"""Manual application declarations, withdrawals, and uncertain-submission reconciliation."""

from __future__ import annotations

from career_copilot.store import applications as apps_mod
from career_copilot.store import offers as offers_mod
from career_copilot.store.connection import DatabaseHandle, is_manual_channel


def declare_manual_application(
    handle: DatabaseHandle,
    offer_id: str,
    *,
    channel: str,
    note: str = "",
    applied_at: str = "",
    allow_existing: bool = True,
) -> bool:
    if not is_manual_channel(channel):
        raise ValueError("Canal de déclaration manuelle invalide")
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        offer = offers_mod.get(handle, offer_id, conn=conn)
        if offer is None or offer["status"] not in (
            "new",
            "shortlist",
            "prepared",
            "applied",
            "replied",
            "interview",
        ):
            return False
        if conn.execute(
            "SELECT 1 FROM email_submission_claims WHERE offer_id = ?", (offer_id,)
        ).fetchone():
            return False
        has_active_app = (
            conn.execute(
                "SELECT 1 FROM applications WHERE offer_id = ? AND status != 'withdrawn' LIMIT 1",
                (offer_id,),
            ).fetchone()
            is not None
        )
        if not has_active_app and apps_mod.add_application(
            handle,
            offer_id,
            offer["company"],
            offer["title"],
            channel,
            note,
            applied_at=applied_at,
            conn=conn,
        ):
            if offer["status"] in ("new", "shortlist", "prepared"):
                offers_mod.set_status(handle, offer_id, "applied", note, conn=conn)
            return True
        if not allow_existing:
            return False
        rows = conn.execute(
            """SELECT channel FROM applications WHERE offer_id = ?
               AND status = 'sent' AND COALESCE(external_id, '') = ''
               AND COALESCE(proof_kind, '') = ''""",
            (offer_id,),
        ).fetchall()
        return any(is_manual_channel(str(row["channel"] or "")) for row in rows)


def release_uncertain_submission(
    handle: DatabaseHandle,
    offer_id: str,
    status: str,
    note: str = "",
) -> bool:
    if status not in ("new", "prepared"):
        return False
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        offer = offers_mod.get(handle, offer_id, conn=conn)
        if offer is None or offer["status"] not in ("submission_pending", "submission_unknown"):
            return False
        if conn.execute(
            "SELECT 1 FROM applications WHERE offer_id = ? AND status != 'withdrawn'",
            (offer_id,),
        ).fetchone():
            return False
        if conn.execute(
            "SELECT 1 FROM email_submission_claims WHERE offer_id = ?", (offer_id,)
        ).fetchone():
            return False
        return offers_mod.set_status(
            handle,
            offer_id,
            status,
            f"Absence d’envoi vérifiée manuellement. {note}".strip(),
            conn=conn,
        )


def withdraw_manual_application(handle: DatabaseHandle, offer_id: str) -> bool:
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        offer = offers_mod.get(handle, offer_id, conn=conn)
        if offer is None or offer["status"] not in ("applied", "replied", "interview", "rejected"):
            return False
        if conn.execute(
            "SELECT 1 FROM email_submission_claims WHERE offer_id = ?", (offer_id,)
        ).fetchone():
            return False
        rows = conn.execute(
            "SELECT channel, external_id, proof_kind, status FROM applications "
            "WHERE offer_id = ? AND status != 'withdrawn'",
            (offer_id,),
        ).fetchall()
        if not rows or any(
            not is_manual_channel(row["channel"])
            or row["external_id"]
            or row["proof_kind"]
            or row["status"] != "sent"
            for row in rows
        ):
            return False
        prepared = conn.execute("SELECT 1 FROM kits WHERE offer_id = ?", (offer_id,)).fetchone()
        conn.execute(
            "UPDATE applications SET status = 'withdrawn' WHERE offer_id = ? AND status = 'sent'",
            (offer_id,),
        )
        return offers_mod.set_status(
            handle,
            offer_id,
            "prepared" if prepared else "new",
            "Déclaration annulée par l’utilisateur",
            conn=conn,
        )


def has_unreconciled_submissions(handle: DatabaseHandle) -> bool:
    with handle.db() as conn:
        return (
            conn.execute(
                "SELECT 1 FROM offers WHERE status IN ('submission_pending', 'submission_unknown') LIMIT 1"
            ).fetchone()
            is not None
        )
