"""Real-browser smoke test: launch, WebSocket handshake, set/get round trip, close.

Run it on a machine with a Chromium-based browser and a display. On a headless Linux box:

    xvfb-run -a python scripts/smoke_browser.py

Set PROTON_BROWSER if the browser binary has another name. Exits 0 on success, 1 on any failure
(including a hang, after TIMEOUT seconds, or a temporary profile left behind).
"""

import os
import subprocess
import sys
import tempfile
import threading

from proton import Proton

TIMEOUT = 60
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>smoke</title></head>
<body><p id="t">before</p><input id="i" value="start"></body></html>
"""

results = {}


def run(proton):
    try:
        proton.set_text_by_id("t", "after")
        results["text"] = proton.get_text_by_id("t")
        proton.set_value_by_id("i", "typed")
        results["value"] = proton.get_value_by_id("i")
    except Exception as exc:  # reported below, after close()
        results["error"] = repr(exc)
    finally:
        proton.close()


def on_timeout(proton):
    # os._exit() skips close(), so stop the browser here instead of leaving it running.
    print("FAIL: timed out", file=sys.stderr)
    process = proton._process
    if process is not None and process.poll() is None:
        process.kill()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    os._exit(1)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "smoke.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(PAGE)

        proton = Proton(page, init_size=(400, 300), hide_cmd=False)
        # Fail instead of hanging forever if the browser never connects or never closes.
        watchdog = threading.Timer(TIMEOUT, on_timeout, args=(proton,))
        watchdog.daemon = True
        watchdog.start()
        try:
            proton.start(lambda: run(proton))
        finally:
            watchdog.cancel()

    if "error" in results:
        print("FAIL:", results["error"], file=sys.stderr)
        return 1
    # The browser process must be gone once start() has returned.
    process = proton._process
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        print(f"FAIL: browser process {process.pid} is still running after close()", file=sys.stderr)
        return 1
    # Cleanup check: close() must have removed the temporary browser profile.
    profile = proton._user_data_dir
    if profile and os.path.exists(profile):
        print(f"FAIL: temporary browser profile was not removed: {profile}", file=sys.stderr)
        return 1
    expected = {"text": "after", "value": "typed"}
    if results != expected:
        print(f"FAIL: expected {expected}, got {results}", file=sys.stderr)
        return 1
    print("smoke test OK:", results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
