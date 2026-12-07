"""Manual application declarations, withdrawals, and uncertain-submission reconciliation."""

from __future__ import annotations

import sqlite3

from career_copilot.store import applications as apps_mod
from career_copilot.store import offers as offers_mod
from career_copilot.store.connection import STATUSES, DatabaseHandle, is_manual_channel

_POST_APPLICATION_STATUSES: frozenset[str] = frozenset(
    {"applied", "replied", "interview", "rejected"}
)
_UNCERTAIN_SUBMISSION_STATUSES: frozenset[str] = frozenset(
    {"submission_pending", "submission_unknown"}
)
_DECLARABLE_OFFER_STATUSES: frozenset[str] = frozenset(
    {"new", "shortlist", "prepared", "to_finish", "applied", "replied", "interview"}
)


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
        if offer is None or offer["status"] not in _DECLARABLE_OFFER_STATUSES:
            return False
        if conn.execute(
            "SELECT 1 FROM email_submission_claims WHERE offer_id = ?", (offer_id,)
        ).fetchone():
            return False
        active_rows = conn.execute(
            "SELECT status FROM applications WHERE offer_id = ? AND status != 'withdrawn'",
            (offer_id,),
        ).fetchall()
        has_sent_app = any(str(r["status"] or "") == "sent" for r in active_rows)
        has_to_finish = any(str(r["status"] or "") == "to_finish" for r in active_rows)
        if not active_rows and apps_mod.add_application(
            handle,
            offer_id,
            offer["company"],
            offer["title"],
            channel,
            note,
            applied_at=applied_at,
            conn=conn,
        ):
            if offer["status"] in ("new", "shortlist", "prepared", "to_finish"):
                offers_mod.set_status(handle, offer_id, "applied", note, conn=conn)
            return True
        if has_to_finish and not has_sent_app:
            apps_mod.add_application(
                handle,
                offer_id,
                offer["company"],
                offer["title"],
                channel,
                note,
                applied_at=applied_at,
                conn=conn,
            )
            if offer["status"] in ("new", "shortlist", "prepared", "to_finish"):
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
        updated = offers_mod.set_status(
            handle,
            offer_id,
            status,
            f"Absence d’envoi vérifiée manuellement. {note}".strip(),
            conn=conn,
        )
        if updated:
            conn.execute(
                "UPDATE plan SET status = 'planned' WHERE offer_id = ? "
                "AND status IN ('submission_pending', 'submission_unknown')",
                (offer_id,),
            )
        return updated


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
        updated = offers_mod.set_status(
            handle,
            offer_id,
            "prepared" if prepared else "new",
            "Déclaration annulée par l’utilisateur",
            conn=conn,
        )
        if updated:
            conn.execute(
                "UPDATE plan SET status = 'planned' WHERE offer_id = ? AND status = 'applied'",
                (offer_id,),
            )
        return updated


def _sync_plan_for_status(conn: sqlite3.Connection, offer_id: str, status: str) -> None:
    if status in _POST_APPLICATION_STATUSES:
        conn.execute(
            "UPDATE plan SET status = 'applied' WHERE offer_id = ? "
            "AND status IN ('planned', 'submission_pending', 'submission_unknown')",
            (offer_id,),
        )
    elif status == "ignored":
        conn.execute(
            "UPDATE plan SET status = 'skipped' WHERE offer_id = ? AND status = 'planned'",
            (offer_id,),
        )
    elif status in ("new", "shortlist", "prepared"):
        conn.execute(
            "UPDATE plan SET status = 'planned' WHERE offer_id = ? AND status = 'skipped'",
            (offer_id,),
        )


def transition_offer_status(
    handle: DatabaseHandle,
    offer_id: str,
    status: str,
    note: str = "",
) -> tuple[bool, str]:
    """Atomically transition offer status while enforcing application & submission invariants."""
    if status not in STATUSES:
        raise ValueError(f"statut inconnu : {status}")
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        offer = offers_mod.get(handle, offer_id, conn=conn)
        if offer is None:
            return False, "not_found"
        current_status = str(offer["status"] or "")
        if current_status in _UNCERTAIN_SUBMISSION_STATUSES and status != current_status:
            return False, "submission_locked"
        has_sent_app = (
            conn.execute(
                "SELECT 1 FROM applications WHERE offer_id = ? AND status = 'sent' LIMIT 1",
                (offer_id,),
            ).fetchone()
            is not None
        )
        if has_sent_app and status not in _POST_APPLICATION_STATUSES:
            return False, "application_active"
        has_claim = (
            conn.execute(
                "SELECT 1 FROM email_submission_claims WHERE offer_id = ?", (offer_id,)
            ).fetchone()
            is not None
        )
        if has_claim and not has_sent_app and status in ("applied", "replied", "interview"):
            return False, "submission_locked"
        if status in ("applied", "replied", "interview") and not has_sent_app:
            apps_mod.add_application(
                handle,
                offer_id,
                str(offer["company"] or ""),
                str(offer["title"] or ""),
                channel="candidature-manuelle",
                evidence=note or "Statut mis à jour depuis la fiche offre",
                mark_offer=False,
                conn=conn,
            )
            conn.execute(
                "UPDATE applications SET status = 'sent', channel = 'candidature-manuelle' "
                "WHERE offer_id = ? AND status = 'to_finish'",
                (offer_id,),
            )
        elif status == "rejected" and not has_sent_app:
            conn.execute(
                "UPDATE applications SET status = 'sent', channel = 'candidature-manuelle' "
                "WHERE offer_id = ? AND status = 'to_finish'",
                (offer_id,),
            )
        elif status in ("new", "shortlist", "prepared", "ignored"):
            conn.execute(
                "UPDATE applications SET status = 'withdrawn' "
                "WHERE offer_id = ? AND status = 'to_finish'",
                (offer_id,),
            )
        offers_mod.set_status(handle, offer_id, status, note, conn=conn)
        _sync_plan_for_status(conn, offer_id, status)
        return True, ""


def has_unreconciled_submissions(handle: DatabaseHandle) -> bool:
    with handle.db() as conn:
        return (
            conn.execute(
                "SELECT 1 FROM offers WHERE status IN ('submission_pending', 'submission_unknown') LIMIT 1"
            ).fetchone()
            is not None
        )
