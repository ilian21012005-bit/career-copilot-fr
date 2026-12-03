"""Live AI provider ping with automatic fallback on deprecated or rate-limited models."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from career_copilot.ai.client import _invoke_once, _read_ai_config, list_available_models


def _ping_reply(
    ok: bool, cfg: dict[str, Any], model: str, models: list[str], detail: str
) -> dict[str, Any]:
    return {
        "ok": ok,
        "provider": str(cfg["provider"]),
        "model": model,
        "models": models,
        "detail": detail,
    }


def test_ai_connection(data_dir: Path | None = None) -> dict[str, Any]:
    """Run a tiny live verification ping with automatic anti-404 model fallback."""
    cfg = _read_ai_config(data_dir=data_dir)
    primary = str(cfg["model"])
    if cfg.get("commercial_blocked"):
        return _ping_reply(
            False,
            cfg,
            primary,
            [],
            "Fournisseur gratuit bloqué en mode commercial strict (COMMERCIAL_SAFE=1).",
        )
    if not cfg["configured"]:
        return _ping_reply(
            False,
            cfg,
            primary,
            [],
            "Renseignez un modèle et une clé API (sauf Ollama local) avant de tester.",
        )
    models = list_available_models(data_dir=data_dir, force_refresh=True)
    res = _invoke_once(
        cfg,
        primary,
        "Réponds uniquement par OK.",
        "Test de connexion.",
        timeout=15.0,
        max_tokens=16,
    )
    if res.ok:
        chosen = res.model_used or primary
        if cfg.get("disable_ai"):
            return _ping_reply(
                True,
                cfg,
                chosen,
                models[:25],
                f"Clé valide ({chosen}), mais DISABLE_AI=1 dans l'environnement bloque l'activation IA.",
            )
        return _ping_reply(
            True, cfg, chosen, models[:25], f"Connexion IA opérationnelle ({chosen})."
        )
    if res.error_code in {"model_deprecated", "rate_limited"}:
        for alt in [m for m in models if m and m != primary][:3]:
            retry = _invoke_once(
                cfg,
                alt,
                "Réponds uniquement par OK.",
                "Test de connexion.",
                timeout=15.0,
                max_tokens=16,
            )
            if retry.ok:
                chosen = retry.model_used or alt
                return _ping_reply(
                    True,
                    cfg,
                    chosen,
                    models[:25],
                    f"Connexion IA opérationnelle (basculé automatiquement sur {chosen}).",
                )
            if retry.error_code in {"auth_error", "quota_exhausted"}:
                res = retry
                break
    return _ping_reply(
        False,
        cfg,
        res.model_used or primary,
        models[:25],
        res.detail or "Échec du test de connexion IA.",
    )


__all__ = ["test_ai_connection"]
