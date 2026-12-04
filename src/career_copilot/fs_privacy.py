"""Private filesystem helpers (owner-only 0700/0600, atomic writes, symlink refusal)."""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


def _mkdir_private(node: Path) -> None:
    if node.is_symlink():
        raise ValueError("Répertoire privé symbolique interdit")
    node.mkdir(parents=False, exist_ok=True, mode=0o700)
    if os.name != "nt":
        node.chmod(0o700)


def _resolve_trusted_root_relative(target: Path, trusted_root: Path) -> tuple[Path, Path]:
    if trusted_root.is_symlink():
        raise ValueError("Répertoire privé symbolique interdit")
    root = trusted_root.absolute()
    try:
        return root, target.relative_to(root)
    except ValueError:
        resolved_root = trusted_root.resolve()
        try:
            return resolved_root, target.relative_to(resolved_root)
        except ValueError:
            for anc in (target, *target.parents):
                if anc.exists() and not anc.is_symlink():
                    try:
                        if anc.resolve() == resolved_root:
                            return anc, target.relative_to(anc)
                    except OSError:
                        continue
            raise ValueError("Chemin privé hors de la racine autorisée") from None


def ensure_private_directory(path: Path, *, trusted_root: Path | None = None) -> None:
    """Create and restrict a directory tree to owner-only access (0700)."""
    target = path.absolute()
    if trusted_root is not None:
        current, relative = _resolve_trusted_root_relative(target, trusted_root)
        if ".." in relative.parts:
            raise ValueError("Chemin privé invalide")
        _mkdir_private(current)
        for component in relative.parts:
            current = current / component
            _mkdir_private(current)
        return

    missing: list[Path] = []
    probe = target
    while not probe.exists():
        missing.append(probe)
        if probe == probe.parent:
            break
        probe = probe.parent
    if probe.is_symlink():
        raise ValueError("Répertoire privé symbolique interdit")
    for directory in reversed(missing):
        _mkdir_private(directory)
    _mkdir_private(target)


def protect_private_file(path: Path, *, trusted_root: Path | None = None) -> None:
    """Ensure parent is private and restrict an existing file to mode 0600."""
    ensure_private_directory(path.parent, trusted_root=trusted_root)
    if path.is_symlink():
        raise ValueError("Fichier privé symbolique interdit")
    if path.exists() and os.name != "nt":
        path.chmod(0o600)


def write_private_bytes(
    path: Path,
    content: bytes,
    *,
    trusted_root: Path | None = None,
) -> None:
    """Atomically write a private file in mode 0600 with symlink refusal."""
    if path.is_symlink():
        raise ValueError("Lien symbolique interdit pour le fichier privé")
    ensure_private_directory(path.parent, trusted_root=trusted_root)
    parent = path.parent.absolute()
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=parent)
    fd_open = True
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            fd_open = False
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            for attempt in range(5):
                try:
                    os.replace(temporary, path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        else:
            os.replace(temporary, path)
    except BaseException:
        if fd_open:
            with contextlib.suppress(OSError):
                os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def write_private_text(
    path: Path,
    content: str,
    *,
    trusted_root: Path | None = None,
) -> None:
    """Atomically write UTF-8 text in mode 0600."""
    write_private_bytes(path, content.encode("utf-8"), trusted_root=trusted_root)


def acquire_file_lock(lock_path: Path, *, trusted_root: Path | None = None) -> Any:
    """Acquire an exclusive non-blocking file lock (fcntl on POSIX, msvcrt on Windows)."""
    ensure_private_directory(lock_path.parent, trusted_root=trusted_root)
    if lock_path.is_symlink():
        raise ValueError("Fichier de verrou symbolique interdit")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    lock_fd = os.open(lock_path, flags, 0o600)
    try:
        if os.name != "nt":
            os.fchmod(lock_fd, 0o600)
        lock_fh = os.fdopen(lock_fd, "r+b", buffering=0)
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(lock_fd)
        raise
    if sys.platform == "win32":
        import msvcrt

        try:
            os.lseek(lock_fh.fileno(), 0, os.SEEK_SET)
            msvcrt.locking(lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            lock_fh.close()
            return None
        return lock_fh
    import fcntl

    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_fh.close()
        return None
    return lock_fh


def release_file_lock(lock_fh: Any) -> None:
    """Release and close a file lock acquired via `acquire_file_lock`."""
    try:
        if sys.platform == "win32":
            import msvcrt

            with contextlib.suppress(OSError):
                os.lseek(lock_fh.fileno(), 0, os.SEEK_SET)
                msvcrt.locking(lock_fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            with contextlib.suppress(OSError):
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    finally:
        lock_fh.close()
