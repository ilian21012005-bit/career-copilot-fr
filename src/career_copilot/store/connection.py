"""Explicit WAL database handle for the career store (zero module-global context hacks)."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from career_copilot.db.migrations import open_wal_connection, run_migrations
from career_copilot.fs_privacy import protect_private_file

STATUSES: tuple[str, ...] = (
    "new",
    "shortlist",
    "prepared",
    "applied",
    "to_finish",
    "replied",
    "interview",
    "rejected",
    "submission_unknown",
    "submission_pending",
    "ignored",
)

MANUAL_APPLICATION_CHANNELS: frozenset[str] = frozenset(
    {"candidature-manuelle", "telegram-manuel", "hellowork-manual"}
)
_AUTO_CHANNELS: frozenset[str] = frozenset(
    {"hellowork-auto", "hellowork-redirect", "email-auto", "auto"}
)
_MANUAL_CHANNEL_RE = re.compile(r"[^A-Za-z0-9À-ÿ ._-]+")


def is_manual_channel(channel: str | None) -> bool:
    """Return True when ``channel`` identifies a user-declared manual application."""
    clean = str(channel or "").strip()
    if not clean:
        return False
    low = clean.lower()
    return not (low in _AUTO_CHANNELS or low.startswith(("auto-", "hellowork-auto")))


def sanitize_manual_channel(channel: str | None) -> str:
    """Normalize a manual declaration channel while preserving extension/user labels."""
    clean = _MANUAL_CHANNEL_RE.sub("", str(channel or "")).strip()[:48]
    if not clean or not is_manual_channel(clean):
        return "candidature-manuelle"
    return clean


def now_iso() -> str:
    """Return local timezone-aware ISO-8601 timestamp (seconds precision)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today() -> str:
    """Return local ISO date string (YYYY-MM-DD)."""
    return datetime.now().astimezone().date().isoformat()


@dataclass
class DatabaseHandle:
    """Thread-safe handle to a SQLite WAL database with PRAGMA user_version migrations."""

    db_path_getter: Callable[[], Path]
    data_dir_getter: Callable[[], Path] | None = None
    connect_fn: Callable[[], sqlite3.Connection] | None = None
    init_done: set[tuple[str, int, int]] = field(default_factory=set)
    _init_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def for_path(
        cls,
        db_path: Path | str,
        *,
        data_dir: Path | str | None = None,
    ) -> DatabaseHandle:
        resolved = Path(db_path)
        resolved_data_dir = Path(data_dir) if data_dir is not None else resolved.parent
        return cls(
            db_path_getter=lambda: resolved,
            data_dir_getter=lambda: resolved_data_dir,
        )

    @property
    def db_path(self) -> Path:
        return Path(self.db_path_getter())

    @property
    def data_dir(self) -> Path:
        if self.data_dir_getter is not None:
            return Path(self.data_dir_getter())
        return self.db_path.parent

    def connect(self) -> sqlite3.Connection:
        if self.connect_fn is not None:
            return self.connect_fn()
        return open_wal_connection(self.db_path, foreign_keys=False)

    @contextmanager
    def db(self) -> Generator[sqlite3.Connection]:
        """Short-lived transactional WAL connection closed on exit."""
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()
            if self.connect_fn is None:
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(f"{self.db_path}{suffix}")
                    if sidecar.exists() and not sidecar.is_symlink():
                        protect_private_file(sidecar, trusted_root=self.db_path.parent)

    @contextmanager
    def session(self, conn: sqlite3.Connection | None = None) -> Generator[sqlite3.Connection]:
        """Reuse an open transaction or start a new one."""
        if conn is not None:
            yield conn
            return
        with self.db() as owned:
            yield owned

    def reset(self) -> None:
        """Clear migration cache safely under lock (used after RGPD database erasure)."""
        with self._init_lock:
            self.init_done.clear()

    def init(self) -> None:
        """Apply versioned schema migrations once per (resolved_path, inode, ctime)."""
        path = self.db_path
        resolved = str(path.resolve())
        norm_path = resolved.lower() if os.name == "nt" else resolved
        with self._init_lock:
            if path.exists():
                try:
                    st = path.stat()
                    if st.st_ino != 0 and (norm_path, st.st_ino, st.st_ctime_ns) in self.init_done:
                        return
                except OSError:
                    pass
            with self.db() as conn:
                run_migrations(conn)
            with suppress(OSError):
                st = path.stat()
                if st.st_ino != 0:
                    self.init_done.add((norm_path, st.st_ino, st.st_ctime_ns))
