"""Read-only API service building CSP-safe base64 PNG previews for offer CVs and letters."""

from __future__ import annotations

import base64
from dataclasses import replace
from pathlib import Path
from typing import Any

from career_copilot.api.kit_generator import (
    _SAFE_ID_RE,
    _load_existing_overrides,
    _row_to_offer_obj,
)
from career_copilot.api.offers_service import get_offer_letter
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.cv.preview import render_cv_preview_png, render_letter_preview_png
from career_copilot.cv.typst_engine import DEFAULT_CV_TEMPLATE, resolve_cv_template
from career_copilot.letters.formatting import candidate_name, dateline, header_line
from career_copilot.letters.storage import LetterDeps, compose
from career_copilot.letters.text_utils import is_alternance_text
from career_copilot.paths import kits_root_dir
from career_copilot.profile import (
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    DEFAULT_WEEKS,
    load_profile,
)
from career_copilot.profile.presets_catalog import get_preset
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
    contract_low = str(getattr(offer, "contract", "") or "").lower()
    stage = (
        ("job" not in contract_low and cfg.preset_id != "student_job_only")
        or "stage" in contract_low
        or is_alternance_text(str(getattr(offer, "title", "") or ""))
    )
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
        title=str(getattr(offer, "title", "") or "Poste"),
        company=str(getattr(offer, "company", "") or "Entreprise"),
        city=str(getattr(offer, "city", "") or ""),
        stage=stage,
        source=source,
        mission_items=missions,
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


def _render_cv_preview(
    cfg: Any,
    offer: Any,
    tpl_id: str,
    overrides: dict[str, Any] | None,
) -> tuple[bytes, int, str]:
    cv_cfg = cfg
    headline = str((overrides or {}).get("cv_summary") or "").strip()
    if headline:
        cv_cfg = replace(
            cfg,
            document_prefs={**(cfg.document_prefs or {}), "cv_headline": headline},
        )
    return render_cv_preview_png(
        offer,
        cfg=cv_cfg,
        get_preset_fn=get_preset,
        default_start_date=DEFAULT_START_DATE,
        default_end_date=DEFAULT_END_DATE,
        default_weeks=DEFAULT_WEEKS,
        template=tpl_id,
        cv_overrides=overrides,
    )


def _render_letter_preview(
    handle: DatabaseHandle,
    data_dir: Path,
    cfg: Any,
    offer: Any,
    offer_id: str,
    tpl_id: str,
) -> tuple[bytes, int, str]:
    kit = kits_store.kit_for(handle, offer_id) or {}
    subject = str(kit.get("subject") or "")
    try:
        letter_text = get_offer_letter(handle, data_dir, offer_id).letter
    except ApiServiceError:
        draft_subj, letter_text = _draft_letter_in_memory(cfg, offer)
        if not subject:
            subject = draft_subj
    if not subject:
        subject = f"Candidature – {offer.title}"
    cand = candidate_name(cfg)
    return render_letter_preview_png(
        candidate_name=cand,
        header_lines=_clean_letter_header(cfg, cand),
        recipient=offer.company or "Entreprise",
        dateline=dateline(cfg),
        subject=subject,
        letter_text=letter_text,
        template=tpl_id,
    )


def get_offer_document_preview(
    handle: DatabaseHandle,
    data_dir: Path,
    profile_file: Path,
    offer_id: str,
    kind: str,
    *,
    template: str | None = None,
) -> dict[str, Any]:
    """Render an in-memory PNG preview (``data:image/png;base64,...``) for ``kind`` in ``{cv,letter}``."""
    clean_kind = str(kind or "").strip().lower()
    if clean_kind not in {"cv", "letter"}:
        raise ApiServiceError(400, "Type d'aperçu invalide (cv ou letter)", code="invalid_kind")

    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")

    cfg = load_profile(profile_file)
    default_tpl = str((cfg.document_prefs or {}).get("cv_template") or DEFAULT_CV_TEMPLATE)
    try:
        tpl_id = resolve_cv_template(template or default_tpl)
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_cv_template") from exc

    kits_root = kits_root_dir(data_dir).resolve()
    safe_id = _SAFE_ID_RE.sub("_", offer_id).strip("._") or "offre"
    kit_dir = (kits_root / safe_id).resolve()
    if not kit_dir.is_relative_to(kits_root):
        raise ApiServiceError(400, "Identifiant d'offre invalide", code="invalid_offer_id")

    offer = _row_to_offer_obj(row)
    if clean_kind == "cv":
        overrides = _load_existing_overrides(kit_dir / "dossier.json")
        png_bytes, pages, used_tpl = _render_cv_preview(cfg, offer, tpl_id, overrides)
    else:
        png_bytes, pages, used_tpl = _render_letter_preview(
            handle, data_dir, cfg, offer, offer_id, tpl_id
        )

    b64 = base64.b64encode(png_bytes).decode("ascii")
    return {
        "ok": True,
        "offer_id": offer_id,
        "kind": clean_kind,
        "template": used_tpl,
        "pages": pages,
        "data_url": f"data:image/png;base64,{b64}",
    }


__all__ = ["get_offer_document_preview"]
