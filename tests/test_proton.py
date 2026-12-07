import asyncio
import json
import threading
import urllib.error
import urllib.request

import pytest
import websockets

from proton import Proton, browser
from proton.server import SCRIPT_URL, inject_script


# ------------------------------------------------------------------ browser


def test_find_browser_env_override(monkeypatch):
    monkeypatch.setattr(browser.shutil, "which", lambda name: "/opt/mybrowser" if name == "mybrowser" else None)
    monkeypatch.setenv(browser.BROWSER_ENV, "mybrowser")
    assert browser.find_browser() == "/opt/mybrowser"


def test_find_browser_linux_path(monkeypatch):
    monkeypatch.delenv(browser.BROWSER_ENV, raising=False)
    monkeypatch.setattr(browser.sys, "platform", "linux")
    monkeypatch.setattr(
        browser.shutil, "which", lambda name: "/usr/bin/chromium" if name == "chromium" else None
    )
    assert browser.find_browser() == "/usr/bin/chromium"


def test_find_browser_none(monkeypatch):
    monkeypatch.delenv(browser.BROWSER_ENV, raising=False)
    monkeypatch.setattr(browser.sys, "platform", "linux")
    monkeypatch.setattr(browser.shutil, "which", lambda name: None)
    assert browser.find_browser() is None


def test_build_command():
    cmd = browser.build_command("/bin/chrome", "http://x/", (300, 400), (1, 2), "/tmp/p")
    assert cmd[0] == "/bin/chrome"
    assert "--app=http://x/" in cmd
    assert "--window-size=300,400" in cmd
    assert "--window-position=1,2" in cmd
    assert "--user-data-dir=/tmp/p" in cmd


# ------------------------------------------------------------ script inject


@pytest.mark.parametrize(
    "html, expected_before",
    [
        ("<html><head></head><body></body></html>", "</head>"),
        ("<html><body>hi</body></html>", "</body>"),
        ("<p>fragment</p>", None),
    ],
)
def test_inject_script(html, expected_before):
    result = inject_script(html)
    assert SCRIPT_URL in result
    if expected_before:
        assert result.index(SCRIPT_URL) < result.index(expected_before)


# -------------------------------------------------------- end to end (no browser)


@pytest.fixture
def app(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("<html><head></head><body><p id='a'>x</p></body></html>", encoding="utf-8")
    (tmp_path / "style.css").write_text("p{}", encoding="utf-8")
    proton = Proton(str(page), hide_cmd=False, timeout=2)
    proton._start_servers()
    yield proton
    proton._bridge.stop()
    proton._page_server.stop()


def test_page_server_injects_script(app):
    url = "http://127.0.0.1:%d/index.html" % app._page_server.port
    body = urllib.request.urlopen(url).read().decode()
    assert SCRIPT_URL in body
    css = urllib.request.urlopen("http://127.0.0.1:%d/style.css" % app._page_server.port).read()
    assert css == b"p{}"
    js = urllib.request.urlopen("http://127.0.0.1:%d%s" % (app._page_server.port, SCRIPT_URL)).read()
    assert b"WebSocket" in js


def test_page_url_rejects_outside_root(app, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "x.html"
    outside.write_text("<html></html>")
    with pytest.raises(ValueError):
        app._page_url(str(outside))


def _origin(app):
    return "http://127.0.0.1:%d" % app._page_server.port


def _fake_page(app, handler, token=None):
    """Runs a fake browser page in a thread; ``handler(ws)`` is the page logic."""
    ready = threading.Event()
    result = {}

    async def run():
        uri = "ws://127.0.0.1:%d" % app.port
        async with websockets.connect(uri, origin=_origin(app)) as ws:
            await ws.send(json.dumps({"action": "success", "token": token or app._token}))
            ready.set()
            await handler(ws, result)

    thread = threading.Thread(target=lambda: asyncio.run(run()), daemon=True)
    thread.start()
    return thread, ready, result


def test_request_response_roundtrip(app):
    async def page(ws, result):
        message = json.loads(await ws.recv())
        result["request"] = message
        await ws.send(json.dumps({"action": "response", "rid": message["rid"], "text": "hello"}))
        await asyncio.sleep(0.2)

    thread, ready, result = _fake_page(app, page)
    assert ready.wait(3)
    assert app.get_value_by_id("name") == "hello"
    thread.join(3)
    assert result["request"]["action"] == "getById"
    assert result["request"]["type"] == "getValueById"
    assert result["request"]["id"] == "name"


def test_messages_queued_until_page_connects(app):
    app.set_text_by_id("a", "queued")

    async def page(ws, result):
        result["message"] = json.loads(await ws.recv())

    thread, ready, result = _fake_page(app, page)
    thread.join(3)
    assert result["message"]["action"] == "setById"
    assert result["message"]["text"] == "queued"


def test_signal_dispatch(app):
    received = threading.Event()
    seen = {}

    def on_login(data):
        seen.update(data)
        received.set()

    app.signal("login", on_login)

    async def page(ws, result):
        await ws.send(json.dumps({"action": "login", "user": "bob"}))
        await asyncio.sleep(0.3)

    _fake_page(app, page)
    assert received.wait(3)
    assert seen["user"] == "bob"


def test_wrong_token_rejected(app):
    async def page(ws, result):
        try:
            await asyncio.wait_for(ws.recv(), 2)
        except websockets.exceptions.ConnectionClosed as error:
            result["closed"] = error.code

    thread, ready, result = _fake_page(app, page, token="wrong")
    thread.join(4)
    assert result.get("closed") == 1008
    assert not app._bridge.connected


@pytest.mark.parametrize("origin", [None, "http://evil.example", "http://127.0.0.1:1"])
def test_foreign_origin_rejected(app, origin):
    async def connect():
        async with websockets.connect("ws://127.0.0.1:%d" % app.port, origin=origin):
            pass

    with pytest.raises(websockets.exceptions.InvalidHandshake):
        asyncio.run(connect())


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_foreign_host_header_rejected(app, method):
    request = urllib.request.Request(
        app._page_url(app.path), headers={"Host": "evil.example"}, method=method
    )
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=3)
    assert error.value.code == 403


def test_token_not_logged(app, caplog):
    caplog.set_level("DEBUG", logger="proton")
    urllib.request.urlopen(app._page_url(app.path), timeout=3).close()
    app.new_page(app.path)
    assert "token=***" in caplog.text
    assert app._token not in caplog.text


def test_request_timeout_returns_none(app):
    assert app.get_text_by_id("nobody") is None


def test_inject_adds_placeholder_title_and_blank_icon():
    result = inject_script("<html><head></head><body></body></html>")
    assert "<title>Proton</title>" in result
    assert 'rel="icon" href="data:,"' in result


def test_inject_keeps_existing_title_and_icon():
    html = '<html><head><title>X</title><link rel="icon" href="a.ico"></head></html>'
    result = inject_script(html)
    assert "<title>Proton</title>" not in result
    assert "data:," not in result
    assert SCRIPT_URL in result


def test_inject_replaces_legacy_main_js_instead_of_duplicating():
    html = (
        '<html><head><!-- <script src="old/main.js"></script> --></head><body>'
        '<script src="../src/components/main.js"></script></body></html>'
    )
    result = inject_script(html)
    assert result.count(SCRIPT_URL) == 1
    assert "../src/components/main.js" not in result
    assert "<!-- <script src=\"old/main.js\"></script> -->" in result  # comment untouched


def test_root_allows_sibling_folders(tmp_path):
    (tmp_path / "pages").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "pages" / "main.html").write_text(
        '<html><head><script src="../src/app.js"></script></head></html>', encoding="utf-8"
    )
    (tmp_path / "src" / "app.js").write_text("var x=1;", encoding="utf-8")
    proton = Proton(str(tmp_path / "pages" / "main.html"), root=str(tmp_path), hide_cmd=False)
    proton._start_servers()
    try:
        base = "http://127.0.0.1:%d" % proton._page_server.port
        assert urllib.request.urlopen(base + "/src/app.js").read() == b"var x=1;"
        assert "/pages/main.html" in proton._page_url(str(tmp_path / "pages" / "main.html"))
    finally:
        proton._bridge.stop()
        proton._page_server.stop()


def test_page_outside_root_rejected(tmp_path):
    (tmp_path / "a").mkdir()
    page = tmp_path / "x.html"
    page.write_text("<html></html>")
    with pytest.raises(ValueError):
        Proton(str(page), root=str(tmp_path / "a"), hide_cmd=False)
