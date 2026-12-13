# API reference

🇧🇷 [Português](api.pt-BR.md)

```python
from proton import Proton
```

## `Proton(path, debug=0, init_size=(400, 560), init_position=(0, 0), hide_cmd=True, timeout=5.0, hide_until_ready=None, root=None)`

| Argument | Meaning |
|---|---|
| `path` | First HTML file, or the `https://` URL of a remote page. |
| `root` | Web root folder. Defaults to the folder of `path`; set it to a parent folder when pages use `../` to reach sibling folders (`css/`, `src/`). `new_page()` targets must be inside it. For a remote `path`, `root` is a base URL (`https://site.com/app/`). |

### Remote pages

`Proton("https://site.com/app/pages/main.html", root="https://site.com/app/")` loads the
interface from a web server. The window still opens a loopback address: Proton's page server
fetches each file from `root` and injects the bridge script into the HTML, so the Origin/Host
checks and the session token work exactly as with local files.

- Only `https://` is accepted (plain `http://` only for `localhost`/`127.0.0.1`, for development).
- Requests outside `root` are refused (no `../` escapes) and redirects to other places are not followed.
- The remote page can call your Python signals like a local one: only use sites you control.
- `new_page()` accepts a full URL or a path relative to `root` (`"pages/other.html"`).
  `new_page_static()` still reads local files.
| `debug` | `1` turns on verbose logging and browser-console logs. |
| `init_size` / `init_position` | Initial window size / position in pixels. |
| `hide_cmd` | Hide the console window (Windows only). |
| `hide_until_ready` | Open off-screen and show the window only when the page/title are ready (no logo/URL flash). Default: on for Windows. |
| `timeout` | Seconds to wait for an answer to a `get_*` call (returns `None` on timeout). |

## Lifecycle

| Method | Description |
|---|---|
| `start(func=None, *args, **kwargs)` | Opens the window, runs `func` in a thread, blocks until the window closes. |
| `wait()` | Blocks until the window closes (Ctrl+C closes it). |
| `close()` | Closes the window and cleans up. Safe to call repeatedly. |
| `active` | `True` while the window is open. |
| `signal(action, function)` | Runs `function(data)` in a thread when the page sends `{"action": action, ...}`. |
| `send_signal(data)` | Sends a raw JSON command to the page. |

## Reading the page

| Method | Returns |
|---|---|
| `get_value_by_id(id)` | `element.value` |
| `get_text_by_id(id)` | `element.innerHTML` |
| `get_form_data(id)` | `dict` with the form fields |
| `is_checked_id(id)` | checkbox `checked` (bool) |
| `get_radio_checked(name)` | value of the checked radio in the group |
| `get_object(id, "style.color")` | any property path of the element |

All return `None` if the element doesn't exist or the page doesn't answer within `timeout`.

## Writing to the page

| Method | Description |
|---|---|
| `set_text_by_id(id, text)` | sets `innerHTML` |
| `set_value_by_id(id, value)` | sets `value` |
| `check_id(id, checked=True)` | checks/unchecks a checkbox |
| `set_radio_checked(name, value)` | selects a radio by group name and value |
| `set_object(id, value, "style.color")` | sets any property path |
| `run_function("jsFunction", [arg1, ...])` | calls `window.jsFunction(args)` in the page (`args` is passed as a single value: use a list or dict) |

## Window and navigation

| Method | Description |
|---|---|
| `set_title(title)` | window title |
| `resize(w, h)` | needs `pygetwindow` (Windows), `pf` (supported Wayland/X11) or `xdotool` (X11) |
| `window` | native window controller: `resize`, `move`, `maximize`, `minimize`, `activate`, `close`, `visible` |
| `new_page(path)` | navigates to another HTML file **inside the web root** |
| `new_page_static(path)` | replaces the body with the file's HTML (scripts do not run) |
| `location(url)` | raw navigation; the target must load Proton's script or the window closes. Pages from another origin cannot connect |

## From the page (JavaScript)

```js
send(JSON.stringify({ action: "login", user: "bob" }));  // → app.signal("login", ...)
proton.send({ action: "login" });                         // same, accepts objects
getFormData(document.getElementById("form"));             // form → object
proton.close();                                           // close the window (no-op in debug)
```

Legacy v1 camelCase names (`setTextById`, …) remain available as aliases.
So do the Portuguese JavaScript globals `encerra()` (now `proton.close()`) and `processa()`.
