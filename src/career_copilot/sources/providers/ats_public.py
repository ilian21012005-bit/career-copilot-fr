"""Documented public JSON/RSS career ATS providers (Greenhouse, Lever, Ashby, SmartRecruiters, Teamtailor, Recruitee)."""

from __future__ import annotations

import importlib
import json
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from career_copilot.geo import locate_coordinates, lookup_city
from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig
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
    parse_ashby,
    parse_greenhouse,
    parse_lever,
    parse_recruitee,
    parse_teamtailor_rss,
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


def _enrich_city(city: str, title: str, desc: str, postal_code: str = "") -> tuple[str, str]:
    dept = extract_department(city) or extract_department(postal_code)
    if postal_code and (not city or is_ambiguous_location(city) or not lookup_city(city, dept)):
        postal_hit = lookup_city(postal_code)
        if postal_hit:
            return str(postal_hit["name"]), dept or str(postal_hit["department"])
    if is_ambiguous_location(city):
        inferred_city, inferred_dept = infer_fr_city(title, desc)
        if inferred_city:
            return inferred_city, dept or inferred_dept
    return city, dept


_JSON_BOARDS = (
    (
        "greenhouse",
        "GREENHOUSE_COMPANIES",
        "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
        GREENHOUSE_DEFAULTS,
        parse_greenhouse,
    ),
    (
        "lever",
        "LEVER_COMPANIES",
        "https://api.lever.co/v0/postings/{slug}?mode=json",
        LEVER_DEFAULTS,
        parse_lever,
    ),
    (
        "ashby",
        "ASHBY_COMPANIES",
        "https://api.ashbyhq.com/posting-api/job-board/{slug}?listedOnly=true",
        ASHBY_DEFAULTS,
        parse_ashby,
    ),
    (
        "recruitee",
        "RECRUITEE_SLUGS",
        "https://{slug}.recruitee.com/api/offers/",
        RECRUITEE_DEFAULTS,
        parse_recruitee,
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


def _make_cached_fetch(
    http_fetch: Callable[[str, str], tuple[int, bytes]],
    cache: dict[tuple[str, str], tuple[int, bytes]] | None,
    lock: threading.Lock | None,
) -> Callable[[str, str], tuple[int, bytes]]:
    if cache is None:
        return http_fetch
    active_lock = lock or threading.Lock()

    def _wrapped(url: str, accept: str = "application/json") -> tuple[int, bytes]:
        key = (url, accept)
        with active_lock:
            hit = cache.get(key)
        if hit is not None:
            return hit
        res = http_fetch(url, accept)
        with active_lock:
            cache[key] = res
        return res

    return _wrapped


def _is_likely_in_zone(
    raw_city: str,
    lat: Any,
    lon: Any,
    campaign: str,
    cfg: CandidateProfileConfig,
    postal_code: str = "",
) -> bool:
    zones = cfg.effective_job_zones if campaign == "job" else cfg.zones
    if not zones:
        return True
    if lat is None or lon is None:
        matched = lookup_city(raw_city) if raw_city else None
        if not matched and postal_code:
            matched = lookup_city(postal_code)
        if not matched:
            return True
        lat, lon = matched["lat"], matched["lon"]
    loc = locate_coordinates(
        lat,
        lon,
        zones,
        default_radius_km=float(cfg.job_radius_km) if campaign == "job" else 30.0,
        use_zone_radii=bool(cfg.job_zones) if campaign == "job" else True,
    )
    return str(loc.get("status")) != "out_zone"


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
    detail_pool: ThreadPoolExecutor | None = None,
) -> None:
    matched_items: list[tuple[dict[str, Any], str]] = []
    sr_futures: dict[int, Any] = {}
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
        oid = stable_id(provider[:2], slug, item.get("raw_id") or url)
        if oid in seen_ids:
            continue
        seen_ids.add(oid)
        idx = len(matched_items)
        matched_items.append((item, oid))
        if (
            provider == "smartrecruiters"
            and sr_budget[0] < 25
            and _is_likely_in_zone(
                raw_city,
                item.get("latitude"),
                item.get("longitude"),
                campaign,
                cfg,
                str(item.get("postal_code") or "").strip(),
            )
        ):
            sr_budget[0] += 1
            pid = str(item.get("raw_id") or "")
            if detail_pool is not None:
                sr_futures[idx] = detail_pool.submit(
                    _fetch_smartrecruiters_detail, slug, pid, http_fetch
                )
            else:
                sr_futures[idx] = _fetch_smartrecruiters_detail(slug, pid, http_fetch)

    for idx, (item, oid) in enumerate(matched_items):
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        desc = str(item.get("description") or "")
        raw_city = str(item.get("city") or "").strip()
        postal_code = str(item.get("postal_code") or "").strip()
        if idx in sr_futures:
            fut = sr_futures[idx]
            detail_desc = fut.result() if hasattr(fut, "result") else str(fut or "")
            if detail_desc:
                meta_prefix = str(item.get("meta_desc") or "").strip()
                desc = f"{meta_prefix}\n\n{detail_desc}" if meta_prefix else detail_desc
                if not _matches_campaign(title, desc, campaign, cfg):
                    continue
        city, dept = _enrich_city(raw_city, title, desc, postal_code)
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


def _fetch_one_board(
    kind: str,
    provider: str,
    slug: str,
    label: str,
    url_or_camp: str,
    parser: Callable[[str, Any], list[dict[str, Any]]] | None,
    http_fetch: Callable[[str, str], tuple[int, bytes]],
) -> tuple[str, str, str, list[dict[str, Any]]]:
    try:
        if kind == "sr":
            return (
                provider,
                slug,
                label,
                _fetch_smartrecruiters_pages(slug, url_or_camp, http_fetch),
            )
        if kind == "json" and parser is not None:
            status, raw = http_fetch(url_or_camp, "application/json")
            if status == 200 and raw:
                return (
                    provider,
                    slug,
                    label,
                    parser(slug, json.loads(raw.decode("utf-8", errors="replace"))),
                )
        elif kind == "rss":
            status, raw = http_fetch(url_or_camp, "application/rss+xml, application/xml")
            if status == 200 and raw:
                return provider, slug, label, parse_teamtailor_rss(raw)
    except (NetworkPolicyError, OSError, ValueError, etree.XMLSyntaxError) as exc:
        LOG.debug("%s/%s ignoré (%s)", provider, slug, type(exc).__name__)
    return provider, slug, label, []


def _collect_board_tasks(env: dict[str, str], campaign: str) -> list[tuple[Any, ...]]:
    tasks: list[tuple[Any, ...]] = []
    for slug, label in parse_company_slugs(
        str(env.get("SMARTRECRUITERS_COMPANIES") or ""), SMARTRECRUITERS_DEFAULTS
    ):
        tasks.append(("sr", "smartrecruiters", slug, label, campaign, None))
    for provider, env_key, tmpl, defaults, parser in _JSON_BOARDS:
        for slug, label in parse_company_slugs(str(env.get(env_key) or ""), defaults):
            tasks.append(("json", provider, slug, label, tmpl.format(slug=slug), parser))
    for slug, label in parse_company_slugs(
        str(env.get("TEAMTAILOR_SLUGS") or ""), TEAMTAILOR_DEFAULTS
    ):
        tasks.append(
            ("rss", "teamtailor", slug, label, f"https://{slug}.teamtailor.com/jobs.rss", None)
        )
    return tasks


def search(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[[str, str], tuple[int, bytes]] | None = None,
    cache: dict[tuple[str, str], tuple[int, bytes]] | None = None,
    cache_lock: threading.Lock | None = None,
) -> list[dict[str, Any]]:
    """Collect offers concurrently from documented public JSON/RSS career endpoints."""
    if campaign not in ("stage", "alternance", "job") or not enabled(env):
        return []
    http_fetch = _make_cached_fetch(fetcher or _default_fetch, cache, cache_lock)
    tasks = _collect_board_tasks(env, campaign)
    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    sr_budget = [0]

    # When a custom synchronous test fetcher is injected, avoid multithreading shared test state
    if fetcher is not None:
        fetched = [_fetch_one_board(*t, http_fetch) for t in tasks]
        for provider, slug, label, items in fetched:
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
        return results

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_fetch_one_board, *t, http_fetch) for t in tasks]
        fetched = [f.result() for f in futs]
        for provider, slug, label, items in fetched:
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
                detail_pool=pool,
            )
    return results
