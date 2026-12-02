"""Standalone on-demand kit, letter, and Typst CV PDF generator for Career Copilot API."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from career_copilot.ai.client import ai_status
from career_copilot.ai.composer import compose_offer_with_ai
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import KitSummary
from career_copilot.cv.typst_engine import (
    DEFAULT_CV_TEMPLATE,
    build_typst_cv_pdf,
    compile_letter_pdf_typst,
    resolve_cv_template,
)
from career_copilot.fs_privacy import (
    ensure_private_directory,
    protect_private_file,
    write_private_text,
)
from career_copilot.letters.formatting import candidate_name, dateline, header_line
from career_copilot.letters.storage import LetterDeps, load, save, validation_metadata
from career_copilot.letters.text_utils import url_key
from career_copilot.paths import kits_root_dir
from career_copilot.profile import (
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    DEFAULT_WEEKS,
    CandidateProfileConfig,
    load_profile,
)
from career_copilot.profile.presets_catalog import get_preset
from career_copilot.store import DatabaseHandle, now_iso
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store

LOGGER = logging.getLogger(__name__)
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _profile_fp(cfg: CandidateProfileConfig) -> str:
    payload = {"kit_schema_version": kits_store.KIT_SCHEMA_VERSION, "profile": cfg.to_dict()}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _slug(text: str) -> str:
    safe = "".join(ch if ch.isalnum() else "-" for ch in (text or "entreprise"))
    return "-".join(part for part in safe.split("-") if part)[:40] or "entreprise"


def _row_to_offer_obj(row: Any) -> SimpleNamespace:
    return SimpleNamespace(
        id=str(row["id"]),
        url=str(row["url"] or "").strip(),
        title=str(row["title"] or "").strip(),
        company=str(row["company"] or "").strip(),
        city=str(row["city"] or "").strip(),
        department=str(row["department"] or "").strip(),
        contract=str(row["contract"] or "").strip(),
        salary=str(row["salary"] or "").strip(),
        description=str(row["description"] or "").strip(),
        missions=str(row["missions"] or "").strip(),
        profile=str(row["profile"] or "").strip(),
        benefits=str(row["benefits"] or "").strip(),
        apply_mode=str(row["apply_mode"] or "").strip(),
    )


def render_letter_pdf_for_offer(
    *,
    cfg: CandidateProfileConfig,
    company: str,
    subject: str,
    letter_text: str,
    dest_pdf: Path,
    data_dir: Path,
    template: str | None = None,
) -> Path:
    """Compile a French cover letter PDF with Typst into ``dest_pdf``."""
    cand = candidate_name(cfg)
    raw_header = header_line(cfg)
    header_parts: list[str] = []
    for line in raw_header.splitlines():
        segments = [
            seg.strip()
            for seg in line.split("|")
            if seg.strip() and seg.strip().lower() != cand.lower()
        ]
        if segments:
            header_parts.append(" | ".join(segments))
    written = dateline(cfg)
    compile_letter_pdf_typst(
        dest_pdf,
        candidate_name=cand,
        header_lines=header_parts,
        recipient=company or "Entreprise",
        dateline=written,
        subject=subject,
        letter_text=letter_text,
        signature=cand,
        template=template,
        trusted_root=data_dir,
    )
    return dest_pdf


def _generate_letter_files(
    *,
    offer: SimpleNamespace,
    cfg: CandidateProfileConfig,
    prof_fp: str,
    data_dir: Path,
    kit_dir: Path,
    safe_id: str,
    template: str | None = None,
    allow_ai: bool = True,
) -> tuple[str, str, Path, str, dict[str, Any]]:
    lettres_dir = data_dir / "lettres"
    ensure_private_directory(lettres_dir, trusted_root=data_dir)
    letter_url = offer.url or f"offer://{safe_id}"

    letter_deps = LetterDeps(
        folder=lambda: lettres_dir,
        get_profile=lambda: cfg,
        ensure_private_directory=lambda p: ensure_private_directory(p, trusted_root=data_dir),
        protect_private_file=lambda p: protect_private_file(p, trusted_root=data_dir),
        write_private_text=lambda p, txt: write_private_text(p, txt, trusted_root=data_dir),
        read_offer_page=lambda _u: offer.description,
        html_to_pdf=lambda _html_p, _pdf_p: None,
        profile_fingerprint=lambda: prof_fp,
        ai_profile=lambda: "",
        name_override=lambda: "",
        sender_name=lambda: "",
    )
    target = {
        "url": letter_url,
        "title": offer.title,
        "name": offer.company or "Entreprise",
        "city": offer.city,
        "type": offer.contract,
        "description": "\n".join(
            p for p in (offer.description, offer.missions, offer.profile) if p
        ),
    }
    missions = [line.strip(" -–—•") for line in offer.missions.splitlines() if line.strip()][:3]
    save(letter_deps, target, page_text=target["description"], mission_items=missions)
    saved_letter = load(letter_deps, letter_url) or {}
    subject = str(saved_letter.get("subject") or f"Candidature – {offer.title}")
    letter_text = str(saved_letter.get("letter") or "")
    is_manual_letter = str(saved_letter.get("info") or "") == "Édité manuellement"
    ai_cv_overrides: dict[str, Any] = {}
    if allow_ai and letter_text and ai_status(data_dir=data_dir)["enabled"]:
        composed = compose_offer_with_ai(offer, cfg, letter_text, data_dir=data_dir)
        if composed.get("ok"):
            new_letter = str(composed.get("letter") or "").strip()
            raw_ov = composed.get("cv_overrides")
            if isinstance(raw_ov, dict) and raw_ov:
                ai_cv_overrides = raw_ov
            if not is_manual_letter and new_letter and new_letter != letter_text:
                letter_text = new_letter
                stage_flag = bool(saved_letter.get("stage", True))
                saved_letter.update(
                    {
                        "url": letter_url,
                        "subject": subject,
                        "letter": letter_text,
                        "company": offer.company or "Entreprise",
                        "stage": stage_flag,
                        "ai": True,
                        "info": "Généré par IA (vérifié sans hallucination)",
                        "validation": validation_metadata(
                            letter_deps, letter_text, stage_flag, "ai_checked"
                        ),
                    }
                )
                write_private_text(
                    lettres_dir / f"{url_key(letter_url)}.json",
                    json.dumps(saved_letter, ensure_ascii=False, indent=2) + "\n",
                    trusted_root=data_dir,
                )

    lettre_txt_path = kit_dir / "lettre.txt"
    txt_body = (
        f"{letter_text}\n"
        if "objet :" in letter_text.lower() or "objet:" in letter_text.lower()
        else f"Objet : {subject}\n\n{letter_text}\n"
    )
    write_private_text(lettre_txt_path, txt_body, trusted_root=data_dir)

    letter_pdf_dest = kit_dir / f"Lettre-{_slug(offer.company)}.pdf"
    stored_letter: Path = lettre_txt_path
    try:
        render_letter_pdf_for_offer(
            cfg=cfg,
            company=offer.company,
            subject=subject,
            letter_text=letter_text,
            dest_pdf=letter_pdf_dest,
            data_dir=data_dir,
            template=template,
        )
        if letter_pdf_dest.is_file():
            stored_letter = letter_pdf_dest
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        LOGGER.warning("PDF lettre ignoré pour %s (%s)", offer.id, type(exc).__name__)
    return subject, letter_text, stored_letter, letter_url, ai_cv_overrides


def _generate_cv_pdf(
    *,
    offer: SimpleNamespace,
    cfg: CandidateProfileConfig,
    data_dir: Path,
    kit_dir: Path,
    template: str,
    cv_overrides: dict[str, Any] | None = None,
) -> tuple[Path | None, dict[str, Any] | None]:
    cv_pdf_path = kit_dir / f"CV-{_slug(offer.company or offer.id)}.pdf"
    try:
        meta = build_typst_cv_pdf(
            offer,
            cv_pdf_path,
            cfg=cfg,
            get_preset_fn=get_preset,
            default_start_date=DEFAULT_START_DATE,
            default_end_date=DEFAULT_END_DATE,
            default_weeks=DEFAULT_WEEKS,
            template=template,
            cv_overrides=cv_overrides,
            trusted_root=data_dir,
        )
        return (cv_pdf_path if cv_pdf_path.is_file() else None), meta
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        LOGGER.warning("PDF CV Typst ignoré pour %s (%s)", offer.id, type(exc).__name__)
        return None, None


def _load_existing_overrides(dossier_path: Path) -> dict[str, Any] | None:
    if not dossier_path.is_file() or dossier_path.is_symlink():
        return None
    try:
        loaded = json.loads(dossier_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    raw = loaded.get("cv_overrides") if isinstance(loaded, dict) else None
    return raw if isinstance(raw, dict) and raw else None


def _persist_kit_dossier(
    handle: DatabaseHandle,
    *,
    offer: SimpleNamespace,
    subject: str,
    tpl_id: str,
    resolved_overrides: dict[str, Any] | None,
    cv_meta: dict[str, Any] | None,
    letter_url: str,
    letter_text: str,
    letter_stored: Path,
    cv_stored: Path | None,
    dossier_path: Path,
    prof_fp: str,
    data_dir: Path,
) -> KitSummary:
    dossier_payload = {
        "offer_id": offer.id,
        "url_key": url_key(letter_url),
        "subject": subject,
        "template": tpl_id,
        "cv_overrides": resolved_overrides or {},
        "ats_check": cv_meta.get("ats_check") if cv_meta else None,
        "letter_text_sha256": hashlib.sha256(letter_text.encode("utf-8")).hexdigest(),
        "files": {
            "letter": str(letter_stored),
            "cv": str(cv_stored) if cv_stored else "",
        },
        "prepared_at": now_iso(),
    }
    write_private_text(
        dossier_path,
        json.dumps(dossier_payload, ensure_ascii=False, indent=2),
        trusted_root=data_dir,
    )
    kits_store.save_kit(
        handle,
        offer.id,
        subject,
        letter_stored,
        cv_stored,
        dossier_path,
        profile_fp_fn=lambda: prof_fp,
    )
    offers_store.set_status(
        handle,
        offer.id,
        "prepared",
        expected_statuses=("new", "shortlist"),
    )
    stored_kit = kits_store.kit_for(handle, offer.id) or {}
    stamp = str(stored_kit.get("created_at") or now_iso())
    return KitSummary(
        offer_id=offer.id,
        company=offer.company,
        title=offer.title,
        subject=subject,
        created_at=stamp,
        updated_at=stamp,
        has_cv=bool(cv_stored and cv_stored.is_file()),
        has_letter=bool(letter_stored.is_file()),
        has_dossier=dossier_path.is_file(),
        is_current=kits_store.kit_is_current(handle, offer.id, kit=stored_kit),
    )


def generate_offer_kit(
    handle: DatabaseHandle,
    data_dir: Path,
    profile_file: Path,
    offer_id: str,
    *,
    template: str | None = None,
    allow_ai: bool = True,
    cv_headline_override: str | None = None,
    cv_overrides: dict[str, Any] | None = None,
) -> tuple[bool, KitSummary]:
    """Build or regenerate an offer's letter, Typst CV PDF, and kit dossier on demand."""
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")

    cfg = load_profile(profile_file)
    if cv_headline_override and cv_headline_override.strip():
        cfg = replace(
            cfg,
            document_prefs={
                **(cfg.document_prefs or {}),
                "cv_headline": cv_headline_override.strip(),
            },
        )
    default_tpl = str((cfg.document_prefs or {}).get("cv_template") or DEFAULT_CV_TEMPLATE)
    try:
        tpl_id = resolve_cv_template(template or default_tpl)
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_cv_template") from exc

    created = kits_store.kit_for(handle, offer_id) is None
    prof_fp = _profile_fp(cfg)
    offer = _row_to_offer_obj(row)

    kits_root = kits_root_dir(data_dir).resolve()
    ensure_private_directory(kits_root, trusted_root=data_dir)
    safe_id = _SAFE_ID_RE.sub("_", offer.id).strip("._") or "offre"
    kit_dir = (kits_root / safe_id).resolve()
    if not kit_dir.is_relative_to(kits_root):
        raise ApiServiceError(400, "Identifiant d'offre invalide", code="invalid_offer_id")
    ensure_private_directory(kit_dir, trusted_root=data_dir)

    dossier_path = kit_dir / "dossier.json"
    resolved_overrides = (
        dict(cv_overrides) if cv_overrides is not None else _load_existing_overrides(dossier_path)
    )
    if cv_headline_override and cv_headline_override.strip():
        resolved_overrides = {
            **(resolved_overrides or {}),
            "cv_summary": cv_headline_override.strip(),
        }

    subject, letter_text, letter_stored, letter_url, ai_cv_overrides = _generate_letter_files(
        offer=offer,
        cfg=cfg,
        prof_fp=prof_fp,
        data_dir=data_dir,
        kit_dir=kit_dir,
        safe_id=safe_id,
        template=tpl_id,
        allow_ai=allow_ai,
    )
    if cv_overrides is None and ai_cv_overrides:
        resolved_overrides = {**(resolved_overrides or {}), **ai_cv_overrides}
    cv_stored, cv_meta = _generate_cv_pdf(
        offer=offer,
        cfg=cfg,
        data_dir=data_dir,
        kit_dir=kit_dir,
        template=tpl_id,
        cv_overrides=resolved_overrides,
    )

    return created, _persist_kit_dossier(
        handle,
        offer=offer,
        subject=subject,
        tpl_id=tpl_id,
        resolved_overrides=resolved_overrides,
        cv_meta=cv_meta,
        letter_url=letter_url,
        letter_text=letter_text,
        letter_stored=letter_stored,
        cv_stored=cv_stored,
        dossier_path=dossier_path,
        prof_fp=prof_fp,
        data_dir=data_dir,
    )


__all__ = ["generate_offer_kit", "render_letter_pdf_for_offer"]
