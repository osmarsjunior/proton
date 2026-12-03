# Form validation

The page sends one `submit` signal. Python then reads every field with `get_form_data("form")`,
validates them in a plain function (easy to unit test) and writes the result back with `set_text_by_id`.

```bash
python examples/form_validation/main.py
```

Note: `get_form_data` returns the fields by their `name`. An unchecked checkbox is missing from the result.
