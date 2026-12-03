# To-do list

A small list kept in Python. The page only sends signals; Python owns the state and redraws the page.

| Proton call | Used for |
|---|---|
| `signal("add", fn)` / `signal("clear", fn)` | run Python when a button is pressed |
| `set_text_by_id("list", html)` | redraw the list (this sets `innerHTML`, so escape user text) |
| `set_value_by_id("task", "")` | empty the input after adding |

```bash
python examples/todo/main.py
```
