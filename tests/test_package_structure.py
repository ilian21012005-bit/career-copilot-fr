"""Executable structural, security, filesystem, and doc-drift invariants."""

from __future__ import annotations

import ast
import io
import re
import tokenize
import tomllib
import unittest
from pathlib import Path

from career_copilot import __version__
from career_copilot.ai.config import _is_disable_ai
from career_copilot.api.app import _DEFAULT_ALLOWED_HOSTS, SECURITY_HEADERS
from career_copilot.api.auth import MIN_TOKEN_LENGTH

JOB_ROOT = Path(__file__).resolve().parents[1]
SRC_PKG = JOB_ROOT / "src" / "career_copilot"

_FORBIDDEN_CONTEXT_HACK = "sys.modules[" + "__name__]"
_FORBIDDEN_SYSTEMD_MOD = "bot_" + "units"
_FORBIDDEN_SITES = "Sites-" + "commerces"
_FORBIDDEN_SYSPATH_INSERT = "sys.path." + "insert"
_FORBIDDEN_SYSPATH_APPEND = "sys.path." + "append"
_FORBIDDEN_HW_IMPORT = 'import_module("' + "hellowork"
_FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {_FORBIDDEN_SYSTEMD_MOD, "playwright", "smtplib", "aiosmtplib"}
)
_FS_WRITE_ALLOWLIST: frozenset[str] = frozenset(
    {"src/career_copilot/fs_privacy.py", "src/career_copilot/api/auth.py"}
)
_MKDIR_ALLOWLIST: frozenset[str] = frozenset(
    {"src/career_copilot/fs_privacy.py", "src/career_copilot/db/migrations.py"}
)
_DOC_SKIP_DIRS: frozenset[str] = frozenset(
    {".git", ".venv", "node_modules", ".pytest_cache", ".hypothesis", "dist", "build", "dist-demo"}
)
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_NOQA_ANY_RE = re.compile(r"#\s*(?:ruff:\s*)?noqa\b", re.IGNORECASE)
_NOQA_VALID_RE = re.compile(r"#\s*noqa:\s*[A-Z]{1,6}\d{2,4}(?:\s*,\s*[A-Z]{1,6}\d{2,4})*\b")
_TYPE_IGNORE_BARE_RE = re.compile(r"#\s*(?:type|ty):\s*ignore\b(?!\[[a-zA-Z0-9_,-]+\])")
_ANY_TYPE_IGNORE_RE = re.compile(r"#\s*(?:type|ty):\s*ignore\b")
_FORBIDDEN_SKIP_DECORATORS: frozenset[str] = frozenset(
    {
        "pytest.mark.skip",
        "pytest.mark.xfail",
        "unittest.skip",
        "unittest.expectedFailure",
        "skip",
        "expectedFailure",
    }
)
_CONDITIONAL_SKIP_DECORATORS: frozenset[str] = frozenset(
    {"pytest.mark.skipif", "unittest.skipIf", "skipIf", "skipif"}
)


def _attr_dotted_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _attr_dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Call):
        return _attr_dotted_name(node.func)
    return ""


def _is_exception_node(node: ast.expr) -> bool:
    if isinstance(node, ast.Name) and node.id == "Exception":
        return True
    if isinstance(node, ast.Tuple):
        return any(_is_exception_node(elt) for elt in node.elts)
    return False


def _is_write_open_call(call: ast.Call) -> bool:
    if not (isinstance(call.func, ast.Name) and call.func.id == "open"):
        return False
    mode_node: ast.expr | None = call.args[1] if len(call.args) >= 2 else None
    for kw in call.keywords:
        if kw.arg == "mode":
            mode_node = kw.value
            break
    if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
        return any(ch in mode_node.value for ch in ("w", "a", "x", "+"))
    return False


def _check_ast_call(rel_posix: str, node: ast.Call) -> list[str]:
    violations: list[str] = []
    if isinstance(node.func, ast.Attribute):
        attr = node.func.attr
        if attr in {"write_text", "write_bytes"} and rel_posix not in _FS_WRITE_ALLOWLIST:
            violations.append(f"{rel_posix}:{node.lineno} .{attr}() interdit hors fs_privacy")
        if attr == "makedirs" and rel_posix not in _MKDIR_ALLOWLIST:
            violations.append(f"{rel_posix}:{node.lineno} makedirs() interdit")
        if attr == "mkdir" and rel_posix not in _MKDIR_ALLOWLIST:
            violations.append(f"{rel_posix}:{node.lineno} .mkdir() interdit hors fs_privacy")
        if attr == "copy2":
            follow = next(
                (kw.value for kw in node.keywords if kw.arg == "follow_symlinks"),
                None,
            )
            if not (isinstance(follow, ast.Constant) and follow.value is False):
                violations.append(f"{rel_posix}:{node.lineno} copy2 sans follow_symlinks=False")
    elif _is_write_open_call(node) and rel_posix not in _FS_WRITE_ALLOWLIST:
        violations.append(f"{rel_posix}:{node.lineno} open() en écriture interdit hors fs_privacy")
    return violations


def _check_src_ast(rel_posix: str, tree: ast.AST) -> list[str]:
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                violations.append(f"{rel_posix}:{node.lineno} bare except interdit")
            elif _is_exception_node(node.type):
                violations.append(f"{rel_posix}:{node.lineno} except Exception interdit")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] in _FORBIDDEN_IMPORTS:
                    violations.append(f"{rel_posix}:{node.lineno} import interdit: {alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".", 1)[0] in _FORBIDDEN_IMPORTS:
                violations.append(f"{rel_posix}:{node.lineno} import interdit: {node.module}")
        elif isinstance(node, ast.Call):
            violations.extend(_check_ast_call(rel_posix, node))
    return violations


class PackageStructureTest(unittest.TestCase):
    def test_all_src_modules_are_modular_and_free_of_legacy_couplings(self) -> None:
        py_files = sorted(SRC_PKG.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 20)
        ast_violations: list[str] = []
        for path in py_files:
            content = path.read_text(encoding="utf-8")
            rel = path.relative_to(JOB_ROOT)
            rel_posix = rel.as_posix()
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
                _FORBIDDEN_SYSPATH_INSERT, content, f"Mutation sys.path interdite dans {rel}"
            )
            self.assertNotIn(
                _FORBIDDEN_SYSPATH_APPEND, content, f"Mutation sys.path interdite dans {rel}"
            )
            self.assertNotIn(_FORBIDDEN_SITES, content, f"Couplage externe interdit dans {rel}")
            self.assertNotIn(_FORBIDDEN_HW_IMPORT, content, f"Import legacy interdit dans {rel}")
            tree = ast.parse(content, filename=rel_posix)
            ast_violations.extend(_check_src_ast(rel_posix, tree))
        self.assertEqual(ast_violations, [], "\n".join(ast_violations))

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

    def test_security_auth_loopback_and_safe_defaults(self) -> None:
        self.assertGreaterEqual(MIN_TOKEN_LENGTH, 32)
        self.assertLessEqual(_DEFAULT_ALLOWED_HOSTS, {"127.0.0.1", "localhost", "::1", "[::1]"})
        csp = SECURITY_HEADERS["Content-Security-Policy"]
        for directive in (
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            "object-src 'none'",
            "frame-ancestors 'none'",
        ):
            self.assertIn(directive, csp)
        self.assertTrue(_is_disable_ai({}))

        auth_tree = ast.parse((SRC_PKG / "api" / "auth.py").read_text(encoding="utf-8"))
        verify_fn = next(
            n
            for n in auth_tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "verify_auth_header"
        )
        compare_calls = [
            n
            for n in ast.walk(verify_fn)
            if isinstance(n, ast.Attribute) and n.attr == "compare_digest"
        ]
        self.assertGreaterEqual(len(compare_calls), 2, "hmac.compare_digest requis dans auth.py")

        app_src = (SRC_PKG / "api" / "app.py").read_text(encoding="utf-8")
        self.assertIn('os.getenv("CAREER_COPILOT_HOST", "127.0.0.1")', app_src)
        self.assertIn('os.getenv("CAREER_COPILOT_PORT", "8765")', app_src)

    def test_docker_and_env_example_hardening_invariants(self) -> None:
        compose = (JOB_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        for token in (
            '"127.0.0.1:8765:8765"',
            "read_only: true",
            "cap_drop:",
            "- ALL",
            "no-new-privileges:true",
            'AUTOPILOT_SEND: "0"',
        ):
            self.assertIn(
                token, compose, f"Invariant Docker manquant dans docker-compose.yml: {token}"
            )

        dockerfile = (JOB_ROOT / "Dockerfile").read_text(encoding="utf-8")
        for token in ("--uid 10001", "USER copilot", "AUTOPILOT_SEND=0"):
            self.assertIn(token, dockerfile, f"Invariant Dockerfile manquant: {token}")

        env_ex = (JOB_ROOT / ".env.example").read_text(encoding="utf-8")
        for token in (
            "CAREER_COPILOT_HOST=127.0.0.1",
            "CAREER_COPILOT_PORT=8765",
            "DISABLE_AI=1",
            "AUTOPILOT_SEND=0",
        ):
            self.assertIn(token, env_ex, f"Défaut sûr manquant dans .env.example: {token}")

    def test_docs_links_and_metadata_do_not_drift(self) -> None:
        broken_links: list[str] = []
        for md in sorted(JOB_ROOT.rglob("*.md")):
            if any(part in _DOC_SKIP_DIRS for part in md.parts):
                continue
            text = md.read_text(encoding="utf-8")
            for raw in _MD_LINK_RE.findall(text):
                target = raw.strip().split()[0].split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                candidate = (md.parent / target).resolve()
                root_candidate = (JOB_ROOT / target).resolve()
                if not candidate.exists() and not (
                    md.relative_to(JOB_ROOT).parts[0] == ".github" and root_candidate.exists()
                ):
                    broken_links.append(f"{md.relative_to(JOB_ROOT)} -> {raw}")
        self.assertEqual(broken_links, [], "Liens Markdown cassés:\n" + "\n".join(broken_links))

        major_minor = ".".join(__version__.split(".")[:2]) + ".x"
        security_txt = (JOB_ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn(f"`{major_minor}`", security_txt)

        pyproject = tomllib.loads((JOB_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        declared_deps = {
            re.split(r"[<>=!~;\[\s]", dep, maxsplit=1)[0].strip().lower()
            for dep in pyproject["project"]["dependencies"]
        }
        licenses_txt = (JOB_ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        backend_block = licenses_txt.split("### Backend Python", 1)[1].split("### Frontend", 1)[0]
        listed_pkgs = [
            m.group(1).strip().lower() for m in re.finditer(r"-\s+\*\*([^*]+)\*\*", backend_block)
        ]
        self.assertTrue(listed_pkgs)
        for pkg in listed_pkgs:
            norm = pkg.split()[0]
            self.assertIn(
                norm,
                declared_deps,
                f"Dépendance fantôme dans THIRD_PARTY_LICENSES.md: {pkg}",
            )

    def test_ablation_failure_modes_hardened_as_executable_guards(self) -> None:
        from types import SimpleNamespace

        from career_copilot.ai.grounding import detect_ai_cliches
        from career_copilot.letters.bodies import job_body, stage_body
        from career_copilot.letters.formatting import _clean_subject_title, subject_for
        from career_copilot.profile import (
            build_config_from_normalized,
            build_example_profile_v2,
            validate_and_normalize_profile_payload,
        )
        from career_copilot.scoring.legal_checks import statutory_offer_notes

        # 1. CRLF / header-injection / gender tags / preposition guard on subjects
        injected = subject_for(
            "stage",
            "Stage Juriste Social (H/F)\r\nBcc: evil@example.org",
            "Cabinet Mercier (M/F)\nCc: leak@example.org",
        )
        self.assertNotIn("\r", injected)
        self.assertNotIn("\n", injected)
        self.assertNotIn("(H/F)", injected)
        self.assertNotIn("(M/F)", injected)
        self.assertNotIn("Bcc:", injected)
        self.assertNotIn("evil@example.org", injected)
        self.assertNotIn("leak@example.org", injected)
        self.assertIn("Juriste Social", injected)
        self.assertEqual(
            _clean_subject_title("Stage de fin d'études (H/F/X)"),
            "Stage de fin d'études",
        )

        # 2. AI clichés caught + deterministic non-IT bodies emit zero clichés / IT leaks
        self.assertTrue(detect_ai_cliches("Je confirme mon vif intérêt pour le poste."))
        self.assertTrue(detect_ai_cliches("Disponible pour échanger de vive voix."))
        raw_prof = build_example_profile_v2(cities=("lyon",))
        raw_prof["preset_id"] = "general_custom"
        raw_prof["candidate"].update(
            {
                "name": "Camille Laurent",
                "level": "Master 1 Droit social",
                "track": "Droit du travail",
                "school": "Université Lyon 2",
            }
        )
        raw_prof["facts"] = ["Veille jurisprudentielle et rédaction de notes juridiques"]
        raw_prof["experiences"] = []
        raw_prof["projects"] = []
        raw_prof["skills_weights"] = {}
        cfg = build_config_from_normalized(
            validate_and_normalize_profile_payload(raw_prof),
            path=Path("candidate-profile.json"),
            configured=True,
            source_version=2,
        )
        for body in (
            stage_body(
                cfg,
                "Camille Laurent",
                "Cabinet Mercier",
                " à Lyon",
                "Stage Juriste Social",
                ["Veille jurisprudentielle et suivi de dossiers."],
                "Veille jurisprudentielle",
                campaign="stage",
            ),
            stage_body(
                cfg,
                "Camille Laurent",
                "Cabinet Mercier",
                " à Lyon",
                "Alternance Juriste",
                ["Rédaction de contrats de travail."],
                "Rédaction de contrats",
                campaign="alternance",
            ),
            job_body(
                cfg,
                "Camille Laurent",
                "Musée des Arts",
                " à Lyon",
                "Hôte d'accueil week-end",
                "Accueil public et billetterie",
            ),
        ):
            self.assertEqual(detect_ai_cliches(body), ())
            for it_tok in ("python", "linux", "ansible", "docker", "siem"):
                self.assertNotRegex(body.lower(), rf"\b{it_tok}\b")

        # 3. Statutory legal checks: Art. L124-6 <= 8w exemption + strictly neutral wording
        short_offer = SimpleNamespace(
            title="Stage découverte",
            description="Stage non rémunéré de 6 semaines.",
            missions="",
            profile="",
            salary="",
            contract="Stage",
        )
        self.assertEqual(
            statutory_offer_notes(short_offer, campaign="stage", duration_lo_weeks=6), []
        )
        alt_offer = SimpleNamespace(
            title="Alternance Assistant",
            description="Rejoindre notre école partenaire, frais d'inscription demandés.",
            missions="",
            profile="",
            salary="",
            contract="Alternance",
        )
        alt_notes = statutory_offer_notes(alt_offer, campaign="alternance")
        self.assertTrue(alt_notes)
        joined_alt = " ".join(alt_notes).lower()
        for defam in ("arnaque", "scam", "escroquerie", "fraude", "frauduleu"):
            self.assertNotIn(defam, joined_alt)

    def test_golden_paths_registry_and_executable_proofs(self) -> None:
        from tests.test_golden_paths_e2e import GOLDEN_PATHS, GoldenPathsE2ETest

        self.assertGreaterEqual(len(GOLDEN_PATHS), 7)
        seen_ids: set[str] = set()
        for entry in GOLDEN_PATHS:
            gp_id = str(entry["id"])
            self.assertNotIn(gp_id, seen_ids, f"Golden path dupliqué: {gp_id}")
            seen_ids.add(gp_id)
            self.assertTrue(entry["entry_points"], f"entry_points manquant pour {gp_id}")
            self.assertTrue(entry["owners"], f"owners manquant pour {gp_id}")
            for owner_rel in entry["owners"]:
                owner_path = JOB_ROOT / str(owner_rel)
                self.assertTrue(
                    owner_path.is_file(),
                    f"Owner introuvable pour {gp_id}: {owner_rel} — mettre à jour GOLDEN_PATHS",
                )
            test_name = str(entry["e2e_test"])
            method = getattr(GoldenPathsE2ETest, test_name, None)
            self.assertTrue(
                callable(method),
                f"Test E2E manquant pour {gp_id}: GoldenPathsE2ETest.{test_name}",
            )

        for proof_file in ("tests/test_state_machines.py", "tests/test_fuzz_boundaries.py"):
            self.assertTrue((JOB_ROOT / proof_file).is_file(), f"Preuve manquante: {proof_file}")

    def test_no_unjustified_lint_bypasses_or_unconditional_test_skips(self) -> None:
        violations: list[str] = []
        for root_name in ("src", "tests", "scripts"):
            root = JOB_ROOT / root_name
            for path in sorted(root.rglob("*.py")):
                rel = path.relative_to(JOB_ROOT).as_posix()
                content = path.read_text(encoding="utf-8")
                for tok in tokenize.generate_tokens(io.StringIO(content).readline):
                    if tok.type != tokenize.COMMENT:
                        continue
                    comment = tok.string
                    if _NOQA_ANY_RE.search(comment) and not _NOQA_VALID_RE.search(comment):
                        violations.append(
                            f"{rel}:{tok.start[0]} noqa nu ou invalide interdit — préciser le code (ex: # noqa: S608)"
                        )
                    if root_name in ("src", "scripts") and _ANY_TYPE_IGNORE_RE.search(comment):
                        violations.append(
                            f"{rel}:{tok.start[0]} type/ty: ignore interdit hors tests — typer explicitement"
                        )
                    elif root_name == "tests" and _TYPE_IGNORE_BARE_RE.search(comment):
                        violations.append(
                            f"{rel}:{tok.start[0]} type/ty: ignore nu interdit — préciser le code [code]"
                        )
                if root_name == "tests":
                    tree = ast.parse(content, filename=rel)
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            for dec in node.decorator_list:
                                dotted = _attr_dotted_name(dec)
                                if dotted in _FORBIDDEN_SKIP_DECORATORS:
                                    violations.append(
                                        f"{rel}:{dec.lineno} @{dotted} interdit — corriger le test au lieu de le sauter"
                                    )
                                elif (
                                    dotted in _CONDITIONAL_SKIP_DECORATORS
                                    and isinstance(dec, ast.Call)
                                    and dec.args
                                    and isinstance(dec.args[0], ast.Constant)
                                    and bool(dec.args[0].value) is True
                                ):
                                    violations.append(
                                        f"{rel}:{dec.lineno} @{dotted}(True, ...) inconditionnel interdit"
                                    )
                        elif isinstance(node, ast.Call) and _attr_dotted_name(node.func) in {
                            "pytest.skip",
                            "pytest.xfail",
                        }:
                            violations.append(
                                f"{rel}:{node.lineno} {_attr_dotted_name(node.func)}() interdit — corriger le test"
                            )
        self.assertEqual(violations, [], "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
