"""Remote pages: the local page server proxies an https:// site (loopback http in tests)."""

import functools
import http.client
import threading
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from proton import Proton
from proton.server import SCRIPT_URL, check_remote_url, remote_join


class _Site(SimpleHTTPRequestHandler):
    """Fake remote site; ``/jump`` redirects to another host."""

    def do_GET(self):  # noqa: N802
        if self.path.endswith("/jump"):
            self.send_response(302)
            self.send_header("Location", "http://evil.example/steal.html")
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, *args):
        pass


@pytest.fixture
def site(tmp_path):
    """Serves ``tmp_path`` like a remote site: ``ui/pages/main.html`` + ``ui/src/app.js``."""
    ui = tmp_path / "ui"
    (ui / "pages").mkdir(parents=True)
    (ui / "src").mkdir()
    (ui / "pages" / "main.html").write_text(
        '<html><head><script src="../src/app.js"></script></head><body>remote</body></html>',
        encoding="utf-8",
    )
    (ui / "pages" / "other.html").write_text("<html><body>other</body></html>", encoding="utf-8")
    (ui / "src" / "app.js").write_text("var remote=1;", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the root", encoding="utf-8")

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Site, directory=str(tmp_path)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def remote_app(site):
    app = Proton(site + "ui/pages/main.html", root=site + "ui/", hide_cmd=False)
    app._start_servers()
    yield app
    app._bridge.stop()
    app._page_server.stop()


def _local(app, path):
    return "http://127.0.0.1:%d/%s" % (app._page_server.port, path)


def test_remote_html_gets_the_bridge_script(remote_app):
    body = urllib.request.urlopen(_local(remote_app, "pages/main.html")).read().decode()
    assert "remote" in body
    assert SCRIPT_URL in body


def test_remote_assets_pass_through(remote_app):
    assert urllib.request.urlopen(_local(remote_app, "src/app.js")).read() == b"var remote=1;"


def test_bridge_script_is_served_locally(remote_app):
    assert b"WebSocket" in urllib.request.urlopen(_local(remote_app, SCRIPT_URL.lstrip("/"))).read()


def test_page_url_points_to_the_loopback_proxy(remote_app, site):
    url = remote_app._page_url(remote_app.path)
    assert url.startswith("http://127.0.0.1:%d/pages/main.html?" % remote_app._page_server.port)
    assert "token=" in url
    # relative paths and full URLs inside the root both work for new pages
    assert "/pages/other.html?" in remote_app._page_url("pages/other.html")
    assert "/pages/other.html?" in remote_app._page_url(site + "ui/pages/other.html")


def test_page_url_outside_the_remote_root_is_rejected(remote_app, site):
    with pytest.raises(ValueError):
        remote_app._page_url(site + "secret.txt")
    with pytest.raises(ValueError):
        remote_app._page_url("https://other.example/ui/pages/main.html")


def test_dot_dot_cannot_escape_the_remote_root(remote_app):
    conn = http.client.HTTPConnection("127.0.0.1", remote_app._page_server.port, timeout=5)
    conn.request("GET", "/pages/%2e%2e/%2e%2e/secret.txt")
    response = conn.getresponse()
    assert response.status == 404
    assert b"outside the root" not in response.read()


def test_redirect_to_another_host_is_not_followed(remote_app):
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(_local(remote_app, "jump"))
    assert error.value.code == 502


def test_missing_remote_file_is_404(remote_app):
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(_local(remote_app, "pages/nope.html"))
    assert error.value.code == 404


def test_foreign_host_header_still_rejected(remote_app):
    request = urllib.request.Request(_local(remote_app, "pages/main.html"),
                                     headers={"Host": "evil.example"})
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 403


def test_root_defaults_to_the_folder_of_the_url(site):
    app = Proton(site + "ui/pages/main.html", hide_cmd=False)
    assert app.root == site + "ui/pages/"


@pytest.mark.parametrize("url", [
    "http://example.com/app/main.html",      # plain http outside loopback
    "ftp://example.com/main.html",
    "https:///no-host.html",
])
def test_only_https_or_loopback_http(url):
    with pytest.raises(ValueError):
        check_remote_url(url)


def test_insecure_remote_page_rejected():
    with pytest.raises(ValueError):
        Proton("http://example.com/app/main.html", hide_cmd=False)


def test_page_outside_remote_root_rejected():
    with pytest.raises(ValueError):
        Proton("https://example.com/a/main.html", root="https://example.com/b/", hide_cmd=False)


def test_url_root_with_local_page_rejected(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ValueError):
        Proton(str(page), root="https://example.com/", hide_cmd=False)


def test_remote_join():
    root = "https://site.example/ui/"
    assert remote_join(root, "/pages/main.html") == root + "pages/main.html"
    assert remote_join(root, "/pages/../../x") is None
    assert remote_join(root, "/pages/%2E%2E/x") is None
    assert remote_join(root, "/a\\b") is None
