"""Runtime AI provider configuration loader (zero-secret status, loopback validation)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from career_copilot.ai.presets import get_ai_preset
from career_copilot.sources.catalog import is_commercial_edition, load_runtime_env

_SUPPORTED_PROVIDERS = {"none", "ollama", "openai_compat", "anthropic"}
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
_NON_COMMERCIAL_AI_HOSTS = {"generativelanguage.googleapis.com"}
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
DEFAULT_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


def _is_disable_ai(env: dict[str, str] | os._Environ[str] | None = None) -> bool:
    src = env if env is not None else os.environ
    raw = str(src.get("DISABLE_AI", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _validate_ollama_url(raw_url: str) -> str:
    clean = str(raw_url or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    parsed = urlsplit(clean)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in {"http", "https"}
        or host not in _LOOPBACK_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("URL Ollama refusée : hôte loopback requis (127.0.0.1 / localhost / ::1)")
    return clean


def _read_ai_config(data_dir: Path | None = None) -> dict[str, Any]:
    env_map: dict[str, str] = (
        load_runtime_env(data_dir) if data_dir is not None else dict(os.environ)
    )
    disable_ai = _is_disable_ai(env_map)
    provider = str(env_map.get("CAREER_COPILOT_AI_PROVIDER", "none") or "none").strip().lower()
    if provider not in _SUPPORTED_PROVIDERS:
        provider = "none"
    preset_id = str(env_map.get("CAREER_COPILOT_AI_PRESET", "none") or "none").strip().lower()
    preset = get_ai_preset(preset_id)
    model = str(env_map.get("CAREER_COPILOT_AI_MODEL", "") or "").strip()
    api_key = str(env_map.get("CAREER_COPILOT_AI_API_KEY", "") or "").strip()
    raw_base_url = str(env_map.get("CAREER_COPILOT_AI_BASE_URL", "") or "").strip()
    if raw_base_url:
        base_url = raw_base_url
    elif preset_id == "cloudflare_free":
        base_url = ""
    else:
        base_url = DEFAULT_OPENAI_BASE
    ollama_url = str(
        env_map.get("CAREER_COPILOT_OLLAMA_URL", DEFAULT_OLLAMA_URL) or DEFAULT_OLLAMA_URL
    ).strip()

    if preset is not None:
        if provider == "none":
            provider = preset.provider
        if not model:
            model = preset.default_model
        if not raw_base_url and preset.base_url and preset.provider != "ollama":
            base_url = preset.base_url

    # Do not forward an ambient process-env API key to a different .env-overridden host.
    env_api_key = os.getenv("CAREER_COPILOT_AI_API_KEY", "").strip()
    env_base_url = os.getenv("CAREER_COPILOT_AI_BASE_URL", "").strip()
    if env_api_key and api_key == env_api_key and raw_base_url and not env_base_url:
        expected_host = (urlsplit(DEFAULT_OPENAI_BASE).hostname or "").lower()
        actual_host = (urlsplit(base_url).hostname or "").lower()
        if provider == "openai_compat" and actual_host and actual_host != expected_host:
            api_key = ""

    commercial_safe = is_commercial_edition() or (
        str(env_map.get("COMMERCIAL_SAFE", "")).strip().lower() in {"1", "true", "yes", "on", "oui"}
    )
    base_host = (urlsplit(base_url).hostname or "").lower()
    commercial_blocked = bool(
        commercial_safe
        and (
            (preset is not None and not preset.commercial_allowed)
            or base_host in _NON_COMMERCIAL_AI_HOSTS
        )
    )

    configured = False
    if provider == "ollama":
        configured = bool(model)
    elif provider == "openai_compat":
        configured = bool(model and api_key and base_url)
    elif provider == "anthropic":
        configured = bool(model and api_key)

    return {
        "disable_ai": disable_ai,
        "provider": provider,
        "preset": preset_id,
        "model": model,
        "api_key": api_key,
        "base_url": base_url.rstrip("/"),
        "ollama_url": ollama_url,
        "configured": configured,
        "commercial_blocked": commercial_blocked,
        "enabled": (not disable_ai)
        and (not commercial_blocked)
        and configured
        and provider != "none",
    }


def ai_status(data_dir: Path | None = None) -> dict[str, Any]:
    """Return non-sensitive AI runtime status (never exposes API keys)."""
    cfg = _read_ai_config(data_dir=data_dir)
    return {
        "enabled": bool(cfg["enabled"]),
        "provider": str(cfg["provider"]),
        "model": str(cfg["model"]),
        "configured": bool(cfg["configured"]),
        "disable_ai": bool(cfg["disable_ai"]),
    }


__all__ = [
    "DEFAULT_ANTHROPIC_URL",
    "DEFAULT_OLLAMA_URL",
    "DEFAULT_OPENAI_BASE",
    "_is_disable_ai",
    "_read_ai_config",
    "_validate_ollama_url",
    "ai_status",
]
