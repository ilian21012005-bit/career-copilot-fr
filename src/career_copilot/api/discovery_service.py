"""Standalone discovery, import, offline geo, spontaneous search, and letter update services."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from career_copilot.api.daily_runner import (
    build_subprocess_daily_runner as build_subprocess_daily_runner,
)
from career_copilot.api.kit_generator import (
    _row_to_offer_obj,
    _slug,
    render_letter_pdf_for_offer,
    sync_kit_after_letter_update,
)
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import OfferLetterResponse
from career_copilot.api.schemas_discovery import (
    CitySearchResponse,
    CitySuggestion,
    OfferImportRequest,
    OfferImportResponse,
    OfferLetterUpdateRequest,
    RescoreOffersResponse,
    RgpdExportResponse,
    RgpdPurgeRequest,
    RgpdPurgeResponse,
    RomeoPredictionItem,
    RomeoPredictRequest,
    RomeoPredictResponse,
    RomeSearchResponse,
    RomeSuggestion,
    SourceListResponse,
    SourcePluginStatus,
    SpontaneousCompany,
    SpontaneousSearchRequest,
    SpontaneousSearchResponse,
)
from career_copilot.api.service import CareerApiService
from career_copilot.cv_vault import resolve_offer_cv_category
from career_copilot.fs_privacy import (
    ensure_private_directory,
    write_private_bytes,
    write_private_text,
)
from career_copilot.geo.cities import lookup_city, search_cities
from career_copilot.letters.formatting import subject_for
from career_copilot.letters.text_utils import short_title, url_key
from career_copilot.paths import kits_root_dir
from career_copilot.profile.rome_index import infer_rome_codes_from_titles, search_rome_offline
from career_copilot.scoring.rescore import rescore_stored_offers
from career_copilot.sources.catalog import (
    is_commercial_edition,
    list_sources_status,
    load_runtime_env,
)
from career_copilot.sources.importer import import_offer_from_url_or_text
from career_copilot.sources.providers import labonneboite, lba_nonprofit, romeo, sirene
from career_copilot.sources.rgpd import ActiveRunError, export_rgpd_archive, purge_rgpd_data
from career_copilot.store import now_iso
from career_copilot.store import offers as offers_store

LOGGER = logging.getLogger(__name__)
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")


def import_offer(service: CareerApiService, payload: OfferImportRequest) -> OfferImportResponse:
    """Import, geocode offline, score, and save a user-submitted offer."""
    try:
        result = import_offer_from_url_or_text(
            payload.model_dump(),
            handle=service.handle,
            profile_path=service.profile_file,
        )
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_offer_import") from exc
    return OfferImportResponse(ok=True, offer=dict(result["offer"]))


def search_cities_offline(q: str, *, limit: int = 10) -> CitySearchResponse:
    """Search offline French communes dataset by name or postal/dept code."""
    return CitySearchResponse(
        query=q, items=[CitySuggestion(**item) for item in search_cities(q, limit=limit)]
    )


def search_rome_metiers_offline(q: str, *, limit: int = 8) -> RomeSearchResponse:
    """Search offline France Travail ROME 4.0 job titles and codes."""
    return RomeSearchResponse(
        query=q, items=[RomeSuggestion(**item) for item in search_rome_offline(q, limit=limit)]
    )


def _merge_spontaneous_sources(
    *,
    companies: list[dict[str, Any]],
    payload: SpontaneousSearchRequest,
    env: dict[str, str],
    comm_safe: bool,
    zone: dict[str, Any] | None,
    rome_codes: list[str],
) -> None:
    if payload.include_lbb and labonneboite.enabled(env):
        by_siret = {c["siret"]: c for c in companies if c.get("siret")}
        seen_names = {c["name"].lower() for c in companies}
        lbb_rows = labonneboite.search_companies(
            env,
            romes=rome_codes,
            lat=zone.get("lat") if zone else None,
            lon=zone.get("lon") if zone else None,
            city=payload.city or (zone.get("name", "") if zone else ""),
            distance_km=int(zone.get("km") or 30) if zone else 30,
            naf_code=payload.naf_code,
            degree_level=payload.degree_level,
            contract=payload.contract,
            limit=payload.limit,
        )
        for extra in lbb_rows:
            if payload.pme_only and not extra.get("is_pme"):
                continue
            existing = by_siret.get(extra.get("siret", ""))
            if existing is not None:
                if extra.get("hiring_potential") is not None:
                    existing["hiring_potential"] = extra["hiring_potential"]
            elif extra["name"].lower() not in seen_names:
                seen_names.add(extra["name"].lower())
                companies.append(extra)

    if (
        payload.include_lba
        and not comm_safe
        and lba_nonprofit.enabled(env, ("alternance",))
        and zone
        and rome_codes
    ):
        seen_names = {c["name"].lower() for c in companies}
        for extra in lba_nonprofit.search_spontaneous(env, zone, tuple(rome_codes)):
            if extra["name"].lower() not in seen_names:
                seen_names.add(extra["name"].lower())
                companies.append(extra)


def search_spontaneous(
    service: CareerApiService,
    payload: SpontaneousSearchRequest,
) -> SpontaneousSearchResponse:
    """Search active French legal entities via SIRENE, La Bonne Boîte v2, and LBA."""
    cfg = service._profile()
    env = load_runtime_env(service.data_dir)
    comm_safe = is_commercial_edition(env)

    dept = payload.department.strip().upper()
    postal = payload.postal_code.strip()
    city_info = lookup_city(payload.city.strip(), dept) if payload.city.strip() else None
    if city_info and not dept:
        dept = str(city_info.get("department") or "")

    companies = sirene.search_companies(
        query=payload.query,
        department=dept,
        postal_code=postal,
        naf_code=payload.naf_code,
        pme_only=payload.pme_only,
        include_employing_ei=payload.include_employing_ei,
        degree_level=payload.degree_level,
        contract=payload.contract,
        limit=payload.limit,
    )
    zone = (
        {
            "name": city_info["name"],
            "department": city_info["department"],
            "insee": city_info["insee"],
            "lat": city_info["lat"],
            "lon": city_info["lon"],
            "km": 30,
        }
        if city_info
        else (dict(cfg.zones[0]) if cfg.zones else None)
    )
    rome_codes: list[str] = [str(c) for c in (cfg.preset.rome_codes or ())]
    if payload.query.strip() and romeo.enabled(env):
        for pred in romeo.predict_metiers(env, title=payload.query, max_results=3):
            code = str(pred.get("code_rome") or "")
            if code and code not in rome_codes:
                rome_codes.insert(0, code)
    offline_hints = ([payload.query.strip()] if payload.query.strip() else []) + list(
        cfg.custom_stage_titles
    )
    if offline_hints and (not rome_codes or payload.query.strip()):
        for code in infer_rome_codes_from_titles(offline_hints, limit=4):
            if code not in rome_codes:
                rome_codes.insert(0, code)

    _merge_spontaneous_sources(
        companies=companies,
        payload=payload,
        env=env,
        comm_safe=comm_safe,
        zone=zone,
        rome_codes=rome_codes,
    )
    items = [SpontaneousCompany(**c) for c in companies[: max(1, min(payload.limit, 25))]]
    return SpontaneousSearchResponse(total=len(items), commercial_safe=comm_safe, items=items)


def predict_rome_metiers(
    service: CareerApiService,
    payload: RomeoPredictRequest,
) -> RomeoPredictResponse:
    """Predict ROME codes via zero-PII ROMEO v2 or fall back to configured preset ROME codes."""
    cfg = service._profile()
    env = load_runtime_env(service.data_dir)
    if romeo.enabled(env):
        hits = romeo.predict_metiers(
            env,
            title=payload.title,
            context=payload.context,
            max_results=payload.max_results,
        )
        if hits:
            return RomeoPredictResponse(
                ok=True,
                source="romeo_v2",
                items=[RomeoPredictionItem(**hit) for hit in hits],
            )
    if cfg.preset.rome_codes:
        fallback = [
            RomeoPredictionItem(code_rome=code, label=cfg.preset.label, score=0.5)
            for code in list(cfg.preset.rome_codes)[: payload.max_results]
        ]
        return RomeoPredictResponse(ok=True, source="preset_fallback", items=fallback)
    offline_hits = search_rome_offline(payload.title, limit=payload.max_results)
    return RomeoPredictResponse(
        ok=True,
        source="rome_offline",
        items=[
            RomeoPredictionItem(code_rome=h["code_rome"], label=h["label"], score=h["score"])
            for h in offline_hits
        ],
    )


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.is_symlink():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def update_offer_letter(
    service: CareerApiService,
    offer_id: str,
    payload: OfferLetterUpdateRequest,
    *,
    compile_pdf: bool = True,
    cv_id: str | None = None,
) -> OfferLetterResponse:
    """Update an offer's motivation letter text atomically (`0600`) and refresh PDF if possible."""
    row = offers_store.get(service.handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")

    safe_id = _SAFE_ID_RE.sub("_", offer_id).strip("._") or "offre"
    offer_url = str(row["url"] or "").strip() or f"offer://{safe_id}"
    company = str(row["company"] or "Entreprise").strip()
    title = str(row["title"] or "Poste").strip()
    lettres_dir = service.data_dir / "lettres"
    ensure_private_directory(lettres_dir, trusted_root=service.data_dir)
    lkey = url_key(offer_url)
    json_path = lettres_dir / f"{lkey}.json"
    existing = _load_json_dict(json_path)

    offer_obj = _row_to_offer_obj(row)
    default_subject = subject_for(
        resolve_offer_cv_category(offer_obj),
        short_title(title),
        company,
    )
    subject = (payload.subject or str(existing.get("subject") or "") or default_subject).strip()
    letter_text = payload.letter.strip()

    existing.update(
        {
            "url": offer_url,
            "subject": subject,
            "letter": letter_text,
            "company": company,
            "info": "Édité manuellement",
        }
    )
    write_private_text(
        json_path,
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n",
        trusted_root=service.data_dir,
    )

    kits_root = kits_root_dir(service.data_dir).resolve()
    kit_dir = (kits_root / safe_id).resolve()
    if not kit_dir.is_relative_to(kits_root):
        raise ApiServiceError(400, "Identifiant d'offre invalide", code="invalid_offer_id")
    ensure_private_directory(kit_dir, trusted_root=service.data_dir)

    lettre_txt = kit_dir / "lettre.txt"
    txt_body = (
        f"{letter_text}\n"
        if "objet :" in letter_text.lower() or "objet:" in letter_text.lower()
        else f"Objet : {subject}\n\n{letter_text}\n"
    )
    write_private_text(lettre_txt, txt_body, trusted_root=service.data_dir)
    cfg = service._profile()
    dossier_path = kit_dir / "dossier.json"
    existing_dossier = _load_json_dict(dossier_path)
    stored_letter: Path = lettre_txt
    pdf_path = lettres_dir / f"{lkey}.pdf"
    if compile_pdf:
        try:
            render_letter_pdf_for_offer(
                cfg=cfg,
                company=company,
                subject=subject,
                letter_text=letter_text,
                dest_pdf=pdf_path,
                data_dir=service.data_dir,
            )
            if pdf_path.is_file():
                kit_pdf = kit_dir / f"Lettre-{_slug(company)}.pdf"
                write_private_bytes(kit_pdf, pdf_path.read_bytes(), trusted_root=service.data_dir)
                stored_letter = kit_pdf
        except (OSError, RuntimeError, ValueError, ImportError) as exc:
            # Remove any stale PDF so /letter.pdf never serves an outdated version after a compile error
            for stale in (pdf_path, kit_dir / f"Lettre-{_slug(company)}.pdf"):
                if stale.is_file() and not stale.is_symlink():
                    stale.unlink(missing_ok=True)
            LOGGER.warning(
                "Recompilation PDF lettre ignorée pour %s (%s)", offer_id, type(exc).__name__
            )

    sync_kit_after_letter_update(
        service.handle,
        service.data_dir,
        cfg,
        row,
        offer_id=offer_id,
        lkey=lkey,
        subject=subject,
        letter_text=letter_text,
        stored_letter=stored_letter,
        dossier_path=dossier_path,
        existing_dossier=existing_dossier,
        cv_id=cv_id,
    )

    return OfferLetterResponse(
        offer_id=offer_id,
        letter=letter_text,
        updated_at=now_iso(),
        is_customized=True,
        pdf_ready=bool(compile_pdf and stored_letter.suffix.lower() == ".pdf"),
    )


def list_sources(service: CareerApiService) -> SourceListResponse:
    """List registered source plugins and commercial-edition compliance state."""
    env = load_runtime_env(service.data_dir)
    rows = list_sources_status(service._profile(), data_dir=service.data_dir, env=env)
    return SourceListResponse(
        commercial_safe=is_commercial_edition(env), items=[SourcePluginStatus(**r) for r in rows]
    )


def rescore_offers(service: CareerApiService) -> RescoreOffersResponse:
    """Re-evaluate all stored offers against the active candidate profile."""
    return RescoreOffersResponse(
        ok=True, **rescore_stored_offers(service.handle, profile_path=service.profile_file)
    )


def rgpd_export(service: CareerApiService) -> RgpdExportResponse:
    """Export all local candidate data as a portable JSON archive (RGPD Art. 20)."""
    return RgpdExportResponse(
        **export_rgpd_archive(service.handle, profile_path=service.profile_file)
    )


def rgpd_purge(service: CareerApiService, _payload: RgpdPurgeRequest) -> RgpdPurgeResponse:
    """Erase local personal data after explicit confirmation (RGPD Art. 17)."""
    try:
        return RgpdPurgeResponse(
            **purge_rgpd_data(service.handle, profile_path=service.profile_file)
        )
    except ActiveRunError as exc:
        raise ApiServiceError(409, str(exc), code="run_already_active") from exc
