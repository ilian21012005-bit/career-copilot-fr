"""Centralized XDG-compliant data directory and database path resolution."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "career-copilot-fr"
PRIMARY_DB_NAME = "career-copilot.db"
LEGACY_DB_NAME = "hellowork.db"
PROFILE_FILENAME = "candidate-profile.json"
TOKEN_FILENAME = "career-copilot-token"  # noqa: S105


def default_data_dir() -> Path:
    """Resolve the default private data directory (env > XDG_DATA_HOME > ~/.local/share)."""
    env_dir = os.getenv("CAREER_COPILOT_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    xdg = os.getenv("XDG_DATA_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "share")
    return base / APP_DIR_NAME


def resolve_db_path(data_dir: Path | str, *, db_name: str | None = None) -> Path:
    """Resolve SQLite database path, falling back to legacy `hellowork.db` if already present."""
    root = Path(data_dir)
    if db_name is not None:
        return root / db_name
    primary = root / PRIMARY_DB_NAME
    if primary.exists():
        return primary
    legacy = root / LEGACY_DB_NAME
    if legacy.exists():
        return legacy
    return primary


def kits_root_dir(data_dir: Path | str) -> Path:
    """Return the kits directory under `data_dir` (preserving legacy `hellowork/kits` if present)."""
    root = Path(data_dir)
    primary = root / "kits"
    if primary.exists():
        return primary
    legacy = root / "hellowork" / "kits"
    if legacy.exists():
        return legacy
    return primary


def last_run_state_path(data_dir: Path | str) -> Path:
    """Return `last-run.json` path (preferring top-level `data_dir`, falling back to legacy)."""
    root = Path(data_dir)
    primary = root / "last-run.json"
    if primary.exists():
        return primary
    legacy = root / "hellowork" / "last-run.json"
    if legacy.exists():
        return legacy
    return primary
