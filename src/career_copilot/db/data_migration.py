"""Safe WAL-checkpointed migration from legacy data directories to XDG `career-copilot.db`."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from career_copilot.fs_privacy import ensure_private_directory, protect_private_file
from career_copilot.paths import (
    LEGACY_DB_NAME,
    PRIMARY_DB_NAME,
    PROFILE_FILENAME,
    TOKEN_FILENAME,
)


def _checkpoint_sqlite_wal(db_path: Path) -> None:
    if db_path.is_symlink() or not db_path.is_file():
        return
    with closing(sqlite3.connect(db_path, timeout=10.0)) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.commit()


def _copy_private_file(src: Path, dst: Path, *, trusted_root: Path) -> bool:
    if src.is_symlink() or not src.is_file():
        return False
    if dst.is_symlink():
        raise ValueError(f"Lien symbolique interdit sur la destination : {dst}")
    ensure_private_directory(dst.parent, trusted_root=trusted_root)
    shutil.copy2(src, dst, follow_symlinks=False)
    protect_private_file(dst, trusted_root=trusted_root)
    return True


def _copy_private_tree(src_dir: Path, dst_dir: Path, *, trusted_root: Path) -> int:
    if src_dir.is_symlink() or not src_dir.is_dir():
        return 0
    copied = 0
    for item in sorted(src_dir.rglob("*")):
        if item.is_symlink() or not item.is_file():
            continue
        rel = item.relative_to(src_dir)
        target = dst_dir / rel
        if _copy_private_file(item, target, trusted_root=trusted_root):
            copied += 1
    return copied


def migrate_data_directory(from_dir: Path | str, to_dir: Path | str) -> dict[str, Any]:
    """Checkpoint WAL and migrate legacy DB, profile, token, kits, and letters safely."""
    raw_src = Path(from_dir).expanduser()
    raw_dst = Path(to_dir).expanduser()
    if raw_src.is_symlink() or raw_dst.is_symlink():
        raise ValueError("Lien symbolique interdit pour les répertoires de migration.")
    src_root = raw_src.resolve()
    dst_root = raw_dst.resolve()
    if not src_root.is_dir():
        raise ValueError(f"Répertoire source introuvable : {src_root}")
    if src_root == dst_root:
        raise ValueError("Les répertoires source et destination doivent être distincts.")

    ensure_private_directory(dst_root, trusted_root=dst_root)
    copied_files: list[str] = []

    src_db = src_root / PRIMARY_DB_NAME
    if not src_db.is_file():
        src_db = src_root / LEGACY_DB_NAME
    if src_db.is_file() and not src_db.is_symlink():
        _checkpoint_sqlite_wal(src_db)
        dst_db = dst_root / PRIMARY_DB_NAME
        _copy_private_file(src_db, dst_db, trusted_root=dst_root)
        copied_files.append(PRIMARY_DB_NAME)

    for fname in (
        PROFILE_FILENAME,
        TOKEN_FILENAME,
        ".env",
        "daemon-state.json",
        "runtime-settings.json",
    ):
        if _copy_private_file(src_root / fname, dst_root / fname, trusted_root=dst_root):
            copied_files.append(fname)

    kits_src = src_root / "kits"
    if not kits_src.is_dir():
        kits_src = src_root / "hellowork" / "kits"
    kits_count = _copy_private_tree(kits_src, dst_root / "kits", trusted_root=dst_root)
    letters_count = _copy_private_tree(
        src_root / "lettres", dst_root / "lettres", trusted_root=dst_root
    )
    cvs_count = _copy_private_tree(src_root / "cvs", dst_root / "cvs", trusted_root=dst_root)
    interviews_count = _copy_private_tree(
        src_root / "interviews", dst_root / "interviews", trusted_root=dst_root
    )
    last_run_src = src_root / "last-run.json"
    if not last_run_src.is_file():
        last_run_src = src_root / "hellowork" / "last-run.json"
    if _copy_private_file(last_run_src, dst_root / "last-run.json", trusted_root=dst_root):
        copied_files.append("last-run.json")

    return {
        "ok": True,
        "from_dir": str(src_root),
        "to_dir": str(dst_root),
        "copied_files": copied_files,
        "kits_files": kits_count,
        "letters_files": letters_count,
        "cvs_files": cvs_count,
        "interviews_files": interviews_count,
    }
