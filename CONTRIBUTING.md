# Contributing to Proton

🇧🇷 [Português](CONTRIBUTING.pt-BR.md)

Thanks for helping! Proton is MIT-licensed and open to everyone. Bug reports, docs, tests,
new platform support and features are all welcome.

## Setup

```bash
git clone https://github.com/osmarsjunior/proton.git
cd proton
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest
```

Tests don't need a browser. To try the real thing run `python examples/basic/main.py`. CI also runs `xvfb-run -a python scripts/smoke_browser.py` on Linux, a real-browser smoke test you can run locally the same way.
Read [docs/architecture.md](docs/architecture.md) first to see where things live.

## Workflow

1. Open an issue for larger changes so we can agree on the approach.
2. Fork, then create a branch: `git checkout -b feat/my-change`.
3. Keep changes focused; add or update tests (`tests/`) and docs (**English and Portuguese** files when user-facing).
4. Make sure `python -m pytest` passes (CI runs Linux and Windows).
5. Open a pull request describing what and why.

## Guidelines

- Python 3.8+ compatible; standard library first, keep dependencies minimal.
- Code, comments and identifiers in English; follow PEP 8 and add docstrings to public functions.
- Platform-specific code goes in `browser.py` / `window.py`, never in `app.py`.
- Anything the page can trigger must stay safe (no `eval`, no unauthenticated access).
- Add new public methods in `snake_case`.
- **PR titles follow [Conventional Commits](https://www.conventionalcommits.org/)** (`feat: ...`, `fix: ...`, `docs: ...`): releases and the changelog are generated from them. See [docs/RELEASING.md](docs/RELEASING.md).

## Releasing (maintainers)

See [docs/RELEASING.md](docs/RELEASING.md).

## Licensing

By contributing you agree your work is released under the [MIT License](LICENSE).
Everyone is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
