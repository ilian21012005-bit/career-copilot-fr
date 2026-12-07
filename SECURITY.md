# Security Policy

## Supported Versions

| Version | Supported | Notes |
| --- | --- | --- |
| `6.0.x` | :white_check_mark: Yes | Active release branch (Onboarding 3 étapes, ROME 4.0, Coffre multi-CV, Pont LDM, Extension Co-pilot v2, React 19, SQLite FTS5) |
| `5.5.x` | :warning: Security fixes only | Upgrade to `6.0.x` recommended |
| `< 5.5` | :x: No | Legacy pre-5.5 branches |

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

Please report vulnerabilities privately via GitHub Security Advisories:

- <https://github.com/ilian21012005-bit/career-copilot-fr/security/advisories/new>

Include, when possible:

1. Affected component (`career_copilot.api`, `career_copilot.db`, `career_copilot.fs_privacy`, `frontend/`, `extension/`, or dependencies).
2. Minimal reproduction steps or proof of concept (without personal PII).
3. Impact assessment and suggested remediation, if known.

You can expect an initial acknowledgment within **72 hours** and a remediation plan once verified.

## Security & Zero-PII Architecture

`career-copilot-fr` is designed as a **local-first, zero-PII-in-git** workspace:

- **Zero PII in version control**: personal profiles (`candidate-profile.json`), `.env` secrets, SQLite databases (`*.db*`), and generated CVs/cover letters (`*.pdf`, `*.docx`) are excluded via `.gitignore` and verified by `scripts/verify_oss_export.py`.
- **Filesystem hardening (`career_copilot.fs_privacy`)**:
  - Private data directories are created and enforced with `0700` permissions.
  - Private files (`candidate-profile.json`, API token, SQLite DB) are written atomically with `0600` permissions.
  - Symlinks and path-traversal attempts are explicitly rejected before reading or writing.
- **Loopback HTTP & constant-time auth**:
  - The FastAPI server binds to `127.0.0.1:8765` by default.
  - API authentication requires a minimum 32-character token verified with constant-time comparison (`hmac.compare_digest`), supporting `Authorization: Bearer` and HTTP `Basic`.
- **Strict Content Security Policy & XSS prevention**:
  - Strict `Content-Security-Policy` headers (`default-src 'self'`, zero `unsafe-inline`, zero external CDNs).
  - The frontend uses React 19 + TypeScript + Tailwind v4 compiled to `/static/assets/` with zero `innerHTML` / `dangerouslySetInnerHTML` / `eval` / inline `style=`.
- **Safe automation defaults**:
  - `DISABLE_AI=1` / `AI_ENABLED=0` disables external AI providers unless explicitly enabled.
  - `AUTOPILOT_SEND=0` keeps submission sending disabled by default.
- **Hardened Docker runtime**:
  - Non-root user (`10001:10001`), `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, loopback-only port publication (`127.0.0.1:8765:8765`).
