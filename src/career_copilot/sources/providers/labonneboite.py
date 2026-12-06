"""Optional BYO-key France Travail La Bonne Boite v2 hiring-potential connector."""

from __future__ import annotations

import json
import logging
import urllib.parse
from collections.abc import Callable
from typing import Any

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.sources.common import extract_department
from career_copilot.sources.providers import francetravail, sirene

LOG = logging.getLogger("career_copilot.sources.labonneboite")

LBB_SEARCH_URL = "https://api.francetravail.io/partenaire/labonneboite/v2/recherche"
LBB_SCOPE = "api_labonneboitev2"
_FALSY = frozenset({"0", "false", "no", "non"})


def enabled(env: dict[str, str] | None = None) -> bool:
    """Active when France Travail credentials are configured unless `LBB_ENABLED=0`."""
    cfg = env or {}
    if str(cfg.get("LBB_ENABLED", "1")).strip().lower() in _FALSY:
        return False
    return francetravail.enabled(cfg)


def _headcount_to_band(headcount_min: Any, headcount_max: Any, raw_band: Any) -> str:
    band = str(raw_band or "").strip()
    if band:
        return band
    try:
        hi = int(headcount_max) if headcount_max is not None else int(headcount_min or 0)
    except (TypeError, ValueError):
        return ""
    if hi <= 0:
        return ""
    if hi <= 2:
        return "01"
    if hi <= 5:
        return "02"
    if hi <= 9:
        return "03"
    if hi <= 19:
        return "11"
    if hi <= 49:
        return "12"
    if hi <= 99:
        return "21"
    if hi <= 199:
        return "22"
    if hi <= 249:
        return "31"
    return "32"


def _normalize_potential(raw: Any) -> float | None:
    try:
        if raw is None or raw == "":
            return None
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if val <= 1.0:
        val *= 100.0
    elif val <= 5.0 and not float(val).is_integer():
        val = (val / 5.0) * 100.0
    return round(max(0.0, min(100.0, val)), 1)


def _normalize_lbb_item(
    item: dict[str, Any],
    *,
    degree_level: str = "bac3_5",
    contract: str = "alternance",
) -> dict[str, Any] | None:
    siret = str(item.get("siret") or "").strip()
    siren = str(item.get("siren") or siret[:9] or "").strip()
    name = str(
        item.get("company_name") or item.get("office_name") or item.get("name") or ""
    ).strip()
    if not name:
        return None
    city = str(item.get("city") or item.get("commune") or "").strip()
    postal = str(item.get("postcode") or item.get("postal_code") or "").strip()
    dept = str(item.get("department") or extract_department(postal) or "").strip()
    naf = str(item.get("naf") or item.get("naf_label") or "").strip()
    band = _headcount_to_band(
        item.get("headcount_min"),
        item.get("headcount_max"),
        item.get("tranche_effectif_salarie"),
    )
    aid = sirene.alternance_aid_details_2026(band, degree_level=degree_level)
    loc = item.get("location") if isinstance(item.get("location"), dict) else {}
    lat_raw = loc.get("lat") if loc else item.get("latitude")
    lon_raw = loc.get("lon") if loc else item.get("longitude")
    try:
        lat = float(lat_raw) if lat_raw not in (None, "") else None
        lon = float(lon_raw) if lon_raw not in (None, "") else None
    except (TypeError, ValueError):
        lat, lon = None, None
    links = sirene._build_last_mile_links(
        siren=siren,
        name=name,
        city=city,
        is_pme=bool(aid["is_pme"]),
        net_aid_eur=int(aid["net_aid_eur"]),
        contract=contract,
    )
    hmin, hmax = item.get("headcount_min"), item.get("headcount_max")
    emp_label = (
        f"{hmin}–{hmax} salariés"
        if hmin is not None and hmax is not None
        else sirene._BAND_LABELS.get(band, "Effectif n/c")
    )
    potential = _normalize_potential(
        item.get("hiring_potential")
        if item.get("hiring_potential") is not None
        else item.get("score")
    )
    return {
        "source": "labonneboite",
        "siren": siren,
        "siret": siret,
        "name": name,
        "naf": naf,
        "city": city,
        "department": dept,
        "postal_code": postal,
        "address": str(item.get("address") or "").strip(),
        "employees_label": emp_label,
        "lat": lat,
        "lon": lon,
        "is_pme": bool(aid["is_pme"]),
        "aid_amount_eur": int(aid["aid_amount_eur"]),
        "net_aid_eur": int(aid["net_aid_eur"]),
        "hiring_potential": potential,
        **links,
        "alternance_pitch": str(aid["pitch"]),
        "attribution": "France Travail — La Bonne Boite v2 (potentiel d'embauche à 6 mois)",
    }


def search_companies(
    env: dict[str, str],
    *,
    romes: list[str] | tuple[str, ...],
    lat: float | None = None,
    lon: float | None = None,
    city: str = "",
    distance_km: int = 30,
    naf_code: str = "",
    degree_level: str = "bac3_5",
    contract: str = "alternance",
    limit: int = 15,
    fetcher: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """Query La Bonne Boite v2; degrades silently on HTTP 401/403 if scope disabled."""
    if not enabled(env):
        return []
    clean_romes = [
        str(r).strip().upper()
        for r in romes
        if francetravail.ROME_CODE_RE.fullmatch(str(r or "").strip().upper())
    ]
    if not clean_romes:
        return []
    http_fetch = fetcher or public_network.fetch
    try:
        token = francetravail.fetch_oauth_token(env, LBB_SCOPE, fetcher=http_fetch)
    except (NetworkPolicyError, OSError, RuntimeError, ValueError) as exc:
        LOG.debug("LBB v2 auth ignorée (%s)", type(exc).__name__)
        return []

    params: dict[str, str | int | float] = {
        "rome": ",".join(clean_romes[:5]),
        "distance": max(5, min(int(distance_km), 100)),
        "page": 1,
        "page_size": max(1, min(int(limit), 25)),
    }
    if lat is not None and lon is not None:
        params["latitude"] = round(float(lat), 5)
        params["longitude"] = round(float(lon), 5)
    elif city.strip():
        params["city"] = city.strip()[:80]
    if naf_code.strip():
        params["naf"] = naf_code.strip().upper()[:10]

    try:
        status, raw = http_fetch(
            f"{LBB_SEARCH_URL}?{urllib.parse.urlencode(params)}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=10.0,
            max_bytes=2 * 1024 * 1024,
        )
    except (NetworkPolicyError, OSError, ValueError) as exc:
        LOG.debug("LBB v2 indisponible (%s)", type(exc).__name__)
        return []

    if status in (401, 403):
        LOG.info("La Bonne Boite v2 non habilitée (HTTP %s) — repli SIRENE", status)
        return []
    if status != 200 or not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return []

    raw_items = payload.get("items") or payload.get("companies") or []
    out: list[dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, dict):
            norm = _normalize_lbb_item(item, degree_level=degree_level, contract=contract)
            if norm:
                out.append(norm)
    return out[: max(1, min(int(limit), 25))]
