"""Read-only zero-PII standalone OSS export verifier for `career-copilot-fr`.

Stages a clean temporary export into a TemporaryDirectory, scans every staged
file for personal PII, secrets, forbidden machine paths, and monorepo couplings,
and runs `tests/` against the staged tree. Exits 0 only when 100% clean.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EXCLUDED_TOP_DIRS: frozenset[str] = frozenset(
    {"1-Job-etudiant", "2-Stage-SOC", "3-Archives", "cvs", "data", ".cursor"}
) | frozenset({".git", ".venv", "node_modules", "dist", "build"})
EXCLUDED_DIR_NAMES: frozenset[str] = frozenset(
    {"__pycache__", ".pytest_cache", ".hypothesis", ".ruff_cache", ".mypy_cache"}
) | frozenset({"node_modules", "dist-demo"})
EXCLUDED_BOT_SUBDIRS: frozenset[str] = frozenset({"data", "tests", "static"})
_PRIVATE_FILE_NAMES: frozenset[str] = (
    frozenset({"candidate-profile.json", "career-copilot-token", "runtime-settings.json"})
    | frozenset({"ai-models-cache.json", "daemon-state.json", "last-run.json", "daemon.lock"})
    | frozenset({"dashboard_post_commerce.py", "bot_units.py"})
)
EXCLUDED_FILES: frozenset[str] = _PRIVATE_FILE_NAMES | frozenset(
    {"uv.lock", "Dockerfile.dockerignore", "mission_control.html", "AGY_AUDIT_STATE.md"}
)
FORBIDDEN_SUFFIXES: tuple[str, ...] = (
    (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm")
    + (".pyc", ".pyo", ".pdf", ".docx", ".png", ".jpg", ".jpeg")
    + (".pem", ".key", ".p12", ".pfx", ".crt")
)

_MACHINE_PATH_RE = re.compile(
    r"(?:(?:/home|/Users)/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\)"
)
_COUPLING_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bserver-bots\b", re.IGNORECASE), "référence monorepo parent"),
    (re.compile(r"\bSites-commerces\b", re.IGNORECASE), "couplage sous-projet externe"),
    (re.compile(r"\bbot_units\b"), "couplage systemd externe"),
)
_PRIVATE_KEY_RE = re.compile(r"BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY")
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:gh[po]|github_pat)_[A-Za-z0-9_]{4,}"), "jeton GitHub"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), "clé API privée"),
    (re.compile(r"\bxox[bpoa]-[A-Za-z0-9-]{4,}"), "jeton Slack"),
    (
        re.compile(
            r"\b(?:AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,}|glpat-[A-Za-z0-9_-]{8,}|hf_[A-Za-z0-9]{16,})"
        ),
        "jeton cloud/API",
    ),
)
_PERSONAL_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@(?:gmail\.com|outlook\.(?:com|fr)|hotmail\.(?:com|fr)|yahoo\.(?:com|fr)|"
    r"proton(?:mail)?\.(?:me|com)|icloud\.com|laposte\.net|orange\.fr|free\.fr|sfr\.fr|wanadoo\.fr)\b",
    re.IGNORECASE,
)
_FR_MOBILE_RE = re.compile(r"(?<!\d)(?:(?:\+33|0033)[\s.-]*[67]|0[67])(?:[\s.-]?\d{2}){4}(?!\d)")
_SYNTHETIC_PHONE_DIGITS: frozenset[str] = frozenset(
    {"0600000000", "0700000000", "0612345678", "0611223344"}
) | frozenset({"0655667788", "0655443322", "0699887766"})
_SELF_SCRIPT_REL = Path("scripts") / "verify_oss_export.py"


def _is_env_secret_name(name: str) -> bool:
    return name != ".env.example" and (name == ".env" or name.startswith(".env."))


_ALLOWED_PWA = frozenset({"apple-touch-icon.png", "icon-192.png", "icon-512.png"})


def _is_allowed_image_asset(relative: Path) -> bool:
    p = relative.parts
    if len(p) == 2 and p[0] == "extension" and p[1].startswith("icon-") and p[1].endswith(".png"):
        return True
    if (
        p[:-1] in {("frontend", "public"), ("src", "career_copilot", "web", "static")}
        and p[-1] in _ALLOWED_PWA
    ):
        return True
    return (
        len(p) == 3
        and p[:2] == ("docs", "screenshots")
        and relative.suffix.lower() in {".png", ".webp"}
    )


def _should_exclude(relative: Path) -> bool:
    parts = relative.parts
    if not parts or parts[0] in EXCLUDED_TOP_DIRS:
        return True
    if any(part in EXCLUDED_DIR_NAMES or part.endswith(".egg-info") for part in parts):
        return True
    if len(parts) >= 2 and parts[0] == "bot" and parts[1] in EXCLUDED_BOT_SUBDIRS:
        return True
    name = relative.name
    if _is_env_secret_name(name):
        return True
    if name.lower().endswith(FORBIDDEN_SUFFIXES) and not _is_allowed_image_asset(relative):
        return True
    return name in EXCLUDED_FILES and (len(parts) == 1 or parts[0] == "bot")


def stage_export(source_root: Path, dest_root: Path) -> int:
    """Copy a clean standalone OSS export from `source_root` into `dest_root`."""
    copied = 0
    for cur_root, dirnames, filenames in os.walk(source_root):
        cur_path = Path(cur_root)
        rel_dir = cur_path.relative_to(source_root)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not _should_exclude(rel_dir / d) and not (cur_path / d).is_symlink()
        )
        for fname in sorted(filenames):
            path = cur_path / fname
            relative = rel_dir / fname
            if _should_exclude(relative) or path.is_symlink() or not path.is_file():
                continue
            target = dest_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target, follow_symlinks=False)
            copied += 1
    return copied


def _scan_text_content(relative: Path, text: str) -> list[str]:
    findings: list[str] = []
    if relative == _SELF_SCRIPT_REL:
        return findings
    rel_str = relative.as_posix()
    for match in _MACHINE_PATH_RE.findall(text):
        findings.append(f"chemin machine personnel ({match}) : {rel_str}")
    for pattern, label in _COUPLING_PATTERNS:
        if pattern.search(text):
            findings.append(f"{label} : {rel_str}")
    if _PRIVATE_KEY_RE.search(text):
        findings.append(f"clé privée détectée : {rel_str}")
    for pattern, label in _SECRET_PATTERNS:
        if pattern.search(text):
            findings.append(f"{label} détecté : {rel_str}")
    for match in _PERSONAL_EMAIL_RE.findall(text):
        findings.append(f"adresse email personnelle ({match}) : {rel_str}")
    for raw_phone in _FR_MOBILE_RE.findall(text):
        digits = re.sub(r"\D", "", raw_phone)
        if digits.startswith("33") and len(digits) == 11:
            digits = "0" + digits[2:]
        elif digits.startswith("0033") and len(digits) == 13:
            digits = "0" + digits[4:]
        if digits not in _SYNTHETIC_PHONE_DIGITS:
            findings.append(f"numéro de téléphone personnel ({raw_phone}) : {rel_str}")
    return findings


def scan_tree(root: Path) -> list[str]:
    """Scan a staged OSS tree for PII, secrets, forbidden paths, and disallowed files."""
    findings: list[str] = []
    forbidden_names = _PRIVATE_FILE_NAMES
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        rel_str = relative.as_posix()
        if path.is_symlink():
            findings.append(f"lien symbolique interdit : {rel_str}")
            continue
        if not path.is_file():
            continue
        name = path.name
        if relative.parts[0] in EXCLUDED_TOP_DIRS:
            findings.append(f"répertoire exclu présent : {rel_str}")
        if any(part.endswith(".egg-info") for part in relative.parts):
            findings.append(f"métadonnées egg-info présentes : {rel_str}")
        if relative.parts[:2] == ("bot", "data"):
            findings.append(f"répertoire runtime bot/data présent : {rel_str}")
        if _is_env_secret_name(name):
            findings.append(f"fichier d'environnement interdit : {rel_str}")
        if name.lower().endswith(FORBIDDEN_SUFFIXES) and not _is_allowed_image_asset(relative):
            findings.append(f"extension interdite : {rel_str}")
        if name in forbidden_names:
            findings.append(f"fichier interdit présent : {rel_str}")
        try:
            text = path.read_bytes().decode("utf-8", errors="ignore")
        except OSError as exc:
            findings.append(f"fichier illisible ({type(exc).__name__}) : {rel_str}")
            continue
        findings.extend(_scan_text_content(relative, text))
    return findings


def run_staged_tests(
    staged_root: Path, *, python_executable: str | None = None
) -> tuple[bool, str]:
    """Run `tests/` against the staged standalone export in an isolated environment."""
    exe = python_executable or sys.executable
    iso_home, iso_tmp = staged_root.parent / "iso-home", staged_root.parent / "iso-tmp"
    iso_home.mkdir(parents=True, exist_ok=True)
    iso_tmp.mkdir(parents=True, exist_ok=True)
    win_keys = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "OS")
    env = {k: v for k in win_keys if (v := os.environ.get(k))}
    env.update(dict.fromkeys(("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"), str(iso_home)))
    env.update(dict.fromkeys(("TEMP", "TMP"), str(iso_tmp)))
    env.update(
        {
            "PYTHONPATH": str(staged_root / "src"),
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "DISABLE_AI": "1",
            "AI_ENABLED": "0",
            "AUTOPILOT_SEND": "0",
            "STANDALONE_CAREER_MODE": "1",
        }
    )
    proc = subprocess.run(  # noqa: S603
        [exe, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q"],
        cwd=staged_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=240,
    )
    return proc.returncode == 0, (proc.stdout + "\n" + proc.stderr).strip()


def verify_export(
    source_root: Path | None = None,
    *,
    run_tests: bool = True,
    python_executable: str | None = None,
) -> dict[str, Any]:
    """Stage, scan, and optionally test a temporary standalone OSS export."""
    resolved = Path(source_root).resolve() if source_root else Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="career-copilot-oss-verify-") as tmp:
        staged = Path(tmp) / "career-copilot-fr"
        staged.mkdir(parents=True, exist_ok=True)
        staged_files = stage_export(resolved, staged)
        findings = scan_tree(staged)
        tests_ok, tests_output = (
            run_staged_tests(staged, python_executable=python_executable)
            if run_tests
            else (True, "")
        )
    return {
        "ok": not findings and tests_ok,
        "staged_files": staged_files,
        "findings": findings,
        "tests_ok": tests_ok,
        "tests_output": tests_output,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Vérificateur lecture seule d'export OSS zero-PII pour career-copilot-fr."
    )
    parser.add_argument("--source", type=Path, default=None, help="Racine du projet à exporter.")
    parser.add_argument("--skip-tests", action="store_true", help="Ne pas lancer tests/.")
    parser.add_argument("--json", action="store_true", help="Afficher le rapport en JSON.")
    args = parser.parse_args(argv)
    report = verify_export(source_root=args.source, run_tests=not args.skip_tests)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "CLEAN" if report["ok"] else "FAILED"
        print(
            f"[verify_oss_export] {status} — {report['staged_files']} fichier(s) stagés, "
            f"{len(report['findings'])} anomalie(s), tests={'OK' if report['tests_ok'] else 'FAIL'}."
        )
        for finding in report["findings"]:
            print(f"  - {finding}")
        if not report["tests_ok"] and report["tests_output"]:
            print(report["tests_output"])
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
