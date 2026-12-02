"""Standalone discovery, import, offline geo, spontaneous search, and letter update services."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from career_copilot.api.kit_generator import _profile_fp, _slug, render_letter_pdf_for_offer
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import OfferLetterResponse
from career_copilot.api.schemas_discovery import (
    CitySearchResponse,
    CitySuggestion,
    CvImportRequest,
    CvImportResponse,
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
    SourceListResponse,
    SourcePluginStatus,
    SpontaneousCompany,
    SpontaneousSearchRequest,
    SpontaneousSearchResponse,
)
from career_copilot.api.service import CareerApiService
from career_copilot.fs_privacy import (
    ensure_private_directory,
    write_private_bytes,
    write_private_text,
)
from career_copilot.geo.cities import lookup_city, search_cities
from career_copilot.letters.text_utils import url_key
from career_copilot.paths import kits_root_dir
from career_copilot.profile import save_profile_payload
from career_copilot.scoring.rescore import rescore_stored_offers
from career_copilot.sources.catalog import (
    is_commercial_edition,
    list_sources_status,
    load_runtime_env,
)
from career_copilot.sources.cv_parser import parse_cv_to_profile_draft
from career_copilot.sources.importer import import_offer_from_url_or_text
from career_copilot.sources.providers import labonneboite, lba_nonprofit, romeo, sirene
from career_copilot.sources.rgpd import export_rgpd_archive, purge_rgpd_data
from career_copilot.store import kits as kits_store
from career_copilot.store import now_iso
from career_copilot.store import offers as offers_store

LOGGER = logging.getLogger(__name__)
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")


def build_subprocess_daily_runner(
    data_dir: Path,
    *,
    timeout_seconds: float = 900.0,
) -> Callable[[int, bool], dict[str, Any]]:
    """Create a bounded subprocess daily runner (cleanly killable on timeout)."""

    def _runner(_run_id: int, auto_submit: bool) -> dict[str, Any]:
        cmd = [
            sys.executable,
            "-m",
            "career_copilot.cli",
            "--data-dir",
            str(data_dir),
            "discover",
            "--json",
        ]
        from career_copilot.runtime_settings import load_runtime_settings

        if auto_submit or bool(load_runtime_settings(data_dir).get("radar_prepare_kits", False)):
            cmd.append("--prepare-kits")
        env = dict(os.environ)
        env.setdefault("STANDALONE_CAREER_MODE", "1")
        proc = subprocess.Popen(  # noqa: S603
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            stdout, stderr = proc.communicate(timeout=max(1.0, float(timeout_seconds)))
        except subprocess.TimeoutExpired as exc:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            raise TimeoutError("Cycle de découverte expiré") from exc
        if proc.returncode != 0:
            msg = (stderr or stdout or "").strip().splitlines()[-1:] or ["discover_failed"]
            raise RuntimeError(msg[0][:300])
        try:
            parsed = json.loads((stdout or "").strip() or "{}")
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
        return {"summary": "Découverte terminée"}

    return _runner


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


def import_cv(service: CareerApiService, payload: CvImportRequest) -> CvImportResponse:
    """Parse CV text or PDF locally and optionally merge extracted facts/skills into profile."""
    try:
        parsed = parse_cv_to_profile_draft(
            raw_text=payload.raw_text,
            pdf_base64=payload.pdf_base64,
            preset_hint=payload.preset_hint,
        )
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_cv_import") from exc

    draft = dict(parsed["draft"])
    applied = False
    if payload.apply:
        cand = {k: v for k, v in (draft.get("candidate") or {}).items() if v}
        patch: dict[str, Any] = {
            "preset": draft["preset_id"],
            **({"candidate": cand} if cand else {}),
        }
        if draft.get("owned_skills"):
            patch["skills"] = {"owned": list(draft["owned_skills"])}
        if draft.get("facts"):
            patch["facts"] = list(draft["facts"])
        try:
            save_profile_payload(patch, path=service.profile_file)
        except ValueError as exc:
            raise ApiServiceError(400, str(exc), code="invalid_cv_profile") from exc
        applied = True

    return CvImportResponse(ok=True, applied=applied, draft=draft)


def search_cities_offline(q: str, *, limit: int = 10) -> CitySearchResponse:
    """Search offline French communes dataset by name or postal/dept code."""
    return CitySearchResponse(
        query=q, items=[CitySuggestion(**item) for item in search_cities(q, limit=limit)]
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
    if city_info and not postal and dept not in {"75", "69", "13"}:
        postal = str(city_info.get("postal_code") or "")

    companies = sirene.search_companies(
        query=payload.query,
        department=dept,
        postal_code=postal,
        naf_code=payload.naf_code,
        pme_only=payload.pme_only,
        degree_level=payload.degree_level,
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
    fallback = [
        RomeoPredictionItem(code_rome=code, label=cfg.preset.label, score=0.5)
        for code in list(cfg.preset.rome_codes)[: payload.max_results]
    ]
    return RomeoPredictResponse(ok=True, source="preset_fallback", items=fallback)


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

    subject = (
        payload.subject or str(existing.get("subject") or "") or f"Candidature – {title}"
    ).strip()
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
    try:
        render_letter_pdf_for_offer(
            cfg=cfg,
            company=company,
            subject=subject,
            letter_text=letter_text,
            dest_pdf=pdf_path,
            data_dir=service.data_dir,
            template=str(existing_dossier.get("template") or "").strip() or None,
        )
        if pdf_path.is_file():
            kit_pdf = kit_dir / f"Lettre-{_slug(company)}.pdf"
            write_private_bytes(kit_pdf, pdf_path.read_bytes(), trusted_root=service.data_dir)
            stored_letter = kit_pdf
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        LOGGER.warning(
            "Recompilation PDF lettre ignorée pour %s (%s)", offer_id, type(exc).__name__
        )

    kit = kits_store.kit_for(service.handle, offer_id)
    if kit is not None:
        existing_dossier.update(
            {
                "offer_id": offer_id,
                "url_key": lkey,
                "subject": subject,
                "letter_text_sha256": hashlib.sha256(letter_text.encode("utf-8")).hexdigest(),
                "files": {"letter": str(stored_letter), "cv": str(kit.get("cv_path") or "")},
                "prepared_at": now_iso(),
            }
        )
        write_private_text(
            dossier_path,
            json.dumps(existing_dossier, ensure_ascii=False, indent=2),
            trusted_root=service.data_dir,
        )
        cv_p = Path(str(kit["cv_path"])) if kit.get("cv_path") else None
        kits_store.save_kit(
            service.handle,
            offer_id,
            subject,
            stored_letter,
            cv_p if cv_p and cv_p.is_file() else None,
            dossier_path,
            profile_fp_fn=lambda: _profile_fp(cfg),
        )

    return OfferLetterResponse(offer_id=offer_id, letter=letter_text, updated_at=now_iso())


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
    return RgpdPurgeResponse(**purge_rgpd_data(service.handle, profile_path=service.profile_file))
