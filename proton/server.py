"""Local servers used by Proton.

* :class:`BridgeServer` - WebSocket server that talks to the page (one client, token protected).
* :class:`PageServer`   - tiny HTTP server that serves your HTML and injects ``main.js``.
  With a remote root it works as a proxy: pages still load from the loopback
  address (so the Origin/Host checks and the token stay the same), but the files
  come from the remote site.
"""

import asyncio
import functools
import hmac
import json
import logging
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, List, Optional, Tuple

import websockets

log = logging.getLogger("proton.server")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
SCRIPT_URL = "/__proton__/main.js"
_SCRIPT_TAG = '<script src="%s"></script>' % SCRIPT_URL


_ICON_RE = re.compile(r"<link[^>]+rel=[\"']?(?:shortcut )?icon", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title[\s>]", re.IGNORECASE)
_BLANK_ICON = '<link rel="icon" href="data:,">'
# A comment (kept untouched) or a <script src=".../main.js"> tag from older Proton pages.
_LEGACY_SCRIPT_RE = re.compile(
    r"""(<!--.*?-->)|<script[^>]+src=["'](?:[^"']*[/\\])?main\.js(?:\?[^"']*)?["'][^>]*>\s*</script>""",
    re.IGNORECASE | re.DOTALL,
)


_TOKEN_RE = re.compile(r"([?&]token=)[\w-]+")


class Redacted:
    """Wraps a log argument so the session token never reaches the logs."""

    def __init__(self, value):
        self._value = value

    def __str__(self) -> str:
        return _TOKEN_RE.sub(r"\1***", str(self._value))


def inject_script(html: str) -> str:
    """Prepare ``html`` for Proton.

    Inserts the bridge script and, when the page has none, a placeholder ``<title>``
    and a blank favicon, so the browser's own logo or the raw URL never show up
    while the page loads. The script goes before ``</head>``, else ``</body>``,
    else at the end.
    """
    # Pages written for Proton 1.x include their own copy of main.js: swap it for ours
    # (an old copy would connect without the token and be rejected).
    replaced = []

    def swap(match):
        if match.group(1):  # HTML comment: leave as is
            return match.group(0)
        replaced.append(True)
        return _SCRIPT_TAG if len(replaced) == 1 else ""

    html = _LEGACY_SCRIPT_RE.sub(swap, html)
    if replaced:
        script = ""
    else:
        script = _SCRIPT_TAG

    extra = ""
    if not _TITLE_RE.search(html):
        extra += "<title>Proton</title>"
    if not _ICON_RE.search(html):
        extra += _BLANK_ICON
    extra += script
    if not extra:
        return html

    lowered = html.lower()
    for marker in ("</head>", "</body>"):
        index = lowered.rfind(marker)
        if index != -1:
            return html[:index] + extra + html[index:]
    return html + extra


class _PageHandler(SimpleHTTPRequestHandler):
    """Serves files from one directory; HTML responses get the Proton script injected."""

    def parse_request(self) -> bool:
        """Refuse any ``Host`` other than our own address (blocks DNS rebinding)."""
        if not super().parse_request():
            return False
        if self.headers.get("Host") != "%s:%d" % self.server.server_address[:2]:
            self.send_error(403, "Forbidden host")
            return False
        return True

    def do_GET(self):  # noqa: N802 (stdlib naming)
        path = self.path.split("?", 1)[0]
        if path == SCRIPT_URL:
            return self._send_file(os.path.join(STATIC_DIR, "main.js"), "application/javascript")

        local = self.translate_path(self.path)
        if os.path.isfile(local) and local.lower().endswith((".html", ".htm")):
            return self._send_file(local, "text/html; charset=utf-8", transform=inject_script)
        return super().do_GET()

    def _send_file(self, path: str, content_type: str, transform: Optional[Callable] = None):
        try:
            with open(path, "rb") as handle:
                body = handle.read()
        except OSError:
            self.send_error(404, "File not found")
            return
        if transform:
            body = transform(body.decode("utf-8", errors="replace")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # route stdlib access logs to logging
        log.debug("http: %s", Redacted(fmt % args))


#: Hosts allowed over plain ``http://`` for remote pages (local development only).
_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
#: Seconds to wait for the remote site.
REMOTE_TIMEOUT = 15.0


def is_url(value: str) -> bool:
    """``True`` for ``http://`` and ``https://`` addresses."""
    return str(value).lower().startswith(("http://", "https://"))


def check_remote_url(url: str) -> None:
    """Refuse remote pages that are not served over HTTPS (loopback ``http`` is allowed).

    The remote page gets the same bridge to Python as a local one, so it must
    come from a source that cannot be tampered with on the way.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and parts.hostname:
        return
    if parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS:
        return
    raise ValueError("remote pages must use https:// (got %s)" % url)


def remote_join(remote_root: str, request_path: str) -> Optional[str]:
    """Remote URL for a request path, or ``None`` if it would leave ``remote_root``."""
    decoded = urllib.parse.unquote(request_path)
    if "\\" in decoded or any(part == ".." for part in decoded.split("/")):
        return None
    url = remote_root + request_path.lstrip("/")
    return url if url.startswith(remote_root) else None


class _SameRootRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects only while they stay under the remote root."""

    def __init__(self, remote_root: str):
        super().__init__()
        self.remote_root = remote_root

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(self.remote_root):
            raise urllib.error.HTTPError(newurl, 502, "redirect outside the remote root", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_remote(url: str, remote_root: str) -> Tuple[bytes, str]:
    """Download ``url`` and return ``(body, content_type)``."""
    opener = urllib.request.build_opener(_SameRootRedirect(remote_root))
    request = urllib.request.Request(url, headers={"User-Agent": "Proton"})
    with opener.open(request, timeout=REMOTE_TIMEOUT) as response:
        content_type = response.headers.get("Content-Type") or "application/octet-stream"
        return response.read(), content_type


class _RemotePageHandler(_PageHandler):
    """Serves the pages of a remote site from the loopback address.

    HTML gets the Proton script injected (as with local files); every other
    file is passed through. Paths outside the remote root are refused.
    """

    def __init__(self, *args, remote_root: str, **kwargs):
        self.remote_root = remote_root
        super().__init__(*args, **kwargs)

    def do_GET(self):  # noqa: N802 (stdlib naming)
        path = self.path.split("?", 1)[0]
        if path == SCRIPT_URL:
            return self._send_file(os.path.join(STATIC_DIR, "main.js"), "application/javascript")

        url = remote_join(self.remote_root, path)
        if url is None:
            self.send_error(404, "File not found")
            return
        try:
            body, content_type = fetch_remote(url, self.remote_root)
        except urllib.error.HTTPError as error:
            self.send_error(error.code if 400 <= error.code < 600 else 502)
            return
        except Exception as error:
            log.warning("remote page unavailable: %s", Redacted(error))
            self.send_error(502, "Remote page unavailable")
            return

        if content_type.split(";")[0].strip().lower() == "text/html" or path.lower().endswith(
            (".html", ".htm")
        ):
            body = inject_script(body.decode("utf-8", errors="replace")).encode("utf-8")
            content_type = "text/html; charset=utf-8"
        self._send_bytes(body, content_type)

    def do_HEAD(self):  # noqa: N802 (stdlib naming)
        self.send_error(405, "Method not allowed")

    def _send_bytes(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


class PageServer:
    """HTTP server for the page files, bound to a free loopback port.

    Args:
        root: local folder with the pages (ignored when ``remote_root`` is set).
        host: loopback address to bind.
        remote_root: base URL (ending in ``/``) of a remote site to serve instead.
    """

    def __init__(self, root: Optional[str], host: str = "127.0.0.1",
                 remote_root: Optional[str] = None):
        self.root = root
        self.host = host
        self.remote_root = remote_root
        if remote_root:
            check_remote_url(remote_root)
            handler = functools.partial(_RemotePageHandler, directory=STATIC_DIR,
                                        remote_root=remote_root)
        else:
            handler = functools.partial(_PageHandler, directory=root)
        self._httpd = ThreadingHTTPServer((host, 0), handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


class BridgeServer:
    """WebSocket server between Python and the page.

    The page must send a first message containing the shared ``token``; anything
    else is rejected. With ``origins``, browsers on any other origin are refused
    during the opening handshake. Messages sent before the page connects are queued and
    delivered in order once it does. A new valid connection replaces the old one
    (this happens when the page navigates).
    """

    AUTH_TIMEOUT = 5.0

    def __init__(
        self,
        token: str,
        on_message: Callable[[dict], None],
        on_connect: Optional[Callable[[], None]] = None,
        on_disconnect: Optional[Callable[[], None]] = None,
        host: str = "127.0.0.1",
        origins: Optional[List[str]] = None,
    ):
        self.host = host
        self.port = 0
        self._origins = origins
        self._token = token
        self._on_message = on_message
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect

        self._lock = threading.Lock()
        self._pending: List[str] = []
        self._ws = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._ready = threading.Event()
        self._error: Optional[BaseException] = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def connected(self) -> bool:
        return self._ws is not None

    # ------------------------------------------------------------ public API

    def start(self, timeout: float = 5.0) -> None:
        self._thread.start()
        if not self._ready.wait(timeout):
            raise RuntimeError("WebSocket server did not start in time")
        if self._error:
            raise RuntimeError("WebSocket server failed to start") from self._error

    def stop(self) -> None:
        loop, stop_event = self._loop, self._stop_event
        if loop and stop_event and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(stop_event.set)
            except RuntimeError:  # loop already closed
                pass

    def send(self, data: Dict) -> None:
        """Send a JSON message to the page (queued until the page connects)."""
        payload = json.dumps(data)
        with self._lock:
            ws = self._ws
            if ws is None:
                self._pending.append(payload)
                return
        future = asyncio.run_coroutine_threadsafe(ws.send(payload), self._loop)
        future.add_done_callback(self._log_send_error)

    # --------------------------------------------------------------- internals

    @staticmethod
    def _log_send_error(future) -> None:
        if not future.cancelled() and future.exception():
            log.debug("send failed: %s", future.exception())

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._serve())
        except Exception as error:  # surfaced by start()
            self._error = error
            self._ready.set()
        finally:
            loop.close()

    async def _serve(self) -> None:
        self._stop_event = asyncio.Event()
        async with websockets.serve(self._handler, self.host, 0, origins=self._origins) as server:
            self.port = server.sockets[0].getsockname()[1]
            self._ready.set()
            await self._stop_event.wait()

    async def _authenticate(self, websocket) -> Optional[dict]:
        try:
            first = await asyncio.wait_for(websocket.recv(), self.AUTH_TIMEOUT)
            hello = json.loads(first)
        except Exception:
            return None
        if not isinstance(hello, dict):
            return None
        token = str(hello.pop("token", ""))
        return hello if hmac.compare_digest(token, self._token) else None

    async def _handler(self, websocket) -> None:
        hello = await self._authenticate(websocket)
        if hello is None:
            log.warning("rejected unauthenticated WebSocket client")
            await websocket.close(1008, "unauthorized")
            return

        previous = self._ws
        if previous is not None:
            await previous.close(1001, "replaced")

        # Flush queued messages in order, then publish the connection.
        while True:
            with self._lock:
                if not self._pending:
                    self._ws = websocket
                    break
                payload = self._pending.pop(0)
            await websocket.send(payload)

        log.debug("page connected")
        if self._on_connect:
            self._on_connect()
        self._on_message(hello)

        try:
            async for message in websocket:
                self._dispatch(message)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            if self._ws is websocket:
                self._ws = None
                log.debug("page disconnected")
                if self._on_disconnect:
                    self._on_disconnect()

    def _dispatch(self, raw) -> None:
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            log.warning("ignoring non-JSON message")
            return
        if isinstance(data, dict):
            self._on_message(data)
