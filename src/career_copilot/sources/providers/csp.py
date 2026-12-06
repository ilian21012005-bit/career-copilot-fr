"""Choisir le Service Public (Etalab 2.0) read-only RSS offer provider."""

from __future__ import annotations

import gzip
import importlib
import io
import json
import logging
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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
    stage_candidate_ok,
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
        if str(getattr(cfg.preset, "id", "") or "") in {"it_infra_cyber", "software_data"}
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


_CSP_PERMANENT_RE = re.compile(
    r"(?<![a-z0-9])(titulaires?|contractuels?|contractuelles?|fonctionnaires?|"
    r"mutations?|detachements?|cdi|cdd)(?![a-z0-9])"
)
_CSP_ALT_TITLE_RE = re.compile(
    r"(?<![a-z0-9])(alternance|alternants?|alternantes?|apprentissage|apprentis?|apprenties?|"
    r"contrat\s+(?:d['’]\s*)?(?:apprentissage|professionnalisation|pro))(?![a-z0-9])"
)
_CSP_ALT_DESC_RE = re.compile(
    r"(?<![a-z0-9])(contrat\s+(?:d['’]\s*)?(?:apprentissage|professionnalisation|pro)|"
    r"en\s+alternance|en\s+apprentissage|poste\s+(?:en\s+alternance|d['’]apprenti)|"
    r"alternant(?:e)?s?|apprenti(?:e)?s?)(?![a-z0-9])"
)
_CSP_STAGE_TITLE_RE = re.compile(
    r"(?<![a-z0-9])(stage|stages|stagiaire|stagiaires|intern|internship)(?![a-z0-9])"
)
_CSP_STAGE_DESC_RE = re.compile(
    r"(?<![a-z0-9])(offre\s+de\s+stage|stage\s+(?:de|d['’]|conventionne|remunere|gratifie|long|court|"
    r"m[12]|bac\s*\+\s*[2345]|fin\s+d['’]etudes)|pour\s+un\s+stage|en\s+stage|"
    r"dans\s+le\s+cadre\s+d['’]un\s+stage|stagiaire|internship)(?![a-z0-9])"
)
_CSP_NOISE_RE = re.compile(
    r"(?:courbe|capacite|vitesse|facilite|plateforme|environnement|outil)s?\s+d['’]apprentissage|"
    r"stage\s+(?:de\s+titularisation|probatoire|prealable|d['’]integration|de\s+formation\s+initiale)|"
    r"(?:encadrer|encadrement|accueil|tutorat|suivi)\s+(?:de|des|d['’]un|d['’]une)\s+(?:stagiaires?|apprentis?)|"
    r"encadrement[^.;\n]{0,60}d['’]un(?:e)?\s+(?:apprentis?|alternants?|stagiaires?)"
)


def _matches_contract(
    text: str,
    *,
    campaign: str,
    nature: str = "",
    desc: str = "",
) -> bool:
    title_f = _CSP_NOISE_RE.sub(" ", fold(text))
    nature_f = _CSP_NOISE_RE.sub(" ", fold(nature))
    desc_f = _CSP_NOISE_RE.sub(" ", fold(desc))
    header = f"{title_f} {nature_f}".strip()
    if not header and not desc_f:
        return False

    is_alt_header = bool(_CSP_ALT_TITLE_RE.search(header))
    is_stage_header = bool(_CSP_STAGE_TITLE_RE.search(header))
    # Reject explicit civil-service permanent postings unless title or nature itself confirms contract
    header_match = is_alt_header if campaign == "alternance" else is_stage_header
    if nature_f and _CSP_PERMANENT_RE.search(nature_f) and not header_match:
        return False

    is_alt = is_alt_header or bool(_CSP_ALT_DESC_RE.search(desc_f))
    if campaign == "alternance":
        return is_alt
    if is_alt:
        return False
    return (
        is_stage_header
        or bool(_CSP_STAGE_DESC_RE.search(header))
        or bool(_CSP_STAGE_DESC_RE.search(desc_f))
    )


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
        nature = " ".join(categories[:-1]) if len(categories) >= 2 else ""
        location = categories[-1] if categories else ""
        if (
            not title
            or not link
            or not _matches_contract(title, campaign=campaign, nature=nature, desc=desc)
        ):
            continue
        dept = extract_department(location)
        city = location
        if not city or is_ambiguous_location(city) or len(city) > 45:
            inferred_city, inferred_dept = infer_fr_city(title, f"{location} {desc}")
            if inferred_city:
                city = inferred_city
                dept = dept or inferred_dept
        dept = dept or dept_hint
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


def parse_dgafp_index(
    raw_bytes: bytes,
    *,
    campaign: str = "stage",
    target_depts: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Parse a pre-filtered DGAFP student micro-index (plain JSON or ``.json.gz``)."""
    if not raw_bytes or len(raw_bytes) > 3 * 1024 * 1024:
        return []
    if raw_bytes[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
            blob = gz.read(12 * 1024 * 1024 + 1)
    else:
        blob = raw_bytes
    if len(blob) > 12 * 1024 * 1024:
        return []
    payload = json.loads(blob.decode("utf-8", errors="replace"))
    raw_items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(raw_items, list):
        return []
    want_contract = "alternance" if campaign == "alternance" else "stage"
    out: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        if fold(str(item.get("contract") or "")) != want_contract:
            continue
        dept = str(item.get("department") or "").strip().upper()
        if target_depts and dept and dept not in target_depts:
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        if not title or not url.startswith("https://"):
            continue
        out.append(
            {
                "id": str(item.get("id") or stable_id("csp", str(item.get("ref") or url))),
                "ref": str(item.get("ref") or "").strip(),
                "title": title,
                "url": url,
                "company": str(item.get("company") or "Fonction publique / CSP").strip(),
                "city": str(item.get("city") or "").strip(),
                "department": dept,
                "contract": "Alternance" if campaign == "alternance" else "Stage",
                "posted_at": str(item.get("posted_at") or "").strip(),
                "description": str(item.get("description") or title).strip(),
                "source": "csp",
            }
        )
    return out


def _load_dgafp_index_rows(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    http_fetch: Callable[[str], tuple[int, bytes]],
    cache: dict[str, tuple[int, bytes]] | None,
    lock: threading.Lock | None,
) -> list[dict[str, Any]]:
    target_depts = {
        str(z.get("department") or "").strip().upper()
        for z in cfg.zones
        if str(z.get("department") or "").strip()
    }
    raw_bytes = b""
    index_file = str(env.get("CSP_INDEX_FILE") or "").strip()
    index_url = str(env.get("CSP_INDEX_URL") or "").strip()
    try:
        if index_file:
            path = Path(index_file)
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= 3 * 1024 * 1024:
                raw_bytes = path.read_bytes()
        elif index_url.startswith("https://"):
            status, body = _fetch_csp_feed(index_url, http_fetch, cache, lock)
            if status == 200 and body:
                raw_bytes = body
        return parse_dgafp_index(raw_bytes, campaign=campaign, target_depts=target_depts or None)
    except (NetworkPolicyError, OSError, ValueError) as exc:
        LOG.debug("Micro-index DGAFP ignoré (%s)", type(exc).__name__)
        return []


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
    for row in _load_dgafp_index_rows(env, campaign, cfg, http_fetch, cache, cache_lock):
        if not stage_candidate_ok(row["title"], row["description"], cfg):
            continue
        if row["url"] not in seen_urls:
            seen_urls.add(row["url"])
            results.append(row)
    for dept_hint, status, body in loaded:
        if status != 200 or not body:
            continue
        try:
            for row in parse_rss_items(body, dept_hint=dept_hint, campaign=campaign):
                if not stage_candidate_ok(row["title"], row["description"], cfg):
                    continue
                if row["url"] not in seen_urls:
                    seen_urls.add(row["url"])
                    results.append(row)
        except (ValueError, etree.XMLSyntaxError) as exc:
            LOG.debug("CSP RSS %s ignoré (%s)", dept_hint or "global", type(exc).__name__)
    return results
