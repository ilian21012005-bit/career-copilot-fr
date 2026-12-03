"""Direct ATS URL detection, URL prioritization, and passive employer slug discovery."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from career_copilot.store.connection import DatabaseHandle

_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]{2,80}$")
_GENERIC_PATH_TOKENS: frozenset[str] = frozenset(
    {
        "jobs",
        "job",
        "postings",
        "posting",
        "apply",
        "embed",
        "v1",
        "v0",
        "api",
        "offers",
        "en",
        "fr",
        "oneclick-ui",
        "company",
    }
)
_GENERIC_SUBDOMAINS: frozenset[str] = frozenset({"www", "app", "careers", "jobs", "api"})
_AGGREGATOR_HOSTS: tuple[str, ...] = (
    "hellowork.com",
    "candidat.francetravail.fr",
    "francetravail.fr",
    "indeed.com",
    "indeed.fr",
    "apec.fr",
    "meteojob.com",
    "jobteaser.com",
    "wizbii.com",
)


def _extract_smartrecruiters_slug(parts: list[str], query: str) -> str:
    if not parts:
        return ""
    if parts[0].lower() != "oneclick-ui":
        return parts[0]
    lowered = [p.lower() for p in parts]
    if "company" in lowered:
        idx = lowered.index("company")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    qs = parse_qs(query)
    return (qs.get("dcr_ci") or qs.get("company") or [""])[0]


def extract_ats_from_url(url: str) -> tuple[str, str] | None:
    """Extract ``(provider, slug)`` from a supported public ATS URL, or ``None``."""
    raw = str(url or "").strip()
    if not raw:
        return None
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    slug = ""
    provider = ""

    if host in {"jobs.smartrecruiters.com", "careers.smartrecruiters.com"} and parts:
        provider, slug = "smartrecruiters", _extract_smartrecruiters_slug(parts, parsed.query)
    elif (
        host
        in {
            "boards.greenhouse.io",
            "job-boards.greenhouse.io",
            "boards.eu.greenhouse.io",
            "job-boards.eu.greenhouse.io",
        }
        and parts
    ):
        provider, slug = "greenhouse", parts[0]
    elif host == "jobs.ashbyhq.com" and parts:
        provider, slug = "ashby", parts[0]
    elif host in {"jobs.lever.co", "jobs.eu.lever.co"} and parts:
        provider, slug = "lever", parts[0]
    elif host.endswith(".teamtailor.com"):
        sub = host[: -len(".teamtailor.com")].split(".")[0]
        if sub not in _GENERIC_SUBDOMAINS:
            provider, slug = "teamtailor", sub
    elif host.endswith(".recruitee.com"):
        sub = host[: -len(".recruitee.com")].split(".")[0]
        if sub not in _GENERIC_SUBDOMAINS:
            provider, slug = "recruitee", sub

    if not provider or not slug:
        return None
    if slug.lower() in _GENERIC_PATH_TOKENS or not _SLUG_RE.fullmatch(slug):
        return None
    return provider, slug


def is_direct_ats_url(url: str) -> bool:
    """Return True when ``url`` points directly to a supported public ATS posting."""
    return extract_ats_from_url(url) is not None


def _is_aggregator_url(url: str) -> bool:
    host = (urlsplit(str(url or "")).hostname or "").lower()
    return any(host == agg or host.endswith(f".{agg}") for agg in _AGGREGATOR_HOSTS)


def pick_best_offer_url(candidates: Sequence[str], fallback: str = "") -> str:
    """Prefer direct ATS URL > direct employer URL > aggregator URL among HTTPS candidates."""
    valid = [
        str(c or "").strip() for c in candidates if str(c or "").strip().startswith("https://")
    ]
    for candidate in valid:
        if is_direct_ats_url(candidate):
            return candidate
    for candidate in valid:
        if not _is_aggregator_url(candidate):
            return candidate
    if valid:
        return valid[0]
    return fallback


def _configured_slug_sets(data_dir: Path) -> dict[str, set[str]]:
    from career_copilot.runtime_settings import load_runtime_settings
    from career_copilot.sources.common import parse_company_slugs

    cfg = load_runtime_settings(data_dir)
    boards = dict(cfg.get("ats_defaults") or {})
    for k, v in (cfg.get("ats_boards") or {}).items():
        if str(v or "").strip():
            boards[k] = str(v)
    out: dict[str, set[str]] = {}
    for provider, raw in boards.items():
        pairs = parse_company_slugs(raw, ())
        out[provider] = {slug.lower() for slug, _ in pairs}
    return out


def discover_ats_employers_in_store(
    handle: DatabaseHandle,
    *,
    data_dir: Path,
) -> dict[str, Any]:
    """Summarize stored offer origins and surface unconfigured direct-ATS employers."""
    configured = _configured_slug_sets(data_dir)
    host_counts: Counter[str] = Counter()
    discovered: dict[tuple[str, str], dict[str, Any]] = {}
    direct_offers = 0
    aggregator_offers = 0
    total = 0

    with handle.db() as conn:
        rows = conn.execute("SELECT url, company FROM offers").fetchall()

    for row in rows:
        total += 1
        url = str(row["url"] or "").strip()
        company = str(row["company"] or "").strip()
        host = (urlsplit(url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host:
            host_counts[host] += 1
        match = extract_ats_from_url(url)
        if match is not None:
            direct_offers += 1
            provider, slug = match
            key = (provider, slug.lower())
            if key not in discovered:
                discovered[key] = {
                    "provider": provider,
                    "slug": slug,
                    "label": company if company and company.lower() != "entreprise" else slug,
                    "offer_count": 0,
                    "already_configured": slug.lower() in configured.get(provider, set()),
                }
            discovered[key]["offer_count"] += 1
        elif host and _is_aggregator_url(url):
            aggregator_offers += 1

    items = sorted(
        discovered.values(),
        key=lambda item: (-int(item["offer_count"]), str(item["label"]).lower()),
    )[:25]
    top_hosts = dict(host_counts.most_common(8))
    return {
        "total_offers_scanned": total,
        "direct_ats_offers": direct_offers,
        "aggregator_offers": aggregator_offers,
        "breakdown_by_host": top_hosts,
        "items": items,
    }


__all__ = [
    "discover_ats_employers_in_store",
    "extract_ats_from_url",
    "is_direct_ats_url",
    "pick_best_offer_url",
]
