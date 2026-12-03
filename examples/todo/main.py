"""To-do list: the page sends signals, Python keeps the state and updates the page.

Uses signal(), set_text_by_id() and set_value_by_id().

Run from the repository root:  python examples/todo/main.py
"""

import html
import os

from proton import Proton

HERE = os.path.dirname(os.path.abspath(__file__))


class TodoApp:
    def __init__(self):
        self.tasks = []
        self.proton = Proton(os.path.join(HERE, "index.html"), init_size=(420, 420))
        # Runs in a thread whenever the page sends {"action": "add", ...} or {"action": "clear"}.
        self.proton.signal("add", self.on_add)
        self.proton.signal("clear", self.on_clear)
        self.proton.start(self.render)

    def on_add(self, data):
        text = (data.get("text") or "").strip()
        if text:
            self.tasks.append(text)
            self.proton.set_value_by_id("task", "")  # empty the input box
        self.render()

    def on_clear(self, data):
        self.tasks.clear()
        self.render()

    def render(self):
        # set_text_by_id sets innerHTML, so escape what the user typed.
        items = "".join(f"<li>{html.escape(task)}</li>" for task in self.tasks)
        self.proton.set_text_by_id("list", items)
        self.proton.set_text_by_id("count", f"{len(self.tasks)} task(s)")


if __name__ == "__main__":
    TodoApp()
