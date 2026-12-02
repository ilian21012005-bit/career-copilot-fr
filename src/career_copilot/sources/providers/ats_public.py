"""Documented public JSON/RSS career ATS providers (Greenhouse, Lever, Ashby, SmartRecruiters, Teamtailor, Recruitee)."""

from __future__ import annotations

import importlib
import json
import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig
from career_copilot.scoring.text import fold
from career_copilot.sources.common import (
    UA,
    extract_department,
    infer_fr_city,
    is_ambiguous_location,
    is_non_france_location,
    matches_ats_campaign,
    parse_company_slugs,
    stable_id,
    strip_html,
)
from career_copilot.sources.providers.ats_boards import (
    ASHBY_DEFAULTS,
    ATS_ENV_KEYS,
    GREENHOUSE_DEFAULTS,
    LEVER_DEFAULTS,
    RECRUITEE_DEFAULTS,
    SMARTRECRUITERS_DEFAULTS,
    TEAMTAILOR_DEFAULTS,
    default_ats_boards,
    extract_smartrecruiters_sections,
)
from career_copilot.sources.providers.ats_boards import (
    parse_smartrecruiters as _parse_smartrecruiters,
)

__all__ = [
    "ATS_ENV_KEYS",
    "default_ats_boards",
    "enabled",
    "search",
]

etree: Any = importlib.import_module("lxml.etree")

LOG = logging.getLogger("career_copilot.sources.ats_public")


_SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    load_dtd=False,
    huge_tree=False,
)
_matches_campaign = matches_ats_campaign


def enabled(env: dict[str, str] | None = None) -> bool:
    flag = str((env or {}).get("ATS_PUBLIC_ENABLED", "1")).strip().lower()
    return flag not in {"0", "false", "no", "non"}


def _default_fetch(url: str, accept: str = "application/json") -> tuple[int, bytes]:
    return public_network.fetch(
        url,
        headers={"User-Agent": UA, "Accept": accept},
        timeout=12.0,
        max_bytes=6 * 1024 * 1024,
    )


def _enrich_city(city: str, title: str, desc: str) -> tuple[str, str]:
    dept = extract_department(city)
    if is_ambiguous_location(city):
        inferred_city, inferred_dept = infer_fr_city(title, desc)
        if inferred_city:
            return inferred_city, dept or inferred_dept
    return city, dept


def _parse_greenhouse(_slug: str, payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    out: list[dict[str, Any]] = []
    for item in payload.get("jobs") or []:
        if not isinstance(item, dict):
            continue
        loc = item.get("location")
        city = str(loc.get("name") or "") if isinstance(loc, dict) else str(loc or "")
        out.append(
            {
                "raw_id": str(item.get("id") or ""),
                "title": str(item.get("title") or "").strip(),
                "city": city.strip(),
                "url": str(item.get("absolute_url") or "").strip(),
                "posted_at": str(item.get("updated_at") or "").strip(),
                "description": strip_html(str(item.get("content") or "")),
            }
        )
    return out


def _parse_lever(_slug: str, payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    out: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        cats = item.get("categories")
        city = str(cats.get("location") or "") if isinstance(cats, dict) else ""
        desc = str(item.get("descriptionPlain") or "") or strip_html(
            str(item.get("description") or "")
        )
        out.append(
            {
                "raw_id": str(item.get("id") or ""),
                "title": str(item.get("text") or "").strip(),
                "city": city.strip(),
                "url": str(item.get("hostedUrl") or "").strip(),
                "posted_at": str(item.get("createdAt") or "").strip(),
                "description": desc,
            }
        )
    return out


def _parse_ashby(_slug: str, payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    out: list[dict[str, Any]] = []
    for item in payload.get("jobs") or []:
        if not isinstance(item, dict):
            continue
        desc = str(item.get("descriptionPlain") or "") or strip_html(
            str(item.get("descriptionHtml") or "")
        )
        city = str(item.get("location") or "").strip()
        addr_raw = item.get("address")
        addr: dict[str, Any] = addr_raw if isinstance(addr_raw, dict) else {}
        postal_raw = addr.get("postalAddress")
        postal: dict[str, Any] = postal_raw if isinstance(postal_raw, dict) else {}
        country = str(postal.get("addressCountry") or "").strip()
        if country and country.upper() not in {"FR", "FRANCE"} and "france" not in fold(city):
            city = f"{city}, {country}" if city else country
        out.append(
            {
                "raw_id": str(item.get("id") or ""),
                "title": str(item.get("title") or "").strip(),
                "city": city,
                "url": str(item.get("jobUrl") or "").strip(),
                "posted_at": str(item.get("publishedAt") or "").strip(),
                "description": desc,
            }
        )
    return out


def _parse_recruitee(_slug: str, payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    out: list[dict[str, Any]] = []
    for row in payload.get("offers") or []:
        if not isinstance(row, dict):
            continue
        code = str(row.get("country_code") or "").strip().upper()
        if code and code != "FR":
            continue
        url = str(row.get("careers_url") or row.get("url") or "").strip()
        if urlparse(url).scheme != "https":
            continue
        out.append(
            {
                "raw_id": str(row.get("id") or row.get("slug") or url),
                "title": str(row.get("title") or "").strip(),
                "city": str(row.get("city") or row.get("location") or "").strip(),
                "url": url,
                "posted_at": str(row.get("published_at") or row.get("created_at") or "").strip(),
                "description": strip_html(
                    f"{row.get('description') or ''}\n{row.get('requirements') or ''}", limit=5000
                ),
            }
        )
    return out


def _parse_teamtailor_rss(raw_xml: bytes) -> list[dict[str, Any]]:
    if not raw_xml:
        return []
    head = raw_xml[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        return []
    root = etree.fromstring(raw_xml, parser=_SAFE_XML_PARSER)
    out: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or urlparse(link).scheme != "https":
            continue
        desc = strip_html(item.findtext("description") or "", limit=5000)
        city = (item.findtext("location") or "").strip()
        out.append(
            {
                "raw_id": (item.findtext("guid") or link).strip(),
                "title": title,
                "city": city,
                "url": link,
                "posted_at": (item.findtext("pubDate") or "").strip(),
                "description": desc,
            }
        )
    return out


_JSON_BOARDS = (
    (
        "greenhouse",
        "GREENHOUSE_COMPANIES",
        "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
        GREENHOUSE_DEFAULTS,
        _parse_greenhouse,
    ),
    (
        "lever",
        "LEVER_COMPANIES",
        "https://api.lever.co/v0/postings/{slug}?mode=json",
        LEVER_DEFAULTS,
        _parse_lever,
    ),
    (
        "ashby",
        "ASHBY_COMPANIES",
        "https://api.ashbyhq.com/posting-api/job-board/{slug}?listedOnly=true",
        ASHBY_DEFAULTS,
        _parse_ashby,
    ),
    (
        "recruitee",
        "RECRUITEE_SLUGS",
        "https://{slug}.recruitee.com/api/offers/",
        RECRUITEE_DEFAULTS,
        _parse_recruitee,
    ),
)


def _fetch_smartrecruiters_detail(
    slug: str,
    pid: str,
    http_fetch: Callable[[str, str], tuple[int, bytes]],
) -> str:
    if not pid:
        return ""
    try:
        status, raw = http_fetch(
            f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}",
            "application/json",
        )
        if status != 200 or not raw:
            return ""
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except (NetworkPolicyError, OSError, ValueError):
        return ""
    return extract_smartrecruiters_sections(payload, strip_html)


def _fetch_smartrecruiters_pages(
    slug: str,
    campaign: str,
    http_fetch: Callable[[str, str], tuple[int, bytes]],
    *,
    max_pages: int = 3,
) -> list[dict[str, Any]]:
    sr_queries = (
        ("stage", "intern")
        if campaign == "stage"
        else (("alternance", "apprentice") if campaign == "alternance" else ("",))
    )
    collected: list[dict[str, Any]] = []
    seen_pids: set[str] = set()
    for term in sr_queries:
        sr_q = f"&q={term}" if term else ""
        for page_idx in range(max_pages):
            offset = page_idx * 100
            url = (
                f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
                f"?limit=100&offset={offset}&country=fr{sr_q}"
            )
            status, raw = http_fetch(url, "application/json")
            if status != 200 or not raw:
                break
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            for row in _parse_smartrecruiters(slug, payload):
                pid = str(row.get("raw_id") or "")
                if pid and pid in seen_pids:
                    continue
                if pid:
                    seen_pids.add(pid)
                collected.append(row)
            content = payload.get("content") if isinstance(payload, dict) else None
            total_found = int(payload.get("totalFound") or 0) if isinstance(payload, dict) else 0
            if not isinstance(content, list) or len(content) < 100:
                break
            if total_found and offset + len(content) >= total_found:
                break
    return collected


def _append_board_items(
    *,
    provider: str,
    slug: str,
    label: str,
    items: list[dict[str, Any]],
    campaign: str,
    cfg: CandidateProfileConfig,
    http_fetch: Callable[[str, str], tuple[int, bytes]],
    results: list[dict[str, Any]],
    seen_ids: set[str],
    sr_budget: list[int],
) -> None:
    for item in items:
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        desc = str(item.get("description") or "")
        raw_city = str(item.get("city") or "").strip()
        if (
            not title
            or not url
            or is_non_france_location(raw_city)
            or not _matches_campaign(title, desc, campaign, cfg)
        ):
            continue
        if provider == "smartrecruiters" and sr_budget[0] < 15:
            sr_budget[0] += 1
            detail_desc = _fetch_smartrecruiters_detail(
                slug, str(item.get("raw_id") or ""), http_fetch
            )
            if detail_desc:
                desc = detail_desc
        city, dept = _enrich_city(raw_city, title, desc)
        oid = stable_id(provider[:2], slug, item.get("raw_id") or url)
        if oid in seen_ids:
            continue
        seen_ids.add(oid)
        results.append(
            {
                "id": oid,
                "url": url,
                "title": title,
                "company": label,
                "city": city,
                "department": dept,
                "posted_at": str(item.get("posted_at") or ""),
                "description": desc or title,
                "latitude": item.get("latitude"),
                "longitude": item.get("longitude"),
                "contract": "Alternance"
                if campaign == "alternance"
                else ("job_etudiant" if campaign == "job" else "Stage"),
                "source": provider,
            }
        )


def search(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[[str, str], tuple[int, bytes]] | None = None,
) -> list[dict[str, Any]]:
    """Collect offers from documented public JSON/RSS career endpoints only."""
    if campaign not in ("stage", "alternance", "job") or not enabled(env):
        return []
    http_fetch = fetcher or _default_fetch
    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    sr_budget = [0]

    def _emit(provider: str, slug: str, label: str, items: list[dict[str, Any]]) -> None:
        _append_board_items(
            provider=provider,
            slug=slug,
            label=label,
            items=items,
            campaign=campaign,
            cfg=cfg,
            http_fetch=http_fetch,
            results=results,
            seen_ids=seen_ids,
            sr_budget=sr_budget,
        )

    for slug, label in parse_company_slugs(
        str(env.get("SMARTRECRUITERS_COMPANIES") or ""), SMARTRECRUITERS_DEFAULTS
    ):
        try:
            _emit(
                "smartrecruiters",
                slug,
                label,
                _fetch_smartrecruiters_pages(slug, campaign, http_fetch),
            )
        except (NetworkPolicyError, OSError, ValueError) as exc:
            LOG.debug("smartrecruiters/%s ignoré (%s)", slug, type(exc).__name__)
    for provider, env_key, tmpl, defaults, parser in _JSON_BOARDS:
        for slug, label in parse_company_slugs(str(env.get(env_key) or ""), defaults):
            try:
                status, raw = http_fetch(tmpl.format(slug=slug), "application/json")
                if status == 200 and raw:
                    _emit(
                        provider,
                        slug,
                        label,
                        parser(slug, json.loads(raw.decode("utf-8", errors="replace"))),
                    )
            except (NetworkPolicyError, OSError, ValueError) as exc:
                LOG.debug("%s/%s ignoré (%s)", provider, slug, type(exc).__name__)

    for slug, label in parse_company_slugs(
        str(env.get("TEAMTAILOR_SLUGS") or ""), TEAMTAILOR_DEFAULTS
    ):
        try:
            status, raw = http_fetch(
                f"https://{slug}.teamtailor.com/jobs.rss", "application/rss+xml, application/xml"
            )
            if status == 200 and raw:
                _emit("teamtailor", slug, label, _parse_teamtailor_rss(raw))
        except (NetworkPolicyError, OSError, ValueError, etree.XMLSyntaxError) as exc:
            LOG.debug("teamtailor/%s ignoré (%s)", slug, type(exc).__name__)

    return results
