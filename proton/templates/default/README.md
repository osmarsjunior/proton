# {{name}}

A desktop app built with [Proton](https://github.com/osmarsjunior/proton).

## Run

Needs Python 3.8+ and a Chromium-based browser.

```bash
pip install proton-gui
python main.py
```

- `index.html` is the window.
- `main.py` is the Python side.

## Package as one executable

```bash
pip install pyinstaller
```

Linux and macOS:

```bash
pyinstaller --onefile --name "{{name}}" --add-data "index.html:." --collect-data proton main.py
```

Windows:

```bat
pyinstaller --onefile --name "{{name}}" --add-data "index.html;." --collect-data proton main.py
```

More details in the
[packaging guide](https://github.com/osmarsjunior/proton/blob/main/docs/pyinstaller.md).
