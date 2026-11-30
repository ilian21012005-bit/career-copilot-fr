# Contributing to `career-copilot-fr`

Thank you for helping improve `career-copilot-fr`! Every contribution must preserve the project's **zero-PII**, **local-first**, and **security-by-default** guarantees.

## Development Setup

```bash
git clone https://github.com/ilian21012005-bit/career-copilot-fr.git
cd career-copilot-fr
uv sync --dev
```

## Non-Negotiable Rules

1. **Strict Zero-PII Policy**:
   - **Never** commit personal city names, personal email addresses, phone numbers, real user names, machine paths, `.env` files, `candidate-profile.json`, `*.db*`, or generated PDF/DOCX artifacts.
   - Use only synthetic fixtures (e.g., `Alex Martin`, `alex.martin@example.org`, `06 00 00 00 00`, `Paris` / `Lyon` / `Bordeaux` or synthetic `BassinAlpha` / `BassinBeta`).
2. **Modularity & Maintainability**:
   - Keep Python modules under 450 lines and web UI modules under their line budgets (`tests/test_web_ui.py` & `tests/test_package_structure.py`).
   - Avoid `except Exception` in `src/career_copilot/`—handle specific exceptions explicitly.
3. **Web UI Security (Strict CSP)**:
   - Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval()`, `document.write()`, inline `on*=`, or inline `style=` / `.style.`.
   - Build all DOM nodes safely via `src/career_copilot/web/static/js/dom.js`.
4. **Private Filesystem Operations**:
   - Use `career_copilot.fs_privacy` for atomic `0600` writes, `0700` directories, and symlink/path-traversal protection.

## Quality & Verification Checklist

Run the full suite locally before opening a pull request:

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts bot
uv run ty check src
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run pytest -q
python3 scripts/verify_oss_export.py --source .
```

## Pull Request Workflow

1. Create a focused branch from `main`.
2. Add or update unit tests covering your changes.
3. Verify all checks above pass without skipping or weakening assertions.
4. Fill out `.github/PULL_REQUEST_TEMPLATE.md` when opening your PR.
