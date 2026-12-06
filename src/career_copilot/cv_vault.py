"""Local `0600` uploaded multi-CV PDF vault (`stage`, `alternance`, `job`)."""

from __future__ import annotations

import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.cv_vault_pdf import (
    MAX_SAVED_TEXT_CHARS,
    MIN_READABLE_CV_CHARS,
    apply_cv_auto_fill,
    decode_pdf_payload,
    inspect_pdf_bytes,
    render_pdf_preview_png,
)
from career_copilot.cv_vault_store import (
    CV_CATEGORIES,
    CV_CATEGORY_LABELS,
    MAX_TOTAL_CVS,
    VAULT_LOCK,
    empty_cv_slot,
    normalize_cv_category,
    normalize_cv_id,
    normalize_cv_name,
    read_vault_items,
    resolve_offer_cv_category,
    safe_download_name,
    safe_vault_file,
    select_best_cv_entry,
    unlink_stem_files,
    write_cv_files,
    write_vault_manifest,
)

_safe_download_name = safe_download_name
_unlink_stem_files = unlink_stem_files
_write_cv_files = write_cv_files


def _public_item(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k != "storage_stem"}


def _new_entry(
    *,
    cv_id: str,
    cat: str,
    display_name: str,
    is_default: bool,
    safe_name: str,
    raw: bytes,
    pages: int,
    extracted_text: str,
) -> dict[str, Any]:
    return {
        "id": cv_id,
        "category": cat,
        "label": CV_CATEGORY_LABELS[cat],
        "name": display_name,
        "is_default": is_default,
        "uploaded": True,
        "filename": safe_name,
        "storage_stem": cv_id,
        "size_bytes": len(raw),
        "pages": pages,
        "text_chars": len(extracted_text),
        "text_readable": len(extracted_text) >= MIN_READABLE_CV_CHARS,
        "uploaded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _next_cv_id(items: list[dict[str, Any]]) -> str:
    existing_ids = {it["id"] for it in items}
    cv_id = f"cv_{secrets.token_hex(4)}"
    while cv_id in existing_ids:
        cv_id = f"cv_{secrets.token_hex(4)}"
    return cv_id


def create_uploaded_cv(
    data_dir: Path,
    *,
    category: str,
    name: str = "",
    is_default: bool = False,
    pdf_bytes: bytes | None = None,
    pdf_base64: str = "",
    filename: str = "",
    auto_fill_profile: bool = False,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and add a new named PDF CV to the private `0600` vault (max 20 total)."""
    cat = normalize_cv_category(category)
    raw = decode_pdf_payload(pdf_bytes, pdf_base64)
    pages, extracted_text = inspect_pdf_bytes(raw)
    safe_name = safe_download_name(filename, cat)
    display_name = normalize_cv_name(name, filename, cat)

    with VAULT_LOCK:
        items = read_vault_items(data_dir)
        if len(items) >= MAX_TOTAL_CVS:
            raise ValueError(f"Limite atteinte ({MAX_TOTAL_CVS} CV maximum dans le coffre).")
        cv_id = _next_cv_id(items)
        _write_cv_files(data_dir, cv_id, raw, extracted_text)
        has_cat_default = any(it["category"] == cat and it["is_default"] for it in items)
        make_default = bool(is_default or not has_cat_default)
        items.append(
            _new_entry(
                cv_id=cv_id,
                cat=cat,
                display_name=display_name,
                is_default=make_default,
                safe_name=safe_name,
                raw=raw,
                pages=pages,
                extracted_text=extracted_text,
            )
        )
        saved_items = write_vault_manifest(
            data_dir, items, preferred_default_id=cv_id if make_default else None
        )
        stored = next(it for it in saved_items if it["id"] == cv_id)

    profile_updated, extracted_draft = apply_cv_auto_fill(
        extracted_text, auto_fill_profile, profile_path, category=cat
    )
    return {
        **_public_item(stored),
        "profile_updated": profile_updated,
        "extracted_draft": extracted_draft,
    }


def save_uploaded_cv(
    data_dir: Path,
    category: str,
    *,
    name: str = "",
    pdf_bytes: bytes | None = None,
    pdf_base64: str = "",
    filename: str = "",
    auto_fill_profile: bool = False,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    """Legacy `PUT /api/v1/cvs/{category}`: replace the default CV for `category` or create one."""
    cat = normalize_cv_category(category)
    raw = decode_pdf_payload(pdf_bytes, pdf_base64)
    pages, extracted_text = inspect_pdf_bytes(raw)
    safe_name = safe_download_name(filename, cat)

    with VAULT_LOCK:
        items = read_vault_items(data_dir)
        target = next((it for it in items if it["category"] == cat and it["is_default"]), None)
        if target is None:
            if len(items) >= MAX_TOTAL_CVS:
                raise ValueError(f"Limite atteinte ({MAX_TOTAL_CVS} CV maximum dans le coffre).")
            cv_id = _next_cv_id(items)
            _write_cv_files(data_dir, cv_id, raw, extracted_text)
            items.append(
                _new_entry(
                    cv_id=cv_id,
                    cat=cat,
                    display_name=normalize_cv_name(name, filename, cat),
                    is_default=True,
                    safe_name=safe_name,
                    raw=raw,
                    pages=pages,
                    extracted_text=extracted_text,
                )
            )
            saved_items = write_vault_manifest(data_dir, items, preferred_default_id=cv_id)
            stored = next(it for it in saved_items if it["id"] == cv_id)
        else:
            _write_cv_files(data_dir, target["storage_stem"], raw, extracted_text)
            target.update(
                {
                    "name": normalize_cv_name(name or target["name"], filename, cat),
                    "filename": safe_name,
                    "size_bytes": len(raw),
                    "pages": pages,
                    "text_chars": len(extracted_text),
                    "text_readable": len(extracted_text) >= MIN_READABLE_CV_CHARS,
                    "uploaded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                }
            )
            saved_items = write_vault_manifest(data_dir, items, preferred_default_id=target["id"])
            stored = next(it for it in saved_items if it["id"] == target["id"])

    profile_updated, extracted_draft = apply_cv_auto_fill(
        extracted_text, auto_fill_profile, profile_path, category=cat
    )
    return {
        **_public_item(stored),
        "profile_updated": profile_updated,
        "extracted_draft": extracted_draft,
    }


def update_uploaded_cv(
    data_dir: Path,
    cv_id: str,
    *,
    name: str | None = None,
    category: str | None = None,
    is_default: bool | None = None,
) -> dict[str, Any] | None:
    """Rename, re-categorize, or promote an uploaded CV in `cvs/manifest.json`."""
    cid = normalize_cv_id(cv_id)
    with VAULT_LOCK:
        items = read_vault_items(data_dir)
        target = next((it for it in items if it["id"] == cid), None)
        if target is None:
            return None
        old_cat = target["category"]
        new_cat = normalize_cv_category(category) if category is not None else old_cat
        target["category"] = new_cat
        target["label"] = CV_CATEGORY_LABELS[new_cat]
        if name is not None:
            target["name"] = normalize_cv_name(name, target["filename"], new_cat)
        if is_default is not None:
            target["is_default"] = bool(is_default)
        elif new_cat != old_cat:
            target["is_default"] = False
        saved_items = write_vault_manifest(
            data_dir, items, preferred_default_id=cid if is_default else None
        )
        return _public_item(next(it for it in saved_items if it["id"] == cid))


def delete_uploaded_cv_by_id(data_dir: Path, cv_id: str) -> tuple[bool, str]:
    """Delete a specific uploaded CV by `cv_id` and auto-promote next default if needed."""
    cid = normalize_cv_id(cv_id)
    with VAULT_LOCK:
        items = read_vault_items(data_dir)
        target = next((it for it in items if it["id"] == cid), None)
        if target is None:
            return False, ""
        cat = target["category"]
        _unlink_stem_files(data_dir, target["storage_stem"])
        write_vault_manifest(data_dir, [it for it in items if it["id"] != cid])
        return True, cat


def delete_uploaded_cv(data_dir: Path, category: str) -> bool:
    """Legacy delete: remove the default uploaded CV for `category`."""
    cat = normalize_cv_category(category)
    with VAULT_LOCK:
        items = read_vault_items(data_dir)
        target = next((it for it in items if it["category"] == cat and it["is_default"]), None)
        if target is None:
            if any(it["storage_stem"] == cat for it in items):
                return False
            return _unlink_stem_files(data_dir, cat)
        _unlink_stem_files(data_dir, target["storage_stem"])
        write_vault_manifest(data_dir, [it for it in items if it["id"] != target["id"]])
        return True


def list_cv_items(data_dir: Path) -> list[dict[str, Any]]:
    """Return all uploaded named CVs sorted by category order, default first."""
    items = read_vault_items(data_dir)
    cat_rank = {cat: idx for idx, cat in enumerate(CV_CATEGORIES)}
    ordered = sorted(
        items,
        key=lambda it: (cat_rank.get(it["category"], 99), 0 if it["is_default"] else 1),
    )
    return [_public_item(it) for it in ordered]


def list_uploaded_cvs(data_dir: Path) -> list[dict[str, Any]]:
    """Legacy 3-slot summary (`stage`, `alternance`, `job`) reflecting each category default."""
    items = read_vault_items(data_dir)
    out: list[dict[str, Any]] = []
    for cat in CV_CATEGORIES:
        entry = next((it for it in items if it["category"] == cat and it["is_default"]), None)
        out.append(_public_item(entry) if entry is not None else empty_cv_slot(cat))
    return out


def _read_entry_pdf(data_dir: Path, entry: dict[str, Any] | None) -> tuple[bytes, str] | None:
    if entry is None:
        return None
    pdf_path = safe_vault_file(data_dir, entry["storage_stem"], ".pdf")
    if pdf_path is None:
        return None
    try:
        return pdf_path.read_bytes(), entry["filename"]
    except FileNotFoundError:
        return None


def get_uploaded_cv_bytes_by_id(data_dir: Path, cv_id: str) -> tuple[bytes, str] | None:
    """Read stored PDF bytes and download filename for a specific `cv_id`."""
    cid = normalize_cv_id(cv_id)
    with VAULT_LOCK:
        entry = next((it for it in read_vault_items(data_dir) if it["id"] == cid), None)
        return _read_entry_pdf(data_dir, entry)


def get_uploaded_cv_bytes(data_dir: Path, category: str) -> tuple[bytes, str] | None:
    """Read stored PDF bytes and download filename for the default CV of `category`."""
    cat = normalize_cv_category(category)
    with VAULT_LOCK:
        entry = next(
            (it for it in read_vault_items(data_dir) if it["category"] == cat and it["is_default"]),
            None,
        )
        return _read_entry_pdf(data_dir, entry)


def resolve_cv_entry_for_offer(
    data_dir: Path,
    offer: Any,
    *,
    preferred_cv_id: str | None = None,
    preferred_category: str | None = None,
) -> dict[str, Any] | None:
    """Resolve the best CV entry (with `pdf_path`) for `offer`."""
    chosen = select_best_cv_entry(
        data_dir,
        read_vault_items(data_dir),
        offer,
        preferred_cv_id=preferred_cv_id,
        preferred_category=preferred_category,
    )
    if chosen is None:
        return None
    pdf_path = safe_vault_file(data_dir, chosen["storage_stem"], ".pdf")
    return {**chosen, "pdf_path": pdf_path} if pdf_path is not None else None


def resolve_cv_for_offer(
    data_dir: Path,
    offer: Any,
    *,
    preferred_cv_id: str | None = None,
    preferred_category: str | None = None,
) -> tuple[str, Path, str] | None:
    """Pick the best uploaded CV PDF for `offer` -> `(category, pdf_path, filename)`."""
    entry = resolve_cv_entry_for_offer(
        data_dir, offer, preferred_cv_id=preferred_cv_id, preferred_category=preferred_category
    )
    if entry is None:
        return None
    return str(entry["category"]), Path(entry["pdf_path"]), str(entry["filename"])


def read_cv_text_for_offer(
    data_dir: Path,
    offer: Any,
    *,
    preferred_cv_id: str | None = None,
    preferred_category: str | None = None,
) -> str:
    """Return cached extracted text of the uploaded CV matching `offer` (or empty string)."""
    entry = resolve_cv_entry_for_offer(
        data_dir, offer, preferred_cv_id=preferred_cv_id, preferred_category=preferred_category
    )
    if entry is None:
        return ""
    txt_path = safe_vault_file(data_dir, str(entry["storage_stem"]), ".txt")
    if txt_path is None:
        return ""
    try:
        return txt_path.read_text(encoding="utf-8", errors="ignore").strip()[:MAX_SAVED_TEXT_CHARS]
    except OSError:
        return ""


def _render_entry_preview(data_dir: Path, entry: dict[str, Any] | None) -> tuple[bytes, int] | None:
    if entry is None:
        return None
    pdf_path = safe_vault_file(data_dir, entry["storage_stem"], ".pdf")
    return render_pdf_preview_png(pdf_path, int(entry.get("pages") or 1)) if pdf_path else None


def render_uploaded_cv_preview_png_by_id(data_dir: Path, cv_id: str) -> tuple[bytes, int] | None:
    """Render page 1 of a specific CV PDF to PNG via `pdftoppm`."""
    cid = normalize_cv_id(cv_id)
    entry = next((it for it in read_vault_items(data_dir) if it["id"] == cid), None)
    return _render_entry_preview(data_dir, entry)


def render_uploaded_cv_preview_png(data_dir: Path, category: str) -> tuple[bytes, int] | None:
    """Render page 1 of the default CV PDF for `category` to PNG via `pdftoppm`."""
    cat = normalize_cv_category(category)
    entry = next(
        (it for it in read_vault_items(data_dir) if it["category"] == cat and it["is_default"]),
        None,
    )
    return _render_entry_preview(data_dir, entry)


__all__ = [
    "CV_CATEGORIES",
    "CV_CATEGORY_LABELS",
    "MAX_TOTAL_CVS",
    "MIN_READABLE_CV_CHARS",
    "create_uploaded_cv",
    "delete_uploaded_cv",
    "delete_uploaded_cv_by_id",
    "get_uploaded_cv_bytes",
    "get_uploaded_cv_bytes_by_id",
    "list_cv_items",
    "list_uploaded_cvs",
    "normalize_cv_category",
    "normalize_cv_id",
    "read_cv_text_for_offer",
    "render_uploaded_cv_preview_png",
    "render_uploaded_cv_preview_png_by_id",
    "resolve_cv_entry_for_offer",
    "resolve_cv_for_offer",
    "resolve_offer_cv_category",
    "save_uploaded_cv",
    "update_uploaded_cv",
]
