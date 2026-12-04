"""Bounded subprocess daily discovery runner cleanly killable on timeout or shutdown."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from career_copilot.runtime_settings import load_runtime_settings

if TYPE_CHECKING:
    from career_copilot.api.runs_service import SubprocessTracker


def build_subprocess_daily_runner(
    data_dir: Path,
    *,
    timeout_seconds: float = 900.0,
    proc_tracker: SubprocessTracker | None = None,
) -> Callable[[int, bool], dict[str, Any]]:
    """Create a bounded subprocess daily runner (cleanly killable on timeout/shutdown)."""

    def _runner(_run_id: int, auto_submit: bool) -> dict[str, Any]:
        cmd = [
            sys.executable,
            "-m",
            "career_copilot.cli",
            "--data-dir",
            str(data_dir),
            "discover",
            "--json",
        ]
        if auto_submit or bool(load_runtime_settings(data_dir).get("radar_prepare_kits", False)):
            cmd.append("--prepare-kits")
        env = {
            **os.environ,
            "STANDALONE_CAREER_MODE": os.environ.get("STANDALONE_CAREER_MODE", "1"),
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        proc = subprocess.Popen(  # noqa: S603
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        if proc_tracker is not None:
            proc_tracker.register(proc)
        try:
            stdout, stderr = proc.communicate(timeout=max(1.0, float(timeout_seconds)))
        except subprocess.TimeoutExpired as exc:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            raise TimeoutError("Cycle de découverte expiré") from exc
        finally:
            if proc_tracker is not None:
                proc_tracker.unregister(proc)
        if proc.returncode != 0:
            msg = (stderr or stdout or "").strip().splitlines()[-1:] or ["discover_failed"]
            raise RuntimeError(msg[0][:300])
        try:
            parsed = json.loads((stdout or "").strip() or "{}")
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
        return {"summary": "Découverte terminée"}

    return _runner
