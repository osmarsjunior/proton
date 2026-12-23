<p align="center"><img src="https://raw.githubusercontent.com/osmarsjunior/proton/main/docs/assets/logo.png" alt="Proton logo" width="120"></p>

<p align="center"><a href="https://pypi.org/project/proton-gui/"><img src="https://img.shields.io/pypi/v/proton-gui" alt="PyPI"></a> <a href="https://github.com/osmarsjunior/proton/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT"></a> <a href="https://github.com/osmarsjunior/proton/actions/workflows/ci.yml"><img src="https://github.com/osmarsjunior/proton/actions/workflows/ci.yml/badge.svg" alt="CI"></a></p>

# Proton

**Build desktop-style Python interfaces with plain HTML.** Proton opens your HTML page in a
Chromium-based browser window (app mode, no tabs or address bar) and connects it to Python
through a local WebSocket, so you can read and change the page from your code.

🇧🇷 [Leia em português](https://github.com/osmarsjunior/proton/blob/main/README.pt-BR.md) · 📚 [API reference](https://github.com/osmarsjunior/proton/blob/main/docs/api.md) · 🏗️ [Architecture](https://github.com/osmarsjunior/proton/blob/main/docs/architecture.md) · 🤝 [Contributing](https://github.com/osmarsjunior/proton/blob/main/CONTRIBUTING.md) · 🗺️ [Roadmap](https://github.com/osmarsjunior/proton/blob/main/ROADMAP.md) · 📦 [Packaging (PyInstaller)](https://github.com/osmarsjunior/proton/blob/main/docs/pyinstaller.md)

> Looking for a lightweight **Electron alternative for Python**, or an alternative to **Eel** / **pywebview**?
> Proton lets you write a desktop GUI in HTML/CSS/JS and drive it from Python over a local WebSocket.

<p align="center"><img src="https://raw.githubusercontent.com/osmarsjunior/proton/main/docs/assets/demo.gif" alt="Proton demo: Python code filling in a login form" width="375"></p>

## Features

- Lightweight: ~30 MB for Python + ~10 MB for the window; no bundled browser engine.
- Works on **Windows, Linux and macOS** with Chrome, Chromium, Edge, Brave or Vivaldi.
- Read/write any element by `id`: text, values, checkboxes, radios, forms, any property.
- Page → Python events (`signal`) and Python → page function calls.
- Local-only and authenticated: loopback ports, random token, no `eval`.
- No logo/URL flash on start: the window stays off-screen until the page and title are ready (Windows).
- Debug mode (`debug=1`): right-click → **Inspect**, F12 and DevTools shortcuts enabled.
- No temp HTML files: pages are served by a small built-in HTTP server and the bridge script is injected automatically.

## Installation

```bash
pip install proton-gui
```

Or from source:

```bash
git clone https://github.com/osmarsjunior/proton.git
cd proton
pip install -e .
```

Requirements: Python 3.8+ and one Chromium-based browser installed.

**Linux extras (optional):** Install [Perfuncted](https://github.com/nskaggs/perfuncted) 2.3.2 or newer and
put `pf` on PATH for window control on supported Wayland desktops (GNOME, KDE Plasma and
Sway) and X11. Proton uses it automatically when window discovery succeeds. Check your
desktop's capabilities with `pf info`; individual operations depend on the compositor.
Sway minimizes to its scratchpad and has no separate maximize operation.
On X11, `sudo apt install xdotool wmctrl` remains an alternative. Without a supported
backend, Proton can still run and close the browser. Off-screen startup
(`hide_until_ready`) remains disabled by default on Linux.

Use `PROTON_BROWSER=/path/to/browser` to choose a specific browser.

## Quick start

Create a ready-to-run project:

```bash
proton new myapp      # or: python -m proton new myapp
cd myapp
python main.py
```

Or write the two files by hand:

`index.html`

```html
<html height="300" width="320">
<body>
  <form id="form">
    <input id="user" name="user" placeholder="User">
    <button type="button" onclick="send(JSON.stringify({action: 'login', user: user.value}))">Login</button>
  </form>
  <p id="status"></p>
</body>
</html>
```

`app.py`

```python
from proton import Proton

app = Proton("index.html", init_size=(320, 300))

def on_login(data):
    app.set_text_by_id("status", "Welcome, " + data["user"])

app.signal("login", on_login)   # runs when the page sends {"action": "login", ...}
app.start()                     # blocks until the window is closed
```

A fuller example lives in [examples/basic](https://github.com/osmarsjunior/proton/tree/main/examples/basic) (`python examples/basic/main.py`).
Smaller examples: [todo](https://github.com/osmarsjunior/proton/tree/main/examples/todo) (`signal`, `set_text_by_id`), [form_validation](https://github.com/osmarsjunior/proton/tree/main/examples/form_validation) (`get_form_data`) and [run_function](https://github.com/osmarsjunior/proton/tree/main/examples/run_function) (Python calling JavaScript).

## Debugging

`Proton("index.html", debug=1)` enables verbose logs, keeps the native right-click menu (**Inspect**), unblocks F12 /
Ctrl shortcuts and prevents the window from closing when the connection drops. Without debug, those are disabled so the app feels native.

## HTML tips

- Pages and assets must live under the web root: by default the folder of the first HTML file. If pages use `../` to reach sibling folders, pass `root=` (e.g. `Proton("ui/pages/main.html", root="ui")`).
- The interface can also come from your server over HTTPS: `Proton("https://site.com/app/pages/main.html", root="https://site.com/app/")`. Proton proxies it through its local page server, so the bridge stays protected. See [remote pages](https://github.com/osmarsjunior/proton/blob/main/docs/api.md#remote-pages).
- Pages from Proton 1.x that include their own `main.js` work unchanged: it is replaced by the current one automatically.
- Use `type="button"` on form buttons and identify elements with `id`.
- Don't use `<a href>` for navigation; use `new_page()` from Python.
- Reserved JavaScript names: `send`, `getFormData`, `proton` (plus the legacy `encerra` and `processa`).
- Fix the window size with `<html width="300" height="400">`.

## Upgrading from v1

The v1 camelCase methods (`setTextById`, `getValueById`, …) still work as aliases. Changes to be aware of:
`proton.py` became the `proton` package, `janela` is now `window`, `checkId(text, id)` is now
`check_id(id, checked=True)` (the old call still works), and `start(*args)` is `start(func, *args)`.
See the [changelog](https://github.com/osmarsjunior/proton/blob/main/CHANGELOG.md).

## Roadmap

A self-contained runtime (system WebView / CEF / Node-based shell, Electron-style) is planned — see [ROADMAP.md](https://github.com/osmarsjunior/proton/blob/main/ROADMAP.md).

## Contributing

Contributions of every size are welcome — see [CONTRIBUTING.md](https://github.com/osmarsjunior/proton/blob/main/CONTRIBUTING.md).
Please follow the [Code of Conduct](https://github.com/osmarsjunior/proton/blob/main/CODE_OF_CONDUCT.md).

## License

[MIT](https://github.com/osmarsjunior/proton/blob/main/LICENSE) © Osmar Jr and Proton contributors. Free to use, modify and distribute.
