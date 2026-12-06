"""Curated default public ATS board slugs and formatting helpers."""

from __future__ import annotations

import importlib
from typing import Any
from urllib.parse import urlparse

from career_copilot.scoring.text import fold
from career_copilot.sources.common import strip_html

etree: Any = importlib.import_module("lxml.etree")

_SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    load_dtd=False,
    huge_tree=False,
)

GREENHOUSE_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("datadog", "Datadog"),
    ("algolia", "Algolia"),
    ("mirakl", "Mirakl"),
)
LEVER_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("blablacar", "BlaBlaCar"),
    ("veepee", "Veepee"),
)
ASHBY_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("alan", "Alan"),
    ("qonto", "Qonto"),
    ("dust", "Dust"),
    ("nabla", "Nabla"),
    ("photoroom", "PhotoRoom"),
    ("swan", "Swan"),
    ("poolside", "Poolside"),
)
SMARTRECRUITERS_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("Devoteam", "Devoteam"),
    ("Alten", "Alten"),
    ("Talan", "Talan"),
    ("Ubisoft2", "Ubisoft"),
    ("Eurofins", "Eurofins"),
    ("Accor", "Accor"),
    ("BoschGroup", "Bosch"),
    ("JYSK", "JYSK"),
    ("LVMH", "LVMH"),
    ("Courir", "Courir"),
    ("KIABI", "Kiabi"),
    ("Boulanger", "Boulanger"),
)
TEAMTAILOR_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("almond", "Almond"),
    ("shine", "Shine"),
    ("indy", "Indy"),
)
RECRUITEE_DEFAULTS: tuple[tuple[str, str], ...] = ()

ATS_ENV_KEYS: dict[str, str] = {
    "smartrecruiters": "SMARTRECRUITERS_COMPANIES",
    "greenhouse": "GREENHOUSE_COMPANIES",
    "lever": "LEVER_COMPANIES",
    "ashby": "ASHBY_COMPANIES",
    "teamtailor": "TEAMTAILOR_SLUGS",
    "recruitee": "RECRUITEE_SLUGS",
}


def default_ats_boards() -> dict[str, str]:
    """Return formatted `slug:Nom` defaults per direct public ATS provider."""
    mapping = {
        "smartrecruiters": SMARTRECRUITERS_DEFAULTS,
        "greenhouse": GREENHOUSE_DEFAULTS,
        "lever": LEVER_DEFAULTS,
        "ashby": ASHBY_DEFAULTS,
        "teamtailor": TEAMTAILOR_DEFAULTS,
        "recruitee": RECRUITEE_DEFAULTS,
    }
    return {
        key: ", ".join(f"{slug}:{label}" for slug, label in pairs) for key, pairs in mapping.items()
    }


def extract_smartrecruiters_sections(payload: Any, strip_html_fn: Any) -> str:
    """Extract cleaned job description sections from a SmartRecruiters posting detail JSON."""
    job_ad = payload.get("jobAd") if isinstance(payload, dict) else None
    sections = job_ad.get("sections") if isinstance(job_ad, dict) else None
    if not isinstance(sections, dict):
        return ""
    blocks: list[str] = []
    for sec_key in ("jobDescription", "qualifications", "additionalInformation"):
        sec = sections.get(sec_key)
        if isinstance(sec, dict) and sec.get("text"):
            cleaned = strip_html_fn(str(sec["text"]), limit=2500)
            if cleaned:
                blocks.append(cleaned)
    return "\n\n".join(blocks)[:6000]


def _smartrecruiters_desc(item: dict[str, Any], loc: dict[str, Any], title: str) -> str:
    parts = [title]
    for key in ("department", "typeOfEmployment", "experienceLevel", "function"):
        obj = item.get(key)
        if isinstance(obj, dict) and obj.get("label"):
            parts.append(str(obj["label"]).strip())
    for loc_key in ("region", "address"):
        val = str(loc.get(loc_key) or "").strip()
        if val:
            parts.append(val)
    return " · ".join(p for p in parts if p)


def parse_smartrecruiters(slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse SmartRecruiters postings list payload for France-located roles."""
    if not isinstance(payload, dict):
        return []
    out: list[dict[str, Any]] = []
    for item in payload.get("content") or []:
        if not isinstance(item, dict):
            continue
        loc = item.get("location") if isinstance(item.get("location"), dict) else {}
        country = str(loc.get("country") or "").strip().lower()
        if country and country != "fr":
            continue
        pid = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        meta_desc = _smartrecruiters_desc(item, loc, title)
        out.append(
            {
                "raw_id": pid,
                "title": title,
                "city": str(loc.get("city") or "").strip(),
                "postal_code": str(loc.get("postalCode") or "").strip(),
                "url": f"https://jobs.smartrecruiters.com/{slug}/{pid}",
                "posted_at": str(item.get("releasedDate") or "").strip(),
                "description": meta_desc,
                "meta_desc": meta_desc,
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
            }
        )
    return out


def parse_greenhouse(_slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse Greenhouse board JSON payload."""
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


def parse_lever(_slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse Lever postings JSON payload."""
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


def parse_ashby(_slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse Ashby posting API JSON payload."""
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
            continue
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


def parse_recruitee(_slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse Recruitee public offers JSON payload for France-located roles."""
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


def _extract_teamtailor_location(item: Any) -> tuple[str, bool]:
    """Extract city/zip from Teamtailor `<tt:locations>` or `<location>` and report if non-FR."""
    plain = (item.findtext("location") or "").strip()
    if plain:
        return plain, False
    tt_locs = item.findall(".//{*}location")
    if not tt_locs:
        return "", False
    cities: list[str] = []
    saw_country = False
    has_fr = False
    for loc in tt_locs:
        country = (loc.findtext("{*}country") or "").strip()
        city_val = (loc.findtext("{*}city") or loc.findtext("{*}name") or "").strip()
        zip_val = (loc.findtext("{*}zip") or "").strip()
        if country:
            saw_country = True
            if country.lower() in {"fr", "france"}:
                has_fr = True
            else:
                continue
        if city_val:
            piece = f"{zip_val} {city_val}".strip() if zip_val else city_val
            if piece not in cities:
                cities.append(piece)
    if saw_country and not has_fr:
        return "", True
    return cities[0] if cities else "", False


def parse_teamtailor_rss(raw_xml: bytes) -> list[dict[str, Any]]:
    """Parse Teamtailor RSS feed safely with XXE/DOCTYPE disabled."""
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
        city, is_non_fr = _extract_teamtailor_location(item)
        if is_non_fr:
            continue
        desc = strip_html(item.findtext("description") or "", limit=5000)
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
