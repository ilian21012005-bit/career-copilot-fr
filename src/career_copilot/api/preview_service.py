"""Read-only API service building CSP-safe PNG previews for uploaded CVs and Typst cover letters."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from career_copilot.api.kit_generator import _row_to_offer_obj
from career_copilot.api.offers_service import get_offer_letter
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.cv_vault import (
    render_uploaded_cv_preview_png_by_id,
    resolve_cv_entry_for_offer,
    resolve_offer_cv_category,
)
from career_copilot.letters.formatting import candidate_name, dateline, header_line, subject_for
from career_copilot.letters.pdf_render import render_letter_preview_png
from career_copilot.letters.storage import LetterDeps, compose
from career_copilot.letters.text_utils import is_alternance_text, short_title
from career_copilot.profile import load_profile
from career_copilot.scoring.tracks import is_explicit_job_contract, is_stage_text
from career_copilot.store import DatabaseHandle
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store


def _draft_letter_in_memory(cfg: Any, offer: Any) -> tuple[str, str]:
    deps = LetterDeps(
        folder=lambda: Path("."),
        get_profile=lambda: cfg,
        ensure_private_directory=lambda _p: None,
        protect_private_file=lambda _p: None,
        write_private_text=lambda _p, _t: None,
        read_offer_page=lambda _u: str(getattr(offer, "description", "") or ""),
        html_to_pdf=lambda _h, _p: None,
        profile_fingerprint=lambda: "",
        ai_profile=lambda: "",
        name_override=lambda: "",
        sender_name=lambda: "",
    )
    contract_raw = str(getattr(offer, "contract", "") or "")
    title_raw = str(getattr(offer, "title", "") or "")
    combined = f"{contract_raw} {title_raw}"
    if is_alternance_text(combined):
        resolved_campaign = "alternance"
    elif is_explicit_job_contract(contract_raw):
        resolved_campaign = "job"
    elif is_stage_text(combined) or cfg.preset_id != "student_job_only":
        resolved_campaign = "stage"
    else:
        resolved_campaign = "job"
    stage = resolved_campaign != "job"
    source = "\n".join(
        p
        for p in (
            getattr(offer, "description", ""),
            getattr(offer, "missions", ""),
            getattr(offer, "profile", ""),
        )
        if p
    )
    missions = [
        ln.strip(" -–—•")
        for ln in str(getattr(offer, "missions", "") or "").splitlines()
        if ln.strip()
    ][:3]
    subject, letter_text, _note = compose(
        deps,
        title=title_raw or "Poste",
        company=str(getattr(offer, "company", "") or "Entreprise"),
        city=str(getattr(offer, "city", "") or ""),
        stage=stage,
        source=source,
        mission_items=missions,
        campaign=resolved_campaign,
    )
    return subject, letter_text


def _clean_letter_header(cfg: Any, cand: str) -> list[str]:
    out: list[str] = []
    for line in header_line(cfg).splitlines():
        segs = [
            s.strip() for s in line.split("|") if s.strip() and s.strip().lower() != cand.lower()
        ]
        if segs:
            out.append(" | ".join(segs))
    return out


def _render_letter_preview(
    handle: DatabaseHandle,
    data_dir: Path,
    cfg: Any,
    offer: Any,
    offer_id: str,
) -> tuple[bytes, int]:
    kit = kits_store.kit_for(handle, offer_id) or {}
    subject = str(kit.get("subject") or "")
    try:
        letter_text = get_offer_letter(handle, data_dir, offer_id).letter
    except ApiServiceError:
        draft_subj, letter_text = _draft_letter_in_memory(cfg, offer)
        if not subject:
            subject = draft_subj
    if not subject:
        subject = subject_for(
            resolve_offer_cv_category(offer),
            short_title(str(getattr(offer, "title", "") or "Poste")),
            str(getattr(offer, "company", "") or "Entreprise"),
        )
    cand = candidate_name(cfg)
    return render_letter_preview_png(
        candidate_name=cand,
        header_lines=_clean_letter_header(cfg, cand),
        recipient=offer.company or "Entreprise",
        dateline=dateline(cfg),
        subject=subject,
        letter_text=letter_text,
    )


def get_offer_document_preview(
    handle: DatabaseHandle,
    data_dir: Path,
    profile_file: Path,
    offer_id: str,
    kind: str,
    *,
    category: str | None = None,
    cv_id: str | None = None,
) -> dict[str, Any]:
    """Render an in-memory PNG preview (``data:image/png;base64,...``) for ``kind`` in ``{cv,letter}``."""
    clean_kind = str(kind or "").strip().lower()
    if clean_kind not in {"cv", "letter"}:
        raise ApiServiceError(400, "Type d'aperçu invalide (cv ou letter)", code="invalid_kind")

    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")

    offer = _row_to_offer_obj(row)
    clean_cv_id = (cv_id or "").strip() or None
    if clean_kind == "cv":
        try:
            entry = resolve_cv_entry_for_offer(
                data_dir, offer, preferred_cv_id=clean_cv_id, preferred_category=category
            )
        except ValueError as exc:
            err_code = "invalid_cv_id" if clean_cv_id else "invalid_cv_category"
            raise ApiServiceError(400, str(exc), code=err_code) from exc
        if entry is None:
            if clean_cv_id:
                raise ApiServiceError(404, "CV introuvable dans le coffre.", code="cv_not_found")
            raise ApiServiceError(
                404,
                "Aucun CV PDF déposé. Ajoute ton CV dans Profil → Mes CV PDF.",
                code="cv_not_uploaded",
            )
        rendered = render_uploaded_cv_preview_png_by_id(data_dir, str(entry["id"]))
        if rendered is None:
            raise ApiServiceError(
                404,
                "Aperçu PNG indisponible localement (utilise le bouton Ouvrir / Télécharger CV PDF).",
                code="cv_preview_unavailable",
            )
        png_bytes, pages = rendered
        label = str(entry.get("name") or entry.get("category") or "cv")
    else:
        cfg = load_profile(profile_file)
        png_bytes, pages = _render_letter_preview(handle, data_dir, cfg, offer, offer_id)
        label = "letter_fr"

    b64 = base64.b64encode(png_bytes).decode("ascii")
    return {
        "ok": True,
        "offer_id": offer_id,
        "kind": clean_kind,
        "template": label,
        "pages": pages,
        "data_url": f"data:image/png;base64,{b64}",
    }


__all__ = ["get_offer_document_preview"]
