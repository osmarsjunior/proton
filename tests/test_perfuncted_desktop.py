"""Opt-in smoke test for a disposable GNOME or Sway Wayland session.

Run with pf >= 2.3.2, Chromium and PROTON_TEST_REAL_DESKTOP=1 pytest -q
tests/test_perfuncted_desktop.py. The test opens and closes its own window.
"""
import json
import os
import subprocess
import time

import pytest

from proton import Proton
from proton.window import PerfunctedWindow

pytestmark = pytest.mark.skipif(
    os.getenv("PROTON_TEST_REAL_DESKTOP") != "1",
    reason="requires an isolated real Wayland desktop and browser",
)


def query(*args):
    return json.loads(subprocess.check_output(args, text=True, timeout=4))


def eventually(read, predicate):
    deadline = time.monotonic() + 4
    while True:
        state = read()
        if predicate(state):
            return state
        if time.monotonic() >= deadline:
            pytest.fail("unexpected compositor state: %r" % state)
        time.sleep(0.05)


def sway_node(window_id):
    def find(node):
        if str(node.get("id")) == window_id:
            return node
        for child in node.get("nodes", []) + node.get("floating_nodes", []):
            found = find(child)
            if found is not None:
                return found
        return None

    return find(query("swaymsg", "-t", "get_tree"))


def outer_geometry(node):
    rect, deco = node["rect"], node["deco_rect"]
    x, y, w, h = (rect[k] for k in ("x", "y", "width", "height"))
    # Sway's title bar is reported separately from the window rectangle.
    if deco["width"] and deco["height"] and deco["y"] + deco["height"] == y:
        return min(x, deco["x"]), deco["y"], max(w, deco["width"]), h + deco["height"]
    return x, y, w, h


def test_perfuncted_real_desktop(tmp_path, caplog):
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    assert desktop in ("gnome", "sway")
    assert os.environ.get("XDG_SESSION_TYPE") == "wayland"
    sway = desktop == "sway"
    html = tmp_path / "index.html"
    html.write_text("<title>Proton desktop test</title><p>Window test</p>", encoding="utf-8")
    app = Proton(str(html), init_size=(600, 440), init_position=(30, 40), hide_cmd=False)
    try:
        app._launch()
        assert isinstance(app.window, PerfunctedWindow)
        wid = app.window.window_id

        def state():
            return next((row for row in query("pf", "window", "list", "--json")
                         if str(row.get("NativeID") or row.get("ID")) == wid), None)

        def geometry():
            if sway:
                node = sway_node(wid)
                return outer_geometry(node) if node else None
            row = state()
            return tuple(row[k] for k in ("X", "Y", "W", "H")) if row else None

        app.resize(520, 360)
        eventually(geometry, lambda g: g and g[2:] == (520, 360))
        app.window.move(160, 110)
        eventually(geometry, lambda g: g == (160, 110, 520, 360))
        app.window.maximize()
        if sway:
            # Fullscreen and maximize are not interchangeable.
            assert "pf maximize failed:" in caplog.text
            assert not state()["Fullscreen"]
        else:
            eventually(state, lambda row: row and row["Maximized"])
        app.window.minimize()
        if sway:
            eventually(lambda: sway_node(wid),
                       lambda n: n and n["scratchpad_state"] != "none" and not n["visible"])
        else:
            eventually(state, lambda row: row and row["Minimized"])
        app.window.activate()
        eventually(state, lambda row: row and row["Active"] and not row["Minimized"])
        if sway:
            eventually(lambda: sway_node(wid), lambda n: n and n["visible"] and n["focused"])
            subprocess.run(["swaymsg", "[con_id=" + wid + "]", "kill"], check=True,
                           stdout=subprocess.DEVNULL, timeout=4)
        else:
            subprocess.run(["pf", "window", "close", "--id", wid], check=True, timeout=4)
        assert app._finished.wait(10), "external close did not shut down Proton"
        assert not app.active
        assert app._process.poll() is not None
        eventually(state, lambda row: row is None)
    finally:
        app.close()
