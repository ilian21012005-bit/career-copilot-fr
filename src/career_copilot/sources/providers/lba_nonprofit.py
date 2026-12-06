"""La Bonne Alternance (beta.gouv.fr) non-commercial OSS-only connector."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import urllib.parse
from collections.abc import Callable
from typing import Any

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig
from career_copilot.profile.rome_index import infer_rome_codes_from_titles
from career_copilot.sources.common import UA, stable_id, stage_candidate_ok, strip_html

LOG = logging.getLogger("career_copilot.sources.lba")

LBA_V3_SEARCH_URL = "https://api.apprentissage.beta.gouv.fr/api/job/v1/search"
LBA_RADII: tuple[int, ...] = (10, 30, 60, 100)
ROME_RE = re.compile(r"^[A-N]\d{4}$")
_FALSY = frozenset({"0", "false", "no", "non"})


def _is_commercial_blocked(env: dict[str, str]) -> bool:
    comm = str(env.get("COMMERCIAL_SAFE") or os.getenv("COMMERCIAL_SAFE", "0")).strip().lower()
    edition = str(env.get("CAREER_EDITION") or os.getenv("CAREER_EDITION", "")).strip().lower()
    return comm in {"1", "true", "yes", "on", "oui"} or edition == "commercial"


def enabled(env: dict[str, str], contracts: tuple[str, ...] | None = None) -> bool:
    """Active only in non-commercial OSS mode with ``LBA_API_KEY`` when alternance is targeted."""
    if _is_commercial_blocked(env):
        return False
    if str(env.get("LBA_ENABLED", "1")).strip().lower() in _FALSY:
        return False
    if not str(env.get("LBA_API_KEY") or "").strip():
        return False
    if contracts is not None:
        return any(str(c or "").strip().lower() == "alternance" for c in contracts)
    return True


def nearest_lba_radius(km: float) -> int:
    try:
        value = float(km)
    except (TypeError, ValueError):
        return 30
    if not math.isfinite(value):
        return 30
    return min(LBA_RADII, key=lambda r: (abs(r - value), r))


def _valid_romes(romes: tuple[str, ...] | list[str], *, allow_empty: bool = False) -> list[str]:
    valid: list[str] = []
    for raw in romes:
        code = str(raw or "").strip().upper()
        if ROME_RE.fullmatch(code) and code not in valid:
            valid.append(code)
    if valid:
        return valid[:15]
    return [] if allow_empty else ["M1802", "M1801", "M1805"]


def _extract_lba_entries(
    payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    jobs: list[dict[str, Any]] = []
    spontaneous: list[dict[str, Any]] = []
    for bucket in ("jobs", "matchas", "peJobs", "partnerJobs"):
        block = payload.get(bucket)
        rows = block.get("results") if isinstance(block, dict) else block
        if isinstance(rows, list):
            jobs.extend(r for r in rows if isinstance(r, dict))
    for bucket in ("recruiters", "lbaCompanies", "recruteurs_lba"):
        block = payload.get(bucket)
        rows = block.get("results") if isinstance(block, dict) else block
        if isinstance(rows, list):
            spontaneous.extend(r for r in rows if isinstance(r, dict))
    return jobs, spontaneous


def _to_float_pair(lat_val: Any, lon_val: Any) -> tuple[float | None, float | None]:
    try:
        if lat_val is None or lon_val is None:
            return None, None
        lat_f, lon_f = float(lat_val), float(lon_val)
        return (lat_f, lon_f) if (math.isfinite(lat_f) and math.isfinite(lon_f)) else (None, None)
    except (TypeError, ValueError):
        return None, None


def _extract_geopoint(
    address: dict[str, Any], fallback: dict[str, Any]
) -> tuple[float | None, float | None]:
    geopoint = address.get("geopoint")
    coords: Any = geopoint.get("coordinates") if isinstance(geopoint, dict) else geopoint
    if isinstance(coords, (list, tuple)) and len(coords) >= 2:
        lat_f, lon_f = _to_float_pair(coords[1], coords[0])
        if lat_f is not None and lon_f is not None:
            return lat_f, lon_f
    if isinstance(geopoint, dict):
        lat_f, lon_f = _to_float_pair(geopoint.get("latitude"), geopoint.get("longitude"))
        if lat_f is not None and lon_f is not None:
            return lat_f, lon_f
    return _to_float_pair(
        address.get("latitude")
        if address.get("latitude") is not None
        else fallback.get("latitude"),
        address.get("longitude")
        if address.get("longitude") is not None
        else fallback.get("longitude"),
    )


def _normalize_job_item(item: dict[str, Any]) -> dict[str, Any] | None:
    job_raw = item.get("job")
    job_obj: dict[str, Any] = job_raw if isinstance(job_raw, dict) else {}
    title = str(
        item.get("appellation")
        or item.get("title")
        or job_obj.get("title")
        or item.get("rome_label")
        or ""
    ).strip()
    if not title:
        return None

    workplace_raw = item.get("workplace")
    workplace: dict[str, Any] = workplace_raw if isinstance(workplace_raw, dict) else {}
    comp_raw = item.get("company")
    company_obj: dict[str, Any] = comp_raw if isinstance(comp_raw, dict) else {}
    company = str(
        workplace.get("company_enseigne")
        or workplace.get("company_name")
        or company_obj.get("name")
        or item.get("companyName")
        or "Entreprise"
    ).strip()

    addr_raw = workplace.get("address")
    addr: dict[str, Any] = addr_raw if isinstance(addr_raw, dict) else {}
    place_raw = item.get("place")
    place: dict[str, Any] = place_raw if isinstance(place_raw, dict) else {}
    city = str(addr.get("city") or place.get("city") or "").strip()
    dept = str(addr.get("department") or "").strip()
    lat, lon = _extract_geopoint(addr, place)

    contact_raw = item.get("contact")
    contact_obj: dict[str, Any] = contact_raw if isinstance(contact_raw, dict) else {}
    url = str(item.get("url") or contact_obj.get("url") or "").strip()
    if not url.startswith("https://"):
        url = f"https://labonnealternance.apprentissage.beta.gouv.fr/recherche-apprentissage?&job={urllib.parse.quote(title)}"
    desc = strip_html(str(job_obj.get("description") or item.get("description") or title))
    out: dict[str, Any] = {
        "id": stable_id("lba", item.get("id") or url, title),
        "title": title,
        "company": company,
        "city": city,
        "url": url,
        "posted_at": str(job_obj.get("creationDate") or item.get("creationDate") or "").strip(),
        "description": desc,
        "latitude": lat,
        "longitude": lon,
        "contract": "Alternance",
        "source": "lba",
    }
    if dept:
        out["department"] = dept
    return out


def _query_lba_zone(
    env: dict[str, str],
    zone: dict[str, Any],
    romes: list[str],
    fetcher: Callable[[str, dict[str, str]], tuple[int, bytes]],
) -> dict[str, Any]:
    api_key = str(env.get("LBA_API_KEY") or "").strip()
    if not api_key:
        return {}
    params: dict[str, str | int | float] = {
        "romes": ",".join(romes),
        "radius": nearest_lba_radius(float(zone.get("km") or 30)),
    }
    if zone.get("lat") is not None and zone.get("lon") is not None:
        params["latitude"] = float(zone["lat"])
        params["longitude"] = float(zone["lon"])

    headers = {
        "User-Agent": UA,
        "Accept": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    status, raw = fetcher(f"{LBA_V3_SEARCH_URL}?{urllib.parse.urlencode(params)}", headers)
    if status != 200 or not raw:
        LOG.warning("LBA API v3 a répondu HTTP %s", status)
        return {}
    data = json.loads(raw.decode("utf-8", errors="replace"))
    return data if isinstance(data, dict) else {}


def search(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[[str, dict[str, str]], tuple[int, bytes]] | None = None,
) -> list[dict[str, Any]]:
    """Fetch alternance job postings in non-commercial OSS mode."""
    if campaign != "alternance" or not enabled(env, cfg.contracts):
        return []
    http_fetch = fetcher or (
        lambda u, h: public_network.fetch(u, headers=h, timeout=12.0, max_bytes=2 * 1024 * 1024)
    )
    raw_romes = list(cfg.preset.rome_codes)
    if not raw_romes and cfg.preset_id == "general_custom" and cfg.custom_stage_titles:
        raw_romes = infer_rome_codes_from_titles(cfg.custom_stage_titles, limit=6)
    romes = _valid_romes(raw_romes, allow_empty=(cfg.preset_id == "general_custom"))
    if not romes:
        return []
    offers: list[dict[str, Any]] = []
    seen: set[str] = set()
    for zone in cfg.zones[:3]:
        try:
            payload = _query_lba_zone(env, zone, romes, http_fetch)
            jobs, _ = _extract_lba_entries(payload)
            for item in jobs:
                norm = _normalize_job_item(item)
                if (
                    norm
                    and norm["id"] not in seen
                    and stage_candidate_ok(norm["title"], norm["description"], cfg)
                ):
                    seen.add(norm["id"])
                    offers.append(norm)
        except (NetworkPolicyError, OSError, ValueError) as exc:
            LOG.debug("LBA zone ignorée (%s)", type(exc).__name__)
    return offers


def search_spontaneous(
    env: dict[str, str],
    zone: dict[str, Any],
    romes: tuple[str, ...] | list[str],
    *,
    fetcher: Callable[[str, dict[str, str]], tuple[int, bytes]] | None = None,
) -> list[dict[str, Any]]:
    """Fetch LBA predictive hiring companies (``recruiters`` / ``recruteurs_lba``) in OSS mode."""
    if not enabled(env, ("alternance",)):
        return []
    http_fetch = fetcher or (
        lambda u, h: public_network.fetch(u, headers=h, timeout=12.0, max_bytes=2 * 1024 * 1024)
    )
    try:
        payload = _query_lba_zone(env, zone, _valid_romes(romes), http_fetch)
    except (NetworkPolicyError, OSError, ValueError) as exc:
        LOG.debug("LBA spontanées ignorées (%s)", type(exc).__name__)
        return []
    _, spontaneous = _extract_lba_entries(payload)
    out: list[dict[str, Any]] = []
    for item in spontaneous:
        comp_raw = item.get("company")
        company_obj: dict[str, Any] = comp_raw if isinstance(comp_raw, dict) else {}
        place_raw = item.get("place")
        place: dict[str, Any] = place_raw if isinstance(place_raw, dict) else {}
        addr_raw = item.get("address")
        addr: dict[str, Any] = addr_raw if isinstance(addr_raw, dict) else {}
        name = str(
            item.get("company_enseigne")
            or item.get("company_name")
            or company_obj.get("name")
            or item.get("name")
            or ""
        ).strip()
        if not name:
            continue
        siret = str(item.get("siret") or company_obj.get("siret") or "")
        lat, lon = _extract_geopoint(addr, place)
        size_label = str(item.get("company_size") or company_obj.get("size") or "PME / ETI")
        size_low = size_label.lower()
        is_large = any(tok in size_low for tok in ("250", "500", "1000", "2000", "5000", "10000"))
        is_pme = not is_large
        aid_eur = 2000 if is_pme else 750
        out.append(
            {
                "source": "lba",
                "siren": siret[:9],
                "siret": siret,
                "name": name,
                "naf": str(item.get("naf_label") or item.get("nafs") or ""),
                "city": str(addr.get("city") or place.get("city") or "").strip(),
                "department": str(addr.get("department") or "").strip(),
                "postal_code": str(addr.get("zipcode") or place.get("zipCode") or "").strip(),
                "address": str(addr.get("street") or place.get("fullAddress") or "").strip(),
                "employees_label": size_label,
                "is_pme": is_pme,
                "aid_amount_eur": aid_eur,
                "net_aid_eur": max(0, aid_eur - 750),
                "lat": lat,
                "lon": lon,
                "alternance_pitch": "Entreprise identifiée à fort potentiel d'embauche en alternance (La Bonne Alternance).",
                "attribution": "Source : La Bonne Alternance (DGEFP / beta.gouv.fr, usage non lucratif)",
            }
        )
    return out
