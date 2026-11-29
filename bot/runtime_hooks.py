"""Adaptateurs d'exécution autonomes pour Career Copilot."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

BOT_DIR = Path(__file__).resolve().parent
REPO_ROOT = BOT_DIR.parent
LOGGER = logging.getLogger(__name__)


class WorkloadBusy(RuntimeError):
    """Indique qu'une tâche lourde occupe déjà le verrou d'exécution."""


def recovery_paused(root: Path | None = None) -> dict[str, Any]:
    """Vérifie si les envois sont suspendus suite à une restauration."""
    base = Path(root) if root is not None else REPO_ROOT
    pause_file = base / "data" / "recovery-pause.json"
    if pause_file.is_file():
        try:
            data = json.loads(pause_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("paused"):
                return data
        except (OSError, ValueError, TypeError):
            return {"paused": True, "reason": "recovery_pause_unreadable"}
    return {}


def backup_directory(root: Path | None = None) -> Path:
    """Retourne le répertoire de sauvegardes configuré ou local."""
    env_dir = os.getenv("BOTS_BACKUP_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    base = Path(root) if root is not None else BOT_DIR
    return base / "data" / "backups"


def run_heavy(
    cmd: list[str],
    *,
    cwd: str | Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | float | None = None,
    scope: str = "career-copilot",
    capture_output: bool = False,
    text: bool = False,
    input: str | bytes | None = None,
) -> subprocess.CompletedProcess[Any]:
    """Exécute un sous-processus lourd en mode autonome."""
    del scope
    return subprocess.run(  # noqa: S603
        list(cmd),
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        timeout=timeout,
        check=False,
        capture_output=capture_output,
        text=text,
        input=input,
    )


class _StandaloneAIFailover:
    def __init__(self) -> None:
        self._state: dict[str, Any] = {}

    def state(self) -> dict[str, Any]:
        return dict(self._state)

    def blocked(self) -> bool:
        try:
            return float(self._state.get("retry_at", 0) or 0) > time.time()
        except (TypeError, ValueError):
            return False

    def defer(self, reason: str, seconds: int = 3600) -> None:
        if seconds <= 0:
            self._state = {"reason": str(reason), "retry_at": 0.0}
        else:
            self._state = {"reason": str(reason), "retry_at": time.time() + seconds}

    def attempt(self, fn: Callable[[], str | None]) -> str | None:
        if self.blocked():
            return None
        try:
            return fn()
        except (OSError, RuntimeError, ValueError) as exc:
            LOGGER.warning("AI failover attempt failed (%s)", type(exc).__name__)
            return None


class _StandaloneGeminiAPI:
    MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    def enabled(self) -> bool:
        return bool(os.getenv("GEMINI_API_KEY", "").strip())

    def ask(
        self,
        prompt: str,
        reserve_fn: Callable[[], bool] | None = None,
        *,
        timeout: int = 30,
    ) -> str | None:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            return None
        if reserve_fn is not None and not reserve_fn():
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.MODEL}:generateContent"
        if not url.startswith("https://"):
            raise ValueError("URL Gemini invalide")
        payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(
            "utf-8"
        )
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
                candidates = data.get("candidates") or []
                if candidates:
                    parts = ((candidates[0].get("content") or {}).get("parts")) or []
                    if parts and isinstance(parts[0].get("text"), str):
                        return parts[0]["text"].strip()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            LOGGER.warning("Gemini API call failed (%s)", type(exc).__name__)
            return None
        return None


class _StandaloneOpenRouterAPI:
    MODEL = os.getenv("OPENROUTER_MODEL", "google/gemma-4-31b-it:free")

    def enabled(self) -> bool:
        return bool(os.getenv("OPENROUTER_API_KEY", "").strip())

    def ask(
        self,
        prompt: str,
        reserve_fn: Callable[[], bool] | None = None,
        *,
        timeout: int = 30,
    ) -> str | None:
        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key:
            return None
        if reserve_fn is not None and not reserve_fn():
            return None
        payload = json.dumps(
            {
                "model": self.MODEL,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")
        openrouter_url = "https://openrouter.ai/api/v1/chat/completions"
        req = urllib.request.Request(
            openrouter_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                data = json.loads(resp.read().decode("utf-8"))
                choices = data.get("choices") or []
                if choices:
                    msg = (choices[0].get("message") or {}).get("content")
                    if isinstance(msg, str):
                        return msg.strip()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            LOGGER.warning("OpenRouter API call failed (%s)", type(exc).__name__)
            return None
        return None


def get_ai_backends() -> tuple[Any, Any, Any]:
    """Retourne `(ai_failover, gemini_api, openrouter_api)` autonomes."""
    return (
        _StandaloneAIFailover(),
        _StandaloneGeminiAPI(),
        _StandaloneOpenRouterAPI(),
    )
