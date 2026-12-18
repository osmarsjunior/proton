# Referência da API

🇺🇸 [English](api.md)

```python
from proton import Proton
```

## `Proton(path, debug=0, init_size=(400, 560), init_position=(0, 0), hide_cmd=True, timeout=5.0, hide_until_ready=None, root=None)`

| Argumento | Significado |
|---|---|
| `path` | Primeiro arquivo HTML. |
| `root` | Pasta raiz web. Padrão: a pasta de `path`; use uma pasta acima quando as páginas usarem `../` para alcançar pastas irmãs (`css/`, `src/`). Os destinos de `new_page()` devem estar dentro dela. |
| `debug` | `1` ativa logs detalhados e logs no console do navegador. |
| `init_size` / `init_position` | Tamanho / posição inicial da janela em pixels. |
| `hide_cmd` | Oculta a janela do console (somente Windows). |
| `hide_until_ready` | Abre fora da tela e mostra a janela só com página/título prontos (sem piscar logo/URL). Padrão: ligado no Windows. |
| `timeout` | Segundos de espera pela resposta de um `get_*` (retorna `None` ao expirar). |

## Ciclo de vida

| Método | Descrição |
|---|---|
| `start(func=None, *args, **kwargs)` | Abre a janela, executa `func` em uma thread e bloqueia até a janela fechar. |
| `wait()` | Bloqueia até a janela fechar (Ctrl+C fecha). |
| `close()` | Fecha a janela e limpa tudo. Pode ser chamado várias vezes. |
| `active` | `True` enquanto a janela estiver aberta. |
| `signal(action, function)` | Executa `function(data)` em uma thread quando a página enviar `{"action": action, ...}`. |
| `send_signal(data)` | Envia um comando JSON bruto para a página. |

## Lendo a página

| Método | Retorno |
|---|---|
| `get_value_by_id(id)` | `element.value` |
| `get_text_by_id(id)` | `element.innerHTML` |
| `get_form_data(id)` | `dict` com os campos do formulário |
| `is_checked_id(id)` | `checked` do checkbox (bool) |
| `get_radio_checked(name)` | valor do radio marcado no grupo |
| `get_object(id, "style.color")` | qualquer caminho de propriedade do elemento |

Todos retornam `None` se o elemento não existir ou a página não responder dentro de `timeout`.

## Escrevendo na página

| Método | Descrição |
|---|---|
| `set_text_by_id(id, text)` | define `innerHTML` |
| `set_value_by_id(id, value)` | define `value` |
| `check_id(id, checked=True)` | marca/desmarca um checkbox |
| `set_radio_checked(name, value)` | seleciona um radio pelo nome do grupo e valor |
| `set_object(id, value, "style.color")` | define qualquer caminho de propriedade |
| `run_function("funcaoJs", [arg1, ...])` | chama `window.funcaoJs(args)` na página (`args` é passado como um único valor: use lista ou dict) |

## Janela e navegação

| Método | Descrição |
|---|---|
| `set_title(title)` | título da janela |
| `resize(w, h)` | requer `pygetwindow` (Windows), `pf` (Wayland/X11 compatíveis) ou `xdotool` (X11) |
| `window` | controlador da janela nativa: `resize`, `move`, `maximize`, `minimize`, `activate`, `close`, `visible` |
| `new_page(path)` | navega para outro HTML **dentro da raiz web** |
| `new_page_static(path)` | substitui o corpo pelo HTML do arquivo (scripts não executam) |
| `location(url)` | navegação direta; o destino precisa carregar o script do Proton, senão a janela fecha. Páginas de outra origem não conseguem conectar |

## Pela página (JavaScript)

```js
send(JSON.stringify({ action: "login", user: "bob" }));  // → app.signal("login", ...)
proton.send({ action: "login" });                         // igual, aceita objetos
getFormData(document.getElementById("form"));             // formulário → objeto
proton.close();                                           // fecha a janela (sem efeito em debug)
```

Os nomes camelCase da v1 (`setTextById`, …) continuam disponíveis como aliases.
Os globais JavaScript em português `encerra()` (agora `proton.close()`) e `processa()` também.
