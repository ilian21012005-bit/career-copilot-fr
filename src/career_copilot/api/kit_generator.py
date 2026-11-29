"""Standalone on-demand kit, letter, and CV PDF generator for Career Copilot API."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import KitSummary
from career_copilot.cv.render import CvDeps, build_pdf_for_offer, pdf_page_count
from career_copilot.fs_privacy import (
    ensure_private_directory,
    protect_private_file,
    write_private_text,
)
from career_copilot.letters.storage import LetterDeps, ensure_pdf, load, save
from career_copilot.letters.text_utils import url_key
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
_ALLOWED_DATA_PREFIXES = ("image/png;", "image/jpeg;", "image/svg+xml;", "font/")


def _validate_weasyprint_url(url: str) -> str:
    candidate = str(url or "").strip()
    parsed = urlsplit(candidate)
    scheme = parsed.scheme.lower()
    if scheme == "data" and parsed.path.lower().startswith(_ALLOWED_DATA_PREFIXES):
        return candidate
    raise ValueError(f"Ressource WeasyPrint bloquée (schéma interdit : {scheme or 'relatif'})")


def _build_weasyprint_url_fetcher(weasyprint_mod: Any) -> Any:
    base_cls = getattr(weasyprint_mod, "URLFetcher", None)
    if base_cls is not None:

        class _SafeURLFetcher(base_cls):
            def __init__(self) -> None:
                super().__init__(
                    allowed_protocols=("data",),
                    allow_redirects=False,
                    fail_on_errors=False,
                )

            def fetch(self, url: str, headers: Any = None) -> Any:
                clean = _validate_weasyprint_url(url)
                return super().fetch(clean, headers=headers)

        return _SafeURLFetcher()
    return _restricted_url_fetcher


def _restricted_url_fetcher(url: str, *args: Any, **kwargs: Any) -> Any:
    clean = _validate_weasyprint_url(url)
    import weasyprint

    if hasattr(weasyprint, "URLFetcher"):
        return _build_weasyprint_url_fetcher(weasyprint).fetch(clean)
    return weasyprint.default_url_fetcher(clean, *args, **kwargs)


def _html_to_pdf(html_path: Path, pdf_path: Path, *, data_dir: Path) -> None:
    try:
        import weasyprint
    except ImportError as exc:
        raise RuntimeError("WeasyPrint indisponible dans cet environnement") from exc

    ensure_private_directory(pdf_path.parent, trusted_root=data_dir)
    html_content = html_path.read_text(encoding="utf-8")
    doc = weasyprint.HTML(
        string=html_content,
        base_url=None,
        url_fetcher=_build_weasyprint_url_fetcher(weasyprint),
    )
    try:
        doc.write_pdf(str(pdf_path), pdf_tags=True)
    except TypeError:
        doc.write_pdf(str(pdf_path))
    protect_private_file(pdf_path, trusted_root=data_dir)


def _count_pdf_pages(pdf_path: Path, html_path: Path) -> int:
    pages = pdf_page_count(pdf_path)
    if pages > 0:
        return pages
    try:
        import weasyprint

        doc = weasyprint.HTML(
            string=html_path.read_text(encoding="utf-8"),
            base_url=None,
            url_fetcher=_build_weasyprint_url_fetcher(weasyprint),
        ).render()
        return len(doc.pages)
    except (OSError, ValueError, RuntimeError, ImportError):
        return 1 if pdf_path.is_file() and pdf_path.stat().st_size > 500 else 0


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


def _generate_letter_files(
    *,
    offer: SimpleNamespace,
    cfg: CandidateProfileConfig,
    prof_fp: str,
    data_dir: Path,
    kit_dir: Path,
    safe_id: str,
) -> tuple[str, str, Path, str]:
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
        html_to_pdf=lambda html_p, pdf_p: _html_to_pdf(html_p, pdf_p, data_dir=data_dir),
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

    lettre_txt_path = kit_dir / "lettre.txt"
    write_private_text(
        lettre_txt_path, f"Objet : {subject}\n\n{letter_text}\n", trusted_root=data_dir
    )

    letter_pdf_dest: Path | None = None
    try:
        src_pdf = ensure_pdf(letter_deps, letter_url)
        if src_pdf is not None and src_pdf.is_file():
            letter_pdf_dest = kit_dir / f"Lettre-{_slug(offer.company)}.pdf"
            letter_pdf_dest.write_bytes(src_pdf.read_bytes())
            protect_private_file(letter_pdf_dest, trusted_root=data_dir)
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        LOGGER.warning("PDF lettre ignoré pour %s (%s)", offer.id, type(exc).__name__)
    return subject, letter_text, letter_pdf_dest or lettre_txt_path, letter_url


def _generate_cv_pdf(
    *,
    offer: SimpleNamespace,
    cfg: CandidateProfileConfig,
    data_dir: Path,
    kit_dir: Path,
) -> Path | None:
    cv_pdf_path = kit_dir / f"CV-{_slug(offer.company or offer.id)}.pdf"
    cv_html_path = cv_pdf_path.with_suffix(".html")
    cv_deps = CvDeps(
        get_profile=lambda: cfg,
        get_preset=get_preset,
        default_start_date=DEFAULT_START_DATE,
        default_end_date=DEFAULT_END_DATE,
        default_weeks=DEFAULT_WEEKS,
        ensure_private_directory=lambda p: ensure_private_directory(p, trusted_root=data_dir),
        protect_private_file=lambda p: protect_private_file(p, trusted_root=data_dir),
        write_private_text=lambda p, txt: write_private_text(p, txt, trusted_root=data_dir),
        html_to_pdf_fn=lambda html_p, pdf_p: _html_to_pdf(html_p, pdf_p, data_dir=data_dir),
        pdf_page_count_fn=lambda pdf_p: _count_pdf_pages(pdf_p, cv_html_path),
    )
    try:
        build_pdf_for_offer(offer, cv_pdf_path, cv_deps, dest_html=cv_html_path)
        return cv_pdf_path if cv_pdf_path.is_file() else None
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        LOGGER.warning("PDF CV ignoré pour %s (%s)", offer.id, type(exc).__name__)
        return None


def generate_offer_kit(
    handle: DatabaseHandle,
    data_dir: Path,
    profile_file: Path,
    offer_id: str,
) -> tuple[bool, KitSummary]:
    """Build or regenerate an offer's letter, CV PDF, and kit dossier on demand."""
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")

    created = kits_store.kit_for(handle, offer_id) is None
    cfg = load_profile(profile_file)
    prof_fp = _profile_fp(cfg)
    offer = _row_to_offer_obj(row)

    kits_root = (data_dir / "hellowork" / "kits").resolve()
    ensure_private_directory(kits_root, trusted_root=data_dir)
    safe_id = _SAFE_ID_RE.sub("_", offer.id).strip("._") or "offre"
    kit_dir = (kits_root / safe_id).resolve()
    if not kit_dir.is_relative_to(kits_root):
        raise ApiServiceError(400, "Identifiant d'offre invalide", code="invalid_offer_id")
    ensure_private_directory(kit_dir, trusted_root=data_dir)

    subject, letter_text, letter_stored, letter_url = _generate_letter_files(
        offer=offer, cfg=cfg, prof_fp=prof_fp, data_dir=data_dir, kit_dir=kit_dir, safe_id=safe_id
    )
    cv_stored = _generate_cv_pdf(offer=offer, cfg=cfg, data_dir=data_dir, kit_dir=kit_dir)

    dossier_path = kit_dir / "dossier.json"
    dossier_payload = {
        "offer_id": offer.id,
        "url_key": url_key(letter_url),
        "subject": subject,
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
    return created, KitSummary(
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
