# Changelog

## [2.2.0](https://github.com/osmarsjunior/proton/compare/v2.1.0...v2.2.0) (2026-12-18)


### Features

* load the interface from an https:// URL through the local page server ([#32](https://github.com/osmarsjunior/proton/issues/32)) ([245d00a](https://github.com/osmarsjunior/proton/commit/245d00a2701b3b8680184f96f39cfee6ee404a71))


### Bug Fixes

* check Origin and Host on local servers, keep token out of logs ([#30](https://github.com/osmarsjunior/proton/issues/30)) ([e56316d](https://github.com/osmarsjunior/proton/commit/e56316d1cd4ff7d7bd42d7df366df5a0b81b1da2))
* hide console flash when taskkill stops the browser on Windows ([#35](https://github.com/osmarsjunior/proton/issues/35)) ([a4dfdc0](https://github.com/osmarsjunior/proton/commit/a4dfdc0d24f41d60aa45c30c9ccc4fcaa98f4f49))
* restore Linux window control with the current CLI  ([#33](https://github.com/osmarsjunior/proton/issues/33)) ([00b1b7d](https://github.com/osmarsjunior/proton/commit/00b1b7dda5735d32a559d7cb99f423038e345a27))

## [2.1.0](https://github.com/osmarsjunior/proton/compare/v2.0.1...v2.1.0) (2026-12-05)


### Features

* add Wayland window control on Linux ([#17](https://github.com/osmarsjunior/proton/issues/17)) ([1a11545](https://github.com/osmarsjunior/proton/commit/1a11545bf6af69306aec20eadf9d80ff55a4e479))

## 2.0.1

### Added
- `root=` option: serve a parent folder so pages can load sibling folders with `../`.

### Fixed
- README images and links use absolute URLs so they render on PyPI.
- Pages that already include a `main.js` (Proton 1.x) no longer get a second copy injected; the old tag is replaced by the current script.

## 2.0.0

### Added
- Linux and macOS support: browser discovery on `PATH`, `$PROTON_BROWSER`, `xdotool`/`wmctrl` window control and a process-only fallback.
- Built-in HTTP server that serves pages and injects `main.js` (no more temporary HTML files).
- WebSocket authentication with a random per-run token.
- snake_case API (`set_text_by_id`, `get_value_by_id`, `check_id(id, checked)`, …); v1 camelCase names kept as aliases.
- `run_function` now works on the page side; `close()`, `active`, `window`.
- Request ids so concurrent `get_*` calls can't mix up answers.
- English and Portuguese documentation, MIT license, contributing guide, tests and CI.

- `hide_until_ready`: the window opens off-screen and is moved into place once the page and title are loaded; pages also get a placeholder `<title>` and blank favicon when they have none (no browser logo / raw URL flash).
- `debug=1` keeps the native right-click menu so **Inspect** works.
- `ROADMAP.md` (English/Portuguese) with the plan for an Electron-style runtime.

### Changed
- `proton.py` split into the `proton` package: `app`, `browser`, `window`, `server`, `static/main.js`.
- `start(*args)` is now `start(func=None, *args, **kwargs)`; the browser is connected before `func` runs.
- Window title lookup, window closing and the temporary browser profile are cleaned up reliably.
- Uses `logging` instead of `print`.
- `pyautogui` replaced by `pygetwindow` (Windows only dependency).
- Servers bind to `127.0.0.1` instead of `0.0.0.0` / `127.1.1.1`.
- Pages loaded with `new_page()` must be inside the first page's folder.

### Removed
- `eval` from `main.js` (`setObject`/`getObject` now use safe property paths) and the raw `cmd` action.
- Windows-only `abrir.bat`, an author-specific browser path (use `PROTON_BROWSER` instead) and the `thread()` helper.

### Notes
- `main.js` follows the latest in-house version: F1-F12 and most Ctrl shortcuts are blocked (not in debug mode), `encerra()` is a no-op in debug mode, and `function` passes `args` as a single argument.
