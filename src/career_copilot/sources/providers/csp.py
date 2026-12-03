"""Choisir le Service Public (Etalab 2.0) read-only RSS offer provider."""

from __future__ import annotations

import importlib
import logging
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig
from career_copilot.scoring.text import fold
from career_copilot.sources.common import (
    UA,
    extract_department,
    infer_fr_city,
    is_ambiguous_location,
    stable_id,
    strip_html,
)

etree: Any = importlib.import_module("lxml.etree")

LOG = logging.getLogger("career_copilot.sources.csp")

TS_RSS_BASE = "https://place-ep-recrute.talent-soft.com/handlers/offerRss.ashx"
NUMERIQUE_FAMILY_ID = "3522"

# Official TalentSoft department IDs for Choisir le Service Public
_DEPT_TO_TS_ID: dict[str, str] = {
    "75": "284",
    "77": "285",
    "78": "289",
    "91": "282",
    "92": "283",
    "93": "286",
    "94": "287",
    "95": "288",
    "33": "239",
    "69": "278",
    "31": "237",
    "59": "265",
    "44": "250",
    "35": "241",
    "34": "240",
    "67": "275",
    "38": "244",
    "13": "219",
    "06": "212",
}

_RSS_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    load_dtd=False,
    huge_tree=False,
)


def enabled(env: dict[str, str] | None = None) -> bool:
    flag = str((env or {}).get("CSP_ENABLED", "1")).strip().lower()
    return flag not in {"0", "false", "no", "non"}


def feeds_for_zones(cfg: CandidateProfileConfig) -> list[tuple[str, str]]:
    """Build CSP RSS URLs dynamically from the candidate's configured departments and preset."""
    depts: list[str] = []
    for zone in cfg.zones:
        d = str(zone.get("department") or "").strip().upper()
        if d and d not in depts:
            depts.append(d)
    if not depts:
        depts = ["75", "69", "31", "33", "59"]
    family_param = (
        f"&Rss_JobFamily={NUMERIQUE_FAMILY_ID}"
        if str(getattr(cfg.preset, "id", "") or "") == "it_infra_cyber"
        else ""
    )
    feeds: list[tuple[str, str]] = []
    for dept in depts:
        ts_id = _DEPT_TO_TS_ID.get(dept)
        if ts_id:
            feeds.append(
                (
                    dept,
                    f"{TS_RSS_BASE}?LCID=1036{family_param}&Rss_JobDepartment={ts_id}",
                )
            )
    if not feeds:
        feeds.append(("", f"{TS_RSS_BASE}?LCID=1036{family_param}"))
    return feeds


def _clean_csp_url(raw: str) -> str:
    url = str(raw or "").strip()
    return re.sub(r"\?tracking=1&idOrigine=\d+$", "", url) if url else ""


def _split_rss_title(raw_title: str) -> tuple[str, str]:
    title = str(raw_title or "").strip()
    if " - " in title:
        prefix, rest = title.split(" - ", 1)
        if re.match(r"^[A-Z0-9_/-]{4,}$", prefix.strip()):
            return prefix.strip(), rest.strip()
    return "", title


def _matches_contract(text: str, *, campaign: str) -> bool:
    folded = fold(text)
    if not folded:
        return False
    is_alt = "alternan" in folded or "apprent" in folded
    if campaign == "alternance":
        return is_alt
    if is_alt:
        return False
    return bool(re.search(r"(?<![a-z0-9])(stage|stagiaire|intern|internship)(?![a-z0-9])", folded))


def parse_rss_items(
    raw_xml: bytes,
    *,
    dept_hint: str = "",
    campaign: str = "stage",
) -> list[dict[str, Any]]:
    """Parse a TalentSoft CSP RSS feed safely with XXE/DOCTYPE disabled."""
    if not raw_xml:
        return []
    upper = raw_xml[:4096].upper()
    if b"<!ENTITY" in upper or b"<!DOCTYPE" in upper:
        raise ValueError("Déclaration XML interdite dans le flux RSS")
    root = etree.fromstring(raw_xml, parser=_RSS_XML_PARSER)
    parsed: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        raw_title = (item.findtext("title") or "").strip()
        ref, title = _split_rss_title(raw_title)
        link = _clean_csp_url(item.findtext("link") or "")
        categories = [
            re.sub(r"\s+", " ", (c.text or "")).strip()
            for c in item.findall("category")
            if (c.text or "").strip()
        ]
        desc = strip_html(item.findtext("description") or "")
        nature = categories[1] if len(categories) >= 2 else ""
        location = categories[-1] if categories else ""
        if (
            not title
            or not link
            or not _matches_contract(f"{title} {nature} {desc}", campaign=campaign)
        ):
            continue
        dept = extract_department(location) or dept_hint
        city = location
        if not city or is_ambiguous_location(city) or len(city) > 45:
            inferred_city, inferred_dept = infer_fr_city(title, f"{location} {desc}")
            if inferred_city:
                city = inferred_city
                dept = dept or inferred_dept
        parsed.append(
            {
                "id": stable_id("csp", ref or link),
                "ref": ref,
                "title": title,
                "url": link,
                "company": "Fonction publique / CSP",
                "city": city,
                "department": dept,
                "contract": "Alternance" if campaign == "alternance" else "Stage",
                "posted_at": (item.findtext("pubDate") or "").strip(),
                "description": f"{title}\n{desc}".strip(),
                "source": "csp",
            }
        )
    return parsed


def _fetch_csp_feed(
    url: str,
    http_fetch: Callable[[str], tuple[int, bytes]],
    cache: dict[str, tuple[int, bytes]] | None,
    lock: threading.Lock | None,
) -> tuple[int, bytes]:
    if cache is None:
        return http_fetch(url)
    active_lock = lock or threading.Lock()
    with active_lock:
        hit = cache.get(url)
    if hit is not None:
        return hit
    res = http_fetch(url)
    with active_lock:
        cache[url] = res
    return res


def search(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[[str], tuple[int, bytes]] | None = None,
    cache: dict[str, tuple[int, bytes]] | None = None,
    cache_lock: threading.Lock | None = None,
) -> list[dict[str, Any]]:
    """Collect read-only internship/apprenticeship offers from Choisir le Service Public."""
    if campaign not in ("stage", "alternance") or not enabled(env):
        return []
    http_fetch = fetcher or (
        lambda url: public_network.fetch(
            url,
            headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml"},
            timeout=12.0,
            max_bytes=2 * 1024 * 1024,
        )
    )
    feeds = feeds_for_zones(cfg)

    def _load(entry: tuple[str, str]) -> tuple[str, int, bytes]:
        dept_hint, url = entry
        try:
            status, body = _fetch_csp_feed(url, http_fetch, cache, cache_lock)
            return dept_hint, status, body
        except (NetworkPolicyError, OSError, ValueError) as exc:
            LOG.debug("CSP RSS %s ignoré (%s)", dept_hint or "global", type(exc).__name__)
            return dept_hint, 0, b""

    if fetcher is not None or len(feeds) <= 1:
        loaded = [_load(f) for f in feeds]
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(feeds))) as pool:
            loaded = list(pool.map(_load, feeds))

    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for dept_hint, status, body in loaded:
        if status != 200 or not body:
            continue
        try:
            for row in parse_rss_items(body, dept_hint=dept_hint, campaign=campaign):
                if row["url"] not in seen_urls:
                    seen_urls.add(row["url"])
                    results.append(row)
        except (ValueError, etree.XMLSyntaxError) as exc:
            LOG.debug("CSP RSS %s ignoré (%s)", dept_hint or "global", type(exc).__name__)
    return results
