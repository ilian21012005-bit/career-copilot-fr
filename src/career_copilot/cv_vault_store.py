"""Storage, v1/v2 manifest compatibility, and deterministic keyword matching for the CV vault."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from career_copilot.fs_privacy import (
    ensure_private_directory,
    write_private_bytes,
    write_private_text,
)
from career_copilot.letters.text_utils import fold
from career_copilot.scoring.job_filters import matches_job_title
from career_copilot.scoring.tracks import (
    has_job_contract_keyword,
    is_alternance_text,
    is_explicit_job_contract,
    is_stage_text,
)

CV_CATEGORIES: tuple[str, ...] = ("stage", "alternance", "job")
CV_CATEGORY_LABELS: dict[str, str] = {
    "stage": "CV Stage",
    "alternance": "CV Alternance",
    "job": "CV Job étudiant",
}
MAX_TOTAL_CVS = 20
_CVS_DIRNAME = "cvs"
_MANIFEST_FILENAME = "manifest.json"
_MAX_CV_NAME_LEN = 80
_MAX_MATCH_TEXT_CHARS = 8_000
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CV_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")
_STEM_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_TOKEN_RE = re.compile(r"[a-z0-9+#./]{2,}")
_SHORT_TECH_TOKENS: frozenset[str] = frozenset(
    {"ia", "ai", "rh", "hr", "it", "bi", "ux", "ui", "qa", "js", "ts", "go", "ci", "cd", "c#"}
)
_JOB_CONTRACT_MARKERS: frozenset[str] = frozenset(
    {"job_etudiant", "job", "student_job", "cdi", "cdd", "temps_partiel", "saisonnier", "interim"}
)
_CV_STOPWORDS: frozenset[str] = (
    frozenset({"les", "des", "une", "pour", "avec", "dans", "sur", "par", "aux", "est", "sont"})
    | frozenset({"stage", "alternance", "job", "etudiant", "poste", "offre", "mission", "missions"})
    | frozenset({"profil", "entreprise", "equipe", "experience", "experiences", "formation"})
    | frozenset({"diplome", "master", "licence", "bachelor", "ecole", "universite", "projet"})
    | frozenset({"projets", "client", "clients", "gestion", "autonomie", "france", "paris"})
    | frozenset({"lyon", "bordeaux", "cdi", "cdd", "the", "and", "for", "with", "from", "you"})
    | frozenset({"your", "our", "are", "this", "that"})
)
VAULT_LOCK = threading.RLock()


def normalize_cv_category(category: str | None) -> str:
    """Validate and normalize a CV vault category (`stage`, `alternance`, or `job`)."""
    clean = fold(str(category or "")).strip()
    if clean in {"job_etudiant", "job etudiant", "student_job"}:
        clean = "job"
    if clean not in CV_CATEGORIES:
        raise ValueError("Catégorie de CV invalide (attendu : stage, alternance ou job).")
    return clean


def normalize_cv_id(cv_id: str | None) -> str:
    """Strictly validate a CV identifier (anti-traversal & safe URL/storage slug)."""
    clean = str(cv_id or "").strip().lower()
    if not _CV_ID_RE.fullmatch(clean):
        raise ValueError("Identifiant de CV invalide.")
    return clean


def normalize_cv_name(raw_name: str | None, fallback_filename: str, category: str) -> str:
    """Sanitize a user-provided display label for a CV (max 80 chars, no control chars)."""
    text = _CTRL_CHARS_RE.sub(" ", str(raw_name or "")).strip()
    text = " ".join(text.split())
    if not text and fallback_filename:
        stem = Path(str(fallback_filename).replace("\\", "/")).stem
        stem = _CTRL_CHARS_RE.sub(" ", stem).replace("_", " ").replace("-", " ")
        text = " ".join(stem.split())
    if not text:
        text = CV_CATEGORY_LABELS.get(category, "Mon CV")
    return text[:_MAX_CV_NAME_LEN]


def safe_download_name(raw_name: str, category: str) -> str:
    """Produce a safe PDF download filename stripping Windows/POSIX directory prefixes."""
    stem = Path(str(raw_name or "").replace("\\", "/")).name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("-", stem).strip(".-")
    if not cleaned:
        return f"CV-{category}.pdf"
    if cleaned.lower().endswith(".pdf"):
        cleaned = cleaned[:-4].strip(".-")
    if not cleaned:
        return f"CV-{category}.pdf"
    return f"{cleaned[:86]}.pdf"


def resolve_offer_cv_category(offer: Any) -> str:
    """Detect the matching CV category (`stage`, `alternance`, or `job`) for an offer."""
    contract_raw = str(getattr(offer, "contract", "") or "")
    title_raw = str(getattr(offer, "title", "") or "")
    mode_raw = str(getattr(offer, "apply_mode", "") or "")
    if is_explicit_job_contract(contract_raw, apply_mode=mode_raw):
        return "job"
    combined = f"{contract_raw} {title_raw}"
    if is_alternance_text(combined):
        return "alternance"
    if is_stage_text(combined):
        return "stage"
    title_f = fold(title_raw)
    if (
        has_job_contract_keyword(contract_raw)
        or "job etudiant" in title_f
        or matches_job_title(title_raw)
    ):
        return "job"
    return "stage"


def vault_dir(data_dir: Path) -> Path:
    return Path(data_dir) / _CVS_DIRNAME


def safe_vault_file(data_dir: Path, storage_stem: str, suffix: str) -> Path | None:
    """Resolve `cvs/<storage_stem><suffix>` strictly inside `data_dir` with symlink refusal."""
    if not _STEM_RE.fullmatch(str(storage_stem or "")):
        return None
    vdir = vault_dir(data_dir)
    if vdir.is_symlink() or not vdir.is_dir():
        return None
    target = vdir / f"{storage_stem}{suffix}"
    if target.is_symlink() or not target.is_file():
        return None
    try:
        if not target.resolve().is_relative_to(Path(data_dir).resolve()):
            return None
    except OSError:
        return None
    return target


def _normalize_public_entry(raw: dict[str, Any], pdf_path: Path) -> dict[str, Any]:
    cat = normalize_cv_category(str(raw.get("category") or "stage"))
    cid = normalize_cv_id(str(raw.get("id") or f"legacy-{cat}"))
    stem = str(raw.get("storage_stem") or cid).strip().lower()
    fname = safe_download_name(str(raw.get("filename") or f"CV-{cat}.pdf"), cat)
    name = normalize_cv_name(str(raw.get("name") or ""), fname, cat)
    try:
        fsize = int(raw.get("size_bytes") or pdf_path.stat().st_size)
    except OSError:
        fsize = 0
    return {
        "id": cid,
        "category": cat,
        "label": CV_CATEGORY_LABELS[cat],
        "name": name,
        "is_default": bool(raw.get("is_default", False)),
        "uploaded": True,
        "filename": fname,
        "storage_stem": stem,
        "size_bytes": fsize,
        "pages": max(1, int(raw.get("pages") or 1)),
        "text_chars": max(0, int(raw.get("text_chars") or 0)),
        "text_readable": bool(raw.get("text_readable", True)),
        "uploaded_at": str(raw.get("uploaded_at") or ""),
    }


def enforce_category_defaults(
    items: list[dict[str, Any]],
    *,
    preferred_default_id: str | None = None,
) -> list[dict[str, Any]]:
    """Ensure exactly one `is_default=True` per non-empty category (mutates shallow copies)."""
    result = [dict(it) for it in items]
    for cat in CV_CATEGORIES:
        cat_items = [it for it in result if it.get("category") == cat]
        if not cat_items:
            continue
        chosen = None
        if preferred_default_id:
            chosen = next((it for it in cat_items if it.get("id") == preferred_default_id), None)
        if chosen is None:
            chosen = next((it for it in cat_items if it.get("is_default")), cat_items[0])
        for it in cat_items:
            it["is_default"] = it is chosen
    return result


def read_vault_items(data_dir: Path) -> list[dict[str, Any]]:
    """Read v2 manifest items or synthesize deterministic legacy items from v1/orphan PDFs."""
    vdir = vault_dir(data_dir)
    if vdir.is_symlink() or not vdir.is_dir():
        return []
    manifest_path = vdir / _MANIFEST_FILENAME
    loaded: Any = None
    if manifest_path.is_file() and not manifest_path.is_symlink():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = None

    if (
        isinstance(loaded, dict)
        and loaded.get("version") == 2
        and isinstance(loaded.get("items"), list)
    ):
        items: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for raw in loaded["items"]:
            if not isinstance(raw, dict):
                continue
            stem = str(raw.get("storage_stem") or raw.get("id") or "").strip().lower()
            pdf_path = safe_vault_file(data_dir, stem, ".pdf")
            if pdf_path is None:
                continue
            try:
                entry = _normalize_public_entry(raw, pdf_path)
            except ValueError:
                continue
            if entry["id"] in seen_ids:
                continue
            seen_ids.add(entry["id"])
            items.append(entry)
        return enforce_category_defaults(items)

    # Legacy v1 manifest or raw orphan cvs/{stage,alternance,job}.pdf files
    legacy_map = loaded if isinstance(loaded, dict) else {}
    legacy_items: list[dict[str, Any]] = []
    for cat in CV_CATEGORIES:
        pdf_path = safe_vault_file(data_dir, cat, ".pdf")
        if pdf_path is None:
            continue
        raw_meta = legacy_map.get(cat)
        meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
        raw_entry = {
            **meta,
            "id": f"legacy-{cat}",
            "category": cat,
            "name": str(meta.get("name") or CV_CATEGORY_LABELS[cat]),
            "is_default": True,
            "storage_stem": cat,
            "filename": str(meta.get("filename") or f"CV-{cat}.pdf"),
        }
        legacy_items.append(_normalize_public_entry(raw_entry, pdf_path))
    return enforce_category_defaults(legacy_items)


def write_vault_manifest(
    data_dir: Path,
    items: list[dict[str, Any]],
    *,
    preferred_default_id: str | None = None,
) -> list[dict[str, Any]]:
    """Normalize defaults and atomically write `cvs/manifest.json` v2 in mode 0600."""
    normalized = enforce_category_defaults(items, preferred_default_id=preferred_default_id)
    vdir = vault_dir(data_dir)
    ensure_private_directory(vdir, trusted_root=data_dir)
    payload = {
        "version": 2,
        "items": [
            {
                "id": it["id"],
                "category": it["category"],
                "name": it["name"],
                "is_default": bool(it["is_default"]),
                "filename": it["filename"],
                "storage_stem": it["storage_stem"],
                "size_bytes": int(it["size_bytes"]),
                "pages": int(it["pages"]),
                "text_chars": int(it["text_chars"]),
                "text_readable": bool(it["text_readable"]),
                "uploaded_at": str(it["uploaded_at"]),
            }
            for it in normalized
        ],
    }
    write_private_text(
        vdir / _MANIFEST_FILENAME,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        trusted_root=data_dir,
    )
    return normalized


def _extract_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for raw in _TOKEN_RE.findall(fold(text)):
        tok = raw.strip("./")
        if not tok or tok in _CV_STOPWORDS:
            continue
        if len(tok) >= 3 or tok in _SHORT_TECH_TOKENS:
            out.add(tok)
    return out


def _read_entry_text(data_dir: Path, item: dict[str, Any]) -> str:
    txt_path = safe_vault_file(data_dir, str(item.get("storage_stem") or ""), ".txt")
    if txt_path is None:
        return ""
    try:
        return txt_path.read_text(encoding="utf-8", errors="ignore")[:_MAX_MATCH_TEXT_CHARS]
    except OSError:
        return ""


def _score_cv_for_offer(
    data_dir: Path,
    item: dict[str, Any],
    offer_title_tokens: set[str],
    offer_all_tokens: set[str],
) -> int:
    name_tokens = _extract_tokens(f"{item.get('name') or ''} {item.get('filename') or ''}")
    body_tokens = _extract_tokens(_read_entry_text(data_dir, item))
    cv_tokens = name_tokens | body_tokens
    if not cv_tokens or not offer_all_tokens:
        return 0
    return (
        3 * len(name_tokens & offer_all_tokens)
        + 2 * len(cv_tokens & offer_title_tokens)
        + len(body_tokens & offer_all_tokens)
    )


def select_best_cv_entry(
    data_dir: Path,
    items: list[dict[str, Any]],
    offer: Any,
    *,
    preferred_cv_id: str | None = None,
    preferred_category: str | None = None,
) -> dict[str, Any] | None:
    """Pick the best CV entry for `offer` (explicit `cv_id` > category > keyword match > default)."""
    if preferred_cv_id is not None and str(preferred_cv_id).strip():
        cid = normalize_cv_id(preferred_cv_id)
        return next((it for it in items if it["id"] == cid), None)
    if not items:
        return None

    pool: list[dict[str, Any]] = []
    if preferred_category is not None and str(preferred_category).strip():
        cat = normalize_cv_category(preferred_category)
        pool = [it for it in items if it["category"] == cat]
    if not pool:
        detected = resolve_offer_cv_category(offer)
        pool = [it for it in items if it["category"] == detected]
    if not pool:
        pool = list(items)
    if len(pool) == 1:
        return pool[0]

    title_text = str(getattr(offer, "title", "") or "")
    body_text = " ".join(
        str(getattr(offer, attr, "") or "")
        for attr in ("title", "description", "missions", "profile", "company")
    )
    title_tokens = _extract_tokens(title_text)
    all_tokens = _extract_tokens(body_text)
    best_idx = 0
    best_key = (-1, -1, 0)
    for idx, item in enumerate(pool):
        score = _score_cv_for_offer(data_dir, item, title_tokens, all_tokens)
        key = (score, int(bool(item.get("is_default"))), -idx)
        if key > best_key:
            best_key = key
            best_idx = idx
    return pool[best_idx]


def unlink_stem_files(data_dir: Path, storage_stem: str) -> bool:
    """Remove stored `.pdf` and `.txt` files for `storage_stem` inside `cvs/`."""
    removed = False
    for suffix in (".pdf", ".txt"):
        target = safe_vault_file(data_dir, storage_stem, suffix)
        if target is not None:
            target.unlink(missing_ok=True)
            removed = True
    return removed


def write_cv_files(data_dir: Path, stem: str, raw: bytes, extracted_text: str) -> None:
    """Atomically write private `0600` `.pdf` and `.txt` files inside `cvs/`."""
    vdir = vault_dir(data_dir)
    ensure_private_directory(vdir, trusted_root=data_dir)
    pdf_path = vdir / f"{stem}.pdf"
    txt_path = vdir / f"{stem}.txt"
    if pdf_path.is_symlink() or txt_path.is_symlink():
        raise ValueError("Lien symbolique interdit dans le coffre CV.")
    write_private_bytes(pdf_path, raw, trusted_root=data_dir)
    write_private_text(txt_path, extracted_text, trusted_root=data_dir)


def empty_cv_slot(cat: str) -> dict[str, Any]:
    """Return an empty legacy 3-slot placeholder dict for `cat`."""
    return {
        "id": "",
        "category": cat,
        "label": CV_CATEGORY_LABELS[cat],
        "name": CV_CATEGORY_LABELS[cat],
        "is_default": False,
        "uploaded": False,
        "filename": "",
        "size_bytes": 0,
        "pages": 0,
        "text_chars": 0,
        "text_readable": False,
        "uploaded_at": "",
    }
