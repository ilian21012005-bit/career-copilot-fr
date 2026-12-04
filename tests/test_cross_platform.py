"""Cross-platform (Linux, macOS, Windows) unit tests for fs_privacy, locks, paths, and binary hashes."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from career_copilot import paths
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


if __name__ == "__main__":
    unittest.main()
