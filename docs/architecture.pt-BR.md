# Arquitetura

🇺🇸 [English](architecture.md)

```
┌────────────── Processo Python ─────────────┐        ┌──── Chromium (modo app) ────┐
│ Proton (app.py)                            │        │  sua página + main.js       │
│   ├─ PageServer   (server.py) ── HTTP ─────┼───────▶│  servida da raiz web,       │
│   │                                        │        │  main.js injetado           │
│   ├─ BridgeServer (server.py) ◀─ WebSocket ┼───────▶│  handshake com token        │
│   ├─ browser.py   localiza/abre o navegador│        └─────────────────────────────┘
│   └─ window.py    controle da janela nativa│
└────────────────────────────────────────────┘
```

| Módulo | Responsabilidade |
|---|---|
| `proton/app.py` | Classe pública `Proton`: ciclo de vida, requisição/resposta, signals, API da página. |
| `proton/server.py` | `PageServer` (HTTP + injeção do script) e `BridgeServer` (WebSocket, autenticação, fila de mensagens). |
| `proton/browser.py` | Descoberta do navegador por SO (`$PROTON_BROWSER`, Program Files, `PATH`, `/Applications`) e linha de comando. |
| `proton/window.py` | Backends de janela: `pygetwindow` (Windows), `pf` (Wayland/X11), `xdotool`/`wmctrl` (X11), fallback só por processo. |
| `proton/cli.py` | `proton new <nome>`: cria um projeto a partir de `proton/templates/default`. |
| `proton/static/main.js` | Lado do navegador: executa comandos e responde requisições. |

## Fluxo

1. `start()` sobe os dois servidores em portas aleatórias de loopback e cria um token aleatório.
2. O navegador abre `http://127.0.0.1:<porta>/<página>?url=<ws>&token=<token>` em modo app com um perfil descartável.
3. O `main.js` (injetado em toda resposta HTML) conecta ao WebSocket e envia o token na primeira mensagem. Token errado → conexão recusada.
4. A janela nativa é localizada dando à página, por instantes, um título único.
5. Sua função roda em uma thread. Os `get_*` enviam um comando com id de requisição (`rid`) e esperam o `response` correspondente.
6. Um observador encerra tudo quando a página desconecta ou a janela some; o perfil temporário é apagado.

## Notas de segurança

- Os servidores escutam apenas em `127.0.0.1`. O WebSocket exige o token aleatório e o `Origin` da página.
- O servidor HTTP recusa qualquer outro header `Host` (DNS rebinding), e o token é mascarado nos logs de debug.
- O `main.js` não usa `eval`; caminhos de propriedade (`style.color`) são percorridos com segurança e `__proto__`/`constructor`/`prototype` são recusados.
- O servidor HTTP serve apenas arquivos da raiz web, e qualquer processo local pode lê-los: não coloque segredos ali.

## Adicionando uma plataforma / backend de janela

Herde de `Window` em `window.py` e retorne-a em `find_window()`. Apenas `visible` e `close` são obrigatórios; os demais
métodos emitem um aviso por padrão.
