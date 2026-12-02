"""Declarative catalog of free (0 EUR, no credit card) and paid BYOK AI presets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


@dataclass(frozen=True)
class AiPresetSpec:
    """Declarative AI provider preset metadata (zero secret)."""

    id: str
    label: str
    provider: str
    base_url: str
    default_model: str
    seed_models: tuple[str, ...]
    free_tier: bool
    commercial_allowed: bool
    signup_url: str
    privacy_note: str
    cost_note: str


AI_PRESETS: tuple[AiPresetSpec, ...] = (
    AiPresetSpec(
        id="gemini_free",
        label="Google Gemini — Gratuit sans CB",
        provider="openai_compat",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_model="gemini-3.5-flash-lite",
        seed_models=(
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3-flash",
            "gemini-4-hydrogen",
            "gemini-2.5-flash-lite",
        ),
        free_tier=True,
        commercial_allowed=False,
        signup_url="https://aistudio.google.com/apikey",
        privacy_note="France/EEE : pas d'entraînement en usage perso local (données pseudonymisées).",
        cost_note="0 € · sans carte bancaire (500 req/j sur Flash Lite)",
    ),
    AiPresetSpec(
        id="groq_free",
        label="Groq — Gratuit ultra-rapide",
        provider="openai_compat",
        base_url="https://api.groq.com/openai/v1",
        default_model="openai/gpt-oss-120b",
        seed_models=(
            "openai/gpt-oss-120b",
            "llama-3.3-70b-versatile",
            "qwen/qwen3.8-27b",
            "openai/gpt-oss-20b",
            "llama-3.1-8b-instant",
        ),
        free_tier=True,
        commercial_allowed=True,
        signup_url="https://console.groq.com/keys",
        privacy_note="0 € sans CB · pas d'entraînement par défaut (données pseudonymisées).",
        cost_note="0 € · sans carte bancaire",
    ),
    AiPresetSpec(
        id="cloudflare_free",
        label="Cloudflare Workers AI — Gratuit Mistral",
        provider="openai_compat",
        base_url="",
        default_model="@cf/mistralai/mistral-small-3.1-24b-instruct",
        seed_models=(
            "@cf/mistralai/mistral-small-3.1-24b-instruct",
            "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
            "@cf/meta/llama-4-scout-17b-16e-instruct",
            "@cf/meta/llama-3.1-8b-instruct",
        ),
        free_tier=True,
        commercial_allowed=True,
        signup_url="https://dash.cloudflare.com/",
        privacy_note="Zéro rétention par défaut ; renseigner l'URL avec votre Account ID Cloudflare.",
        cost_note="0 € · 10k Neurons/jour",
    ),
    AiPresetSpec(
        id="mistral",
        label="Mistral AI — France / UE (Payant)",
        provider="openai_compat",
        base_url="https://api.mistral.ai/v1",
        default_model="mistral-small-latest",
        seed_models=("mistral-small-latest", "mistral-medium-latest", "mistral-large-latest"),
        free_tier=False,
        commercial_allowed=True,
        signup_url="https://console.mistral.ai/api-keys/",
        privacy_note="Très bon français, hébergement européen possible (sans entraînement API payante).",
        cost_note="~0,08 € / 100 dossiers",
    ),
    AiPresetSpec(
        id="openai",
        label="OpenAI (Payant)",
        provider="openai_compat",
        base_url="https://api.openai.com/v1",
        default_model="gpt-6-luna",
        seed_models=("gpt-6-luna", "gpt-6.1-sol", "gpt-5-mini", "gpt-4o-mini"),
        free_tier=False,
        commercial_allowed=True,
        signup_url="https://platform.openai.com/api-keys",
        privacy_note="API zéro entraînement par défaut + JSON strict fiable.",
        cost_note="~0,08 € / 100 dossiers",
    ),
    AiPresetSpec(
        id="anthropic",
        label="Anthropic Claude (Payant)",
        provider="anthropic",
        base_url="https://api.anthropic.com/v1/messages",
        default_model="claude-haiku-5-5",
        seed_models=("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"),
        free_tier=False,
        commercial_allowed=True,
        signup_url="https://console.anthropic.com/settings/keys",
        privacy_note="Plume française très naturelle ; API zéro entraînement par défaut.",
        cost_note="~0,06–1,20 € / 100 dossiers",
    ),
    AiPresetSpec(
        id="openrouter",
        label="OpenRouter (Multi-modèles)",
        provider="openai_compat",
        base_url="https://openrouter.ai/api/v1",
        default_model="openrouter/free",
        seed_models=("openrouter/free", "mistralai/mistral-small-3.1-24b-instruct"),
        free_tier=False,
        commercial_allowed=True,
        signup_url="https://openrouter.ai/keys",
        privacy_note="Sur modèles :free, activer l'opt-out entraînement dans openrouter.ai/settings/privacy.",
        cost_note="0 € (:free, 50/j) ou payant",
    ),
    AiPresetSpec(
        id="deepseek",
        label="DeepSeek (Payant économique)",
        provider="openai_compat",
        base_url="https://api.deepseek.com/v1",
        default_model="deepseek-flash",
        seed_models=("deepseek-flash", "deepseek-v4-pro", "deepseek-chat"),
        free_tier=False,
        commercial_allowed=True,
        signup_url="https://platform.deepseek.com/api_keys",
        privacy_note="Pseudonymisation obligatoire recommandée (hébergement hors UE).",
        cost_note="~0,06–0,16 € / 100 dossiers",
    ),
    AiPresetSpec(
        id="ollama",
        label="Ollama local — 100 % hors-ligne",
        provider="ollama",
        base_url="http://127.0.0.1:11434",
        default_model="qwen2.5:3b",
        seed_models=("qwen2.5:3b", "mistral"),
        free_tier=True,
        commercial_allowed=True,
        signup_url="https://ollama.com/",
        privacy_note="Rien ne sort de votre PC (nécessite suffisamment de RAM ou un GPU local).",
        cost_note="0 € · 100 % local",
    ),
)

_PRESETS_BY_ID: dict[str, AiPresetSpec] = {spec.id: spec for spec in AI_PRESETS}


def get_ai_preset(preset_id: str | None) -> AiPresetSpec | None:
    """Lookup an AI preset by identifier, or return ``None``."""
    clean = str(preset_id or "").strip().lower()
    return _PRESETS_BY_ID.get(clean)


def list_ai_presets(*, commercial_safe: bool = False) -> list[dict[str, Any]]:
    """Serialize active AI presets, filtering non-commercial entries when ``commercial_safe``."""
    out: list[dict[str, Any]] = []
    for spec in AI_PRESETS:
        if commercial_safe and not spec.commercial_allowed:
            continue
        out.append(
            {
                "id": spec.id,
                "label": spec.label,
                "provider": spec.provider,
                "base_url": spec.base_url,
                "default_model": spec.default_model,
                "seed_models": list(spec.seed_models),
                "free_tier": spec.free_tier,
                "commercial_allowed": spec.commercial_allowed,
                "signup_url": spec.signup_url,
                "privacy_note": spec.privacy_note,
                "cost_note": spec.cost_note,
            }
        )
    return out


def fallback_models_for(provider: str, base_url: str, primary_model: str) -> list[str]:
    """Return ordered alternative model IDs on the same provider for 429/404 resilience."""
    host = (urlsplit(str(base_url or "")).hostname or "").lower()
    candidates: list[str] = []
    for spec in AI_PRESETS:
        spec_host = (urlsplit(spec.base_url).hostname or "").lower()
        if spec.provider == provider and (
            (host and spec_host == host) or (not host and spec.id == provider)
        ):
            candidates.extend(spec.seed_models)
    return [m for m in dict.fromkeys(candidates) if m and m != primary_model]


__all__ = ["AI_PRESETS", "AiPresetSpec", "fallback_models_for", "get_ai_preset", "list_ai_presets"]
