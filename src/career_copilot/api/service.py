"""Pure standalone career domain service backing the FastAPI routes."""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from career_copilot import __version__
from career_copilot.api.analytics_service import (
    build_analytics,
    build_followups,
    build_interview_prep_brief,
    build_quality_summary,
    build_setup_status,
    read_last_run_state,
)
from career_copilot.api.applications_service import (
    acknowledge_followup,
    create_application,
    declare_manual_application,
    list_applications,
    withdraw_manual_application,
)
from career_copilot.api.kit_generator import generate_offer_kit
from career_copilot.api.offers_service import (
    get_offer_cv_pdf,
    get_offer_letter,
    get_offer_letter_pdf,
    list_kits,
    list_offers,
    row_to_offer_detail,
)
from career_copilot.api.preview_service import get_offer_document_preview
from career_copilot.api.runs_service import (
    DEFAULT_RUN_TIMEOUT_SECONDS,
    ApiServiceError,
    get_run,
    list_runs,
    trigger_daily_run,
    trigger_sync_run,
)
from career_copilot.api.schemas import (
    AnalyticsResponse,
    ApplicationCreateRequest,
    ApplicationListResponse,
    ApplicationSummary,
    DailyRunTriggerRequest,
    DailyRunTriggerResponse,
    FollowupAckResponse,
    FollowupListResponse,
    HealthCheckDetail,
    HealthMigrationsCheck,
    HealthResponse,
    HealthWalCheck,
    InterviewPrepBrief,
    KitListResponse,
    KitSummary,
    ManualApplicationRequest,
    ManualApplicationResponse,
    ManualWithdrawalResponse,
    OfferDetail,
    OfferLetterResponse,
    OfferListResponse,
    OfferStatusUpdate,
    QualitySummaryResponse,
    RunDetailResponse,
    RunListResponse,
    SetupProfileUpdateRequest,
    SetupStatusResponse,
    StatusCounts,
    StatusLastSummary,
    StatusResponse,
    SyncRunTriggerRequest,
    SyncRunTriggerResponse,
)
from career_copilot.db.migrations import current_version
from career_copilot.paths import PROFILE_FILENAME, resolve_db_path
from career_copilot.profile import (
    CandidateProfileConfig,
    load_profile,
    save_profile_payload,
)
from career_copilot.store import STATUSES, DatabaseHandle, now_iso
from career_copilot.store import applications as apps_store
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store
from career_copilot.store import plan as plan_store
from career_copilot.store import submissions as submissions_store


class CareerApiService:
    """Explicitly injected career domain service (no global module coupling)."""

    def __init__(
        self,
        *,
        data_dir: Path | str,
        profile_path: Path | str | None = None,
        db_name: str | None = None,
        daily_runner: Callable[[int, bool], dict[str, Any] | None] | None = None,
        sync_runner: Callable[[str], int] | None = None,
        run_timeout_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.db_path = resolve_db_path(self.data_dir, db_name=db_name)
        self.profile_file = (
            Path(profile_path) if profile_path is not None else self.data_dir / PROFILE_FILENAME
        )
        self.handle = DatabaseHandle.for_path(self.db_path, data_dir=self.data_dir)
        self._daily_runner = daily_runner
        self._sync_runner = sync_runner
        self._run_timeout_seconds = float(run_timeout_seconds)
        self._workers_lock = threading.Lock()
        self._active_workers: set[threading.Thread] = set()
        self._started_monotonic = time.monotonic()
        self.handle.init()

    def _register_worker(self, worker: threading.Thread) -> None:
        with self._workers_lock:
            self._active_workers.add(worker)

    def _unregister_worker(self, worker: threading.Thread) -> None:
        with self._workers_lock:
            self._active_workers.discard(worker)

    def wait_for_runs(self, timeout: float = 5.0) -> bool:
        """Wait for all active background run workers to finish (test/shutdown helper)."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            with self._workers_lock:
                workers = [w for w in self._active_workers if w.is_alive()]
            if not workers:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            workers[0].join(timeout=min(remaining, 0.25))

    def _profile(self) -> CandidateProfileConfig:
        return load_profile(self.profile_file)

    def _schema_info(self) -> tuple[bool, int]:
        with self.handle.db() as conn:
            mode_row = conn.execute("PRAGMA journal_mode").fetchone()
            journal_mode = str(mode_row[0]).lower() if mode_row else ""
            schema_ver = current_version(conn)
        return journal_mode == "wal", schema_ver

    def healthz(self) -> HealthResponse:
        uptime = round(max(0.0, time.monotonic() - self._started_monotonic), 3)
        try:
            wal_ok, schema_ver = self._schema_info()
        except (sqlite3.Error, OSError, ValueError):
            return HealthResponse(
                status="error",
                version=__version__,
                uptime_s=uptime,
                checked_at=now_iso(),
                checks=HealthCheckDetail(
                    sqlite_wal=HealthWalCheck(status="error"),
                    migrations=HealthMigrationsCheck(status="error", user_version=0),
                    profile_configured=False,
                ),
            )
        cfg = self._profile()
        healthy = wal_ok and schema_ver > 0
        return HealthResponse(
            status="ok" if healthy else "degraded",
            version=__version__,
            uptime_s=uptime,
            checked_at=now_iso(),
            checks=HealthCheckDetail(
                sqlite_wal=HealthWalCheck(status="ok" if wal_ok else "degraded"),
                migrations=HealthMigrationsCheck(
                    status="ok" if schema_ver > 0 else "degraded",
                    user_version=schema_ver,
                ),
                profile_configured=cfg.configured,
            ),
        )

    def status(self) -> StatusResponse:
        _, schema_ver = self._schema_info()
        cfg = self._profile()
        summary = apps_store.stats(self.handle)
        by_status = offers_store.counts(self.handle)
        offers_active = sum(
            by_status.get(st, 0) for st in ("new", "shortlist", "prepared", "to_finish")
        )
        last_state = read_last_run_state(self.data_dir)
        raw_last = last_state.get("last_summary")
        last_summary = (
            StatusLastSummary(
                lm_generated=max(0, int(raw_last.get("lm_generated") or 0)),
                lm_failed=max(0, int(raw_last.get("lm_failed") or 0)),
                errors=[str(err) for err in (raw_last.get("errors") or [])],
            )
            if isinstance(raw_last, dict)
            else StatusLastSummary()
        )
        workspace_label = self.data_dir.name or "local"
        cand_name = str(cfg.candidate.get("name") or "").strip() if cfg.configured else ""
        return StatusResponse(
            version=__version__,
            schema_version=schema_ver,
            workspace_label=workspace_label,
            candidate_name=cand_name,
            profile_configured=cfg.configured,
            preset_id=cfg.preset_id,
            contracts=list(cfg.contracts),
            db_ok=True,
            offers_active=offers_active,
            applications_total=summary["candidatures"],
            last_run_at=str(last_state["last_run_at"]) if last_state.get("last_run_at") else None,
            last_auto_success_at=(
                str(last_state["last_auto_success_at"])
                if last_state.get("last_auto_success_at")
                else None
            ),
            last_summary=last_summary,
            counts=StatusCounts(
                offers_total=summary["offres"],
                offers_by_status=by_status,
                offers_by_zone=offers_store.zone_counts(self.handle),
                kits_total=summary["dossiers"],
                applications_sent=summary["candidatures"],
                applied_today=summary["aujourd'hui"],
                planned_today=plan_store.plan_count(self.handle),
                unreconciled_submissions=submissions_store.has_unreconciled_submissions(
                    self.handle
                ),
            ),
            checked_at=now_iso(),
        )

    def quality_summary(self) -> QualitySummaryResponse:
        return build_quality_summary(self.handle, self.data_dir)

    def list_offers(
        self,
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
        normalized_status: str | None = None
        if status is not None and status != "":
            parts = [s.strip().lower() for s in status.split(",") if s.strip()]
            if not parts or not all(s in STATUSES for s in parts):
                raise ApiServiceError(
                    400,
                    f"Statut invalide (autorisés : {', '.join(STATUSES)})",
                    code="invalid_status",
                )
            normalized_status = ",".join(parts)
        norm_loc = (location or "").strip().lower() or None
        if norm_loc is not None and norm_loc not in {"in_zone", "unknown", "out_zone"}:
            raise ApiServiceError(400, "Filtre location invalide.", code="invalid_location")
        norm_sort = (sort or "").strip().lower() or None
        if norm_sort is not None and norm_sort not in {"score", "priority", "recent"}:
            raise ApiServiceError(400, "Tri demandé invalide.", code="invalid_sort")
        return list_offers(
            self.handle,
            track=track,
            status=normalized_status,
            q=q,
            company=company,
            exact_company=exact_company,
            min_score=min_score,
            zone=zone,
            location=norm_loc,
            sort=norm_sort,
            eligible=eligible,
            limit=limit,
            offset=offset,
        )

    def get_offer(self, offer_id: str) -> OfferDetail | None:
        row = offers_store.get(self.handle, offer_id)
        if row is None:
            return None
        kit = kits_store.kit_for(self.handle, offer_id)
        return row_to_offer_detail(row, has_kit=kit is not None)

    def update_offer_status(self, offer_id: str, payload: OfferStatusUpdate) -> OfferDetail | None:
        updated = offers_store.set_status(self.handle, offer_id, payload.status, payload.note)
        if not updated:
            return None
        if payload.status in ("applied", "replied", "interview") and not apps_store.has_application(
            self.handle, offer_id
        ):
            row = offers_store.get(self.handle, offer_id)
            if row is not None:
                apps_store.add_application(
                    self.handle,
                    offer_id,
                    str(row["company"] or ""),
                    str(row["title"] or ""),
                    channel="candidature-manuelle",
                    evidence=payload.note or "Statut mis à jour depuis la fiche offre",
                )
        return self.get_offer(offer_id)

    def get_offer_letter(self, offer_id: str) -> OfferLetterResponse:
        return get_offer_letter(self.handle, self.data_dir, offer_id)

    def get_offer_letter_pdf(self, offer_id: str) -> tuple[bytes, str]:
        return get_offer_letter_pdf(self.handle, self.data_dir, offer_id)

    def get_offer_cv_pdf(self, offer_id: str, *, category: str | None = None) -> tuple[bytes, str]:
        return get_offer_cv_pdf(self.handle, self.data_dir, offer_id, category=category)

    def get_offer_preview_png(
        self, offer_id: str, kind: str, *, category: str | None = None
    ) -> dict[str, Any]:
        return get_offer_document_preview(
            self.handle,
            self.data_dir,
            self.profile_file,
            offer_id,
            kind,
            category=category,
        )

    def generate_offer_kit(
        self,
        offer_id: str,
        *,
        template: str | None = None,
        allow_ai: bool = True,
    ) -> tuple[bool, KitSummary]:
        return generate_offer_kit(
            self.handle,
            self.data_dir,
            self.profile_file,
            offer_id,
            template=template,
            allow_ai=allow_ai,
        )

    def list_kits(self, *, ready_only: bool = False, limit: int = 100) -> KitListResponse:
        return list_kits(
            self.handle,
            data_dir=self.data_dir,
            ready_only=ready_only,
            limit=limit,
        )

    def list_applications(
        self,
        *,
        include_legacy: bool = True,
        status: str | None = None,
        limit: int = 50,
        since_days: int | None = None,
    ) -> ApplicationListResponse:
        return list_applications(
            self.handle,
            data_dir=self.data_dir,
            include_legacy=include_legacy,
            status=status,
            limit=limit,
            since_days=since_days,
        )

    def create_application(self, payload: ApplicationCreateRequest) -> ApplicationSummary:
        return create_application(self.handle, payload)

    def declare_manual_application(
        self, payload: ManualApplicationRequest
    ) -> tuple[bool, ManualApplicationResponse]:
        return declare_manual_application(self.handle, payload)

    def withdraw_manual_application(
        self, offer_id: str, *, url: str | None = None
    ) -> ManualWithdrawalResponse:
        return withdraw_manual_application(self.handle, offer_id, url=url)

    def list_followups(self, *, due_only: bool = False) -> FollowupListResponse:
        return build_followups(self.handle, due_only=due_only)

    def acknowledge_followup(self, offer_id: str, *, note: str = "") -> FollowupAckResponse:
        return acknowledge_followup(self.handle, offer_id, note=note)

    def analytics(self) -> AnalyticsResponse:
        return build_analytics(self.handle, self.data_dir)

    def list_runs(self, *, limit: int = 8) -> RunListResponse:
        return list_runs(self.handle, limit=limit)

    def get_run(self, run_id: int) -> RunDetailResponse:
        run = get_run(self.handle, run_id)
        if run is None:
            raise ApiServiceError(404, "Cycle introuvable", code="run_not_found")
        return run

    def trigger_daily_run(self, payload: DailyRunTriggerRequest) -> DailyRunTriggerResponse:
        return trigger_daily_run(
            self.handle,
            auto_submit=payload.auto_submit,
            runner=self._daily_runner,
            timeout_seconds=self._run_timeout_seconds,
            register_worker=self._register_worker,
            unregister_worker=self._unregister_worker,
        )

    def trigger_sync_run(self, payload: SyncRunTriggerRequest) -> SyncRunTriggerResponse:
        return trigger_sync_run(
            self.handle,
            source=payload.source,
            runner=self._sync_runner,
            timeout_seconds=self._run_timeout_seconds,
        )

    def get_interview_prep(self, offer_id: str) -> InterviewPrepBrief | None:
        return build_interview_prep_brief(self.handle, self.data_dir, self._profile(), offer_id)

    def get_offer_dossier(self, offer_id: str) -> dict[str, Any]:
        from career_copilot.api.offers_service import get_offer_dossier_json

        return get_offer_dossier_json(self.handle, self.data_dir, offer_id)

    def get_setup(self) -> SetupStatusResponse:
        return build_setup_status(self._profile(), self.data_dir)

    def update_setup(self, payload: SetupProfileUpdateRequest) -> SetupStatusResponse:
        raw = payload.model_dump(exclude_none=True)
        save_profile_payload(raw, path=self.profile_file)
        return self.get_setup()
