"""Safe local browser auto-open guard for non-interactive and headless runners."""

from __future__ import annotations

import ctypes
import os
import sys

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_FALSY = frozenset({"0", "false", "no", "off"})


class _StartupInfoW(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("lpReserved", ctypes.c_void_p),
        ("lpDesktop", ctypes.c_void_p),
        ("lpTitle", ctypes.c_void_p),
        ("dwX", ctypes.c_uint32),
        ("dwY", ctypes.c_uint32),
        ("dwXSize", ctypes.c_uint32),
        ("dwYSize", ctypes.c_uint32),
        ("dwXCountChars", ctypes.c_uint32),
        ("dwYCountChars", ctypes.c_uint32),
        ("dwFillAttribute", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("wShowWindow", ctypes.c_uint16),
        ("cbReserved2", ctypes.c_uint16),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", ctypes.c_void_p),
        ("hStdOutput", ctypes.c_void_p),
        ("hStdError", ctypes.c_void_p),
    ]


def _stream_is_tty(stream: object) -> bool:
    """Return True if *stream* is an open interactive TTY, without raising."""
    if stream is None:
        return False
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty):
        return False
    try:
        return bool(isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _is_windows_hidden_startup() -> bool:
    """Return True if Windows started this process with STARTF_USESHOWWINDOW + SW_HIDE."""
    win_dll_cls = getattr(ctypes, "WinDLL", None)
    if win_dll_cls is None:
        return False
    try:
        kernel32 = win_dll_cls("kernel32")
        get_startup_info = kernel32.GetStartupInfoW
        get_startup_info.argtypes = [ctypes.POINTER(_StartupInfoW)]
        get_startup_info.restype = None
        info = _StartupInfoW(cb=ctypes.sizeof(_StartupInfoW))
        get_startup_info(ctypes.byref(info))
    except (OSError, AttributeError, ctypes.ArgumentError):
        return False
    return bool(int(info.dwFlags) & 0x1) and int(info.wShowWindow) == 0


def can_auto_open_browser() -> bool:
    """Avoid spawning invisible/broken browser processes in non-interactive or headless runs."""
    override = os.getenv("CAREER_COPILOT_FORCE_OPEN_BROWSER", "").strip().lower()
    if override in _TRUTHY:
        return True
    if override in _FALSY:
        return False
    if sys.platform == "win32":
        if not (_stream_is_tty(sys.stdin) or _stream_is_tty(sys.stdout)):
            return False
        return not _is_windows_hidden_startup()
    if sys.platform.startswith("linux"):
        return bool(os.getenv("DISPLAY", "").strip() or os.getenv("WAYLAND_DISPLAY", "").strip())
    return True
