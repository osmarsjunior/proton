"""{{name}} - a Proton app. Run it with: python main.py"""

import html
import os
import sys

from proton import Proton


def resource_path(filename):
    """Find a file next to this script, or inside a PyInstaller executable."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


def main():
    app = Proton(resource_path("index.html"), init_size=(360, 320), hide_cmd=False)

    def on_greet(data):
        # set_text_by_id writes innerHTML, so escape what the user typed.
        name = html.escape(data.get("name") or "world")
        app.set_text_by_id("status", "Hello, " + name + "!")

    app.signal("greet", on_greet)  # runs when the page sends {"action": "greet", ...}
    app.start()  # blocks until the window is closed


if __name__ == "__main__":
    main()
