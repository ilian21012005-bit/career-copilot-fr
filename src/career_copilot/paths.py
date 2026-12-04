"""Centralized XDG-compliant data directory and database path resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "career-copilot-fr"
PRIMARY_DB_NAME = "career-copilot.db"
LEGACY_DB_NAME = "hellowork.db"
PROFILE_FILENAME = "candidate-profile.json"
TOKEN_FILENAME = "career-copilot-token"  # noqa: S105


def default_data_dir() -> Path:
    """Resolve the default private data directory across Linux, macOS, and Windows."""
    env_dir = os.getenv("CAREER_COPILOT_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    xdg = os.getenv("XDG_DATA_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / APP_DIR_NAME
    legacy = Path.home() / ".local" / "share" / APP_DIR_NAME
    if sys.platform == "win32":
        local_app = os.getenv("LOCALAPPDATA", "").strip()
        native = (
            Path(local_app).expanduser() if local_app else Path.home() / "AppData" / "Local"
        ) / APP_DIR_NAME
        if not native.exists() and legacy.exists():
            return legacy
        return native
    if sys.platform == "darwin":
        native = Path.home() / "Library" / "Application Support" / APP_DIR_NAME
        if not native.exists() and legacy.exists():
            return legacy
        return native
    return legacy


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
