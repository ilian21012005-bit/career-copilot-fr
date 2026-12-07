"""Single executable verification entrypoint for career-copilot-fr."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _resolve_python() -> str:
    """Locate a Python interpreter with pytest/deps (works in main repo and git worktrees)."""
    local_rel = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    candidates: list[Path] = [REPO_ROOT / ".venv" / local_rel]
    try:
        proc = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--git-common-dir"],  # noqa: S607
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            common_dir = Path(proc.stdout.strip())
            if not common_dir.is_absolute():
                common_dir = (REPO_ROOT / common_dir).resolve()
            candidates.append(common_dir.parent / ".venv" / local_rel)
    except OSError:
        pass
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _resolve_tool(name: str, python_exe: str) -> list[str]:
    venv_bin = Path(python_exe).parent / (f"{name}.exe" if os.name == "nt" else name)
    if venv_bin.is_file():
        return [str(venv_bin)]
    found = shutil.which(name)
    if found:
        return [found]
    return [python_exe, "-m", name]


def _run_step(label: str, cmd: list[str], env: dict[str, str]) -> bool:
    print(f"[check] {label}...", flush=True)
    proc = subprocess.run(cmd, cwd=REPO_ROOT, env=env, check=False)  # noqa: S603
    if proc.returncode != 0:
        print(f"[check] FAIL: {label} (exit {proc.returncode})", flush=True)
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Vérification complète locale (lint, types, tests, extension, zero-PII)."
    )
    parser.add_argument("--fast", action="store_true", help="Exclure pytest et tests Node.")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Inclure les tests extension Node et la suite complète d'export OSS.",
    )
    args = parser.parse_args(argv)

    py = _resolve_python()
    ruff = _resolve_tool("ruff", py)
    ty = _resolve_tool("ty", py)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["DISABLE_AI"] = "1"
    env["AI_ENABLED"] = "0"
    env["AUTOPILOT_SEND"] = "0"
    env["STANDALONE_CAREER_MODE"] = "1"

    steps: list[tuple[str, list[str]]] = [
        ("ruff check", [*ruff, "check", "src", "tests", "scripts"]),
        ("ruff format", [*ruff, "format", "--check", "src", "tests", "scripts"]),
        ("ty check", [*ty, "check", "src", "scripts"]),
        ("package_extension", [py, "scripts/package_extension.py", "--check"]),
    ]
    if not args.fast:
        steps.append(("pytest", [py, "-m", "pytest", "-q"]))
    oss_cmd = [py, "scripts/verify_oss_export.py", "--source", "."]
    if not args.full:
        oss_cmd.append("--skip-tests")
    steps.append(("verify_oss_export", oss_cmd))
    if args.full and shutil.which("node"):
        steps.append(("extension dom tests", ["node", "--test", "tests/test_extension_dom.mjs"]))

    for label, cmd in steps:
        if not _run_step(label, cmd, env):
            return 1
    print("[check] ALL PASSED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
