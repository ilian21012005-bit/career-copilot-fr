"""In-memory PNG preview renderer (144 DPI) backed by Typst templates and bundled fonts."""

from __future__ import annotations

import copy
from datetime import date
from pathlib import Path
from typing import Any

from career_copilot.cv.payload import build_cv_payload
from career_copilot.cv.typst_engine import (
    _CV_TEMPLATES_DIR,
    _LETTERS_TEMPLATES_DIR,
    _is_sparse_payload,
    _trim_payload_step,
    _typst_compile_raw,
    build_letter_payload,
    resolve_cv_template,
)

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def render_typst_png_pages(
    template_path: Path,
    payload: dict[str, Any],
    *,
    root_dir: Path,
    ppi: float = 144.0,
) -> list[bytes]:
    """Compile a jailed Typst template into validated in-memory PNG page byte buffers."""
    raw = _typst_compile_raw(template_path, payload, root_dir=root_dir, fmt="png", ppi=ppi)
    pages_raw = list(raw) if isinstance(raw, list) else [raw]
    pages: list[bytes] = []
    for item in pages_raw:
        buf = bytes(item)
        if not buf.startswith(_PNG_MAGIC):
            raise RuntimeError("La compilation Typst n'a pas produit une image PNG valide.")
        pages.append(buf)
    if not pages:
        raise RuntimeError("Aucune page PNG générée par Typst.")
    return pages


def render_cv_preview_png(
    offer: Any,
    *,
    cfg: Any,
    get_preset_fn: Any,
    default_start_date: date,
    default_end_date: date,
    default_weeks: int,
    template: str | None = None,
    cv_overrides: dict[str, Any] | None = None,
    ppi: float = 144.0,
) -> tuple[bytes, int, str]:
    """Render first-page PNG of a 1-page-fitted CV in memory, returning ``(png_bytes, pages, tpl_id)``."""
    tpl_id = resolve_cv_template(template)
    tpl_path = _CV_TEMPLATES_DIR / f"{tpl_id}.typ"
    payload, track_key = build_cv_payload(
        offer,
        cfg,
        get_preset_fn,
        default_start_date,
        default_end_date,
        default_weeks,
        density="standard",
        cv_overrides=cv_overrides,
    )
    pages = render_typst_png_pages(tpl_path, payload, root_dir=_CV_TEMPLATES_DIR, ppi=ppi)
    if len(pages) == 1 and _is_sparse_payload(payload):
        exp_payload = copy.deepcopy(payload)
        exp_payload["density"] = "expanded"
        exp_pages = render_typst_png_pages(
            tpl_path, exp_payload, root_dir=_CV_TEMPLATES_DIR, ppi=ppi
        )
        if len(exp_pages) == 1:
            return exp_pages[0], 1, tpl_id

    if len(pages) != 1:
        tight_payload, _ = build_cv_payload(
            offer,
            cfg,
            get_preset_fn,
            default_start_date,
            default_end_date,
            default_weeks,
            track=track_key,
            density="tight",
            cv_overrides=cv_overrides,
        )
        pages = render_typst_png_pages(tpl_path, tight_payload, root_dir=_CV_TEMPLATES_DIR, ppi=ppi)
        for step in range(1, 8):
            if len(pages) == 1:
                break
            if not _trim_payload_step(tight_payload, step):
                continue
            pages = render_typst_png_pages(
                tpl_path, tight_payload, root_dir=_CV_TEMPLATES_DIR, ppi=ppi
            )
    return pages[0], len(pages), tpl_id


def render_letter_preview_png(
    *,
    candidate_name: str,
    header_lines: list[str],
    recipient: str,
    dateline: str,
    subject: str,
    letter_text: str,
    template: str | None = None,
    ppi: float = 144.0,
) -> tuple[bytes, int, str]:
    """Render first-page PNG of a 1-page-fitted French cover letter in memory."""
    tpl_path = _LETTERS_TEMPLATES_DIR / "letter_fr.typ"
    payload = build_letter_payload(
        candidate_name=candidate_name,
        header_lines=header_lines,
        recipient=recipient,
        dateline=dateline,
        subject=subject,
        letter_text=letter_text,
        signature=candidate_name,
        template=template,
        density="standard",
    )
    pages = render_typst_png_pages(tpl_path, payload, root_dir=_LETTERS_TEMPLATES_DIR, ppi=ppi)
    if len(pages) > 1:
        compact_payload = {**payload, "density": "compact"}
        pages = render_typst_png_pages(
            tpl_path, compact_payload, root_dir=_LETTERS_TEMPLATES_DIR, ppi=ppi
        )
    return pages[0], len(pages), str(payload["template"])


__all__ = ["render_cv_preview_png", "render_letter_preview_png", "render_typst_png_pages"]
