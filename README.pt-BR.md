<p align="center"><img src="docs/assets/logo.png" alt="Logo do Proton" width="120"></p>

<p align="center"><a href="https://pypi.org/project/proton-gui/"><img src="https://img.shields.io/pypi/v/proton-gui" alt="PyPI"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT"></a> <a href="https://github.com/osmarsjunior/proton/actions/workflows/ci.yml"><img src="https://github.com/osmarsjunior/proton/actions/workflows/ci.yml/badge.svg" alt="CI"></a></p>

# Proton

**Crie interfaces Python estilo desktop usando apenas HTML.** O Proton abre sua página HTML em uma
janela de navegador baseado em Chromium (modo app, sem abas nem barra de endereço) e a conecta ao
Python por um WebSocket local, para que seu código leia e altere a página.

🇺🇸 [Read in English](README.md) · 📚 [Referência da API](docs/api.pt-BR.md) · 🏗️ [Arquitetura](docs/architecture.pt-BR.md) · 🤝 [Contribuindo](CONTRIBUTING.pt-BR.md) · 🗺️ [Roadmap](ROADMAP.pt-BR.md) · 📦 [Empacotamento (PyInstaller)](docs/pyinstaller.pt-BR.md)

> Procurando uma **alternativa leve ao Electron para Python**, ou uma alternativa ao **Eel** / **pywebview**?
> O Proton permite criar uma GUI desktop em HTML/CSS/JS e controlá-la pelo Python via WebSocket local.

<p align="center"><img src="docs/assets/demo.gif" alt="Demo do Proton: código Python preenchendo um formulário de login" width="375"></p>

## Recursos

- Leve: ~30 MB do Python + ~10 MB da janela; não embute motor de navegador.
- Funciona no **Windows, Linux e macOS** com Chrome, Chromium, Edge, Brave ou Vivaldi.
- Lê/escreve qualquer elemento pelo `id`: texto, valores, checkbox, radio, formulários, qualquer propriedade.
- Eventos página → Python (`signal`) e chamadas Python → funções da página.
- Apenas local e autenticado: portas em loopback, token aleatório, sem `eval`.
- Sem piscar logo/URL do navegador ao abrir: a janela fica fora da tela até a página e o título estarem prontos (Windows).
- Modo debug (`debug=1`): botão direito → **Inspecionar**, F12 e atalhos do DevTools liberados.
- Sem arquivos HTML temporários: as páginas são servidas por um pequeno servidor HTTP interno e o script de comunicação é injetado automaticamente.

## Instalação

```bash
pip install proton-gui
```

Ou a partir do código-fonte:

```bash
git clone https://github.com/osmarsjunior/proton.git
cd proton
pip install -e .
```

Requisitos: Python 3.8+ e um navegador baseado em Chromium instalado.

**Extras no Linux (opcional):** Instale o [Perfuncted](https://github.com/nskaggs/perfuncted) 2.3.2 ou
posterior e coloque `pf` no PATH para controlar janelas no X11 e em ambientes Wayland
compatíveis (GNOME, KDE Plasma e Sway). O Proton o usa automaticamente quando encontra
a janela. Consulte os recursos do seu ambiente com `pf info`; as operações dependem
do compositor. No Sway, a minimização usa o scratchpad; não há uma operação de
maximização distinta. No X11, `sudo apt install xdotool wmctrl` continua sendo uma alternativa.
Sem um backend compatível, o Proton ainda pode executar e fechar o navegador.
`hide_until_ready` continua desativado por padrão no Linux.

Use `PROTON_BROWSER=/caminho/do/navegador` para escolher um navegador específico.

## Início rápido

Crie um projeto pronto para rodar:

```bash
proton new myapp      # ou: python -m proton new myapp
cd myapp
python main.py
```

Ou escreva os dois arquivos à mão:

`index.html`

```html
<html height="300" width="320">
<body>
  <form id="form">
    <input id="user" name="user" placeholder="Usuário">
    <button type="button" onclick="send(JSON.stringify({action: 'login', user: user.value}))">Entrar</button>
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
    app.set_text_by_id("status", "Bem-vindo, " + data["user"])

app.signal("login", on_login)   # roda quando a página envia {"action": "login", ...}
app.start()                     # bloqueia até a janela fechar
```

Um exemplo completo está em [examples/basic](examples/basic) (`python examples/basic/main.py`).
Exemplos menores: [todo](examples/todo) (`signal`, `set_text_by_id`), [form_validation](examples/form_validation) (`get_form_data`) e [run_function](examples/run_function) (Python chamando JavaScript).

## Depuração

`Proton("index.html", debug=1)` ativa logs detalhados, mantém o menu nativo do botão direito (**Inspecionar**), libera F12 e
atalhos Ctrl e impede que a janela feche se a conexão cair. Sem debug, tudo isso fica desativado para o app parecer nativo.

## Dicas para o HTML

- Páginas e arquivos devem ficar dentro da raiz web: por padrão, a pasta do primeiro HTML. Se as páginas usam `../` para pastas irmãs, passe `root=` (ex.: `Proton("ui/pages/main.html", root="ui")`).
- A interface também pode vir do seu servidor por HTTPS: `Proton("https://site.com/app/pages/main.html", root="https://site.com/app/")`. O Proton repassa os arquivos pelo servidor local de páginas, então a ponte continua protegida. Veja [páginas remotas](https://github.com/osmarsjunior/proton/blob/main/docs/api.md#remote-pages).
- Páginas da v1 que incluem o próprio `main.js` funcionam sem mudanças: ele é trocado automaticamente pelo atual.
- Use `type="button"` nos botões de formulário e identifique elementos com `id`.
- Não use `<a href>` para navegar; use `new_page()` no Python.
- Nomes JavaScript reservados: `send`, `getFormData`, `proton` (além dos legados `encerra` e `processa`).
- Fixe o tamanho da janela com `<html width="300" height="400">`.

## Migrando da v1

Os métodos camelCase da v1 (`setTextById`, `getValueById`, …) continuam funcionando como aliases.
Mudanças: `proton.py` virou o pacote `proton`, `janela` agora é `window`, `checkId(text, id)` virou
`check_id(id, checked=True)` (a chamada antiga continua funcionando) e `start(*args)` virou
`start(func, *args)`. Veja o [changelog](CHANGELOG.md).

## Roadmap

Um runtime próprio (WebView do sistema / CEF / shell em Node, estilo Electron) está planejado — veja [ROADMAP.pt-BR.md](ROADMAP.pt-BR.md).

## Contribuindo

Contribuições de qualquer tamanho são bem-vindas — veja [CONTRIBUTING.pt-BR.md](CONTRIBUTING.pt-BR.md).
Siga o [Código de Conduta](CODE_OF_CONDUCT.md).

## Licença

[MIT](LICENSE) © Osmar Jr e colaboradores do Proton. Livre para usar, modificar e distribuir.
