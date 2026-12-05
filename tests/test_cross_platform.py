"""Cross-platform (Linux, macOS, Windows) unit tests for fs_privacy, locks, paths, and binary hashes."""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from career_copilot import paths
from career_copilot.api import app as api_app
from career_copilot.api import browser as api_browser
from career_copilot.cv_vault import _safe_download_name
from career_copilot.fs_privacy import (
    acquire_file_lock,
    ensure_private_directory,
    release_file_lock,
    write_private_text,
)
from career_copilot.store.kits import file_fingerprint


class CrossPlatformSupportTest(unittest.TestCase):
    def test_acquire_file_lock_contention_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock_file = root / "daemon.lock"
            first = acquire_file_lock(lock_file, trusted_root=root)
            self.assertIsNotNone(first)
            try:
                second = acquire_file_lock(lock_file, trusted_root=root)
                self.assertIsNone(second)
            finally:
                release_file_lock(first)

            third = acquire_file_lock(lock_file, trusted_root=root)
            self.assertIsNotNone(third)
            release_file_lock(third)

    def test_ensure_private_directory_handles_resolved_vs_unresolved_parent_alias(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real_parent = base / "real_parent"
            real_parent.mkdir()
            alias_parent = base / "alias_parent"
            try:
                alias_parent.symlink_to(real_parent, target_is_directory=True)
            except OSError as exc:
                if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
                    self.skipTest("Création de symlink non privilégiée indisponible sous Windows")
                raise

            unresolved_root = alias_parent / "data"
            unresolved_root.mkdir()
            resolved_sub = unresolved_root.resolve() / "kits" / "offer-1"
            ensure_private_directory(resolved_sub, trusted_root=unresolved_root)
            write_private_text(
                resolved_sub / "letter.txt",
                "Bonjour",
                trusted_root=unresolved_root,
            )
            self.assertTrue((real_parent / "data" / "kits" / "offer-1" / "letter.txt").is_file())

            # Symmetric case: trusted_root is resolved, target goes through alias_parent
            write_private_text(
                unresolved_root / "kits" / "offer-2" / "letter.txt",
                "Salut",
                trusted_root=unresolved_root.resolve(),
            )
            self.assertTrue((real_parent / "data" / "kits" / "offer-2" / "letter.txt").is_file())

            outside = base / "outside"
            with self.assertRaises(ValueError):
                ensure_private_directory(outside, trusted_root=unresolved_root)

    def test_file_fingerprint_reads_exact_binary_bytes_with_crlf_and_eof(self) -> None:
        raw = b"%PDF-1.4\r\nstream\x1abinary-payload\x00\xff%%EOF\r\n"
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.pdf"
            sample.write_bytes(raw)
            self.assertEqual(file_fingerprint(sample), hashlib.sha256(raw).hexdigest())

    def test_default_data_dir_cross_os_and_legacy_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            env_clean = {
                "CAREER_COPILOT_DATA_DIR": "",
                "XDG_DATA_HOME": "",
                "LOCALAPPDATA": str(fake_home / "AppData" / "Local"),
            }
            with (
                mock.patch.dict(os.environ, env_clean, clear=False),
                mock.patch.object(paths.Path, "home", return_value=fake_home),
            ):
                with mock.patch.object(paths.sys, "platform", "linux"):
                    self.assertEqual(
                        paths.default_data_dir(),
                        fake_home / ".local" / "share" / paths.APP_DIR_NAME,
                    )
                with mock.patch.object(paths.sys, "platform", "darwin"):
                    self.assertEqual(
                        paths.default_data_dir(),
                        fake_home / "Library" / "Application Support" / paths.APP_DIR_NAME,
                    )
                with mock.patch.object(paths.sys, "platform", "win32"):
                    self.assertEqual(
                        paths.default_data_dir(),
                        fake_home / "AppData" / "Local" / paths.APP_DIR_NAME,
                    )
                    # Existing legacy ~/.local/share folder is preserved when native dir is absent
                    legacy = fake_home / ".local" / "share" / paths.APP_DIR_NAME
                    legacy.mkdir(parents=True)
                    self.assertEqual(paths.default_data_dir(), legacy)

    def test_safe_download_name_strips_windows_and_posix_paths(self) -> None:
        self.assertEqual(
            _safe_download_name(r"D:\Docs\Alex\CV Stage 2027.pdf", "stage"), "CV-Stage-2027.pdf"
        )
        self.assertEqual(_safe_download_name("/var/tmp/mon_cv", "job"), "mon_cv.pdf")

    def test_can_auto_open_browser_guards_non_interactive_and_headless_runners(self) -> None:
        fake_tty = mock.Mock()
        fake_tty.isatty.return_value = True
        fake_pipe = mock.Mock()
        fake_pipe.isatty.return_value = False
        closed_stream = io.StringIO()
        closed_stream.close()
        no_isatty_stream = object()
        broken_stream = mock.Mock()
        broken_stream.isatty.side_effect = OSError("bad fd")

        clean_env = {
            "CAREER_COPILOT_FORCE_OPEN_BROWSER": "",
            "DISPLAY": "",
            "WAYLAND_DISPLAY": "",
        }
        with mock.patch.dict(os.environ, clean_env, clear=False):
            with mock.patch.object(api_browser.sys, "platform", "linux"):
                self.assertFalse(api_browser.can_auto_open_browser())
            with (
                mock.patch.object(api_browser.sys, "platform", "linux"),
                mock.patch.dict(os.environ, {"DISPLAY": ":0"}, clear=False),
            ):
                self.assertTrue(api_browser.can_auto_open_browser())
            with (
                mock.patch.object(api_browser.sys, "platform", "linux"),
                mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}, clear=False),
            ):
                self.assertTrue(api_browser.can_auto_open_browser())
            with mock.patch.object(api_browser.sys, "platform", "darwin"):
                self.assertTrue(api_browser.can_auto_open_browser())
            with (
                mock.patch.object(api_browser.sys, "platform", "darwin"),
                mock.patch.dict(
                    os.environ, {"CAREER_COPILOT_FORCE_OPEN_BROWSER": "0"}, clear=False
                ),
            ):
                self.assertFalse(api_browser.can_auto_open_browser())

            # Windows edge cases: pipes, None (pythonw), closed/custom/broken streams
            for stdin_obj, stdout_obj in (
                (fake_pipe, fake_pipe),
                (None, None),
                (closed_stream, closed_stream),
                (no_isatty_stream, broken_stream),
            ):
                with (
                    mock.patch.object(api_browser.sys, "platform", "win32"),
                    mock.patch.object(api_browser.sys, "stdin", stdin_obj),
                    mock.patch.object(api_browser.sys, "stdout", stdout_obj),
                ):
                    self.assertFalse(api_browser.can_auto_open_browser())

            # Explicit override forces open even with pipes and hidden startup
            with (
                mock.patch.object(api_browser.sys, "platform", "win32"),
                mock.patch.dict(
                    os.environ, {"CAREER_COPILOT_FORCE_OPEN_BROWSER": "1"}, clear=False
                ),
                mock.patch.object(api_browser.sys, "stdin", fake_pipe),
                mock.patch.object(api_browser.sys, "stdout", fake_pipe),
                mock.patch.object(api_browser, "_is_windows_hidden_startup", return_value=True),
            ):
                self.assertTrue(api_browser.can_auto_open_browser())

            # Windows asymmetric TTYs and hidden startup flag
            for stdin_obj, stdout_obj in (
                (fake_tty, fake_tty),
                (fake_tty, fake_pipe),
                (fake_pipe, fake_tty),
                (closed_stream, fake_tty),
            ):
                with (
                    mock.patch.object(api_browser.sys, "platform", "win32"),
                    mock.patch.object(api_browser.sys, "stdin", stdin_obj),
                    mock.patch.object(api_browser.sys, "stdout", stdout_obj),
                    mock.patch.object(
                        api_browser, "_is_windows_hidden_startup", return_value=False
                    ),
                ):
                    self.assertTrue(api_browser.can_auto_open_browser())

            with (
                mock.patch.object(api_browser.sys, "platform", "win32"),
                mock.patch.object(api_browser.sys, "stdin", fake_tty),
                mock.patch.object(api_browser.sys, "stdout", fake_tty),
                mock.patch.object(api_browser, "_is_windows_hidden_startup", return_value=True),
            ):
                self.assertFalse(api_browser.can_auto_open_browser())

    def test_is_windows_hidden_startup_struct_and_bitflags(self) -> None:
        self.assertIn(ctypes.sizeof(api_browser._StartupInfoW), {68, 104})

        def _make_fake_windll(dw_flags: int, show_window: int) -> mock.Mock:
            def _get_startup_info(ptr: object) -> None:
                struct_obj = ctypes.cast(ptr, ctypes.POINTER(api_browser._StartupInfoW)).contents
                struct_obj.dwFlags = dw_flags
                struct_obj.wShowWindow = show_window

            fake_kernel32 = mock.Mock()
            fake_kernel32.GetStartupInfoW = mock.Mock(side_effect=_get_startup_info)
            return mock.Mock(return_value=fake_kernel32)

        with mock.patch.object(api_browser.ctypes, "WinDLL", None, create=True):
            self.assertFalse(api_browser._is_windows_hidden_startup())
        with mock.patch.object(
            api_browser.ctypes, "WinDLL", _make_fake_windll(0x1, 0), create=True
        ):
            self.assertTrue(api_browser._is_windows_hidden_startup())
        with mock.patch.object(
            api_browser.ctypes, "WinDLL", _make_fake_windll(0x1, 1), create=True
        ):
            self.assertFalse(api_browser._is_windows_hidden_startup())
        with mock.patch.object(
            api_browser.ctypes, "WinDLL", _make_fake_windll(0x0, 0), create=True
        ):
            self.assertFalse(api_browser._is_windows_hidden_startup())
        with mock.patch.object(
            api_browser.ctypes,
            "WinDLL",
            mock.Mock(side_effect=ctypes.ArgumentError("bad arg")),
            create=True,
        ):
            self.assertFalse(api_browser._is_windows_hidden_startup())
        if sys.platform == "win32":
            self.assertIsInstance(api_browser._is_windows_hidden_startup(), bool)

    def test_run_server_respects_browser_guard_never_logs_code_and_cancels_timer(self) -> None:
        fake_uvicorn = mock.Mock()
        fake_app = mock.Mock()
        fake_app.state.bootstrap_codes.mint_code.return_value = "secret-bootstrap-code-123456"

        # Case 1: open_browser=True, non-interactive -> no code minted, no timer, no #code= logged
        buf = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {"uvicorn": fake_uvicorn}),
            mock.patch.object(api_app, "_resolve_bind_port", return_value=8765),
            mock.patch.object(api_app, "create_app", return_value=fake_app),
            mock.patch.object(api_app, "can_auto_open_browser", return_value=False),
            mock.patch.object(api_app.threading, "Timer") as timer_cls,
            contextlib.redirect_stdout(buf),
        ):
            api_app.run_server(open_browser=True, port=8765)
        fake_app.state.bootstrap_codes.mint_code.assert_not_called()
        timer_cls.assert_not_called()
        self.assertNotIn("#code=", buf.getvalue())
        self.assertIn("http://127.0.0.1:8765/", buf.getvalue())
        fake_uvicorn.run.assert_called_once_with(fake_app, host="127.0.0.1", port=8765)

        # Case 2: open_browser=True, interactive -> daemon timer opened with #code=, not printed, cancelled on error
        fake_uvicorn.run.reset_mock()
        fake_uvicorn.run.side_effect = RuntimeError("bind failed")
        fake_timer = mock.Mock()
        buf = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {"uvicorn": fake_uvicorn}),
            mock.patch.object(api_app, "_resolve_bind_port", return_value=8765),
            mock.patch.object(api_app, "create_app", return_value=fake_app),
            mock.patch.object(api_app, "can_auto_open_browser", return_value=True),
            mock.patch.object(api_app.threading, "Timer", return_value=fake_timer) as timer_cls,
            contextlib.redirect_stdout(buf),
            self.assertRaises(RuntimeError),
        ):
            api_app.run_server(open_browser=True, port=8765)
        fake_app.state.bootstrap_codes.mint_code.assert_called_once_with(ttl_seconds=60.0)
        timer_cls.assert_called_once_with(
            0.6,
            api_app.webbrowser.open,
            args=("http://127.0.0.1:8765/#code=secret-bootstrap-code-123456",),
        )
        self.assertTrue(fake_timer.daemon)
        fake_timer.start.assert_called_once()
        fake_timer.cancel.assert_called_once()
        self.assertNotIn("secret-bootstrap-code-123456", buf.getvalue())

        # Case 3: open_browser=False -> neither guard nor mint_code invoked
        fake_uvicorn.run.reset_mock(side_effect=True)
        fake_app.state.bootstrap_codes.mint_code.reset_mock()
        with (
            mock.patch.dict(sys.modules, {"uvicorn": fake_uvicorn}),
            mock.patch.object(api_app, "_resolve_bind_port", return_value=8765),
            mock.patch.object(api_app, "create_app", return_value=fake_app),
            mock.patch.object(api_app, "can_auto_open_browser") as guard_mock,
        ):
            api_app.run_server(open_browser=False, port=8765)
        guard_mock.assert_not_called()
        fake_app.state.bootstrap_codes.mint_code.assert_not_called()
        fake_uvicorn.run.assert_called_once_with(fake_app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    unittest.main()
