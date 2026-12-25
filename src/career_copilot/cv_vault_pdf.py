"""PDF inspection, PNG preview rendering, and non-destructive profile auto-fill for CV vault."""

from __future__ import annotations

import base64
import binascii
import importlib
import io
import shutil
import subprocess
from pathlib import Path
from typing import Any

from career_copilot.profile import load_profile, save_profile_payload
from career_copilot.sources.cv_parser import extract_text_from_pdf_bytes, parse_cv_to_profile_draft

MAX_CV_PDF_BYTES = 5 * 1024 * 1024
MAX_CV_PDF_PAGES = 15
MIN_READABLE_CV_CHARS = 120
MAX_SAVED_TEXT_CHARS = 8_000


def decode_pdf_payload(pdf_bytes: bytes | None, pdf_base64: str) -> bytes:
    """Decode a raw or base64 PDF upload payload."""
    if pdf_bytes is not None:
        return pdf_bytes
    if not pdf_base64.strip():
        raise ValueError("Fichier PDF vide.")
    try:
        payload_b64 = pdf_base64.split(",", 1)[-1].strip()
        return base64.b64decode(payload_b64, validate=False)
    except (binascii.Error, TypeError, ValueError) as exc:
        raise ValueError("Encodage base64 du PDF invalide.") from exc


def inspect_pdf_bytes(pdf_bytes: bytes) -> tuple[int, str]:
    """Validate PDF header, size, encryption, and page count; return ``(pages, text)``."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Le fichier envoyé n'est pas un PDF valide.")
    if len(pdf_bytes) > MAX_CV_PDF_BYTES:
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
    if pages < 1 or pages > MAX_CV_PDF_PAGES:
        raise ValueError(f"Nombre de pages invalide ({pages}, maximum {MAX_CV_PDF_PAGES}).")

    text = extract_text_from_pdf_bytes(pdf_bytes)
    return pages, text[:MAX_SAVED_TEXT_CHARS]


def extract_cv_profile_preview(extracted_text: str) -> dict[str, Any] | None:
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
    preset_id = str(draft.get("preset_id") or "").strip() if skills else "general_custom"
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
    return {"candidate": cand, "owned_skills": skills, "preset_id": preset_id, "zone": zone}


def auto_fill_missing_profile_fields(
    profile_path: Path,
    extracted_preview: dict[str, Any] | None,
    *,
    category: str = "",
) -> bool:
    """Fill ONLY missing identity/contact/skills fields from extracted CV draft without clobbering."""
    if not extracted_preview:
        return False
    existing = load_profile(profile_path)
    cur_cand = dict(existing.candidate or {})
    cand_patch = {
        key: val
        for key, val in (extracted_preview.get("candidate") or {}).items()
        if val and not str(cur_cand.get(key) or "").strip()
    }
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
        elif category == "job":
            patch["preset"] = "student_job_only"
        elif extracted_preview.get("preset_id"):
            patch["preset"] = extracted_preview["preset_id"]
        else:
            patch["preset"] = "general_custom"
        if category in {"stage", "alternance", "job"}:
            patch["contracts"] = [category]
        patch["preferences"] = {"min_score": 45}
        if isinstance(extracted_preview.get("zone"), dict):
            patch["zones"] = [dict(extracted_preview["zone"])]
        if "zones" not in patch or "preset" not in patch:
            return False
    if not patch:
        return False
    save_profile_payload(patch, path=profile_path)
    return True


def apply_cv_auto_fill(
    extracted_text: str,
    auto_fill_profile: bool,
    profile_path: Path | None,
    *,
    category: str = "",
) -> tuple[bool, dict[str, Any] | None]:
    """Extract preview draft and optionally auto-fill missing fields in `profile_path`."""
    extracted_draft = (
        extract_cv_profile_preview(extracted_text) if auto_fill_profile and extracted_text else None
    )
    profile_updated = False
    if auto_fill_profile and profile_path is not None and extracted_draft is not None:
        profile_updated = auto_fill_missing_profile_fields(
            profile_path, extracted_draft, category=category
        )
    return profile_updated, extracted_draft


_MAX_PREVIEW_EDGE_PX = 2400
_MAX_PREVIEW_PNG_BYTES = 10 * 1024 * 1024


def _render_png_pypdfium2(pdf_path: Path) -> bytes | None:
    try:
        import importlib
        import io

        pdfium = importlib.import_module("pypdfium2")
    except ImportError:
        return None
    try:
        doc = pdfium.PdfDocument(str(pdf_path))
        if len(doc) == 0:
            return None
        page = doc[0]
        scale = 130 / 72
        size_fn = getattr(page, "get_size", None)
        if callable(size_fn):
            width_pt, height_pt = size_fn()
            max_dim = max(float(width_pt or 0.0), float(height_pt or 0.0))
            if max_dim > 0.0 and max_dim * scale > _MAX_PREVIEW_EDGE_PX:
                scale = _MAX_PREVIEW_EDGE_PX / max_dim
        bitmap = page.render(scale=scale)
        pil_img = bitmap.to_pil()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        data = buf.getvalue()
        if len(data) > _MAX_PREVIEW_PNG_BYTES:
            return None
        return data if data.startswith(b"\x89PNG\r\n\x1a\n") else None
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return None


def render_pdf_preview_png(pdf_path: Path, pages: int) -> tuple[bytes, int] | None:
    """Render page 1 of `pdf_path` as PNG bytes via `pypdfium2` or `pdftoppm`."""
    pypdfium_png = _render_png_pypdfium2(pdf_path)
    if pypdfium_png is not None:
        return pypdfium_png, max(1, pages)
    pdftoppm_bin = shutil.which("pdftoppm")
    if not pdftoppm_bin:
        return None
    try:
        res = subprocess.run(  # noqa: S603
            [
                pdftoppm_bin,
                "-png",
                "-r",
                "130",
                "-scale-to",
                str(_MAX_PREVIEW_EDGE_PX),
                "-f",
                "1",
                "-l",
                "1",
                "--",
                str(pdf_path),
            ],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if (
        res.returncode != 0
        or len(res.stdout) > _MAX_PREVIEW_PNG_BYTES
        or not res.stdout.startswith(b"\x89PNG\r\n\x1a\n")
    ):
        return None
    return res.stdout, max(1, pages)
