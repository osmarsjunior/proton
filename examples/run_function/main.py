"""run_function: call JavaScript functions that live in the page, from Python.

run_function("name", args) calls window.name(args). args is passed as a single value,
so use a list or a dict when you need more than one.

Run from the repository root:  python examples/run_function/main.py
"""

import os
from time import sleep

from proton import Proton

HERE = os.path.dirname(os.path.abspath(__file__))


class Gui:
    def __init__(self):
        self.proton = Proton(os.path.join(HERE, "index.html"), init_size=(360, 300))
        self.proton.start(self.run)

    def run(self):
        for n, color in enumerate(("tomato", "gold", "mediumseagreen"), start=1):
            self.proton.run_function("setColor", color)
            self.proton.run_function("addLog", {"text": f"color is now {color}", "n": n})
            sleep(1)


if __name__ == "__main__":
    Gui()
