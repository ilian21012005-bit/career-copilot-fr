"""Standalone legal source plugin catalog, edition checks, and discovery runner."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

from career_copilot.profile import CandidateProfileConfig, load_profile
from career_copilot.sources.common import ingest_offers
from career_copilot.sources.deps import SourcePlugin
from career_copilot.sources.plugins import load_external_source_plugins
from career_copilot.sources.providers import (
    ats_public,
    csp,
    francetravail,
    lba_nonprofit,
)
from career_copilot.store import DatabaseHandle

_DISCOVERY_ERRORS = (
    ImportError,
    KeyError,
    LookupError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
    sqlite3.Error,
)


_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,79}$")


def _unescape_double_quoted(inner: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner) and inner[i + 1] in {'"', "\\", "$", "`"}:
            out.append(inner[i + 1])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_env_line(raw: str) -> tuple[str, str] | None:
    """Parse one ``KEY=VALUE`` line from `.env` safely, unescaping double-quoted values."""
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    k, v = line.split("=", 1)
    key = k.strip()
    if not _ENV_KEY_RE.fullmatch(key):
        return None
    val = v.strip()
    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        return key, _unescape_double_quoted(val[1:-1])
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return key, val[1:-1]
    return key, val


def load_runtime_env(data_dir: Path | None = None) -> dict[str, str]:
    """Read optional BYO credentials from `data_dir/.env` and process environment."""
    values: dict[str, str] = {}
    if data_dir is not None:
        env_path = Path(data_dir) / ".env"
        if env_path.is_file() and not env_path.is_symlink():
            for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                parsed = parse_env_line(raw)
                if parsed is not None:
                    values[parsed[0]] = parsed[1]
    for key, val in os.environ.items():
        if val:
            values[key] = val
    return values


def is_commercial_edition(env: dict[str, str] | None = None) -> bool:
    """Return True when strict commercial mode is active (`COMMERCIAL_SAFE=1` or `CAREER_EDITION=commercial`)."""
    cfg = env if env is not None else os.environ
    comm = str(cfg.get("COMMERCIAL_SAFE") or os.getenv("COMMERCIAL_SAFE", "0")).strip().lower()
    edition = str(cfg.get("CAREER_EDITION") or os.getenv("CAREER_EDITION", "")).strip().lower()
    return comm in {"1", "true", "yes", "on", "oui"} or edition == "commercial"


def build_builtin_plugins(
    cfg: CandidateProfileConfig,
    *,
    ats_cache: dict[tuple[str, str], tuple[int, bytes]] | None = None,
    csp_cache: dict[str, tuple[int, bytes]] | None = None,
    cache_lock: threading.Lock | None = None,
) -> tuple[SourcePlugin, ...]:
    """Build built-in clean source plugins (strictly excluding Workday CXS and scraping)."""
    return (
        SourcePlugin(
            id="url_import",
            label="Import URL / texte / bookmarklet 1-clic (Human-in-the-loop)",
            commercial_safe=True,
            contracts=("stage", "alternance", "job"),
            requires_credentials=False,
            legal_notice="Saisie explicite par l'utilisateur — 100 % conforme CGU & RGPD.",
            is_enabled=lambda _env: True,
            fetch_offers=lambda _env, _c: [],
        ),
        SourcePlugin(
            id="sirene",
            label="API Recherche d'entreprises (DINUM / SIRENE Etalab 2.0)",
            commercial_safe=True,
            contracts=("stage", "alternance", "job"),
            requires_credentials=False,
            legal_notice=(
                "Licence Ouverte Etalab 2.0 — personnes morales actives et diffusibles uniquement "
                "(Entrepreneurs Individuels exclus)."
            ),
            is_enabled=lambda _env: True,
            fetch_offers=lambda _env, _c: [],
        ),
        SourcePlugin(
            id="csp",
            label="Choisir le Service Public (Open Data Etalab 2.0)",
            commercial_safe=True,
            contracts=("stage", "alternance"),
            requires_credentials=False,
            legal_notice="Licence Ouverte Etalab 2.0 (lov2) — flux RSS officiels lecture seule.",
            is_enabled=csp.enabled,
            fetch_offers=lambda env, camp: csp.search(
                env, camp, cfg, cache=csp_cache, cache_lock=cache_lock
            ),
        ),
        SourcePlugin(
            id="ats_public",
            label="API publiques carrières (Greenhouse / Lever / Ashby / SmartRecruiters / Teamtailor / Recruitee)",
            commercial_safe=True,
            contracts=("stage", "alternance", "job"),
            requires_credentials=False,
            legal_notice="Endpoints JSON/RSS carrières officiellement documentés, lecture seule.",
            is_enabled=ats_public.enabled,
            fetch_offers=lambda env, camp: ats_public.search(
                env, camp, cfg, cache=ats_cache, cache_lock=cache_lock
            ),
        ),
        SourcePlugin(
            id="francetravail",
            label="France Travail Offres v2 (BYO-Key partenaire)",
            commercial_safe=True,
            contracts=("stage", "alternance", "job"),
            requires_credentials=True,
            legal_notice=(
                "Licence partenaire France Travail — requiert identifiants OAuth2 utilisateur et mention de la source."
            ),
            is_enabled=francetravail.enabled,
            fetch_offers=lambda env, camp: francetravail.search(env, camp, cfg),
        ),
        SourcePlugin(
            id="lba",
            label="La Bonne Alternance (DGEFP / beta.gouv.fr — OSS non lucratif)",
            commercial_safe=False,
            contracts=("alternance",),
            requires_credentials=True,
            legal_notice=(
                "API Apprentissage v3 (api.apprentissage.beta.gouv.fr) — requiert LBA_API_KEY "
                "gratuite et reste réservé aux usages non lucratifs (désactivé en mode commercial)."
            ),
            is_enabled=lambda env: lba_nonprofit.enabled(env, cfg.contracts),
            fetch_offers=lambda env, camp: lba_nonprofit.search(env, camp, cfg),
        ),
    )


def get_registered_plugins(
    cfg: CandidateProfileConfig,
    *,
    include_external: bool = True,
    ats_cache: dict[tuple[str, str], tuple[int, bytes]] | None = None,
    csp_cache: dict[str, tuple[int, bytes]] | None = None,
    cache_lock: threading.Lock | None = None,
) -> tuple[SourcePlugin, ...]:
    """Return built-in plugins plus any valid external `entry_points` plugins."""
    builtins = build_builtin_plugins(
        cfg, ats_cache=ats_cache, csp_cache=csp_cache, cache_lock=cache_lock
    )
    if not include_external:
        return builtins
    known = {p.id for p in builtins}
    extras = tuple(p for p in load_external_source_plugins() if p.id not in known)
    return (*builtins, *extras)


def list_sources_status(
    cfg: CandidateProfileConfig,
    *,
    data_dir: Path | None = None,
    env: dict[str, str] | None = None,
    include_external: bool = True,
) -> list[dict[str, Any]]:
    """Return status and commercial compliance metadata for every registered source plugin."""
    active_env = load_runtime_env(data_dir)
    if env:
        active_env.update(env)
    comm_safe = is_commercial_edition(active_env)
    items: list[dict[str, Any]] = []
    for plugin in get_registered_plugins(cfg, include_external=include_external):
        allowed_in_edition = plugin.commercial_safe if comm_safe else True
        enabled_now = bool(allowed_in_edition and plugin.is_enabled(active_env))
        items.append(
            {
                "id": plugin.id,
                "label": plugin.label,
                "commercial_safe": plugin.commercial_safe,
                "contracts": list(plugin.contracts),
                "requires_credentials": plugin.requires_credentials,
                "legal_notice": plugin.legal_notice,
                "enabled": enabled_now,
                "blocked_by_commercial_mode": bool(comm_safe and not plugin.commercial_safe),
            }
        )
    return items


def run_discovery_scan(
    handle: DatabaseHandle,
    *,
    profile_path: Path | None = None,
    env: dict[str, str] | None = None,
    commercial_safe: bool | None = None,
    campaigns: list[str] | None = None,
    include_external: bool = True,
) -> dict[str, Any]:
    """Run multi-source standalone discovery directly into `handle`."""
    active_env = load_runtime_env(handle.data_dir)
    if env:
        active_env.update(env)
    if commercial_safe is not None:
        active_env["COMMERCIAL_SAFE"] = "1" if commercial_safe else "0"
    comm_mode = is_commercial_edition(active_env)
    cfg = load_profile(profile_path or (handle.data_dir / "candidate-profile.json"))
    target_campaigns = tuple(campaigns or cfg.contracts or ("stage",))

    checked_sources: list[str] = []
    skipped_commercial: list[str] = []
    errors: list[str] = []
    total_ingested = 0
    ats_cache: dict[tuple[str, str], tuple[int, bytes]] = {}
    csp_cache: dict[str, tuple[int, bytes]] = {}
    cache_lock = threading.Lock()

    for plugin in get_registered_plugins(
        cfg,
        include_external=include_external,
        ats_cache=ats_cache,
        csp_cache=csp_cache,
        cache_lock=cache_lock,
    ):
        if comm_mode and not plugin.commercial_safe:
            skipped_commercial.append(plugin.id)
            continue
        if not plugin.is_enabled(active_env):
            continue
        checked_sources.append(plugin.id)
        for camp in target_campaigns:
            if camp not in plugin.contracts:
                continue
            try:
                raw_offers = plugin.fetch_offers(active_env, camp)
                if raw_offers:
                    total_ingested += ingest_offers(
                        handle, cfg, raw_offers, campaign=camp, skip_out_of_zone=True
                    )
            except _DISCOVERY_ERRORS as exc:
                errors.append(f"{plugin.id} ({camp}): {type(exc).__name__}")

    return {
        "ok": True,
        "commercial_safe": comm_mode,
        "campaigns": list(target_campaigns),
        "checked_sources": checked_sources,
        "skipped_non_commercial": skipped_commercial,
        "added_offers": total_ingested,
        "errors": errors,
    }
