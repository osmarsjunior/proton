# Shipping a Proton app as one executable (PyInstaller)

🇧🇷 [Português](pyinstaller.pt-BR.md)

A Proton app is a Python script plus HTML/CSS/JS files, so a one-file executable has to carry
both. A working example lives in [`examples/packaged`](../examples/packaged).

```bash
pip install proton-gui pyinstaller    # or: pip install . pyinstaller (in a clone)
cd examples/packaged
pyinstaller --onefile --name packaged-demo \
  --add-data "index.html:." --add-data "style.css:." \
  --collect-data proton \
  main.py
```

In a clone, do not use an editable install (`pip install -e .`): PyInstaller may leave Proton's code
out of the executable, which then fails with `ImportError: cannot import name 'Proton' from 'proton'`.

On **Windows** the `--add-data` separator is `;` instead of `:`, and the `\` line continuation above does not work in PowerShell or `cmd`. Use one line:

```bat
pyinstaller --onefile --name packaged-demo --add-data "index.html;." --add-data "style.css;." --collect-data proton main.py
```

## What has to go inside

1. **Your pages** (HTML, CSS, JS, images): one `--add-data "source:destination"` per file or folder
   (`--add-data "web:web"` copies a whole folder).
2. **Proton's own script**, `proton/static/main.js`: `--collect-data proton` adds it. Without it the
   page never connects (no `main.js`, so no `signal()` or `get_*`): `start()` waits for the page and
   raises `TimeoutError` ("the browser did not connect to Proton in time"), and the app closes. On
   Windows the window sits off-screen while it waits. If you run
   PyInstaller against a source folder that is not installed, use
   `--add-data "path/to/proton/static:proton/static"` instead.

## Finding the pages at runtime

A one-file build unpacks to a temporary folder at start-up and PyInstaller exposes it as
`sys._MEIPASS`. Resolve your HTML from there when frozen, and from the script folder otherwise:

```python
import os
import sys

def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)

app = Proton(resource_path("index.html"))
```

Use `sys.frozen` (`getattr(sys, "frozen", False)`) if you need to know whether you are running
the executable.

## Notes

- **Windows:** build on Windows for a `.exe`. Add `--noconsole` to hide the console window
  (`hide_cmd=True` in `Proton(...)` is the default).
- **Linux:** build on Linux; the result needs a Chromium-based browser installed on the target
  machine, like the script does. Building on an older distribution gives the widest compatibility.
- **Browser:** Proton opens the system browser in app mode; the executable does not bundle one.
- Pages that use `../` to reach sibling folders need `root=` set in `Proton(...)` (see the
  [API reference](api.md)) and the same folder layout inside the bundle.
