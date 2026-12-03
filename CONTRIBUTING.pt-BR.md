# Contribuindo com o Proton

🇺🇸 [English](CONTRIBUTING.md)

Obrigado por ajudar! O Proton usa licença MIT e é aberto a todos. Relatos de bugs, documentação,
testes, suporte a novas plataformas e novos recursos são bem-vindos.

## Preparando o ambiente

```bash
git clone https://github.com/osmarsjunior/proton.git
cd proton
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest
```

Os testes não precisam de navegador. Para testar de verdade rode `python examples/basic/main.py`. O CI também roda `xvfb-run -a python scripts/smoke_browser.py` no Linux, um smoke test com navegador real que você pode rodar localmente do mesmo jeito.
Leia antes [docs/architecture.pt-BR.md](docs/architecture.pt-BR.md) para saber onde cada coisa fica.

## Fluxo de trabalho

1. Abra uma issue para mudanças maiores, para alinharmos a abordagem.
2. Faça um fork e crie uma branch: `git checkout -b feat/minha-mudanca`.
3. Mantenha as mudanças focadas; adicione/atualize testes (`tests/`) e docs (arquivos em **inglês e português** quando afetar o usuário).
4. Garanta que `python -m pytest` passa (o CI roda em Linux e Windows).
5. Abra um pull request explicando o quê e por quê.

## Diretrizes

- Compatível com Python 3.8+; biblioteca padrão primeiro, dependências mínimas.
- Código, comentários e identificadores em inglês; siga a PEP 8 e documente funções públicas.
- Código específico de plataforma fica em `browser.py` / `window.py`, nunca em `app.py`.
- Tudo que a página puder acionar deve continuar seguro (sem `eval`, sem acesso não autenticado).
- Novos métodos públicos em `snake_case`.
- **Títulos de PR seguem [Conventional Commits](https://www.conventionalcommits.org/)** (`feat: ...`, `fix: ...`, `docs: ...`): as releases e o changelog são gerados a partir deles. Veja [docs/RELEASING.md](docs/RELEASING.md).

## Licença

Ao contribuir, você concorda que seu trabalho seja distribuído sob a [Licença MIT](LICENSE).
Todos devem seguir o [Código de Conduta](CODE_OF_CONDUCT.md).
