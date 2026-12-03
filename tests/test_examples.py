import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    path = os.path.join(ROOT, "examples", name, "main.py")
    spec = importlib.util.spec_from_file_location(f"example_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_example_pages_exist():
    for name in ("todo", "form_validation", "run_function"):
        assert os.path.isfile(os.path.join(ROOT, "examples", name, "index.html"))
        assert os.path.isfile(os.path.join(ROOT, "examples", name, "README.md"))


def test_form_validation_rules():
    validate = load("form_validation").validate
    good = {"name": "Ana", "email": "ana@example.com", "age": "30", "terms": "on"}
    assert validate(good) == []
    assert len(validate({})) == 4
    assert validate({**good, "email": "not-an-email"}) == ["Enter a valid email address."]
    assert validate({**good, "age": "17"}) == ["Age must be a number from 18 to 120."]
    assert validate({**good, "terms": None}) == ["You must accept the terms."]
    # "²".isdigit() is True but int("²") raises, so the age check uses isdecimal().
    assert validate({**good, "age": "²"}) == ["Age must be a number from 18 to 120."]
    assert validate({**good, "age": "30.5"}) == ["Age must be a number from 18 to 120."]
    assert validate({**good, "age": " 30 "}) == []
