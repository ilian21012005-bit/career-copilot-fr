"""Offer filtering, serialization, letter/PDF retrieval, and kit listing helpers."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from career_copilot.api.kit_generator import _row_to_offer_obj
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import (
    KitListResponse,
    KitSummary,
    OfferDetail,
    OfferLetterResponse,
    OfferListResponse,
    OfferSummary,
)
from career_copilot.cv_vault import resolve_cv_for_offer
from career_copilot.store import DatabaseHandle
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store

_URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)
_ALTERNANCE_TOKENS = (
    "alternance",
    "alternant",
    "apprentissage",
    "apprenti",
    "professionnalisation",
    "contrat pro",
)
_INTERN_RE = re.compile(r"\bintern(?:ship)?\b", re.IGNORECASE)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def decode_json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw]
    try:
        parsed = json.loads(str(raw))
    except (TypeError, ValueError):
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def row_value(row: Any, key: str, default: Any = None) -> Any:
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def classify_offer_track(contract: str, title: str) -> tuple[bool, bool]:
    blob = f"{contract} {title}".lower()
    if any(tok in blob for tok in _ALTERNANCE_TOKENS):
        return False, True
    if "job" in contract.lower():
        return False, False
    is_stage = "stage" in blob or "stagiaire" in blob or bool(_INTERN_RE.search(blob))
    return is_stage, False


def extract_ats_url(partner_url: str | None, notes: str) -> str | None:
    if partner_url:
        return partner_url
    match = _URL_RE.search(notes or "")
    return match.group(0).rstrip(".,;)") if match else None


def _row_to_offer_fields(row: Any, *, has_kit: bool) -> dict[str, Any]:
    contract = str(row_value(row, "contract", "") or "")
    title = str(row_value(row, "title", "") or "")
    url = str(row_value(row, "url", "") or "")
    partner_raw = str(row_value(row, "partner_url", "") or "").strip() or None
    notes = str(row_value(row, "notes", "") or "")
    is_stage, is_alternance = classify_offer_track(contract, title)
    dist = row_value(row, "distance_km")
    return {
        "id": str(row["id"]),
        "url": url,
        "title": title,
        "company": str(row_value(row, "company", "") or ""),
        "city": str(row_value(row, "city", "") or ""),
        "department": str(row_value(row, "department", "") or ""),
        "contract": contract,
        "salary": str(row_value(row, "salary", "") or ""),
        "score": max(0, min(100, int(row_value(row, "score", 0) or 0))),
        "status": str(row_value(row, "status", "new") or "new"),
        "zone": str(row_value(row, "zone", "") or ""),
        "distance_km": float(dist) if dist is not None else None,
        "location_status": str(row_value(row, "location_status", "unknown") or "unknown"),
        "is_stage": is_stage,
        "is_alternance": is_alternance,
        "apply_capability": str(row_value(row, "apply_capability", "") or ""),
        "contact_email": None,
        "partner_url": partner_raw,
        "apply_url": partner_raw or (url or None),
        "ats_url": extract_ats_url(partner_raw, notes),
        "first_seen": str(row_value(row, "first_seen", "") or ""),
        "last_seen": str(row_value(row, "last_seen", "") or ""),
        "notes": notes,
        "has_kit": has_kit,
        "reasons": decode_json_list(row_value(row, "reasons")),
        "gaps": decode_json_list(row_value(row, "gaps")),
    }


def row_to_offer_summary(row: Any, *, has_kit: bool) -> OfferSummary:
    return OfferSummary(**_row_to_offer_fields(row, has_kit=has_kit))


def row_to_offer_detail(row: Any, *, has_kit: bool) -> OfferDetail:
    fields = _row_to_offer_fields(row, has_kit=has_kit)
    fields.update(
        {
            "posted_at": str(row_value(row, "posted_at", "") or ""),
            "description": str(row_value(row, "description", "") or ""),
            "missions": str(row_value(row, "missions", "") or ""),
            "profile": str(row_value(row, "profile", "") or ""),
            "benefits": str(row_value(row, "benefits", "") or ""),
            "apply_mode": str(row_value(row, "apply_mode", "") or ""),
        }
    )
    return OfferDetail(**fields)


def _letter_key(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:24]


def _safe_data_file(data_dir: Path, raw_path: Path) -> Path | None:
    if raw_path.is_symlink() or not raw_path.is_file():
        return None
    try:
        resolved = raw_path.resolve(strict=True)
        root = data_dir.resolve()
    except OSError:
        return None
    return resolved if resolved.is_relative_to(root) else None


def list_offers(
    handle: DatabaseHandle,
    *,
    track: str | None = None,
    status: str | None = None,
    q: str | None = None,
    company: str | None = None,
    exact_company: bool | None = None,
    min_score: int | None = None,
    zone: str | None = None,
    location: str | None = None,
    sort: str | None = None,
    eligible: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> OfferListResponse:
    bounded_limit = max(1, min(int(limit), 200))
    bounded_offset = max(0, int(offset))
    rows, total = offers_store.search_offers(
        handle,
        status=status,
        min_score=int(min_score) if min_score is not None else 0,
        zone=zone,
        location=location,
        eligible=eligible,
        track=track,
        company=company,
        exact_company=bool(exact_company),
        q=q,
        sort=sort,
        limit=bounded_limit,
        offset=bounded_offset,
    )
    kit_map = kits_store.kits_for(handle, [str(r["id"]) for r in rows])
    items = [row_to_offer_summary(row, has_kit=str(row["id"]) in kit_map) for row in rows]
    return OfferListResponse(total=total, offset=bounded_offset, items=items)


def _slug_filename_part(raw: str, *, limit: int = 36) -> str:
    decomposed = unicodedata.normalize("NFKD", str(raw or "").strip())
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", ascii_only) if p]
    return "-".join(parts)[:limit].strip("-")


def _letter_download_filename(data_dir: Path, company: str, offer_id: str) -> str:
    cand_slug = ""
    prof_file = data_dir / "candidate-profile.json"
    if prof_file.is_file() and not prof_file.is_symlink():
        try:
            raw_prof = json.loads(prof_file.read_text(encoding="utf-8"))
            cand_name = str(((raw_prof or {}).get("candidate") or {}).get("name") or "").strip()
            cand_slug = _slug_filename_part(cand_name, limit=28)
        except (OSError, ValueError):
            cand_slug = ""
    comp_slug = _slug_filename_part(company, limit=32)
    parts = ["Lettre", *(p for p in (cand_slug, comp_slug) if p)]
    if len(parts) == 1:
        parts.append(_slug_filename_part(offer_id, limit=24) or "Candidature")
    return f"{'-'.join(parts)}.pdf"


def _read_letter_from_json(json_path: Path, offer_id: str) -> OfferLetterResponse | None:
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    letter_text = str(data.get("letter") or "").strip() if isinstance(data, dict) else ""
    if not letter_text:
        return None
    mtime = datetime.fromtimestamp(json_path.stat().st_mtime).astimezone()
    info = str(data.get("info") or "").strip()
    is_custom = info == "Édité manuellement" or bool(data.get("ai"))
    return OfferLetterResponse(
        offer_id=offer_id,
        letter=letter_text,
        updated_at=mtime.isoformat(timespec="seconds"),
        is_customized=is_custom,
    )


def get_offer_letter(handle: DatabaseHandle, data_dir: Path, offer_id: str) -> OfferLetterResponse:
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    url = str(row["url"] or "").strip()
    if url:
        json_path = _safe_data_file(data_dir, data_dir / "lettres" / f"{_letter_key(url)}.json")
        if json_path is not None:
            found = _read_letter_from_json(json_path, offer_id)
            if found is not None:
                return found
    safe_id = _SAFE_FILENAME_RE.sub("_", offer_id).strip("._") or "offre"
    fallback_json = _safe_data_file(
        data_dir, data_dir / "lettres" / f"{_letter_key(f'offer://{safe_id}')}.json"
    )
    if fallback_json is not None:
        found = _read_letter_from_json(fallback_json, offer_id)
        if found is not None:
            return found
    kit = kits_store.kit_for(handle, offer_id)
    if kit and kit.get("letter_path"):
        raw_letter_path = Path(str(kit["letter_path"]))
        candidates = (raw_letter_path, raw_letter_path.with_name("lettre.txt"))
        for candidate in candidates:
            letter_file = _safe_data_file(data_dir, candidate)
            if letter_file is not None and letter_file.suffix.lower() in {".txt", ".md"}:
                text = letter_file.read_text(encoding="utf-8").strip()
                if text:
                    return OfferLetterResponse(
                        offer_id=offer_id,
                        letter=text,
                        updated_at=str(kit.get("created_at") or "") or None,
                    )
    raise ApiServiceError(404, "Lettre introuvable pour cette offre", code="letter_not_found")


def get_offer_letter_pdf(
    handle: DatabaseHandle, data_dir: Path, offer_id: str
) -> tuple[bytes, str]:
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    candidates: list[Path] = []
    kit = kits_store.kit_for(handle, offer_id)
    if kit and kit.get("letter_path"):
        candidates.append(Path(str(kit["letter_path"])))
    url = str(row["url"] or "").strip()
    if url:
        candidates.append(data_dir / "lettres" / f"{_letter_key(url)}.pdf")
    for candidate in candidates:
        safe = _safe_data_file(data_dir, candidate)
        if safe is not None and safe.suffix.lower() == ".pdf":
            filename = _letter_download_filename(data_dir, str(row["company"] or ""), offer_id)
            return safe.read_bytes(), filename
    raise ApiServiceError(404, "PDF de lettre introuvable", code="letter_pdf_not_found")


def get_offer_cv_pdf(
    handle: DatabaseHandle,
    data_dir: Path,
    offer_id: str,
    *,
    category: str | None = None,
    cv_id: str | None = None,
) -> tuple[bytes, str]:
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    offer = _row_to_offer_obj(row)
    clean_cv_id = (cv_id or "").strip() or None
    try:
        resolved = resolve_cv_for_offer(
            data_dir, offer, preferred_cv_id=clean_cv_id, preferred_category=category
        )
    except ValueError as exc:
        err_code = "invalid_cv_id" if clean_cv_id else "invalid_cv_category"
        raise ApiServiceError(400, str(exc), code=err_code) from exc
    if resolved is None:
        if clean_cv_id:
            raise ApiServiceError(404, "CV introuvable dans le coffre.", code="cv_not_found")
        raise ApiServiceError(
            404,
            "Aucun CV PDF déposé. Ajoute ton CV dans Profil → Mes CV PDF.",
            code="cv_not_uploaded",
        )
    _cat, pdf_path, fname = resolved
    safe = _safe_data_file(data_dir, pdf_path)
    if safe is None or safe.suffix.lower() != ".pdf":
        raise ApiServiceError(404, "PDF de CV introuvable", code="cv_pdf_not_found")
    try:
        return safe.read_bytes(), fname
    except FileNotFoundError as exc:
        raise ApiServiceError(404, "PDF de CV introuvable", code="cv_pdf_not_found") from exc


def get_offer_dossier_json(handle: DatabaseHandle, data_dir: Path, offer_id: str) -> dict[str, Any]:
    """Return persisted `dossier.json` for an offer or synthesize its safe metadata dossier."""
    row = offers_store.get(handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    kit = kits_store.kit_for(handle, offer_id)
    if kit and kit.get("dossier_path"):
        safe = _safe_data_file(data_dir, Path(str(kit["dossier_path"])))
        if safe is not None and safe.suffix.lower() == ".json":
            try:
                loaded = json.loads(safe.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return loaded
            except (OSError, ValueError):
                pass
    return {
        "offer_id": str(row["id"]),
        "url": str(row["url"] or ""),
        "title": str(row["title"] or ""),
        "company": str(row["company"] or ""),
        "city": str(row["city"] or ""),
        "contract": str(row["contract"] or ""),
        "score": int(row["score"] or 0),
        "status": str(row["status"] or ""),
        "reasons": decode_json_list(row["reasons"]),
        "gaps": decode_json_list(row["gaps"]),
        "has_cv": bool(kit and _has_safe_kit_file(data_dir, kit.get("cv_path"))),
        "has_letter": bool(kit and _has_safe_kit_file(data_dir, kit.get("letter_path"))),
    }


def _has_safe_kit_file(data_dir: Path, raw_value: Any) -> bool:
    raw = str(raw_value or "").strip()
    return bool(raw and _safe_data_file(data_dir, Path(raw)) is not None)


def list_kits(
    handle: DatabaseHandle,
    *,
    data_dir: Path | None = None,
    ready_only: bool = False,
    limit: int = 100,
) -> KitListResponse:
    root_dir = data_dir if data_dir is not None else handle.data_dir
    rows = kits_store.list_kits(handle, limit=max(1, min(int(limit), 500)))
    offer_meta: dict[str, tuple[str, str]] = {}
    ids = [str(row["offer_id"]) for row in rows if row.get("offer_id")]
    if ids:
        placeholders = ",".join("?" for _ in ids)
        with handle.db() as conn:
            for offer_row in conn.execute(
                f"SELECT id, company, title FROM offers WHERE id IN ({placeholders})",  # noqa: S608
                ids,
            ):
                offer_meta[str(offer_row["id"])] = (
                    str(offer_row["company"] or ""),
                    str(offer_row["title"] or ""),
                )
    items: list[KitSummary] = []
    for row in rows:
        oid = str(row["offer_id"])
        company, title = offer_meta.get(oid, ("", ""))
        has_cv = _has_safe_kit_file(root_dir, row.get("cv_path"))
        has_letter = _has_safe_kit_file(root_dir, row.get("letter_path"))
        if ready_only and not (has_cv and has_letter):
            continue
        created = str(row["created_at"] or "")
        items.append(
            KitSummary(
                offer_id=oid,
                company=company,
                title=title,
                subject=str(row["subject"] or ""),
                created_at=created,
                updated_at=created,
                has_cv=has_cv,
                has_letter=has_letter,
                has_dossier=_has_safe_kit_file(root_dir, row.get("dossier_path")),
                is_current=kits_store.kit_is_current(handle, oid, kit=row),
            )
        )
    return KitListResponse(total=len(items), items=items)
