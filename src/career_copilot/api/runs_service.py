"""Bounded daily/sync run persistence and async worker execution for Career Copilot API."""

from __future__ import annotations

import concurrent.futures
import logging
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Literal, cast

from career_copilot.api.schemas_ops import (
    DailyRunTriggerResponse,
    RunDetailResponse,
    RunListResponse,
    RunStatus,
    RunSummary,
    SyncRunTriggerResponse,
)
from career_copilot.store.connection import DatabaseHandle, now_iso

DEFAULT_RUN_TIMEOUT_SECONDS = 900.0
_MIN_TIMEOUT_SECONDS = 0.05
LOGGER = logging.getLogger(__name__)


class ApiServiceError(RuntimeError):
    """Typed domain error carrying HTTP status code and machine-readable error code."""

    def __init__(self, status_code: int, detail: str, *, code: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code


def _normalize_timeout(timeout_seconds: float | None) -> float:
    raw = DEFAULT_RUN_TIMEOUT_SECONDS if timeout_seconds is None else float(timeout_seconds)
    return max(_MIN_TIMEOUT_SECONDS, raw)


def _row_to_run_summary(row: sqlite3.Row) -> RunSummary:
    return RunSummary(
        id=int(row["id"]),
        kind=cast(Literal["daily", "sync"], str(row["kind"])),
        status=cast(RunStatus, str(row["status"])),
        started_at=str(row["started_at"]),
        duration_seconds=(
            float(row["duration_seconds"]) if row["duration_seconds"] is not None else None
        ),
        summary=str(row["summary"] or ""),
    )


def _row_to_run_detail(row: sqlite3.Row) -> RunDetailResponse:
    run_id = int(row["id"])
    return RunDetailResponse(
        id=run_id,
        run_id=run_id,
        kind=cast(Literal["daily", "sync"], str(row["kind"])),
        status=cast(RunStatus, str(row["status"])),
        started_at=str(row["started_at"]),
        finished_at=str(row["finished_at"]) if row["finished_at"] is not None else None,
        duration_seconds=(
            float(row["duration_seconds"]) if row["duration_seconds"] is not None else None
        ),
        summary=str(row["summary"] or ""),
        error_code=str(row["error_code"] or ""),
        synced_messages=int(row["synced_messages"] or 0),
    )


class SubprocessTracker:
    """Thread-safe registry of active run subprocesses cleanly terminated on shutdown."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._procs: set[subprocess.Popen[str]] = set()

    def register(self, proc: subprocess.Popen[str]) -> None:
        with self._lock:
            self._procs.add(proc)

    def unregister(self, proc: subprocess.Popen[str]) -> None:
        with self._lock:
            self._procs.discard(proc)

    def terminate_all(self, *, grace_seconds: float = 2.0) -> None:
        with self._lock:
            procs = list(self._procs)
        for proc in procs:
            if proc.poll() is not None:
                continue
            try:
                proc.terminate()
            except OSError:
                continue
        for proc in procs:
            if proc.poll() is not None:
                continue
            try:
                proc.wait(timeout=grace_seconds)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except (OSError, subprocess.TimeoutExpired):
                    pass


def reap_orphaned_runs_on_startup(handle: DatabaseHandle) -> int:
    """Mark leftover `running` rows from a previous crashed/restarted server as failed."""
    try:
        with handle.db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "UPDATE runs SET status = 'failed', finished_at = ?, duration_seconds = 0.0, "
                "summary = ?, error_code = 'server_restarted' WHERE status = 'running'",
                (now_iso(), "Serveur redémarré avant la fin du cycle"),
            )
            return int(cur.rowcount or 0)
    except (OSError, sqlite3.Error):
        return 0


def _reap_stale_running(
    conn: sqlite3.Connection,
    *,
    kind: Literal["daily", "sync"],
    stale_after_seconds: float,
) -> None:
    """Transition orphaned `running` rows older than the timeout window to `timed_out`."""
    rows = conn.execute(
        "SELECT id, started_at FROM runs WHERE kind = ? AND status = 'running'",
        (kind,),
    ).fetchall()
    if not rows:
        return
    now = datetime.now().astimezone()
    grace = timedelta(seconds=max(1.0, stale_after_seconds + 5.0))
    for row in rows:
        try:
            started = datetime.fromisoformat(str(row["started_at"]))
            if started.tzinfo is None:
                started = started.replace(tzinfo=now.tzinfo)
        except ValueError:
            started = now - grace - timedelta(seconds=1)
        if now - started >= grace:
            duration = round(max(0.0, (now - started).total_seconds()), 3)
            conn.execute(
                "UPDATE runs SET status = 'timed_out', finished_at = ?, duration_seconds = ?, "
                "summary = ?, error_code = 'run_stale_timeout' WHERE id = ? AND status = 'running'",
                (
                    now_iso(),
                    duration,
                    "Cycle précédent expiré (nettoyage automatique)",
                    int(row["id"]),
                ),
            )


def _finalize_run(
    handle: DatabaseHandle,
    run_id: int,
    *,
    status: RunStatus,
    duration_seconds: float,
    summary: str,
    error_code: str = "",
    synced_messages: int | None = None,
) -> None:
    with handle.db() as conn:
        if synced_messages is None:
            conn.execute(
                "UPDATE runs SET status = ?, finished_at = ?, duration_seconds = ?, "
                "summary = ?, error_code = ? WHERE id = ? AND status = 'running'",
                (status, now_iso(), duration_seconds, summary, error_code, run_id),
            )
        else:
            conn.execute(
                "UPDATE runs SET status = ?, finished_at = ?, duration_seconds = ?, "
                "summary = ?, error_code = ?, synced_messages = ? WHERE id = ? AND status = 'running'",
                (
                    status,
                    now_iso(),
                    duration_seconds,
                    summary,
                    error_code,
                    max(0, int(synced_messages)),
                    run_id,
                ),
            )


def list_runs(handle: DatabaseHandle, *, limit: int = 8) -> RunListResponse:
    bounded = max(1, min(int(limit), 50))
    with handle.db() as conn:
        rows = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (bounded,)).fetchall()
    return RunListResponse(runs=[_row_to_run_summary(row) for row in rows])


def get_run(handle: DatabaseHandle, run_id: int) -> RunDetailResponse | None:
    with handle.db() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (int(run_id),)).fetchone()
    return _row_to_run_detail(row) if row is not None else None


def _run_daily_worker(
    handle: DatabaseHandle,
    *,
    run_id: int,
    auto_submit: bool,
    runner: Callable[[int, bool], dict[str, Any] | None],
    timeout_seconds: float,
    on_done: Callable[[threading.Thread], None] | None = None,
) -> None:
    t0 = time.monotonic()
    final_status: RunStatus = "failed"
    final_summary = "Erreur inattendue lors du cycle quotidien"
    final_error_code = "daily_run_failed"
    executor = concurrent.futures.ThreadPoolExecutor(
        max_workers=1,
        thread_name_prefix=f"career-daily-exec-{run_id}",
    )
    try:
        future = executor.submit(runner, run_id, bool(auto_submit))
        try:
            exc = future.exception(timeout=timeout_seconds)
        except concurrent.futures.TimeoutError:
            future.cancel()
            final_status = "timed_out"
            final_error_code = "daily_run_timed_out"
            final_summary = f"Cycle quotidien expiré après {timeout_seconds:g}s"
        else:
            if exc is not None:
                if not isinstance(exc, Exception):
                    raise exc
                LOGGER.warning("Daily run %s failed (%s)", run_id, type(exc).__name__)
                final_status = "failed"
                final_error_code = "daily_run_failed"
                final_summary = str(exc) or type(exc).__name__
            else:
                res = future.result(timeout=0)
                final_status = "succeeded"
                final_error_code = ""
                if isinstance(res, dict) and res.get("summary"):
                    final_summary = str(res["summary"])
                else:
                    final_summary = "Cycle quotidien terminé"
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        duration = round(max(0.0, time.monotonic() - t0), 3)
        try:
            _finalize_run(
                handle,
                run_id,
                status=final_status,
                duration_seconds=duration,
                summary=final_summary,
                error_code=final_error_code,
            )
        finally:
            if on_done is not None:
                on_done(threading.current_thread())


def trigger_daily_run(
    handle: DatabaseHandle,
    *,
    auto_submit: bool = False,
    runner: Callable[[int, bool], dict[str, Any] | None] | None = None,
    timeout_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
    register_worker: Callable[[threading.Thread], None] | None = None,
    unregister_worker: Callable[[threading.Thread], None] | None = None,
) -> DailyRunTriggerResponse:
    """Start an async bounded daily run (503 if unconfigured, 409 if active)."""
    if runner is None:
        raise ApiServiceError(
            503,
            "Aucun runner quotidien n'est configuré sur cette instance",
            code="runner_not_configured",
        )

    bounded_timeout = _normalize_timeout(timeout_seconds)
    started_at = now_iso()
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _reap_stale_running(conn, kind="daily", stale_after_seconds=bounded_timeout)
        active = conn.execute(
            "SELECT id FROM runs WHERE kind = 'daily' AND status = 'running' LIMIT 1"
        ).fetchone()
        if active is not None:
            raise ApiServiceError(
                409,
                "Un cycle quotidien est déjà en cours",
                code="run_already_active",
            )
        cursor = conn.execute(
            "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, ?)",
            (started_at, "auto_submit=true" if auto_submit else "auto_submit=false"),
        )
        run_id = int(cursor.lastrowid or 0)

    worker = threading.Thread(
        target=_run_daily_worker,
        kwargs={
            "handle": handle,
            "run_id": run_id,
            "auto_submit": bool(auto_submit),
            "runner": runner,
            "timeout_seconds": bounded_timeout,
            "on_done": unregister_worker,
        },
        name=f"career-daily-run-{run_id}",
        daemon=True,
    )
    if register_worker is not None:
        register_worker(worker)
    try:
        worker.start()
    except RuntimeError as exc:
        if unregister_worker is not None:
            unregister_worker(worker)
        _finalize_run(
            handle,
            run_id,
            status="failed",
            duration_seconds=0.0,
            summary=str(exc) or "Impossible de démarrer le worker",
            error_code="daily_worker_start_failed",
        )
        return DailyRunTriggerResponse(run_id=run_id, status="failed")

    return DailyRunTriggerResponse(run_id=run_id, status="running")


def trigger_sync_run(
    handle: DatabaseHandle,
    *,
    source: str = "imap",
    runner: Callable[[str], int] | None = None,
    timeout_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
) -> SyncRunTriggerResponse:
    """Record and execute a bounded inbox sync run with guaranteed final state."""
    if runner is None:
        raise ApiServiceError(
            503,
            "Aucun runner de synchronisation n'est configuré sur cette instance",
            code="runner_not_configured",
        )

    bounded_timeout = _normalize_timeout(timeout_seconds)
    started_at = now_iso()
    t0 = time.monotonic()
    with handle.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _reap_stale_running(conn, kind="sync", stale_after_seconds=bounded_timeout)
        active = conn.execute(
            "SELECT id FROM runs WHERE kind = 'sync' AND status = 'running' LIMIT 1"
        ).fetchone()
        if active is not None:
            raise ApiServiceError(
                409,
                "Une synchronisation est déjà en cours",
                code="run_already_active",
            )
        cursor = conn.execute(
            "INSERT INTO runs (kind, status, started_at, summary) VALUES ('sync', 'running', ?, ?)",
            (started_at, f"source={source}"),
        )
        run_id = int(cursor.lastrowid or 0)

    synced_messages = 0
    status: RunStatus = "failed"
    error_code = "sync_failed"
    summary = f"Échec inattendu de la synchronisation {source}"
    executor = concurrent.futures.ThreadPoolExecutor(
        max_workers=1,
        thread_name_prefix=f"career-sync-exec-{run_id}",
    )
    try:
        future = executor.submit(runner, source)
        try:
            exc = future.exception(timeout=bounded_timeout)
        except concurrent.futures.TimeoutError:
            future.cancel()
            status = "timed_out"
            error_code = "sync_timed_out"
            summary = f"Synchronisation {source} expirée après {bounded_timeout:g}s"
        else:
            if exc is not None:
                if not isinstance(exc, Exception):
                    raise exc
                LOGGER.warning("Sync run %s failed (%s)", run_id, type(exc).__name__)
                status = "failed"
                error_code = "sync_failed"
                summary = str(exc) or type(exc).__name__
            else:
                try:
                    synced_messages = max(0, int(future.result(timeout=0)))
                except (TypeError, ValueError) as conv_exc:
                    LOGGER.warning("Sync run %s returned invalid count", run_id)
                    status = "failed"
                    error_code = "sync_failed"
                    summary = str(conv_exc) or type(conv_exc).__name__
                else:
                    status = "success"
                    error_code = ""
                    summary = f"Synchronisation {source} terminée"
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        duration = round(max(0.0, time.monotonic() - t0), 3)
        _finalize_run(
            handle,
            run_id,
            status=status,
            duration_seconds=duration,
            summary=summary,
            error_code=error_code,
            synced_messages=synced_messages,
        )

    return SyncRunTriggerResponse(
        run_id=run_id,
        status=status,
        synced_messages=synced_messages,
    )
