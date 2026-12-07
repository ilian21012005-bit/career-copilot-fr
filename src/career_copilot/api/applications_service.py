"""Application listing, creation, and manual declaration/withdrawal helpers."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from career_copilot.api.offers_service import list_kits, row_value
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import (
    ApplicationCreateRequest,
    ApplicationListResponse,
    ApplicationSummary,
    FollowupAckResponse,
    ManualApplicationRequest,
    ManualApplicationResponse,
    ManualWithdrawalResponse,
)
from career_copilot.store import (
    DatabaseHandle,
    is_manual_channel,
    now_iso,
    sanitize_manual_channel,
)
from career_copilot.store import applications as apps_store
from career_copilot.store import offers as offers_store
from career_copilot.store import submissions as submissions_store


def application_row_to_summary(row: Any, *, url: str = "") -> ApplicationSummary:
    channel = str(row["channel"] or "")
    proof_kind = str(row["proof_kind"] or "")
    proof_ref = str(row["proof_reference"] or "")
    raw_status = str(row["status"] or "sent")
    offer_status = str(row_value(row, "offer_status", "") or "")
    effective_status = (
        offer_status
        if raw_status == "sent" and offer_status in ("replied", "interview", "rejected")
        else raw_status
    )
    return ApplicationSummary(
        id=int(row["id"]) if row["id"] is not None else None,
        offer_id=str(row["offer_id"] or ""),
        company=str(row["company"] or ""),
        title=str(row["title"] or ""),
        applied_at=str(row["applied_at"] or ""),
        channel=channel,
        url=url or str(row_value(row, "url", "") or ""),
        evidence=str(row["evidence"] or ""),
        proof_kind=proof_kind,
        proof_reference=proof_ref,
        has_proof=bool(proof_kind and proof_ref),
        manual=is_manual_channel(channel),
        status=effective_status,
    )


def _latest_application_for(
    handle: DatabaseHandle, offer_id: str, offer_row: Any
) -> ApplicationSummary | None:
    with handle.db() as conn:
        top = conn.execute(
            "SELECT a.*, COALESCE(o.url, '') AS url, COALESCE(o.status, '') AS offer_status "
            "FROM applications a LEFT JOIN offers o ON o.id = a.offer_id "
            "WHERE a.offer_id = ? AND a.status != 'withdrawn' "
            "ORDER BY a.id DESC LIMIT 1",
            (offer_id,),
        ).fetchone()
    if top is None:
        return None
    return application_row_to_summary(top, url=str(offer_row["url"] or ""))


def list_applications(
    handle: DatabaseHandle,
    *,
    data_dir: Path | None = None,
    include_legacy: bool = True,
    status: str | None = None,
    limit: int = 50,
    since_days: int | None = None,
) -> ApplicationListResponse:
    bounded = max(1, min(int(limit), 500))
    where = " WHERE a.status != 'withdrawn'"
    params: list[Any] = []
    if status:
        if status in ("replied", "interview", "rejected"):
            where += " AND a.status = 'sent' AND o.status = ?"
            params.append(status)
        elif status == "sent":
            where += (
                " AND a.status = 'sent' "
                "AND COALESCE(o.status, '') NOT IN ('replied', 'interview', 'rejected')"
            )
        else:
            where += " AND a.status = ?"
            params.append(status)
    if not include_legacy:
        where += " AND COALESCE(a.offer_id, '') != ''"
    if since_days is not None:
        bounded_days = max(1, min(int(since_days), 365))
        cutoff = (datetime.now().astimezone() - timedelta(days=bounded_days)).isoformat(
            timespec="seconds"
        )
        where += " AND a.applied_at >= ?"
        params.append(cutoff)
    data_query = (
        "SELECT a.*, COALESCE(o.url, '') AS url, COALESCE(o.status, '') AS offer_status "  # noqa: S608
        "FROM applications a LEFT JOIN offers o ON o.id = a.offer_id"
        f"{where} ORDER BY a.applied_at DESC LIMIT ?"
    )
    count_base = "SELECT COUNT(*) AS n FROM applications a LEFT JOIN offers o ON o.id = a.offer_id"
    count_query = count_base + where  # noqa: S608
    with handle.db() as conn:
        total_count = int(conn.execute(count_query, params).fetchone()["n"])
        rows = list(conn.execute(data_query, [*params, bounded]))
    items = [application_row_to_summary(row) for row in rows]
    kits = list_kits(handle, data_dir=data_dir, limit=bounded).items
    return ApplicationListResponse(
        total=total_count,
        applied_today=apps_store.applied_today(handle),
        items=items,
        kits=kits,
    )


def create_application(
    handle: DatabaseHandle, payload: ApplicationCreateRequest
) -> ApplicationSummary:
    row = offers_store.get(handle, payload.offer_id)
    if row is None:
        raise LookupError(f"Offre introuvable : {payload.offer_id}")
    recorded = apps_store.confirm(
        handle,
        payload.offer_id,
        channel=payload.channel,
        note=payload.note,
        proof_kind=payload.proof_kind,
        proof_reference=payload.proof_reference,
    )
    if not recorded and not apps_store.has_application(handle, payload.offer_id):
        raise ValueError("Impossible d'enregistrer la candidature pour cette offre.")
    latest = _latest_application_for(handle, payload.offer_id, row)
    if latest is not None:
        return latest
    return ApplicationSummary(
        offer_id=payload.offer_id,
        company=str(row["company"] or ""),
        title=str(row["title"] or ""),
        applied_at=now_iso(),
        channel=payload.channel,
        url=str(row["url"] or ""),
        evidence=payload.note,
        proof_kind=payload.proof_kind,
        proof_reference=payload.proof_reference,
        has_proof=bool(payload.proof_kind and payload.proof_reference),
        manual=is_manual_channel(payload.channel),
    )


def declare_manual_application(
    handle: DatabaseHandle, payload: ManualApplicationRequest
) -> tuple[bool, ManualApplicationResponse]:
    if not payload.offer_id and not payload.url:
        raise ApiServiceError(400, "offer_id ou url requis", code="invalid_request")
    row = offers_store.get(handle, payload.offer_id) if payload.offer_id else None
    if row is None and payload.url:
        row = offers_store.by_url(handle, payload.url.strip())
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    offer_id = str(row["id"])
    channel = sanitize_manual_channel(payload.channel)
    existing = _latest_application_for(handle, offer_id, row)
    if existing is not None and existing.status != "to_finish":
        return False, ManualApplicationResponse(
            changed=False,
            reason="already_recorded",
            application=existing,
        )
    recorded = submissions_store.declare_manual_application(
        handle,
        offer_id,
        channel=channel,
        note=payload.note,
        allow_existing=False,
    )
    latest = _latest_application_for(handle, offer_id, row)
    if not recorded or latest is None:
        raise ApiServiceError(
            409,
            "Candidature déjà enregistrée ou verrouillée",
            code="application_conflict",
        )
    return True, ManualApplicationResponse(changed=True, application=latest)


def withdraw_manual_application(
    handle: DatabaseHandle, offer_id: str, *, url: str | None = None
) -> ManualWithdrawalResponse:
    row = offers_store.get(handle, offer_id)
    if row is None and url:
        row = offers_store.by_url(handle, url.strip())
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    resolved_id = str(row["id"])
    withdrawn = submissions_store.withdraw_manual_application(handle, resolved_id)
    if not withdrawn:
        raise ApiServiceError(
            409,
            "Seule une déclaration manuelle peut être annulée",
            code="not_manual_application",
        )
    updated = offers_store.get(handle, resolved_id) or row
    return ManualWithdrawalResponse(
        changed=True,
        offer_id=resolved_id,
        company=str(updated["company"] or ""),
        title=str(updated["title"] or ""),
        status=str(updated["status"] or "new"),
    )


def acknowledge_followup(
    handle: DatabaseHandle, offer_id: str, *, note: str = ""
) -> FollowupAckResponse:
    """Record a `followup_sent` event for `offer_id` so the due followup queue clears."""
    clean_id = str(offer_id or "").strip()
    if not clean_id:
        raise ApiServiceError(400, "Identifiant d'offre requis", code="invalid_request")
    with handle.db() as conn:
        app_row = conn.execute(
            "SELECT offer_id FROM applications WHERE offer_id = ? AND status != 'withdrawn' LIMIT 1",
            (clean_id,),
        ).fetchone()
    if app_row is None and offers_store.get(handle, clean_id) is None:
        raise ApiServiceError(404, "Candidature introuvable", code="offer_not_found")
    stamp = now_iso()
    offers_store.event(handle, "followup_sent", clean_id, str(note or "Relance effectuée")[:240])
    return FollowupAckResponse(ok=True, offer_id=clean_id, acknowledged_at=stamp)
