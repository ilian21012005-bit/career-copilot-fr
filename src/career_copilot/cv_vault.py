"""Local `0600` uploaded PDF CV vault by contract category (`stage`, `alternance`, `job`).

Users keep their own handcrafted PDF CVs (Canva, Word, LaTeX, etc.) instead of
rebuilding CVs from forms. The vault validates PDFs locally, extracts text for
cover-letter grounding / optional profile auto-fill, serves the matching PDF on
each offer and in the browser extension, and supports RGPD Art. 17 erasure.
"""

from __future__ import annotations

import base64
import binascii
import importlib
import io
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.fs_privacy import (
    ensure_private_directory,
    write_private_bytes,
    write_private_text,
)
from career_copilot.letters.text_utils import fold, is_alternance_text
from career_copilot.profile import load_profile, save_profile_payload
from career_copilot.sources.cv_parser import extract_text_from_pdf_bytes, parse_cv_to_profile_draft

CV_CATEGORIES: tuple[str, ...] = ("stage", "alternance", "job")
CV_CATEGORY_LABELS: dict[str, str] = {
    "stage": "CV Stage",
    "alternance": "CV Alternance",
    "job": "CV Job étudiant",
}
_CVS_DIRNAME = "cvs"
_MANIFEST_FILENAME = "manifest.json"
_MAX_CV_PDF_BYTES = 5 * 1024 * 1024
_MAX_CV_PDF_PAGES = 15
_MIN_READABLE_CHARS = 120
MIN_READABLE_CV_CHARS = _MIN_READABLE_CHARS
_MAX_SAVED_TEXT_CHARS = 8_000
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def normalize_cv_category(category: str | None) -> str:
    """Validate and normalize a CV vault slot (`stage`, `alternance`, or `job`)."""
    clean = fold(str(category or "")).strip()
    if clean in {"job_etudiant", "job etudiant", "student_job"}:
        clean = "job"
    if clean not in CV_CATEGORIES:
        raise ValueError("Catégorie de CV invalide (attendu : stage, alternance ou job).")
    return clean


def resolve_offer_cv_category(offer: Any) -> str:
    """Detect the matching CV category (`stage`, `alternance`, or `job`) for an offer."""
    contract_f = fold(str(getattr(offer, "contract", "") or ""))
    title_f = fold(str(getattr(offer, "title", "") or ""))
    mode_f = fold(str(getattr(offer, "apply_mode", "") or ""))
    if (
        contract_f in {"job_etudiant", "job", "student_job"}
        or "job etudiant" in title_f
        or mode_f.endswith("_job")
    ):
        return "job"
    if is_alternance_text(f"{contract_f} {title_f}"):
        return "alternance"
    return "stage"


def _vault_dir(data_dir: Path) -> Path:
    return Path(data_dir) / _CVS_DIRNAME


def _read_manifest(data_dir: Path) -> dict[str, dict[str, Any]]:
    path = _vault_dir(data_dir) / _MANIFEST_FILENAME
    if not path.is_file() or path.is_symlink():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    return {k: v for k, v in loaded.items() if k in CV_CATEGORIES and isinstance(v, dict)}


def _write_manifest(data_dir: Path, manifest: dict[str, dict[str, Any]]) -> None:
    vdir = _vault_dir(data_dir)
    ensure_private_directory(vdir, trusted_root=data_dir)
    write_private_text(
        vdir / _MANIFEST_FILENAME,
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        trusted_root=data_dir,
    )


def _safe_download_name(raw_name: str, category: str) -> str:
    stem = Path(str(raw_name or "").replace("\\", "/")).name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("-", stem).strip(".-")
    if not cleaned:
        return f"CV-{category}.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:90]


def _inspect_pdf_bytes(pdf_bytes: bytes) -> tuple[int, str]:
    """Validate PDF header, size, encryption, and page count; return ``(pages, text)``."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Le fichier envoyé n'est pas un PDF valide.")
    if len(pdf_bytes) > _MAX_CV_PDF_BYTES:
        raise ValueError("Le CV PDF dépasse la limite autorisée (5 Mo).")

    pypdf = importlib.import_module("pypdf")
    pypdf_err = getattr(getattr(pypdf, "errors", None), "PyPdfError", RuntimeError)
    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        is_encrypted = bool(getattr(reader, "is_encrypted", False))
        pages = 0 if is_encrypted else len(reader.pages)
    except (
        pypdf_err,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
    ) as exc:
        raise ValueError("PDF illisible ou corrompu.") from exc

    if is_encrypted:
        raise ValueError("Les PDF chiffrés par mot de passe ne sont pas acceptés.")
    if pages < 1 or pages > _MAX_CV_PDF_PAGES:
        raise ValueError(f"Nombre de pages invalide ({pages}, maximum {_MAX_CV_PDF_PAGES}).")

    text = extract_text_from_pdf_bytes(pdf_bytes)
    return pages, text[:_MAX_SAVED_TEXT_CHARS]


def _extract_cv_profile_preview(extracted_text: str) -> dict[str, Any] | None:
    """Extract normalized candidate fields, skills, preset, and resolved city zone from CV text."""
    if len(extracted_text.strip()) < 25:
        return None
    try:
        parsed = parse_cv_to_profile_draft(raw_text=extracted_text)
    except ValueError:
        return None
    draft = dict(parsed.get("draft") or {})
    cand = {
        str(k): str(v).strip()
        for k, v in (draft.get("candidate") or {}).items()
        if str(v or "").strip()
    }
    skills = [str(s).strip() for s in (draft.get("owned_skills") or ()) if str(s).strip()]
    preset_id = str(draft.get("preset_id") or "").strip() if skills else ""
    zone: dict[str, Any] | None = None
    home_city = str(cand.get("home") or "").strip()
    if home_city:
        from career_copilot.geo.cities import lookup_city

        matched = lookup_city(home_city)
        if matched is not None:
            zone = {
                "name": str(matched.get("name") or home_city),
                "lat": float(matched.get("lat") or 0.0),
                "lon": float(matched.get("lon") or 0.0),
                "km": 30,
                "department": str(matched.get("department") or ""),
                "insee": str(matched.get("insee") or ""),
            }
    if not cand and not skills and zone is None and not preset_id:
        return None
    return {
        "candidate": cand,
        "owned_skills": skills,
        "preset_id": preset_id,
        "zone": zone,
    }


def _auto_fill_missing_profile_fields(
    profile_path: Path,
    extracted_preview: dict[str, Any] | None,
) -> bool:
    """Fill ONLY missing identity/contact/skills fields from extracted CV draft without clobbering."""
    if not extracted_preview:
        return False
    existing = load_profile(profile_path)
    cur_cand = dict(existing.candidate or {})

    cand_patch: dict[str, Any] = {}
    for key, val in (extracted_preview.get("candidate") or {}).items():
        if val and not str(cur_cand.get(key) or "").strip():
            cand_patch[key] = val

    # Never inherit the unconfigured default IT preset skills on a brand-new profile
    existing_skills = list(existing.owned_skills or ()) if existing.configured else []
    extracted_skills = list(extracted_preview.get("owned_skills") or ())
    new_skills = [s for s in extracted_skills if s not in existing_skills]
    patch: dict[str, Any] = {}
    if cand_patch:
        patch["candidate"] = cand_patch
    if new_skills or not existing.configured:
        patch["skills"] = {"owned": [*existing_skills, *new_skills]}
    if not existing.configured:
        if extracted_skills and extracted_preview.get("preset_id"):
            patch["preset"] = extracted_preview["preset_id"]
        patch["preferences"] = {"min_score": 45}
        if isinstance(extracted_preview.get("zone"), dict):
            patch["zones"] = [dict(extracted_preview["zone"])]
        # Never mark a blank profile as configured with fallback IT preset or Paris/Lyon/Bordeaux zones
        if "zones" not in patch or "preset" not in patch:
            return False
    if not patch:
        return False
    save_profile_payload(patch, path=profile_path)
    return True


def save_uploaded_cv(
    data_dir: Path,
    category: str,
    *,
    pdf_bytes: bytes | None = None,
    pdf_base64: str = "",
    filename: str = "",
    auto_fill_profile: bool = False,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and store a user's master PDF CV privately (`0600`) for ``category``."""
    cat = normalize_cv_category(category)
    raw = pdf_bytes
    if raw is None:
        if not pdf_base64.strip():
            raise ValueError("Fichier PDF vide.")
        try:
            payload_b64 = pdf_base64.split(",", 1)[-1].strip()
            raw = base64.b64decode(payload_b64, validate=False)
        except (binascii.Error, TypeError, ValueError) as exc:
            raise ValueError("Encodage base64 du PDF invalide.") from exc

    pages, extracted_text = _inspect_pdf_bytes(raw)
    vdir = _vault_dir(data_dir)
    ensure_private_directory(vdir, trusted_root=data_dir)

    pdf_path = vdir / f"{cat}.pdf"
    txt_path = vdir / f"{cat}.txt"
    if pdf_path.is_symlink() or txt_path.is_symlink():
        raise ValueError("Lien symbolique interdit dans le coffre CV.")

    write_private_bytes(pdf_path, raw, trusted_root=data_dir)
    write_private_text(txt_path, extracted_text, trusted_root=data_dir)

    safe_name = _safe_download_name(filename, cat)
    entry: dict[str, Any] = {
        "category": cat,
        "label": CV_CATEGORY_LABELS[cat],
        "uploaded": True,
        "filename": safe_name,
        "size_bytes": len(raw),
        "pages": pages,
        "text_chars": len(extracted_text),
        "text_readable": len(extracted_text) >= _MIN_READABLE_CHARS,
        "uploaded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    manifest = _read_manifest(data_dir)
    manifest[cat] = entry
    _write_manifest(data_dir, manifest)

    extracted_draft = (
        _extract_cv_profile_preview(extracted_text)
        if auto_fill_profile and extracted_text
        else None
    )
    profile_updated = False
    if auto_fill_profile and profile_path is not None and extracted_draft is not None:
        profile_updated = _auto_fill_missing_profile_fields(profile_path, extracted_draft)

    return {**entry, "profile_updated": profile_updated, "extracted_draft": extracted_draft}


def list_uploaded_cvs(data_dir: Path) -> list[dict[str, Any]]:
    """Return status metadata for all 3 CV slots (`stage`, `alternance`, `job`)."""
    vdir = _vault_dir(data_dir)
    manifest = _read_manifest(data_dir)
    out: list[dict[str, Any]] = []
    for cat in CV_CATEGORIES:
        pdf_path = vdir / f"{cat}.pdf"
        exists = pdf_path.is_file() and not pdf_path.is_symlink()
        meta = manifest.get(cat) if exists else None
        if exists:
            out.append(
                {
                    "category": cat,
                    "label": CV_CATEGORY_LABELS[cat],
                    "uploaded": True,
                    "filename": str((meta or {}).get("filename") or f"CV-{cat}.pdf"),
                    "size_bytes": int((meta or {}).get("size_bytes") or pdf_path.stat().st_size),
                    "pages": int((meta or {}).get("pages") or 1),
                    "text_chars": int((meta or {}).get("text_chars") or 0),
                    "text_readable": bool((meta or {}).get("text_readable", True)),
                    "uploaded_at": str((meta or {}).get("uploaded_at") or ""),
                }
            )
        else:
            out.append(
                {
                    "category": cat,
                    "label": CV_CATEGORY_LABELS[cat],
                    "uploaded": False,
                    "filename": "",
                    "size_bytes": 0,
                    "pages": 0,
                    "text_chars": 0,
                    "text_readable": False,
                    "uploaded_at": "",
                }
            )
    return out


def delete_uploaded_cv(data_dir: Path, category: str) -> bool:
    """Remove an uploaded CV PDF + extracted text cache for ``category``."""
    cat = normalize_cv_category(category)
    vdir = _vault_dir(data_dir)
    removed = False
    for suffix in (".pdf", ".txt"):
        target = vdir / f"{cat}{suffix}"
        if target.is_file() and not target.is_symlink():
            target.unlink(missing_ok=True)
            removed = True
    manifest = _read_manifest(data_dir)
    if cat in manifest:
        manifest.pop(cat, None)
        _write_manifest(data_dir, manifest)
        removed = True
    return removed


def get_uploaded_cv_bytes(data_dir: Path, category: str) -> tuple[bytes, str] | None:
    """Read stored PDF bytes and clean download filename for ``category``."""
    cat = normalize_cv_category(category)
    pdf_path = _vault_dir(data_dir) / f"{cat}.pdf"
    if not pdf_path.is_file() or pdf_path.is_symlink():
        return None
    manifest = _read_manifest(data_dir)
    fname = str((manifest.get(cat) or {}).get("filename") or f"CV-{cat}.pdf")
    return pdf_path.read_bytes(), fname


def resolve_cv_for_offer(
    data_dir: Path,
    offer: Any,
    *,
    preferred_category: str | None = None,
) -> tuple[str, Path, str] | None:
    """Pick the best uploaded CV PDF for ``offer`` (`preferred` -> offer category -> fallback)."""
    vdir = _vault_dir(data_dir)
    manifest = _read_manifest(data_dir)
    order: list[str] = []
    if preferred_category:
        order.append(normalize_cv_category(preferred_category))
    detected = resolve_offer_cv_category(offer)
    if detected not in order:
        order.append(detected)
    for fallback in CV_CATEGORIES:
        if fallback not in order:
            order.append(fallback)
    for cat in order:
        pdf_path = vdir / f"{cat}.pdf"
        if pdf_path.is_file() and not pdf_path.is_symlink():
            fname = str((manifest.get(cat) or {}).get("filename") or f"CV-{cat}.pdf")
            return cat, pdf_path, fname
    return None


def read_cv_text_for_offer(
    data_dir: Path,
    offer: Any,
    *,
    preferred_category: str | None = None,
) -> str:
    """Return cached extracted text of the uploaded CV matching ``offer`` (or empty string)."""
    resolved = resolve_cv_for_offer(data_dir, offer, preferred_category=preferred_category)
    if resolved is None:
        return ""
    cat, _pdf_path, _fname = resolved
    txt_path = _vault_dir(data_dir) / f"{cat}.txt"
    if not txt_path.is_file() or txt_path.is_symlink():
        return ""
    try:
        return txt_path.read_text(encoding="utf-8", errors="ignore").strip()[:_MAX_SAVED_TEXT_CHARS]
    except OSError:
        return ""


def render_uploaded_cv_preview_png(data_dir: Path, category: str) -> tuple[bytes, int] | None:
    """Render page 1 of an uploaded PDF to PNG via ``pdftoppm`` (CSP-safe preview)."""
    cat = normalize_cv_category(category)
    pdf_path = _vault_dir(data_dir) / f"{cat}.pdf"
    if not pdf_path.is_file() or pdf_path.is_symlink():
        return None
    pdftoppm_bin = shutil.which("pdftoppm")
    if not pdftoppm_bin:
        return None
    try:
        res = subprocess.run(  # noqa: S603
            [pdftoppm_bin, "-png", "-r", "130", "-f", "1", "-l", "1", str(pdf_path)],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if res.returncode != 0 or not res.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    manifest = _read_manifest(data_dir)
    pages = int((manifest.get(cat) or {}).get("pages") or 1)
    return res.stdout, pages


__all__ = [
    "CV_CATEGORIES",
    "CV_CATEGORY_LABELS",
    "MIN_READABLE_CV_CHARS",
    "delete_uploaded_cv",
    "get_uploaded_cv_bytes",
    "list_uploaded_cvs",
    "normalize_cv_category",
    "read_cv_text_for_offer",
    "render_uploaded_cv_preview_png",
    "resolve_cv_for_offer",
    "resolve_offer_cv_category",
    "save_uploaded_cv",
]
