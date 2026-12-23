# Architecture

🇧🇷 [Português](architecture.pt-BR.md)

```
┌────────────── Python process ──────────────┐        ┌──── Chromium (app mode) ────┐
│ Proton (app.py)                            │        │  your page + main.js        │
│   ├─ PageServer   (server.py) ── HTTP ─────┼───────▶│  served from the web root,  │
│   │                                        │        │  main.js injected           │
│   ├─ BridgeServer (server.py) ◀─ WebSocket ┼───────▶│  token handshake, commands  │
│   ├─ browser.py   find + launch browser    │        └─────────────────────────────┘
│   └─ window.py    native window control    │
└────────────────────────────────────────────┘
```

| Module | Responsibility |
|---|---|
| `proton/app.py` | Public `Proton` class: lifecycle, request/response, signals, page API. |
| `proton/server.py` | `PageServer` (HTTP + script injection) and `BridgeServer` (WebSocket, auth, message queue). |
| `proton/browser.py` | Per-OS browser discovery (`$PROTON_BROWSER`, Program Files, `PATH`, `/Applications`) and command line. |
| `proton/window.py` | Window backends: `pygetwindow` (Windows), `pf` (Wayland/X11), `xdotool`/`wmctrl` (X11), process-only fallback. |
| `proton/cli.py` | `proton new <name>`: creates a project from `proton/templates/default`. |
| `proton/static/main.js` | Browser side: executes commands and answers requests. |

## Flow

1. `start()` launches both servers on random loopback ports and creates a random token.
2. The browser opens `http://127.0.0.1:<port>/<page>?url=<ws>&token=<token>` in app mode with a throw-away profile.
3. `main.js` (injected into every HTML response) connects to the WebSocket and sends the token as its first message. Wrong token → connection rejected.
4. The native window is located by briefly giving the page a unique title.
5. Your function runs in a thread. `get_*` calls send a command with a request id (`rid`) and wait for the matching `response`.
6. A watcher closes everything when the page disconnects or the window disappears; the temporary profile is deleted.

## Security notes

- Servers bind to `127.0.0.1` only. The WebSocket requires the random token and the page's `Origin`.
- The HTTP server refuses any other `Host` header (DNS rebinding), and the token is masked in debug logs.
- `main.js` has no `eval`; property paths (`style.color`) are walked safely and `__proto__`/`constructor`/`prototype` are refused.
- The HTTP server only serves files under the web root, and any local process can read them: don't put secrets there.

## Adding a platform / window backend

Subclass `Window` in `window.py`, return it from `find_window()`. Only `visible` and `close` are required; the other
methods default to a warning.
