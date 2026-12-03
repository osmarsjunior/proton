"""Form validation: Python reads the whole form with get_form_data() and checks it.

Run from the repository root:  python examples/form_validation/main.py
"""

import os
import re

from proton import Proton

HERE = os.path.dirname(os.path.abspath(__file__))


def validate(form):
    """Return a list of error messages (empty when the form is valid)."""
    errors = []
    if not form.get("name", "").strip():
        errors.append("Name is required.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", form.get("email", "").strip()):
        errors.append("Enter a valid email address.")
    age = form.get("age", "").strip()
    # isdecimal(), not isdigit(): "²".isdigit() is True but int("²") raises ValueError.
    if not age.isdecimal() or not 18 <= int(age) <= 120:
        errors.append("Age must be a number from 18 to 120.")
    if not form.get("terms"):
        errors.append("You must accept the terms.")
    return errors


class Gui:
    def __init__(self):
        self.proton = Proton(os.path.join(HERE, "index.html"), init_size=(380, 420))
        self.proton.signal("submit", self.on_submit)
        self.proton.start()

    def on_submit(self, data):
        # Returns a dict of the form's fields (by their name), or None if the page does not answer.
        form = self.proton.get_form_data("form")
        if form is None:
            # No answer from the page is not the same as an empty form: say so instead of listing errors.
            self.proton.set_text_by_id("message", "<span class='error'>The page did not answer. Try again.</span>")
            return
        errors = validate(form)
        if errors:
            self.proton.set_text_by_id("message", "<span class='error'>" + "<br>".join(errors) + "</span>")
        else:
            self.proton.set_text_by_id("message", "<span class='ok'>Account created.</span>")


if __name__ == "__main__":
    Gui()
