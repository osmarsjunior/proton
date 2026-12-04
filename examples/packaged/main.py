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
        self.proton.start(lambda: self.proton.set_text_by_id("where", f"Running as a {mode}."))


if __name__ == "__main__":
    Gui()
