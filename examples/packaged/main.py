"""A Proton app that also works as a single executable built with PyInstaller.

Run as a script:      python examples/packaged/main.py
Build the executable: see docs/pyinstaller.md
"""

import os
import sys

from proton import Proton


def resource_path(name):
    """Path of ``name`` next to this file when run as a script, or in PyInstaller's extraction folder when frozen."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


class Gui:
    def __init__(self):
        mode = "frozen executable" if getattr(sys, "frozen", False) else "plain script"
        self.proton = Proton(resource_path("index.html"), init_size=(380, 220))
        self.smoke_error = None
        self.proton.start(lambda: self.show_running(mode))

    def show_running(self, mode):
        """Set the status text and, in CI, verify the browser round trip."""
        message = f"Running as a {mode}."
        if os.environ.get("PROTON_PACKAGED_SMOKE") != "1":
            self.proton.set_text_by_id("where", message)
            return

        try:
            self.proton.set_text_by_id("where", message)
            actual = self.proton.get_text_by_id("where")
            if actual != message:
                raise RuntimeError(f"packaged smoke expected {message!r}, got {actual!r}")
            print(f"packaged smoke OK: {actual}", flush=True)
        except Exception as exc:  # reported after start() returns, so CI exits nonzero
            self.smoke_error = exc
        finally:
            self.proton.close()


if __name__ == "__main__":
    gui = Gui()
    if gui.smoke_error is not None:
        raise gui.smoke_error
