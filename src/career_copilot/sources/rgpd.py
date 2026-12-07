"""RGPD portability and erasure tools for standalone local data."""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.paths import LEGACY_DB_NAME, PRIMARY_DB_NAME, PROFILE_FILENAME
from career_copilot.profile import load_profile, reload_profile
from career_copilot.store import DatabaseHandle

LOG = logging.getLogger("career_copilot.sources.rgpd")


class ActiveRunError(RuntimeError):
    """Raised when an RGPD purge is requested while a background run is still active."""


_PURGE_FILES: tuple[str, ...] = (
    f"{PRIMARY_DB_NAME}-wal",
    f"{PRIMARY_DB_NAME}-shm",
    PRIMARY_DB_NAME,
    f"{LEGACY_DB_NAME}-wal",
    f"{LEGACY_DB_NAME}-shm",
    LEGACY_DB_NAME,
    "ai_cache.json",
    "ai_usage.json",
    "ai-models-cache.json",
    "last-run.json",
    "hellowork/last-run.json",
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
    offers: list[dict[str, Any]] = []
    applications: list[dict[str, Any]] = []
    try:
        with handle.db() as conn:
            offers = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM offers ORDER BY first_seen DESC, score DESC"
                ).fetchall()
            ]
            applications = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM applications ORDER BY applied_at DESC"
                ).fetchall()
            ]
    except (OSError, sqlite3.Error) as exc:
        LOG.debug("Lecture données RGPD ignorée: %s", type(exc).__name__)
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


def _ensure_no_active_run(handle: DatabaseHandle) -> None:
    if not handle.db_path.is_file() or handle.db_path.is_symlink():
        return
    from career_copilot.api.runs_service import DEFAULT_RUN_TIMEOUT_SECONDS, reap_stale_running

    try:
        with handle.db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            reap_stale_running(conn, kind=None, stale_after_seconds=DEFAULT_RUN_TIMEOUT_SECONDS)
            active = conn.execute("SELECT id FROM runs WHERE status = 'running' LIMIT 1").fetchone()
    except (OSError, sqlite3.Error):
        return
    if active is not None:
        raise ActiveRunError(
            "Un cycle de collecte ou de synchronisation est en cours. "
            "Attends sa fin avant d'effacer tes données."
        )


def _unlink_for_purge(fpath: Path, *, allow_locked: bool = False) -> bool:
    attempts = 4 if os.name == "nt" else 1
    for attempt in range(attempts):
        try:
            fpath.unlink(missing_ok=True)
            return True
        except PermissionError:
            if attempt < attempts - 1:
                time.sleep(0.05)
                continue
            if allow_locked:
                LOG.debug("Fichier verrouillé conservé lors de la purge : %s", fpath.name)
                return False
            raise
    return False


def purge_rgpd_data(
    handle: DatabaseHandle,
    *,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Delete local personal data on explicit user request (RGPD Art. 17 right to erasure)."""
    _ensure_no_active_run(handle)
    target_dir = handle.data_dir
    prof_path = profile_path or (target_dir / PROFILE_FILENAME)
    removed: list[str] = []

    if prof_path.is_file() and not prof_path.is_symlink():
        prof_path.unlink(missing_ok=True)
        removed.append(prof_path.name)

    resolved_root = target_dir.resolve()
    for fname in _PURGE_FILES:
        fpath = target_dir / fname
        if any(
            (target_dir / Path(*Path(fname).parts[:i])).is_symlink()
            for i in range(1, len(Path(fname).parts) + 1)
        ):
            continue
        if fpath.is_file() and not fpath.is_symlink():
            try:
                if not fpath.resolve().is_relative_to(resolved_root):
                    continue
            except OSError:
                continue
            if _unlink_for_purge(fpath, allow_locked=(fname == "daemon.lock")):
                removed.append(fname)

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
    handle.reset()
    handle.init()
    return {"ok": True, "removed": removed}
