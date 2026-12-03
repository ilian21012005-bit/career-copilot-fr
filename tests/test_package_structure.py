"""Structural invariants for the standalone career_copilot package."""

from __future__ import annotations

import unittest
from pathlib import Path

JOB_ROOT = Path(__file__).resolve().parents[1]
SRC_PKG = JOB_ROOT / "src" / "career_copilot"

_FORBIDDEN_CONTEXT_HACK = "sys.modules[" + "__name__]"
_FORBIDDEN_SYSTEMD_MOD = "bot_" + "units"
_FORBIDDEN_SITES = "Sites-" + "commerces"
_FORBIDDEN_BROAD_EXCEPT = "except " + "Exception"
_FORBIDDEN_SYSPATH = "sys.path." + "insert"
_FORBIDDEN_HW_IMPORT = 'import_module("' + "hellowork"
_FORBIDDEN_PW_IMPORT = "playwright"


class PackageStructureTest(unittest.TestCase):
    def test_all_src_modules_are_modular_and_free_of_legacy_couplings(self) -> None:
        py_files = sorted(SRC_PKG.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 20)
        for path in py_files:
            content = path.read_text(encoding="utf-8")
            rel = path.relative_to(JOB_ROOT)
            line_count = len(content.splitlines())
            self.assertLess(
                line_count,
                450,
                f"{rel} dépasse 450 lignes ({line_count})",
            )
            self.assertNotIn(
                _FORBIDDEN_CONTEXT_HACK, content, f"Context passing interdit dans {rel}"
            )
            self.assertNotIn(
                _FORBIDDEN_SYSTEMD_MOD, content, f"Couplage systemd interdit dans {rel}"
            )
            self.assertNotIn(
                _FORBIDDEN_BROAD_EXCEPT, content, f"except générique interdit dans {rel}"
            )
            self.assertNotIn(_FORBIDDEN_SYSPATH, content, f"Mutation sys.path interdite dans {rel}")
            self.assertNotIn(_FORBIDDEN_SITES, content, f"Couplage externe interdit dans {rel}")
            self.assertNotIn(_FORBIDDEN_HW_IMPORT, content, f"Import legacy interdit dans {rel}")
            self.assertNotIn(
                _FORBIDDEN_PW_IMPORT, content, f"Dépendance playwright interdite dans {rel}"
            )

    def test_standalone_subpackages_and_no_legacy_bot_dir(self) -> None:
        for pkg in (
            "ai",
            "api",
            "db",
            "geo",
            "interview",
            "letters",
            "net",
            "profile",
            "scoring",
            "sources",
            "store",
        ):
            pkg_dir = SRC_PKG / pkg
            self.assertTrue(
                (pkg_dir / "__init__.py").is_file(),
                f"Sous-paquet manquant : {pkg_dir.relative_to(JOB_ROOT)}",
            )
        self.assertTrue(
            (SRC_PKG / "cv_vault.py").is_file(),
            "Module coffre CV manquant : src/career_copilot/cv_vault.py",
        )
        self.assertFalse(
            (SRC_PKG / "cv").exists(),
            "L'ancien générateur src/career_copilot/cv doit rester supprimé",
        )
        bot_dir = JOB_ROOT / "bot"
        if bot_dir.exists():
            non_data = [p.name for p in bot_dir.iterdir() if p.name != "data"]
            self.assertEqual(non_data, [], f"Fichiers legacy restants dans bot/ : {non_data}")
            self.assertEqual(
                list(bot_dir.rglob("*.py")), [], "Code Python legacy restant dans bot/"
            )


if __name__ == "__main__":
    unittest.main()
