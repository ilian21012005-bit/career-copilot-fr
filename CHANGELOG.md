# Changelog

All notable changes to `career-copilot-fr` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.1.0]

### Added

- **Dual Stage/Alternance & Student-Job Geo Zones**:
  - Separate `job_zones` configuration in Profile v2 (`effective_job_zones` fallback to main `zones` when omitted).
  - Dedicated Student-Job availability constraints (`job_availability`: `exclude_sunday`, `exclude_long_weekday_shifts`, `part_time_only`, `max_weekly_hours`, `allow_seasonal_full_time`, `extra_reject_keywords`).
  - Setup UI quick-summary chips displaying active Stage zones count, Job zones count (or `"Mêmes que Stage"`), and active Student-Job availability badges.
- **SQLite FTS5 Search & SQL Pagination**:
  - Schema migration v5 introducing FTS5 full-text search over offers and SQL-level paginated filtering.
- **HTML + Plain-Text Recap**:
  - Daily and evening HTML + plain-text email recap formatting with clean section breakdown.
- **PyPI Packaging & OSS Community Tooling**:
  - `.github/workflows/release.yml` with `verify_oss_export.py`, `python3 -m build`, `SHA256SUMS.txt`, and PEP 740 OIDC trusted publishing (`pypa/gh-action-pypi-publish@release/v1`).
  - `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, issue templates, and PR template.

### Changed

- Bumped minimum `weasyprint>=70.0` dependency for upstream security fixes.
- Updated `[project.urls]` metadata to `https://github.com/ilian21012005-bit/career-copilot-fr`.
- Hardened student-job keyword/geo filters and mail complexity boundaries.

## [3.0.0]

### Added

- **Standalone Zero-PII `src/career_copilot` Package**:
  - `cli`, `fs_privacy`, `db.migrations` (SQLite WAL + `PRAGMA user_version`), `profile` (v1/v2 validation + `0600` atomic storage), `store`, `sources`, `cv`, `assist`, `interview`, `scoring`, `api`, and `web`.
- **FastAPI OpenAPI Server & Strict-CSP Web UI**:
  - Factory `create_app()` with constant-time Bearer/Basic auth, `/healthz`, `/api/v1/*`, Jinja2 shell, and native ES modules with zero `innerHTML` or external CDNs.
- **Hardened Container & OSS Leak Gate**:
  - Non-root read-only `Dockerfile` / `docker-compose.yml` bound to `127.0.0.1:8765`.
  - `scripts/verify_oss_export.py` zero-PII export verifier and CI workflow.
