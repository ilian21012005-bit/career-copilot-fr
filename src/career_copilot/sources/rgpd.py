"""RGPD portability and erasure tools for standalone local data."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.paths import LEGACY_DB_NAME, PRIMARY_DB_NAME, PROFILE_FILENAME
from career_copilot.profile import load_profile, reload_profile
from career_copilot.store import DatabaseHandle
from career_copilot.store import offers as offers_store

LOG = logging.getLogger("career_copilot.sources.rgpd")

_PURGE_FILES: tuple[str, ...] = (
    PRIMARY_DB_NAME,
    f"{PRIMARY_DB_NAME}-wal",
    f"{PRIMARY_DB_NAME}-shm",
    LEGACY_DB_NAME,
    f"{LEGACY_DB_NAME}-wal",
    f"{LEGACY_DB_NAME}-shm",
    "ai_cache.json",
    "ai_usage.json",
    "ai-models-cache.json",
    "last-run.json",
    "daemon-state.json",
    "daemon.lock",
    "runtime-settings.json",
    ".env",
)
_PURGE_DIRS: tuple[str, ...] = ("cvs", "kits", "lettres", "interviews", "hellowork/kits", "letters")


def export_rgpd_archive(
    handle: DatabaseHandle,
    *,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Build a complete JSON portability archive of local candidate data (RGPD Art. 20)."""
    resolved_profile = profile_path or (handle.data_dir / PROFILE_FILENAME)
    cfg = load_profile(resolved_profile)
    handle.init()
    offers = [dict(r) for r in offers_store.list_offers(handle, min_score=0, limit=1000)]
    applications: list[dict[str, Any]] = []
    try:
        with handle.db() as conn:
            applications = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM applications ORDER BY applied_at DESC"
                ).fetchall()
            ]
    except (OSError, sqlite3.Error) as exc:
        LOG.debug("Lecture applications RGPD ignorée: %s", type(exc).__name__)
    return {
        "ok": True,
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "schema_version": 2,
        "profile": cfg.to_dict() if cfg.configured else None,
        "offers_count": len(offers),
        "applications_count": len(applications),
        "offers": offers,
        "applications": applications,
    }


def purge_rgpd_data(
    handle: DatabaseHandle,
    *,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Delete local personal data on explicit user request (RGPD Art. 17 right to erasure)."""
    target_dir = handle.data_dir
    prof_path = profile_path or (target_dir / PROFILE_FILENAME)
    removed: list[str] = []

    if prof_path.is_file() and not prof_path.is_symlink():
        prof_path.unlink(missing_ok=True)
        removed.append(prof_path.name)

    for fname in _PURGE_FILES:
        fpath = target_dir / fname
        if fpath.is_file() and not fpath.is_symlink():
            fpath.unlink(missing_ok=True)
            removed.append(fname)

    resolved_root = target_dir.resolve()
    for sub in _PURGE_DIRS:
        sdir = target_dir / sub
        if any(
            (target_dir / Path(*Path(sub).parts[:i])).is_symlink()
            for i in range(1, len(Path(sub).parts) + 1)
        ):
            continue
        if sdir.is_dir():
            try:
                if not sdir.resolve().is_relative_to(resolved_root):
                    continue
            except OSError:
                continue
            shutil.rmtree(sdir, ignore_errors=True)
            removed.append(sub)

    reload_profile(prof_path)
    handle.init_done.clear()
    handle.init()
    return {"ok": True, "removed": removed}
