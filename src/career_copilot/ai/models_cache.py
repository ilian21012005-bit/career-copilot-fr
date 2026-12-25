"""Live `/models` discovery with 24h `0600` cache and static preset seed fallback."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

from career_copilot.ai.config import _validate_ollama_url
from career_copilot.ai.presets import fallback_models_for
from career_copilot.fs_privacy import write_private_text
from career_copilot.net.public_network import NetworkPolicyError, get_json

_MODELS_CACHE_FILENAME = "ai-models-cache.json"
_MODELS_CACHE_TTL_SEC = 86_400
MAX_OLLAMA_RESPONSE_BYTES = 2 * 1024 * 1024

_NON_CHAT_SUBSTRINGS: tuple[str, ...] = (
    "embedding",
    "tts",
    "imagen",
    "lyria",
    "veo",
    "-live",
    "live-",
    "transcribe",
    "translate",
    "whisper",
    "audio",
    "guard",
    "moderation",
    "nano-banana",
    "robotics",
    "computer-use",
    "deep-research",
    "decision",
    "genie",
    "antigravity",
    "omni",
    "dall-e",
    "sora",
    "realtime",
    "-image",
    "image-",
    "video",
)


def _normalize_model_id(raw: str) -> str:
    clean = str(raw or "").strip()
    if clean.startswith("models/"):
        return clean[len("models/") :]
    return clean


def _is_chat_text_model(model_id: str) -> bool:
    low = model_id.lower()
    if not low:
        return False
    return not any(token in low for token in _NON_CHAT_SUBSTRINGS)


def _extract_data_model_ids(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return []
    data_list = payload.get("data")
    if not isinstance(data_list, list):
        return []
    out: list[str] = []
    for item in data_list:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        norm = _normalize_model_id(str(item["id"]))
        if _is_chat_text_model(norm):
            out.append(norm)
    return list(dict.fromkeys(out))[:60]


def _read_cached_models(cache_path: Path | None, cache_key: str) -> list[str] | None:
    if not cache_path or not cache_path.is_file() or cache_path.is_symlink():
        return None
    try:
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        entry = cached.get(cache_key) if isinstance(cached, dict) else None
        if (
            isinstance(entry, dict)
            and (time.time() - float(entry.get("ts", 0))) < _MODELS_CACHE_TTL_SEC
            and isinstance(entry.get("models"), list)
        ):
            models = [_normalize_model_id(str(m)) for m in entry["models"]]
            filtered = [m for m in models if _is_chat_text_model(m)]
            return filtered or None
    except (OSError, ValueError, TypeError):
        return None
    return None


def _write_cached_models(
    cache_path: Path | None,
    cache_key: str,
    models: list[str],
    *,
    data_dir: Path | None,
) -> None:
    if not cache_path or not models:
        return
    try:
        existing: dict[str, Any] = {}
        if cache_path.is_file() and not cache_path.is_symlink():
            loaded = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        existing[cache_key] = {"ts": time.time(), "models": models}
        write_private_text(
            cache_path,
            json.dumps(existing, ensure_ascii=False, indent=2) + "\n",
            trusted_root=Path(data_dir) if data_dir is not None else None,
        )
    except (OSError, ValueError, TypeError):
        pass


def read_bounded_ollama_json(resp: Any, max_bytes: int | None = None) -> tuple[bool, Any]:
    """Stream Ollama HTTP body up to `max_bytes` before JSON decoding."""
    limit = MAX_OLLAMA_RESPONSE_BYTES if max_bytes is None else max_bytes
    iter_fn = getattr(resp, "iter_content", None)
    if callable(iter_fn):
        stream = iter_fn(chunk_size=16384)
        if hasattr(stream, "__iter__"):
            chunks = bytearray()
            got_bytes = False
            for chunk in stream:
                if not isinstance(chunk, (bytes, bytearray)):
                    break
                got_bytes = True
                if len(chunks) + len(chunk) > limit:
                    return False, None
                chunks.extend(chunk)
            if got_bytes:
                return True, json.loads(chunks.decode("utf-8", errors="ignore"))
    raw_content = getattr(resp, "content", b"")
    if isinstance(raw_content, (bytes, bytearray)) and len(raw_content) > limit:
        return False, None
    return True, resp.json()


def _query_live_models(
    provider: str,
    base_url: str,
    api_key: str,
    ollama_url: str,
) -> list[str]:
    try:
        if provider == "ollama":
            safe_ollama = _validate_ollama_url(ollama_url)
            resp = requests.get(
                f"{safe_ollama}/api/tags",
                timeout=5.0,
                allow_redirects=False,
                proxies={"http": "", "https": ""},
                stream=True,
            )
            try:
                if resp.status_code == 200:
                    ok_size, payload = read_bounded_ollama_json(resp)
                    raw = payload.get("models") if ok_size and isinstance(payload, dict) else []
                    if isinstance(raw, list):
                        return [
                            _normalize_model_id(str(m.get("name") or ""))
                            for m in raw
                            if isinstance(m, dict) and m.get("name")
                        ]
            finally:
                close_fn = getattr(resp, "close", None)
                if callable(close_fn):
                    close_fn()
        elif provider == "openai_compat" and api_key:
            if urlsplit(base_url).scheme != "https":
                raise NetworkPolicyError("CAREER_COPILOT_AI_BASE_URL doit utiliser HTTPS.")
            status, payload = get_json(
                f"{base_url}/models",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=8.0,
            )
            if status == 200:
                return _extract_data_model_ids(payload)
        elif provider == "anthropic" and api_key:
            status, payload = get_json(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=8.0,
            )
            if status == 200:
                return _extract_data_model_ids(payload)
    except (requests.RequestException, NetworkPolicyError, OSError, ValueError, TypeError):
        return []
    return []


def discover_models_for_config(
    cfg: dict[str, Any],
    *,
    data_dir: Path | None = None,
    force_refresh: bool = False,
) -> list[str]:
    """Return merged live + seed chat model list for an active AI configuration."""
    provider = str(cfg.get("provider") or "none")
    base = str(cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    primary = _normalize_model_id(str(cfg.get("model") or ""))
    raw_seed = ([primary] if primary else []) + fallback_models_for(provider, base, primary)
    seed = [m for m in dict.fromkeys(raw_seed) if m]

    cache_path = (Path(data_dir) / _MODELS_CACHE_FILENAME) if data_dir is not None else None
    cache_key = f"{provider}:{base}"
    if not force_refresh:
        cached = _read_cached_models(cache_path, cache_key)
        if cached:
            return cached

    discovered = _query_live_models(
        provider,
        base,
        str(cfg.get("api_key") or ""),
        str(cfg.get("ollama_url") or "http://127.0.0.1:11434"),
    )
    discovered_set = set(discovered)
    recommended_live = [m for m in seed if m in discovered_set]
    other_live = [m for m in discovered if m not in recommended_live]
    merged = list(dict.fromkeys([*recommended_live, *other_live, *seed]))
    if discovered:
        _write_cached_models(cache_path, cache_key, merged, data_dir=data_dir)
    return merged


__all__ = ["MAX_OLLAMA_RESPONSE_BYTES", "discover_models_for_config", "read_bounded_ollama_json"]
