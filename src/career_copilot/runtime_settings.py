"""Web-editable runtime settings (`runtime-settings.json` + `.env` in mode 0600)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from career_copilot.ai.presets import get_ai_preset
from career_copilot.fs_privacy import write_private_text
from career_copilot.net.public_network import NetworkPolicyError
from career_copilot.net.public_network import target as validate_public_target
from career_copilot.sources.catalog import is_commercial_edition, load_runtime_env, parse_env_line
from career_copilot.sources.common import _ATS_SLUG_RE, parse_company_slugs
from career_copilot.sources.providers.ats_public import ATS_ENV_KEYS, default_ats_boards

SETTINGS_FILENAME = "runtime-settings.json"
ENV_FILENAME = ".env"
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,79}$")
_SUPPORTED_AI_PROVIDERS: frozenset[str] = frozenset(
    {"none", "ollama", "openai_compat", "anthropic"}
)
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
_DEFAULT_SETTINGS: dict[str, Any] = {
    "radar_enabled": False,
    "radar_interval_minutes": 30,
    "radar_prepare_kits": False,
    "commercial_safe": False,
    "ai_enabled": False,
    "ai_preset": "none",
    "ai_provider": "none",
    "ai_model": "",
    "ai_base_url": "",
    "ai_on_radar": False,
    "ollama_url": _DEFAULT_OLLAMA_URL,
    "csp_index_url": "",
    "ats_boards": {},
}
_LINE_BREAK_RE = re.compile(r"[\r\n\x00]+")


def _clean_single_line(raw: Any, *, max_len: int = 256) -> str:
    return _LINE_BREAK_RE.sub("", str(raw or "")).strip()[:max_len]


def _clamp_interval(raw: Any) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return 30
    return max(15, min(val, 240))


_NON_COMMERCIAL_AI_HOSTS: frozenset[str] = frozenset({"generativelanguage.googleapis.com"})


def _validate_ollama_url(raw: str) -> str:
    clean = _clean_single_line(raw or _DEFAULT_OLLAMA_URL, max_len=240).rstrip("/")
    if not clean:
        return _DEFAULT_OLLAMA_URL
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
        raise ValueError(
            "URL Ollama refusée : origine loopback stricte requise (ex. http://127.0.0.1:11434)."
        )
    return clean


def _validate_ai_base_url(raw: str) -> str:
    clean = _clean_single_line(raw, max_len=300).rstrip("/")
    if not clean:
        return ""
    parsed = urlsplit(clean)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("URL de base IA cloud refusée : URL HTTPS propre requise.")
    try:
        validate_public_target(clean)
    except NetworkPolicyError as exc:
        raise ValueError(f"URL de base IA cloud refusée : {exc}") from exc
    return clean


def _read_env_file_only(data_dir: Path) -> dict[str, str]:
    env_path = Path(data_dir) / ENV_FILENAME
    if not env_path.is_file() or env_path.is_symlink():
        return {}
    values: dict[str, str] = {}
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parsed = parse_env_line(raw)
        if parsed is not None:
            values[parsed[0]] = parsed[1]
    return values


def _escape_env_value(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")


def _write_env_file(data_dir: Path, env_map: dict[str, str]) -> None:
    lines = ["# Configuration runtime Career Copilot FR (0600 — gérée depuis l'interface web)"]
    for key in sorted(env_map):
        clean_k = _clean_single_line(key, max_len=80)
        if not _ENV_KEY_RE.fullmatch(clean_k):
            continue
        clean_v = _escape_env_value(_clean_single_line(env_map[key], max_len=512))
        if clean_v:
            lines.append(f'{clean_k}="{clean_v}"')
    content = "\n".join(lines) + "\n"
    write_private_text(Path(data_dir) / ENV_FILENAME, content, trusted_root=data_dir)


def _clean_ats_boards(raw: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if not isinstance(raw, dict):
        return out
    for key in ATS_ENV_KEYS:
        val = _clean_single_line(raw.get(key), max_len=1000)
        if val:
            pairs = parse_company_slugs(val, ())
            valid_pairs = [
                f"{slug}:{label}"
                for slug, label in pairs
                if _ATS_SLUG_RE.fullmatch(slug) and ".." not in slug
            ]
            if valid_pairs:
                out[key] = ", ".join(valid_pairs)
    return out


def _read_settings_json(data_dir: Path) -> dict[str, Any]:
    path = Path(data_dir) / SETTINGS_FILENAME
    merged = dict(_DEFAULT_SETTINGS)
    merged["ats_boards"] = {}
    if path.is_file() and not path.is_symlink():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = {}
        if isinstance(loaded, dict):
            if "radar_enabled" in loaded:
                merged["radar_enabled"] = bool(loaded["radar_enabled"])
            if "radar_interval_minutes" in loaded:
                merged["radar_interval_minutes"] = _clamp_interval(loaded["radar_interval_minutes"])
            if "radar_prepare_kits" in loaded:
                merged["radar_prepare_kits"] = bool(loaded["radar_prepare_kits"])
            if "commercial_safe" in loaded:
                merged["commercial_safe"] = bool(loaded["commercial_safe"])
            if "ai_enabled" in loaded:
                merged["ai_enabled"] = bool(loaded["ai_enabled"])
            if "ai_on_radar" in loaded:
                merged["ai_on_radar"] = bool(loaded["ai_on_radar"])
            preset_val = _clean_single_line(loaded.get("ai_preset") or "none", max_len=40).lower()
            if preset_val:
                merged["ai_preset"] = preset_val
            provider = _clean_single_line(loaded.get("ai_provider"), max_len=32).lower()
            if provider in _SUPPORTED_AI_PROVIDERS:
                merged["ai_provider"] = provider
            merged["ai_model"] = _clean_single_line(loaded.get("ai_model"), max_len=120)
            merged["ai_base_url"] = _clean_single_line(loaded.get("ai_base_url"), max_len=300)
            merged["ollama_url"] = _clean_single_line(
                loaded.get("ollama_url") or _DEFAULT_OLLAMA_URL, max_len=240
            )
            merged["csp_index_url"] = _clean_single_line(loaded.get("csp_index_url"), max_len=300)
            merged["ats_boards"] = _clean_ats_boards(loaded.get("ats_boards"))
    return merged


def _mask_hint(secret: str) -> str:
    clean = secret.strip()
    if len(clean) <= 4:
        return "••••" if clean else ""
    return f"••••{clean[-4:]}"


def load_runtime_settings(data_dir: Path) -> dict[str, Any]:
    """Load web runtime settings with secret presence flags (never returns raw secrets)."""
    resolved = Path(data_dir)
    base = _read_settings_json(resolved)
    env = load_runtime_env(resolved)

    ft_id = str(env.get("FT_CLIENT_ID") or env.get("FRANCE_TRAVAIL_CLIENT_ID") or "").strip()
    ft_secret = str(
        env.get("FT_CLIENT_SECRET") or env.get("FRANCE_TRAVAIL_CLIENT_SECRET") or ""
    ).strip()
    ai_key = str(env.get("CAREER_COPILOT_AI_API_KEY") or "").strip()
    lba_key = str(env.get("LBA_API_KEY") or "").strip()
    if not base.get("csp_index_url") and env.get("CSP_INDEX_URL"):
        base["csp_index_url"] = _clean_single_line(env.get("CSP_INDEX_URL"), max_len=300)

    if not base["ai_model"] and env.get("CAREER_COPILOT_AI_MODEL"):
        base["ai_model"] = _clean_single_line(env.get("CAREER_COPILOT_AI_MODEL"), max_len=120)
    if base.get("ai_preset", "none") == "none" and env.get("CAREER_COPILOT_AI_PRESET"):
        base["ai_preset"] = _clean_single_line(
            env.get("CAREER_COPILOT_AI_PRESET"), max_len=40
        ).lower()
    if (
        base["ai_provider"] == "none"
        and env.get("CAREER_COPILOT_AI_PROVIDER") in _SUPPORTED_AI_PROVIDERS
    ):
        base["ai_provider"] = str(env["CAREER_COPILOT_AI_PROVIDER"])
    if is_commercial_edition(env):
        base["commercial_safe"] = True

    boards = dict(base.get("ats_boards") or {})
    for key, env_name in ATS_ENV_KEYS.items():
        if not boards.get(key) and env.get(env_name):
            boards[key] = _clean_single_line(env[env_name], max_len=1000)

    return {
        **base,
        "ats_boards": boards,
        "ats_defaults": default_ats_boards(),
        "has_ft_credentials": bool(ft_id and ft_secret),
        "ft_client_id_hint": _mask_hint(ft_id) if ft_id else "",
        "has_ai_api_key": bool(ai_key),
        "has_lba_api_key": bool(lba_key),
    }


def _apply_ai_urls_and_policy(current: dict[str, Any], patch: dict[str, Any]) -> None:
    if current["ai_provider"] == "ollama":
        raw_ollama = patch.get("ollama_url")
        if raw_ollama is None and patch.get("ai_base_url"):
            raw_ollama = patch.get("ai_base_url")
        if raw_ollama is not None:
            current["ollama_url"] = _validate_ollama_url(str(raw_ollama))
        current["ai_base_url"] = ""
    else:
        if patch.get("ai_base_url") is not None:
            current["ai_base_url"] = _validate_ai_base_url(str(patch["ai_base_url"]))
        if patch.get("ollama_url") is not None:
            current["ollama_url"] = _validate_ollama_url(str(patch["ollama_url"]))
    if current["ai_provider"] == "none":
        current["ai_enabled"] = False
    if (
        current.get("ai_enabled")
        and current.get("ai_preset") == "cloudflare_free"
        and not str(current.get("ai_base_url") or "").strip()
    ):
        raise ValueError(
            "URL HTTPS Cloudflare Workers AI requise (avec ton Account ID) avant activation."
        )
    active_preset = get_ai_preset(str(current.get("ai_preset") or "none"))
    base_host = (urlsplit(str(current.get("ai_base_url") or "")).hostname or "").lower()
    if current.get("commercial_safe") and (
        (active_preset is not None and not active_preset.commercial_allowed)
        or base_host in _NON_COMMERCIAL_AI_HOSTS
    ):
        raise ValueError(
            "Ce fournisseur gratuit non-commercial est incompatible avec le mode commercial strict."
        )


def _apply_ai_patch(current: dict[str, Any], patch: dict[str, Any]) -> None:
    if patch.get("ai_preset") is not None:
        preset_id = _clean_single_line(patch["ai_preset"], max_len=40).lower() or "none"
        preset = get_ai_preset(preset_id)
        if preset_id not in {"none", "custom"} and preset is None:
            raise ValueError(f"Préréglage IA inconnu : {preset_id}")
        current["ai_preset"] = preset_id
        if preset is not None:
            current["ai_provider"] = preset.provider
            if preset.provider == "ollama":
                current["ai_base_url"] = ""
                if patch.get("ollama_url") is None and preset.base_url:
                    current["ollama_url"] = _validate_ollama_url(preset.base_url)
            elif patch.get("ai_base_url") is None:
                current["ai_base_url"] = preset.base_url
            if patch.get("ai_model") is None and not str(current.get("ai_model") or "").strip():
                current["ai_model"] = preset.default_model
    if patch.get("ai_provider") is not None:
        provider = _clean_single_line(patch["ai_provider"], max_len=32).lower()
        if provider not in _SUPPORTED_AI_PROVIDERS:
            raise ValueError("Fournisseur IA non supporté.")
        current["ai_provider"] = provider
    if patch.get("ai_model") is not None:
        current["ai_model"] = _clean_single_line(patch["ai_model"], max_len=120)
    _apply_ai_urls_and_policy(current, patch)


def _apply_settings_patch(current: dict[str, Any], patch: dict[str, Any]) -> bool:
    prev_provider = str(current.get("ai_provider") or "none")
    prev_host = (urlsplit(str(current.get("ai_base_url") or "")).hostname or "").lower()
    for bool_key in (
        "radar_enabled",
        "radar_prepare_kits",
        "commercial_safe",
        "ai_enabled",
        "ai_on_radar",
    ):
        if patch.get(bool_key) is not None:
            current[bool_key] = bool(patch[bool_key])
    if patch.get("radar_interval_minutes") is not None:
        current["radar_interval_minutes"] = _clamp_interval(patch["radar_interval_minutes"])
    if patch.get("ats_boards") is not None:
        current["ats_boards"] = _clean_ats_boards(patch["ats_boards"])
    if patch.get("csp_index_url") is not None:
        raw_csp = _clean_single_line(patch["csp_index_url"], max_len=300)
        current["csp_index_url"] = _validate_ai_base_url(raw_csp) if raw_csp else ""
    _apply_ai_patch(current, patch)
    new_host = (urlsplit(str(current.get("ai_base_url") or "")).hostname or "").lower()
    return (str(current["ai_provider"]) != prev_provider) or (
        bool(prev_host or new_host) and new_host != prev_host
    )


def _sync_secret_env(
    env_map: dict[str, str],
    current: dict[str, Any],
    patch: dict[str, Any],
    *,
    endpoint_changed: bool = False,
) -> None:
    if patch.get("clear_ft_credentials"):
        for k in (
            "FT_CLIENT_ID",
            "FT_CLIENT_SECRET",
            "FRANCE_TRAVAIL_CLIENT_ID",
            "FRANCE_TRAVAIL_CLIENT_SECRET",
        ):
            env_map.pop(k, None)
    else:
        ft_id = _clean_single_line(patch.get("ft_client_id"), max_len=200)
        ft_secret = _clean_single_line(patch.get("ft_client_secret"), max_len=256)
        if ft_id:
            env_map["FT_CLIENT_ID"] = ft_id
        if ft_secret:
            env_map["FT_CLIENT_SECRET"] = ft_secret

    if patch.get("clear_ai_api_key"):
        env_map.pop("CAREER_COPILOT_AI_API_KEY", None)
    else:
        ai_key = _clean_single_line(patch.get("ai_api_key"), max_len=300)
        if ai_key:
            env_map["CAREER_COPILOT_AI_API_KEY"] = ai_key
        elif endpoint_changed:
            env_map.pop("CAREER_COPILOT_AI_API_KEY", None)

    if patch.get("clear_lba_api_key"):
        env_map.pop("LBA_API_KEY", None)
    else:
        lba_key = _clean_single_line(patch.get("lba_api_key"), max_len=300)
        if lba_key:
            env_map["LBA_API_KEY"] = lba_key
    csp_url = str(current.get("csp_index_url") or "").strip()
    if csp_url:
        env_map["CSP_INDEX_URL"] = csp_url
    else:
        env_map.pop("CSP_INDEX_URL", None)


def _sync_env_map(
    env_map: dict[str, str],
    current: dict[str, Any],
    patch: dict[str, Any],
    *,
    endpoint_changed: bool = False,
) -> None:
    env_map["COMMERCIAL_SAFE"] = "1" if current["commercial_safe"] else "0"
    env_map["CAREER_COPILOT_AI_PROVIDER"] = str(current["ai_provider"])
    preset_id = str(current.get("ai_preset") or "none")
    if preset_id and preset_id != "none":
        env_map["CAREER_COPILOT_AI_PRESET"] = preset_id
    else:
        env_map.pop("CAREER_COPILOT_AI_PRESET", None)
    if current["ai_model"]:
        env_map["CAREER_COPILOT_AI_MODEL"] = str(current["ai_model"])
    else:
        env_map.pop("CAREER_COPILOT_AI_MODEL", None)
    if current["ai_base_url"]:
        env_map["CAREER_COPILOT_AI_BASE_URL"] = str(current["ai_base_url"])
    else:
        env_map.pop("CAREER_COPILOT_AI_BASE_URL", None)
    env_map["CAREER_COPILOT_OLLAMA_URL"] = str(current["ollama_url"] or _DEFAULT_OLLAMA_URL)
    env_map["DISABLE_AI"] = (
        "0" if (current["ai_enabled"] and current["ai_provider"] != "none") else "1"
    )
    boards = current.get("ats_boards") or {}
    for key, env_name in ATS_ENV_KEYS.items():
        val = str(boards.get(key) or "").strip()
        if val:
            env_map[env_name] = val
        else:
            env_map.pop(env_name, None)
    _sync_secret_env(env_map, current, patch, endpoint_changed=endpoint_changed)


def save_runtime_settings(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist runtime settings + secret credentials atomically in mode 0600."""
    resolved = Path(data_dir)
    current = _read_settings_json(resolved)
    endpoint_changed = _apply_settings_patch(current, patch)
    env_map = _read_env_file_only(resolved)
    _sync_env_map(env_map, current, patch, endpoint_changed=endpoint_changed)

    write_private_text(
        resolved / SETTINGS_FILENAME,
        json.dumps(current, ensure_ascii=False, indent=2) + "\n",
        trusted_root=resolved,
    )
    _write_env_file(resolved, env_map)
    return load_runtime_settings(resolved)


__all__ = ["SETTINGS_FILENAME", "load_runtime_settings", "save_runtime_settings"]
