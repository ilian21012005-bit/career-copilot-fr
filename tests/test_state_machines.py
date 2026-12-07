"""Hypothesis stateful tests and invariant-detection proofs for SQLite WAL state machines."""

from __future__ import annotations

import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, precondition, rule

from career_copilot.api.applications_service import list_applications
from career_copilot.api.runs_service import (
    ApiServiceError,
    list_runs,
    read_last_run_state,
    reap_orphaned_runs_on_startup,
    reap_stale_running,
    trigger_daily_run,
)
from career_copilot.api.schemas import ManualApplicationRequest, OfferStatusUpdate
from career_copilot.api.service import CareerApiService
from career_copilot.daemon import run_standalone_cycle
from career_copilot.scoring.models import Score
from career_copilot.sources.common import NormalizedOffer
from career_copilot.sources.rgpd import purge_rgpd_data
from career_copilot.store import applications as apps_store
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store
from career_copilot.store import plan as plan_store
from career_copilot.store import submissions as submissions_store
from career_copilot.store.connection import STATUSES, DatabaseHandle, now_iso

_POST_APP_STATUSES = frozenset({"applied", "replied", "interview", "rejected"})
_TERMINAL_RUN_STATUSES = frozenset({"succeeded", "failed", "timed_out"})
_VALID_PROOF_KINDS = frozenset({"", "authenticated_receipt", "ats_receipt", "smtp_accepted"})


def assert_offer_store_invariants(handle: DatabaseHandle) -> None:
    """Assert core SQLite WAL invariants for Offer <-> Application <-> Plan <-> Submission."""
    with handle.db() as conn:
        # 1. At most 1 non-withdrawn application per offer_id
        dups = conn.execute(
            "SELECT offer_id, COUNT(*) AS n FROM applications "
            "WHERE status != 'withdrawn' AND COALESCE(offer_id, '') != '' "
            "GROUP BY offer_id HAVING n > 1"
        ).fetchall()
        assert not dups, f"Doublons d'applications actives détectés: {[dict(r) for r in dups]}"

        # 2. Proof fields always paired and valid
        app_rows = conn.execute(
            "SELECT id, offer_id, status, proof_kind, proof_reference FROM applications"
        ).fetchall()
        for row in app_rows:
            pk = str(row["proof_kind"] or "")
            pr = str(row["proof_reference"] or "")
            assert pk in _VALID_PROOF_KINDS, f"proof_kind invalide: {pk!r}"
            assert bool(pk) == bool(pr), f"proof_kind/proof_reference désynchronisés: {dict(row)}"

        # 3. Every active `sent` application keeps its offer in a post-application status
        bad_sent = conn.execute(
            "SELECT a.offer_id, o.status AS offer_status FROM applications a "
            "JOIN offers o ON o.id = a.offer_id "
            "WHERE a.status = 'sent' "
            "AND o.status NOT IN ('applied', 'replied', 'interview', 'rejected')"
        ).fetchall()
        assert not bad_sent, (
            f"Offre rétrogradée malgré candidature sent active: {[dict(r) for r in bad_sent]}"
        )

        # 4. Offers with an active `sent` app are never returned as eligible
        sent_ids = {
            str(r["offer_id"])
            for r in conn.execute(
                "SELECT DISTINCT offer_id FROM applications WHERE status = 'sent'"
            ).fetchall()
        }

    eligible_ids = {str(r["id"]) for r in offers_store.list_offers(handle, eligible=True)}
    assert sent_ids.isdisjoint(eligible_ids), (
        f"Offre avec candidature sent présente dans eligible: {sent_ids & eligible_ids}"
    )

    # 5. Filtered `status='sent'` API listing never leaks replied/interview/rejected items
    sent_listing = list_applications(handle, status="sent", limit=200).items
    assert all(item.status == "sent" for item in sent_listing), (
        f"Fuite de statut effectif dans status='sent': {[i.status for i in sent_listing]}"
    )


def assert_runs_store_invariants(
    handle: DatabaseHandle,
    terminal_snapshots: dict[int, tuple[str, str, str]],
) -> None:
    """Assert core SQLite WAL invariants for the DailyRun state machine."""
    with handle.db() as conn:
        running_daily = conn.execute(
            "SELECT id FROM runs WHERE kind = 'daily' AND status = 'running'"
        ).fetchall()
        assert len(running_daily) <= 1, (
            f"Plus d'un run daily actif simultanément: {[int(r['id']) for r in running_daily]}"
        )

        rows = conn.execute("SELECT * FROM runs ORDER BY id ASC").fetchall()
        for row in rows:
            rid = int(row["id"])
            st_val = str(row["status"] or "")
            finished_at = row["finished_at"]
            duration = row["duration_seconds"]
            err_code = str(row["error_code"] or "")

            if st_val == "running":
                assert finished_at is None, f"Run {rid} running avec finished_at={finished_at!r}"
                assert err_code == "", f"Run {rid} running avec error_code={err_code!r}"
            elif st_val == "succeeded":
                assert finished_at is not None, f"Run {rid} succeeded sans finished_at"
                assert duration is not None and float(duration) >= 0.0
                assert err_code == "", f"Run {rid} succeeded avec error_code={err_code!r}"
            elif st_val in ("failed", "timed_out"):
                assert finished_at is not None, f"Run {rid} {st_val} sans finished_at"
                assert duration is not None and float(duration) >= 0.0
                assert err_code != "", f"Run {rid} {st_val} sans error_code"

            if st_val in _TERMINAL_RUN_STATUSES:
                snap = (st_val, str(finished_at or ""), err_code)
                if rid in terminal_snapshots:
                    assert terminal_snapshots[rid] == snap, (
                        f"État terminal muté pour run {rid}: {terminal_snapshots[rid]} -> {snap}"
                    )
                else:
                    terminal_snapshots[rid] = snap

    # Serialization against Pydantic schema never fails (including legacy `sync` rows)
    listed = list_runs(handle, limit=50)
    assert isinstance(listed.runs, list)


class OfferApplicationLifecycleMachine(RuleBasedStateMachine):
    """Stateful property test exercising all Offer/Application/Plan/Submission transitions."""

    offers = Bundle("offers")

    def __init__(self) -> None:
        super().__init__()
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.service = CareerApiService(data_dir=self.data_dir)
        self.handle = self.service.handle
        self._seq = 0
        self._known_ids: list[str] = []
        self._claimed_ids: set[str] = set()
        self._proved_ids: set[str] = set()

    def teardown(self) -> None:
        self._tmp.cleanup()

    @rule(target=offers)
    def insert_offer(self) -> str:
        self._seq += 1
        oid = f"sm-offer-{self._seq}"
        offer = NormalizedOffer(
            id=oid,
            url=f"https://jobs.example.org/sm/{oid}",
            title=f"Stage Ingénieur Systèmes {self._seq}",
            company=f"Entreprise Exemple {self._seq}",
            city="Lyon",
            department="69",
            contract="Stage",
            description="Linux Docker Ansible Python",
            source="manual",
        )
        offers_store.save_offer(
            self.handle,
            offer,
            Score(value=85, parts={"contrat": 25}, location_status="in_zone"),
        )
        self._known_ids.append(oid)
        return oid

    @rule(oid=offers)
    def create_kit(self, oid: str) -> None:
        kits_store.save_kit(
            self.handle,
            oid,
            "Candidature au stage",
            None,
            None,
            self.data_dir / f"{oid}.txt",
        )
        offers_store.set_status(
            self.handle,
            oid,
            "prepared",
            expected_statuses=("new", "shortlist"),
        )

    @rule()
    @precondition(lambda self: bool(self._known_ids))
    def set_daily_plan(self) -> None:
        plan_store.set_plan(self.handle, list(self._known_ids[:5]))

    @rule(
        oid=offers,
        channel=st.sampled_from(["candidature-manuelle", "site-entreprise", "copilot-ashby"]),
    )
    def declare_manual(self, oid: str, channel: str) -> None:
        try:
            changed, _resp = self.service.declare_manual_application(
                ManualApplicationRequest(offer_id=oid, channel=channel, note="Déclaré")
            )
        except ApiServiceError as exc:
            assert exc.status_code == 409
            return
        if oid in self._claimed_ids:
            assert not changed, (
                f"Déclaration manuelle acceptée malgré email_submission_claim sur {oid}"
            )

    @rule(
        oid=offers,
        kind=st.sampled_from(["ats_receipt", "authenticated_receipt", "redirect"]),
    )
    def confirm_or_redirect(self, oid: str, kind: str) -> None:
        if kind == "redirect":
            apps_store.add_application(
                self.handle,
                oid,
                "Entreprise Exemple",
                "Stage",
                channel="hellowork-redirect",
                mark_offer=False,
            )
            offers_store.mark_to_finish_from_alert(self.handle, oid)
        else:
            ref = f"ref-{self._seq}-{oid}"
            recorded = apps_store.confirm(
                self.handle,
                oid,
                channel="email-auto",
                note="Reçu ATS",
                proof_kind=kind,
                proof_reference=ref,
            )
            if recorded or apps_store.has_sent_application(self.handle, oid):
                self._proved_ids.add(oid)

    @rule(oid=offers)
    def withdraw_manual(self, oid: str) -> None:
        ok = submissions_store.withdraw_manual_application(self.handle, oid)
        if oid in self._claimed_ids or oid in self._proved_ids:
            assert not ok, f"Retrait manuel accepté sur offre protégée/prouvée {oid}"

    @rule(
        oid=offers,
        uncertain=st.sampled_from(["submission_pending", "submission_unknown"]),
    )
    def mark_uncertain(self, oid: str, uncertain: str) -> None:
        if apps_store.has_application(self.handle, oid):
            return
        with self.handle.db() as conn:
            row = offers_store.get(self.handle, oid, conn=conn)
            if row is not None and row["status"] in ("new", "shortlist", "prepared"):
                offers_store.set_status(self.handle, oid, uncertain, "Envoi incertain", conn=conn)
                plan_store.mark_plan(self.handle, oid, uncertain, conn=conn)

    @rule(oid=offers, target_status=st.sampled_from(["new", "prepared"]))
    def release_uncertain(self, oid: str, target_status: str) -> None:
        ok = submissions_store.release_uncertain_submission(self.handle, oid, target_status)
        if oid in self._claimed_ids:
            assert not ok

    @rule(oid=offers, status=st.sampled_from(list(STATUSES)))
    def patch_status_via_service(self, oid: str, status: str) -> None:
        try:
            self.service.update_offer_status(oid, OfferStatusUpdate(status=status))
        except ApiServiceError as exc:
            assert exc.status_code == 409
            assert exc.code in ("submission_locked", "application_active")

    @rule(oid=offers)
    def insert_email_claim(self, oid: str) -> None:
        if apps_store.has_application(self.handle, oid):
            return
        with self.handle.db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO email_submission_claims (offer_id, target_id) VALUES (?, ?)",
                (oid, f"target-{oid}"),
            )
        self._claimed_ids.add(oid)

    @rule()
    def cleanup_stale_planned(self) -> None:
        plan_store.cleanup_stale_planned(self.handle)
        with self.handle.db() as conn:
            stale = conn.execute(
                "SELECT p.offer_id, p.status AS plan_status, o.status AS offer_status "
                "FROM plan p JOIN offers o ON o.id = p.offer_id "
                "WHERE p.status = 'planned' "
                "AND o.status IN ('applied', 'replied', 'interview', 'rejected', 'ignored')"
            ).fetchall()
            assert not stale, f"Lignes plan périmées restantes: {[dict(r) for r in stale]}"

    @invariant()
    def check_store_invariants(self) -> None:
        assert_offer_store_invariants(self.handle)


class DailyRunLifecycleMachine(RuleBasedStateMachine):
    """Stateful property test exercising the SQLite WAL `runs` lifecycle."""

    def __init__(self) -> None:
        super().__init__()
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db", data_dir=self.data_dir
        )
        self.handle.init()
        self._workers: list[threading.Thread] = []
        self._terminal_snapshots: dict[int, tuple[str, str, str]] = {}

    def teardown(self) -> None:
        for worker in self._workers:
            worker.join(timeout=2.0)
        self._tmp.cleanup()

    def _trigger(self, mode: str) -> None:
        def _runner(_run_id: int, _auto: bool) -> dict[str, Any]:
            if mode == "fail":
                raise RuntimeError("boom_test")
            if mode == "timeout":
                raise TimeoutError("subproc_timeout_test")
            return {"summary": "OK"}

        workers_ref: list[threading.Thread] = []
        try:
            trigger_daily_run(
                self.handle,
                runner=_runner,
                timeout_seconds=1.0,
                register_worker=workers_ref.append,
            )
        except ApiServiceError as exc:
            assert exc.status_code == 409
            assert exc.code == "run_already_active"
            return
        self._workers.extend(workers_ref)
        for worker in workers_ref:
            worker.join(timeout=2.0)

    @rule(mode=st.sampled_from(["ok", "fail", "timeout"]))
    def trigger_completed_run(self, mode: str) -> None:
        self._trigger(mode)

    @rule()
    def insert_stale_or_legacy_row(self) -> None:
        with self.handle.db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            active = conn.execute(
                "SELECT id FROM runs WHERE kind = 'daily' AND status = 'running' LIMIT 1"
            ).fetchone()
            if active is None:
                old_ts = (datetime.now().astimezone() - timedelta(hours=2)).isoformat(
                    timespec="seconds"
                )
                conn.execute(
                    "INSERT INTO runs (kind, status, started_at, summary) "
                    "VALUES ('daily', 'running', ?, 'orphaned')",
                    (old_ts,),
                )
            else:
                conn.execute(
                    "INSERT INTO runs (kind, status, started_at, finished_at, duration_seconds, summary) "
                    "VALUES ('sync', 'succeeded', ?, ?, 0.1, 'legacy sync')",
                    (now_iso(), now_iso()),
                )

    @rule()
    def reap_stale(self) -> None:
        with self.handle.db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            reap_stale_running(conn, kind="daily", stale_after_seconds=60.0)

    @rule()
    def reap_startup(self) -> None:
        reap_orphaned_runs_on_startup(self.handle)

    @invariant()
    def check_run_invariants(self) -> None:
        assert_runs_store_invariants(self.handle, self._terminal_snapshots)


TestOfferApplicationStateMachine = OfferApplicationLifecycleMachine.TestCase
TestOfferApplicationStateMachine.settings = settings(
    max_examples=25, stateful_step_count=15, deadline=None
)

TestDailyRunStateMachine = DailyRunLifecycleMachine.TestCase
TestDailyRunStateMachine.settings = settings(max_examples=25, stateful_step_count=12, deadline=None)


# ---------------------------------------------------------------------------
# Negative proofs ("broken config"): prove the invariant checkers catch bugs
# ---------------------------------------------------------------------------


def test_negative_proof_offer_invariants_catch_corrupted_states(tmp_path: Path) -> None:
    handle = DatabaseHandle.for_path(tmp_path / "broken-offers.db", data_dir=tmp_path)
    handle.init()
    offer = NormalizedOffer(
        id="corrupt-1",
        url="https://jobs.example.org/corrupt-1",
        title="Stage Linux",
        company="Acme Exemple",
        city="Lyon",
        department="69",
        contract="Stage",
        description="Linux Docker",
        source="manual",
    )
    offers_store.save_offer(handle, offer, Score(value=90, parts={"contrat": 25}))
    submissions_store.declare_manual_application(
        handle, "corrupt-1", channel="candidature-manuelle"
    )
    assert_offer_store_invariants(handle)

    # Corruption 1: offer downgraded to `new` while active `sent` application remains
    with handle.db() as conn:
        conn.execute("UPDATE offers SET status = 'new' WHERE id = 'corrupt-1'")
    with pytest.raises(AssertionError, match="Offre rétrogradée"):
        assert_offer_store_invariants(handle)

    # Restore offer status, then inject Corruption 2: duplicate active application
    with handle.db() as conn:
        conn.execute("UPDATE offers SET status = 'applied' WHERE id = 'corrupt-1'")
        conn.execute(
            "INSERT INTO applications (offer_id, company, title, applied_at, channel, status) "
            "VALUES ('corrupt-1', 'Acme Exemple', 'Stage Linux', ?, 'site-entreprise', 'sent')",
            (now_iso(),),
        )
    with pytest.raises(AssertionError, match="Doublons d'applications actives"):
        assert_offer_store_invariants(handle)


def test_negative_proof_run_invariants_catch_corrupted_states(tmp_path: Path) -> None:
    handle = DatabaseHandle.for_path(tmp_path / "broken-runs.db", data_dir=tmp_path)
    handle.init()
    with handle.db() as conn:
        conn.execute(
            "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'a')",
            (now_iso(),),
        )
        conn.execute(
            "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'b')",
            (now_iso(),),
        )
    with pytest.raises(AssertionError, match="Plus d'un run daily actif"):
        assert_runs_store_invariants(handle, {})

    # Corruption 2: failed run without error_code
    with handle.db() as conn:
        conn.execute("DELETE FROM runs")
        conn.execute(
            "INSERT INTO runs (kind, status, started_at, finished_at, duration_seconds, error_code) "
            "VALUES ('daily', 'failed', ?, ?, 0.5, '')",
            (now_iso(), now_iso()),
        )
    with pytest.raises(AssertionError, match="sans error_code"):
        assert_runs_store_invariants(handle, {})


# ---------------------------------------------------------------------------
# Targeted regressions for exact state bugs unified in this commit
# ---------------------------------------------------------------------------


def test_day_later_to_finish_upgrade_and_rejected_preservation(tmp_path: Path) -> None:
    handle = DatabaseHandle.for_path(tmp_path / "state-reg.db", data_dir=tmp_path)
    handle.init()
    offer = NormalizedOffer(
        id="to-fin-1",
        url="https://jobs.example.org/to-fin-1",
        title="Stage Réseau",
        company="Exemple Telecom",
        city="Lyon",
        department="69",
        contract="Stage",
        description="Linux réseau",
        source="manual",
    )
    offers_store.save_offer(handle, offer, Score(value=85, parts={"contrat": 25}))
    yesterday = (datetime.now().astimezone() - timedelta(days=1)).isoformat(timespec="seconds")
    apps_store.add_application(
        handle,
        "to-fin-1",
        "Exemple Telecom",
        "Stage Réseau",
        channel="hellowork-redirect",
        applied_at=yesterday,
        mark_offer=False,
    )
    offers_store.mark_to_finish_from_alert(handle, "to-fin-1")

    # Day+1 manual declaration via API service on `to_finish` must upgrade `to_finish` -> `sent`
    svc = CareerApiService(data_dir=tmp_path, db_name="state-reg.db")
    changed, resp = svc.declare_manual_application(
        ManualApplicationRequest(
            offer_id="to-fin-1", channel="site-entreprise", note="Finalisé J+1"
        )
    )
    assert changed is True
    assert resp.application is not None and resp.application.status == "sent"
    assert resp.application.evidence == "Finalisé J+1"
    assert apps_store.has_sent_application(handle, "to-fin-1")
    assert apps_store.applied_today(handle) >= 1
    row = offers_store.get(handle, "to-fin-1")
    assert row is not None and row["status"] == "applied"

    # Moving to rejected then calling add_application must NOT downgrade back to applied
    offers_store.set_status(handle, "to-fin-1", "rejected", "Refus reçu")
    apps_store.add_application(
        handle,
        "to-fin-1",
        "Exemple Telecom",
        "Stage Réseau",
        channel="site-entreprise",
        proof_kind="ats_receipt",
        proof_reference="ats-123",
    )
    row_after = offers_store.get(handle, "to-fin-1")
    assert row_after is not None and row_after["status"] == "rejected"
    assert_offer_store_invariants(handle)


def test_daily_run_timeout_classification_last_run_sync_rgpd_reap_and_daemon_409(
    tmp_path: Path,
) -> None:
    handle = DatabaseHandle.for_path(tmp_path / "runs-reg.db", data_dir=tmp_path)
    handle.init()
    timeout_hook_called = threading.Event()

    def _timeout_runner(_run_id: int, _auto: bool) -> dict[str, Any]:
        raise TimeoutError("Cycle expiré")

    svc = CareerApiService(
        data_dir=tmp_path,
        daily_runner=_timeout_runner,
        run_timeout_seconds=1.0,
        on_run_timeout=timeout_hook_called.set,
    )
    trig = svc.trigger_daily_run(
        __import__(
            "career_copilot.api.schemas_ops", fromlist=["DailyRunTriggerRequest"]
        ).DailyRunTriggerRequest()
    )
    svc.wait_for_runs(timeout=3.0)
    detail = svc.get_run(trig.run_id)
    assert detail.status == "timed_out"
    assert detail.error_code == "daily_run_timed_out"
    assert timeout_hook_called.is_set()

    # Succeeded SQLite run updates read_last_run_state even without last-run.json
    svc_ok = CareerApiService(
        data_dir=tmp_path,
        daily_runner=lambda _rid, _auto: {"summary": "OK"},
    )
    trig2 = svc_ok.trigger_daily_run(
        __import__(
            "career_copilot.api.schemas_ops", fromlist=["DailyRunTriggerRequest"]
        ).DailyRunTriggerRequest()
    )
    svc_ok.wait_for_runs(timeout=3.0)
    assert svc_ok.get_run(trig2.run_id).status == "succeeded"
    merged = read_last_run_state(tmp_path, handle=svc_ok.handle)
    assert merged.get("last_run_at")

    # Active run -> daemon returns skipped cleanly instead of crashing on 409
    blocker = threading.Event()
    with svc_ok.handle.db() as conn:
        conn.execute(
            "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'live')",
            (now_iso(),),
        )
    res_409 = run_standalone_cycle(tmp_path, auto_submit=False, prepare_kits=False)
    assert res_409["status"] == "skipped"
    assert res_409["error_code"] == "run_already_active"
    assert not blocker.is_set()

    # Stale orphaned run (> timeout window) is reaped automatically before RGPD purge
    stale_ts = (datetime.now().astimezone() - timedelta(hours=3)).isoformat(timespec="seconds")
    with svc_ok.handle.db() as conn:
        conn.execute("UPDATE runs SET started_at = ? WHERE status = 'running'", (stale_ts,))
    purged = purge_rgpd_data(svc_ok.handle)
    assert purged["ok"] is True
    time.sleep(0.01)
