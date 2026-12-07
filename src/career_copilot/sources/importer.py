"""Human-in-the-loop offer importer from URL, pasted text, or 1-click bookmarklet."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.geo.cities import normalize_city_label
from career_copilot.geo.distance import resolve_offer_location
from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig, load_profile
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.models import campaign_of
from career_copilot.scoring.text import fold
from career_copilot.scoring.tracks import is_alternance_text, is_stage_text
from career_copilot.sources.common import (
    UA,
    NormalizedOffer,
    canonicalize_offer_url,
    extract_department,
    infer_fr_city,
    stable_id,
    strip_html,
)
from career_copilot.store import DatabaseHandle
from career_copilot.store import offers as offers_store

LOG = logging.getLogger("career_copilot.sources.importer")

_FETCH_ERRORS = (NetworkPolicyError, OSError, RuntimeError, TimeoutError, ValueError)


def infer_imported_contract(
    raw_contract: str,
    raw_title: str,
    raw_text: str,
    cfg: CandidateProfileConfig,
) -> str:
    """Infer normalized contract type for a manually imported offer."""
    if raw_contract not in ("stage", "alternance", "job", "job_etudiant"):
        snippet = f"{raw_title} {raw_text[:600]}"
        if is_alternance_text(snippet):
            return "Alternance"
        if is_stage_text(snippet):
            return "Stage"
        if cfg.preset_id == "student_job_only" or cfg.contracts == ("job",):
            return "job_etudiant"
        if cfg.target_contract == "alternance":
            return "Alternance"
        return "job_etudiant" if cfg.target_contract == "job" else "Stage"
    if raw_contract == "job":
        return "job_etudiant"
    if raw_contract == "alternance":
        return "Alternance"
    if raw_contract == "stage":
        return "Stage"
    return raw_contract


_JSONLD_RE = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')


def _iter_job_postings(node: Any, *, _depth: int = 0) -> list[dict[str, Any]]:
    if _depth > 12:
        return []
    found: list[dict[str, Any]] = []
    if isinstance(node, list):
        for item in node[:20]:
            found.extend(_iter_job_postings(item, _depth=_depth + 1))
    elif isinstance(node, dict):
        raw_type = node.get("@type")
        types = raw_type if isinstance(raw_type, list) else [raw_type]
        if any(str(t or "").lower() == "jobposting" for t in types):
            found.append(node)
        graph = node.get("@graph")
        if isinstance(graph, list):
            found.extend(_iter_job_postings(graph, _depth=_depth + 1))
    return found


def _extract_jsonld_job(html_str: str) -> dict[str, str]:
    """Extract structured ``schema.org/JobPosting`` fields when present on an offer page."""
    for match in _JSONLD_RE.finditer(html_str[:300_000]):
        raw_blob = match.group(1).strip()
        if not raw_blob or len(raw_blob) > 120_000:
            continue
        try:
            parsed = json.loads(raw_blob)
        except ValueError:
            continue
        postings = _iter_job_postings(parsed)
        if not postings:
            continue
        jp = postings[0]
        org = jp.get("hiringOrganization")
        company = (
            str(org.get("name") or "").strip() if isinstance(org, dict) else str(org or "").strip()
        )
        loc_raw = jp.get("jobLocation")
        loc_obj = loc_raw[0] if isinstance(loc_raw, list) and loc_raw else loc_raw
        addr = loc_obj.get("address") if isinstance(loc_obj, dict) else None
        city = ""
        if isinstance(addr, dict):
            locality = str(addr.get("addressLocality") or "").strip()
            postal = str(addr.get("postalCode") or "").strip()
            city = f"{postal} {locality}".strip() if postal and locality else (locality or postal)
        emp_raw = jp.get("employmentType")
        emp_str = (
            " ".join(str(x) for x in emp_raw) if isinstance(emp_raw, list) else str(emp_raw or "")
        ).strip()
        return {
            "title": strip_html(str(jp.get("title") or ""), limit=180),
            "company": strip_html(company, limit=120),
            "city": strip_html(city, limit=100),
            "employment_type": emp_str[:80],
            "description": strip_html(str(jp.get("description") or ""), limit=6000),
        }
    return {}


def _fetch_remote_offer_text(
    raw_url: str,
    raw_title: str,
    raw_company: str = "",
    raw_city: str = "",
) -> tuple[str, str, str, str]:
    try:
        status, body = public_network.fetch(
            raw_url,
            headers={"User-Agent": UA, "Accept": "text/html"},
            timeout=10,
            max_bytes=1 * 1024 * 1024,
        )
        if status == 200 and body:
            html_str = body.decode("utf-8", errors="replace")
            ld = _extract_jsonld_job(html_str)
            title = raw_title or ld.get("title") or ""
            company = raw_company or ld.get("company") or ""
            city = raw_city or ld.get("city") or ""
            if not title:
                match = re.search(r"(?is)<title[^>]*>(.*?)</title>", html_str[:32_000])
                if match:
                    title = strip_html(match.group(1), limit=180)
            emp_hint = ld.get("employment_type") or ""
            ld_desc = ld.get("description") or ""
            text = (
                f"{emp_hint}\n{ld_desc}".strip()
                if emp_hint and ld_desc
                else (ld_desc or strip_html(html_str, limit=6000))
            )
            return title, text, company, city
    except _FETCH_ERRORS as exc:
        LOG.debug("Récupération distante ignorée (%s): %s", raw_url, type(exc).__name__)
    return raw_title, "", raw_company, raw_city


def _resolve_existing_offer_match(
    handle: DatabaseHandle,
    *,
    raw_url: str,
    canon_url: str,
    raw_title: str,
    company: str,
    raw_city: str,
    raw_text: str,
) -> tuple[str, str, str, str, str]:
    existing = None
    if raw_url:
        existing = offers_store.by_url(handle, raw_url) or (
            offers_store.by_url(handle, canon_url) if canon_url and canon_url != raw_url else None
        )
    if existing is None:
        oid = stable_id("manual", canon_url or raw_url or f"{raw_title}|{company}|{raw_city}")
        return (
            oid,
            (canon_url or raw_url or f"https://manual.local/offers/{oid}"),
            company,
            raw_text,
            "manual",
        )
    eff_company = (
        str(existing["company"] or company) if not company or company == "Entreprise" else company
    )
    existing_desc = str(existing["description"] or "")
    eff_text = existing_desc if len(raw_text) < len(existing_desc) else raw_text
    eff_mode = str(existing["apply_mode"] or "manual")
    return (
        str(existing["id"]),
        str(existing["url"] or canon_url or raw_url),
        eff_company,
        eff_text,
        eff_mode,
    )


def import_offer_from_url_or_text(
    payload: dict[str, Any],
    *,
    handle: DatabaseHandle,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Import, geocode offline, score, and persist an offer from URL, text, or bookmarklet."""
    if not isinstance(payload, dict):
        raise ValueError("Les données de l'offre doivent être un objet JSON.")

    raw_url = str(payload.get("url") or "").strip()
    raw_title = str(payload.get("title") or "").strip()
    raw_company = str(payload.get("company") or "").strip()
    raw_city = str(payload.get("city") or "").strip()
    raw_contract = str(payload.get("contract") or "").strip().lower()
    raw_text = str(payload.get("text") or payload.get("description") or "").strip()

    if raw_url:
        if len(raw_url) > 2048:
            raise ValueError("L'URL de l'offre est trop longue.")
        try:
            scheme, host, _port, _path = public_network.target(raw_url)
        except NetworkPolicyError as exc:
            raise ValueError(f"URL refusée par la politique réseau : {exc}") from exc
        if scheme not in ("http", "https") or not host:
            raise ValueError("Une URL HTTP/HTTPS publique valide est requise.")

    if raw_url and not raw_text and bool(payload.get("fetch_remote", False)):
        raw_title, raw_text, raw_company, raw_city = _fetch_remote_offer_text(
            raw_url, raw_title, raw_company, raw_city
        )

    if not raw_title and raw_text:
        first_line = next((ln.strip() for ln in raw_text.splitlines() if len(ln.strip()) >= 4), "")
        raw_title = first_line[:140]
    if not raw_title:
        raise ValueError("Le titre de l'offre (ou le texte de l'annonce) est requis.")

    if not raw_city and (raw_title or raw_text):
        inferred_city, _dept = infer_fr_city(raw_title, raw_text)
        if inferred_city:
            raw_city = inferred_city

    cfg = load_profile(profile_path or (handle.data_dir / "candidate-profile.json"))
    contract = infer_imported_contract(raw_contract, raw_title, raw_text, cfg)
    fallback_zones = cfg.effective_job_zones if contract == "job_etudiant" else cfg.zones
    if not raw_city and fallback_zones:
        raw_city = str(fallback_zones[0].get("name") or "")

    company = raw_company or "Entreprise"
    canon_url = canonicalize_offer_url(raw_url) if raw_url else ""
    oid, effective_url, company, raw_text, apply_mode = _resolve_existing_offer_match(
        handle,
        raw_url=raw_url,
        canon_url=canon_url,
        raw_title=raw_title,
        company=company,
        raw_city=raw_city,
        raw_text=raw_text,
    )
    clean_city, clean_dept = normalize_city_label(raw_city, extract_department(raw_city))
    effective_desc = raw_text[:8000] or raw_title
    if (
        raw_contract
        and raw_contract not in ("stage", "alternance", "job", "job_etudiant")
        and raw_contract not in fold(effective_desc)
    ):
        effective_desc = f"Contrat : {raw_contract}\n{effective_desc}"[:8000]
    offer = NormalizedOffer(
        id=oid,
        url=effective_url,
        title=raw_title[:200],
        company=company[:140],
        city=clean_city[:120],
        department=clean_dept,
        contract=contract,
        posted_at=datetime.now().astimezone().strftime("%Y-%m-%d"),
        description=effective_desc,
        missions=raw_text[:4000],
        apply_mode=apply_mode,
        source="manual",
    )

    camp = campaign_of(offer, cfg=cfg)
    zones = cfg.effective_job_zones if camp == "job" else cfg.zones
    default_km = float(cfg.job_radius_km) if camp == "job" else 30.0
    resolve_offer_location(
        offer,
        zones,
        default_radius_km=default_km,
        use_zone_radii=(bool(cfg.job_zones) if camp == "job" else True),
    )
    if offer.latitude is None and zones:
        z0 = zones[0]
        if not raw_city or fold(raw_city) == fold(str(z0.get("name") or "")):
            fb_lat = float(z0["lat"])
            fb_lon = float(z0["lon"])
            offer.latitude = fb_lat
            offer.longitude = fb_lon
            resolve_offer_location(
                offer,
                zones,
                default_radius_km=default_km,
                use_zone_radii=(bool(cfg.job_zones) if camp == "job" else True),
                geocoder=lambda _c, _d="": (fb_lat, fb_lon),
            )

    score_res = evaluate(offer, cfg=cfg)
    handle.init()
    offers_store.save_offer(handle, offer, score_res)
    return {
        "ok": True,
        "offer": {
            "id": offer.id,
            "url": offer.url,
            "title": offer.title,
            "company": offer.company,
            "city": offer.city,
            "contract": offer.contract,
            "campaign": camp,
            "zone": score_res.zone,
            "distance_km": score_res.distance_km,
            "location_status": score_res.location_status,
            "score": score_res.value,
            "verdict": score_res.verdict,
            "rejected": score_res.rejected,
            "reject_reason": score_res.reject_reason,
            "parts": score_res.parts,
            "reasons": score_res.reasons,
            "matched": score_res.matched,
            "gaps": score_res.gaps,
        },
    }
