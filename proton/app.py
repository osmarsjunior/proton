"""The :class:`Proton` class: the public API of the library."""

import itertools
import logging
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, Optional, Tuple

from . import browser
from .server import BridgeServer, PageServer, Redacted, check_remote_url, is_url
from .window import Window, can_move_windows, find_window, hide_console

log = logging.getLogger("proton")

#: Seconds to wait for the page to connect after the browser starts.
CONNECT_TIMEOUT = 30.0
#: Where the window waits, out of sight, until the page is ready (see ``hide_until_ready``).
OFFSCREEN_POSITION = (-32000, -32000)
#: Seconds to tolerate a closed socket while the page is navigating.
PAGE_CHANGE_GRACE = 2.0


class _Request:
    """A pending question sent to the page, waiting for its answer."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.value: Any = None


class Proton:
    """A Chromium window controlled from Python.

    Args:
        path: HTML file shown first, or an ``https://`` URL of a remote page.
        root: web root folder; everything under it can be loaded by your pages.
            Defaults to the folder of ``path``. Set it to a parent folder when
            pages reference sibling folders (``../src/app.js``). For a remote
            ``path``, ``root`` is a base URL (``https://site/app/``) and the
            files are fetched from it through the local page server, so the
            page keeps a loopback origin and the bridge stays protected.
        debug: ``1`` enables verbose logging (Python and browser console).
        init_size: initial window ``(width, height)``.
        init_position: initial window ``(x, y)``.
        hide_cmd: hide the console window (Windows only).
        timeout: seconds to wait for answers to ``get_*`` calls.
        hide_until_ready: open the window off-screen and move it into place once
            the page has loaded, hiding the browser logo/URL flash. ``None``
            (default) enables it only where it is reliable (Windows).
    """

    def __init__(
        self,
        path: str,
        debug: int = 0,
        init_size: Tuple[int, int] = (400, 560),
        init_position: Tuple[int, int] = (0, 0),
        hide_cmd: bool = True,
        timeout: float = 5.0,
        hide_until_ready: Optional[bool] = None,
        root: Optional[str] = None,
    ):
        self.remote = is_url(path)
        if self.remote:
            check_remote_url(path)
            self.path = path
            self.root = root if root else path.rsplit("/", 1)[0]
            if not is_url(self.root):
                raise ValueError("root must be a URL when path is a URL: %s" % root)
            check_remote_url(self.root)
            if not self.root.endswith("/"):
                self.root += "/"
        else:
            if root and is_url(root):
                raise ValueError("root is a URL but path is a local file: %s" % path)
            self.path = os.path.abspath(path)
            if not os.path.isfile(self.path):
                raise FileNotFoundError("HTML file not found: %s" % path)
            self.root = os.path.abspath(root) if root else os.path.dirname(self.path)
            if not os.path.isdir(self.root):
                raise NotADirectoryError("root is not a folder: %s" % root)
        if self._relative_to_root(self.path) is None:
            raise ValueError("%s is outside the web root (%s)" % (path, self.root))

        self.debug = debug
        self.init_size = init_size
        self.init_position = init_position
        self.hide_cmd = hide_cmd
        self.timeout = timeout
        self.hide_until_ready = can_move_windows() if hide_until_ready is None else hide_until_ready

        #: Native window controller (resize, maximize, close...). Set after start.
        self.window: Optional[Window] = None
        self.signals: Dict[str, Callable[[dict], Any]] = {}

        self._token = secrets.token_urlsafe(24)
        self._ids = itertools.count(1)
        self._requests: Dict[int, _Request] = {}
        self._page_server: Optional[PageServer] = None
        self._bridge: Optional[BridgeServer] = None
        self._process = None
        self._user_data_dir: Optional[str] = None

        self._connected = threading.Event()
        self._closed = threading.Event()    # close() has started
        self._finished = threading.Event()  # close() has released everything
        self._close_lock = threading.Lock()
        self._changing_page = False
        self._disconnected_at = 0.0
        self._started = False

        if debug:
            logging.getLogger("proton").setLevel(logging.DEBUG)
            if not logging.getLogger().handlers:
                logging.basicConfig(format="%(asctime)s %(name)s %(levelname)s %(message)s")

    # ------------------------------------------------------------ properties

    @property
    def active(self) -> bool:
        """``True`` while the window is open."""
        return self._started and not self._closed.is_set()

    @property
    def port(self) -> int:
        """Port of the WebSocket server."""
        return self._bridge.port if self._bridge else 0

    # ------------------------------------------------------------- lifecycle

    def start(self, func: Optional[Callable] = None, *args, **kwargs) -> None:
        """Open the window, run ``func(*args, **kwargs)`` in a thread and block until it closes."""
        self._launch()
        if func is not None:
            threading.Thread(
                target=self._run_user_code, args=(func, args, kwargs), daemon=True
            ).start()
        self.wait()

    def wait(self) -> None:
        """Block until the window is closed (Ctrl+C closes it)."""
        try:
            while not self._finished.wait(0.5):
                pass
        except KeyboardInterrupt:
            log.info("interrupted")
            self.close()

    def close(self) -> None:
        """Close the window and release every resource. Safe to call many times."""
        with self._close_lock:
            if self._closed.is_set():
                self._finished.wait(10)  # another thread is already closing
                return
            self._closed.set()
        try:
            self._release()
        finally:
            self._finished.set()

    def _release(self) -> None:
        if self.window:
            self.window.close()
        if self._bridge:
            self._bridge.stop()
        if self._page_server:
            self._page_server.stop()
        if self._process:
            self._stop_browser()
        # Remove the temporary browser profile (retry: the browser may still hold files).
        if self._user_data_dir:
            for _ in range(15):
                shutil.rmtree(self._user_data_dir, ignore_errors=True)
                if not os.path.exists(self._user_data_dir):
                    break
                time.sleep(0.2)

    def _stop_browser(self) -> None:
        """Terminate the browser (and, on Windows, its child processes)."""
        process = self._process
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        elif process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()

    def _run_user_code(self, func: Callable, args: tuple, kwargs: dict) -> None:
        try:
            func(*args, **kwargs)
        except Exception:
            log.exception("error in user function")

    def _start_servers(self) -> None:
        if self.remote:
            self._page_server = PageServer(None, remote_root=self.root)
        else:
            self._page_server = PageServer(self.root)
        self._page_server.start()
        self._bridge = BridgeServer(
            self._token,
            on_message=self._process_message,
            on_connect=self._on_connect,
            on_disconnect=self._on_disconnect,
            origins=["http://%s:%d" % (self._page_server.host, self._page_server.port)],
        )
        self._bridge.start()
        self._started = True

    def _launch(self) -> None:
        if self.hide_cmd:
            hide_console()
        try:
            self._start_servers()
            self._user_data_dir = tempfile.mkdtemp(prefix="proton_")
            start_position = OFFSCREEN_POSITION if self.hide_until_ready else self.init_position
            self._process = browser.launch(
                self._page_url(self.path), self.init_size, start_position, self._user_data_dir
            )
            if not self._connected.wait(CONNECT_TIMEOUT):
                raise TimeoutError("the browser did not connect to Proton in time")
            self._locate_window()
        except BaseException:
            self.close()
            raise
        threading.Thread(target=self._watch, daemon=True).start()

    def _locate_window(self) -> None:
        """Find the native window by giving the page a unique, temporary title."""
        title = "proton_%d" % self.port
        self._send({"action": "title", "title": title, "find": True})
        self.window = find_window(title, self._process)
        self._send({"action": "title", "restore": True})
        if self.hide_until_ready:
            self._wait_title_restored(title)
            self.window.move(*self.init_position)
        self.window.activate()

    def _wait_title_restored(self, temporary_title: str, timeout: float = 2.0) -> None:
        """Wait until the temporary title is gone so it is never seen by the user."""
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            current = self.window._title_with_timeout(remaining)
            if current is None or temporary_title not in current:
                return
            time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))

    def _watch(self) -> None:
        """Close everything when the user closes the window."""
        while not self._closed.is_set():
            if not self._bridge.connected:
                grace = PAGE_CHANGE_GRACE if self._changing_page else 0.0
                if time.monotonic() - self._disconnected_at >= grace:
                    break
            elif self.window is not None and not self.window.visible:
                break
            time.sleep(0.05)
        self.close()

    # ------------------------------------------------------ bridge callbacks

    def _on_connect(self) -> None:
        self._connected.set()

    def _on_disconnect(self) -> None:
        self._disconnected_at = time.monotonic()

    def _process_message(self, data: dict) -> None:
        action = data.get("action")
        log.debug("<< %s", data)

        if action == "response":
            request = self._requests.pop(data.get("rid"), None)
            if request:
                request.value = data.get("text")
                request.event.set()
            return
        if action == "success":
            self._changing_page = False
            return

        handler = self.signals.get(action)
        if handler is None:
            log.debug("no signal registered for %r", action)
            return
        threading.Thread(target=self._run_signal, args=(handler, data), daemon=True).start()

    @staticmethod
    def _run_signal(handler: Callable, data: dict) -> None:
        try:
            handler(data)
        except Exception:
            log.exception("error in signal handler")

    # ------------------------------------------------------------- messaging

    def signal(self, action: str, function: Callable[[dict], Any]) -> None:
        """Run ``function(data)`` (in a thread) when the page sends ``{"action": action, ...}``."""
        if not callable(function):
            raise TypeError("function must be callable")
        self.signals[action] = function

    def send_signal(self, data: dict) -> None:
        """Send a raw JSON command to the page (queued until the page connects)."""
        if self._bridge is None:
            raise RuntimeError("Proton is not started")
        self._send(data)

    def _send(self, data: dict) -> None:
        log.debug(">> %s", Redacted(data))
        self._bridge.send(data)

    def _request(self, data: dict) -> Any:
        """Send ``data`` and wait (up to ``self.timeout``) for the page's answer."""
        rid = next(self._ids)
        request = _Request()
        self._requests[rid] = request
        self.send_signal(dict(data, rid=rid))
        if not request.event.wait(self.timeout):
            self._requests.pop(rid, None)
            log.warning("no answer from the page for %s", data)
            return None
        return request.value

    # ----------------------------------------------------------- reading data

    def _get_by_id(self, element_id: str, kind: str, **extra) -> Any:
        return self._request(dict(action="getById", id=element_id, type=kind, **extra))

    def get_form_data(self, id: str) -> Optional[dict]:
        """Return the fields of a ``<form id=...>`` as a dict."""
        return self._get_by_id(id, "getFormData")

    def get_value_by_id(self, id: str) -> Any:
        """``element.value`` of an input/select."""
        return self._get_by_id(id, "getValueById")

    def get_text_by_id(self, id: str) -> Optional[str]:
        """``element.innerHTML``."""
        return self._get_by_id(id, "getTextById")

    def get_object(self, id: str, obj: str) -> Any:
        """Any property path of an element, e.g. ``get_object("box", "style.color")``."""
        return self._get_by_id(id, "getObject", obj=obj)

    def is_checked_id(self, id: str) -> Optional[bool]:
        """``element.checked`` of a checkbox."""
        return self._get_by_id(id, "isCheckedId")

    def get_radio_checked(self, name: str) -> Optional[str]:
        """Value of the checked radio button in the group ``name``."""
        return self._request({"action": "getRadioChecked", "name": name})

    # ----------------------------------------------------------- writing data

    def _set_by_id(self, element_id: str, value: Any, kind: str, **extra) -> None:
        self.send_signal(dict(action="setById", id=element_id, text=value, type=kind, **extra))

    def set_text_by_id(self, id: str, text: str) -> None:
        """Set ``element.innerHTML``."""
        self._set_by_id(id, text, "setTextById")

    def set_value_by_id(self, id: str, value: Any) -> None:
        """Set ``element.value``."""
        self._set_by_id(id, value, "setValueById")

    def set_object(self, id: str, value: Any, obj: str) -> None:
        """Set any property path of an element, e.g. ``set_object("box", "red", "style.color")``."""
        self._set_by_id(id, value, "setObject", obj=obj)

    def check_id(self, id: str, checked: bool = True) -> None:
        """Check or uncheck a checkbox."""
        self._set_by_id(id, checked, "checkId")

    def set_radio_checked(self, name: str, value: str) -> None:
        """Check the radio button of group ``name`` whose value is ``value``."""
        self.send_signal({"action": "setRadioChecked", "name": name, "value": value})

    def run_function(self, function: str, args: Optional[list] = None) -> None:
        """Call ``function(args)`` defined in the page's JavaScript (``args`` is one value, e.g. a list)."""
        data: Dict[str, Any] = {"action": "function", "function": function}
        if args:
            data["args"] = args
        self.send_signal(data)

    # ----------------------------------------------------------------- window

    def set_title(self, title: str) -> None:
        """Change the window title."""
        self.send_signal({"action": "title", "title": title})

    def resize(self, width: int, height: int) -> None:
        """Resize the window (needs a native window backend: pygetwindow, pf or xdotool)."""
        self._require_window().resize(width, height)

    def _require_window(self) -> Window:
        if self.window is None:
            raise RuntimeError("the window is not available yet")
        return self.window

    def location(self, url: str) -> None:
        """Navigate to a raw URL. The new page must load ``main.js`` itself, or the window closes."""
        self.send_signal({"action": "url", "url": url})

    def new_page(self, path: str) -> None:
        """Navigate to another HTML file located inside the web root."""
        self._changing_page = True
        try:
            self.location(self._page_url(path))
        except BaseException:
            self._changing_page = False
            raise

    def new_page_static(self, path: str) -> None:
        """Replace the page body with the HTML of ``path`` (scripts are NOT executed)."""
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            self.send_signal({"action": "newPage", "page": handle.read()})

    def _relative_to_root(self, absolute: str) -> Optional[str]:
        """Path of ``absolute`` relative to the web root, or ``None`` if it is outside."""
        if self.remote:
            url = absolute.split("#", 1)[0].split("?", 1)[0]
            if not url.startswith(self.root):
                return None
            relative = url[len(self.root):]
            decoded = urllib.parse.unquote(relative)
            return None if any(part == ".." for part in decoded.split("/")) else relative
        try:
            relative = os.path.relpath(absolute, self.root)
        except ValueError:  # different drive on Windows
            return None
        return None if relative.startswith("..") else relative

    def _page_url(self, path: str) -> str:
        if self._page_server is None:
            raise RuntimeError("Proton is not started")
        if self.remote:
            # a full URL, or a path relative to the remote root ("pages/other.html")
            url = path if is_url(path) else urllib.parse.urljoin(self.root, path)
            relative = self._relative_to_root(url)
            if relative is None:
                raise ValueError("%s is outside the web root (%s)" % (path, self.root))
            local_path = relative  # already URL-encoded
        else:
            absolute = os.path.abspath(path)
            if not os.path.isfile(absolute):
                raise FileNotFoundError("HTML file not found: %s" % path)
            relative = self._relative_to_root(absolute)
            if relative is None:
                raise ValueError("%s is outside the web root (%s)" % (path, self.root))
            local_path = urllib.parse.quote(relative.replace(os.sep, "/"))
        query = urllib.parse.urlencode(
            {
                "url": "%s:%d" % (self._bridge.host, self._bridge.port),
                "token": self._token,
                "debug": int(bool(self.debug)),
            }
        )
        return "http://%s:%d/%s?%s" % (
            self._page_server.host,
            self._page_server.port,
            local_path,
            query,
        )

    # ----------------------------------------------- legacy (v1) camelCase API

    getFormData = get_form_data
    getValueById = get_value_by_id
    getTextById = get_text_by_id
    getObject = get_object
    isCheckedId = is_checked_id
    getRadioChecked = get_radio_checked
    setTextById = set_text_by_id
    setValueById = set_value_by_id
    setObject = set_object
    setRadioChecked = set_radio_checked
    runFunction = run_function
    setTitle = set_title
    newPage = new_page
    newPageStatic = new_page_static

    def checkId(self, text: bool, id: str) -> None:  # noqa: N802 (v1 argument order)
        self.check_id(id, text)

    @property
    def janela(self) -> Optional[Window]:
        """Legacy alias of :attr:`window`."""
        return self.window
