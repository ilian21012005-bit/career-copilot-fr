# Contributing to `career-copilot-fr`

Every contribution must preserve the project's **zero-PII**, **local-first**, and **security-by-default** guarantees (enforced mechanically by `scripts/check.py`).

## Setup & Verification

```bash
git clone https://github.com/ilian21012005-bit/career-copilot-fr.git
cd career-copilot-fr
uv sync --dev
uv run python scripts/check.py --full
```

If you edit `frontend/`, also run `(cd frontend && npm run typecheck && npm run build)` so `src/career_copilot/web/` stays in sync.

## Pull Request Workflow

1. Create a focused branch from `main` and add tests covering your changes.
2. Ensure `scripts/check.py --full` passes without skipping or weakening assertions.
3. Fill out `.github/PULL_REQUEST_TEMPLATE.md`.

## Code of Conduct & Licensing

- Community interactions follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- Distributed under **AGPL-3.0-or-later** ([LICENSE](LICENSE)) with optional commercial dual licensing ([NOTICE](NOTICE)).
- Non-trivial contributions require accepting [CLA.md](CLA.md), or publishing an independent external plugin via `career_copilot.sources` / `career_copilot.hooks`.
