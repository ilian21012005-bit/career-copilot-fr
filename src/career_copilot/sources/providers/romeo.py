"""Optional zero-PII France Travail ROMEO v2 ROME prediction client."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from typing import Any

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.sources.providers import francetravail

LOG = logging.getLogger("career_copilot.sources.romeo")

ROMEO_URL = "https://api.francetravail.io/partenaire/romeo/v2/predictionMetiers"
ROMEO_SCOPE = "api_romeov2"
_FALSY = frozenset({"0", "false", "no", "non"})
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\s.-]?){8,14}")


def sanitize_zero_pii_text(text: str, *, max_len: int) -> str:
    """Strip any accidental email/phone before calling external ROMEO endpoint."""
    cleaned = _EMAIL_RE.sub(" ", str(text or ""))
    cleaned = _PHONE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def enabled(env: dict[str, str] | None = None) -> bool:
    """Active when France Travail credentials are configured unless `ROMEO_ENABLED=0`."""
    cfg = env or {}
    if str(cfg.get("ROMEO_ENABLED", "1")).strip().lower() in _FALSY:
        return False
    return francetravail.enabled(cfg)


def predict_metiers(
    env: dict[str, str],
    *,
    title: str,
    context: str = "",
    max_results: int = 5,
    fetcher: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """Predict normalized ROME codes from zero-PII job/skill keywords via ROMEO v2."""
    clean_title = sanitize_zero_pii_text(title, max_len=140)
    if not clean_title or not enabled(env):
        return []
    clean_ctx = sanitize_zero_pii_text(context, max_len=300)
    http_fetch = fetcher or public_network.fetch
    try:
        token = francetravail.fetch_oauth_token(env, ROMEO_SCOPE, fetcher=http_fetch)
    except (NetworkPolicyError, OSError, RuntimeError, ValueError) as exc:
        LOG.debug("ROMEO v2 auth ignorée (%s)", type(exc).__name__)
        return []

    appellation: dict[str, Any] = {
        "intitule": clean_title,
        "identifiant": "1",
    }
    if clean_ctx:
        appellation["contexte"] = clean_ctx
    body = json.dumps(
        {
            "appellations": [appellation],
            "options": {
                "nomAppelant": "career-copilot-fr",
                "nbResultats": max(1, min(int(max_results), 10)),
                "seuilScorePrediction": 0.4,
            },
        }
    ).encode("utf-8")

    try:
        status, raw = http_fetch(
            ROMEO_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
            body=body,
            timeout=10.0,
            max_bytes=1 * 1024 * 1024,
        )
    except (NetworkPolicyError, OSError, ValueError) as exc:
        LOG.debug("ROMEO v2 indisponible (%s)", type(exc).__name__)
        return []

    if status in (401, 403):
        LOG.info("ROMEO v2 non habilitée (HTTP %s) — repli ROME du preset", status)
        return []
    if status != 200 or not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []

    entries = payload if isinstance(payload, list) else payload.get("metiersRome") or []
    predictions: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for block in entries:
        if not isinstance(block, dict):
            continue
        metiers = block.get("metiersRome") if "metiersRome" in block else [block]
        if not isinstance(metiers, list):
            continue
        for item in metiers:
            if not isinstance(item, dict):
                continue
            code = str(item.get("codeRome") or item.get("code") or "").strip().upper()
            label = str(item.get("libelleRome") or item.get("libelle") or "").strip()
            if not francetravail.ROME_CODE_RE.fullmatch(code) or code in seen_codes:
                continue
            seen_codes.add(code)
            try:
                score = round(float(item.get("scorePrediction") or item.get("score") or 0.0), 3)
            except (TypeError, ValueError):
                score = 0.0
            predictions.append({"code_rome": code, "label": label, "score": score})
    return predictions[: max(1, min(int(max_results), 10))]
