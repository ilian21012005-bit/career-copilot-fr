"""Bounded daily/sync run persistence and async worker execution for Career Copilot API."""

from __future__ import annotations

import concurrent.futures
import json
import logging
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast

from career_copilot.api.schemas_ops import (
    DailyRunTriggerResponse,
    RunDetailResponse,
    RunListResponse,
    RunStatus,
    RunSummary,
)
from career_copilot.paths import last_run_state_path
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
    raw_kind = str(row["kind"] or "daily")
    kind: Literal["daily", "sync"] = "sync" if raw_kind == "sync" else "daily"
    return RunSummary(
        id=int(row["id"]),
        kind=kind,
        status=cast(RunStatus, str(row["status"])),
        started_at=str(row["started_at"]),
        duration_seconds=(
            float(row["duration_seconds"]) if row["duration_seconds"] is not None else None
        ),
        summary=str(row["summary"] or ""),
    )


def _row_to_run_detail(row: sqlite3.Row) -> RunDetailResponse:
    run_id = int(row["id"])
    raw_kind = str(row["kind"] or "daily")
    kind: Literal["daily", "sync"] = "sync" if raw_kind == "sync" else "daily"
    return RunDetailResponse(
        id=run_id,
        run_id=run_id,
        kind=kind,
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


def _parse_iso_aware(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return dt


def _is_newer_iso(candidate: str, current: str | None) -> bool:
    if not current:
        return True
    dt_cand = _parse_iso_aware(candidate)
    dt_curr = _parse_iso_aware(current)
    if dt_cand is not None and dt_curr is not None:
        return dt_cand > dt_curr
    return candidate > current


def read_last_run_state(data_dir: Path, *, handle: DatabaseHandle | None = None) -> dict[str, Any]:
    """Read `last-run.json` merged with SQLite `runs` as single freshness source of truth."""
    state: dict[str, Any] = {}
    path = last_run_state_path(data_dir)
    if not path.is_symlink() and path.is_file():
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                state = dict(parsed)
        except (OSError, ValueError):
            state = {}
    if handle is not None and handle.db_path.is_file() and not handle.db_path.is_symlink():
        try:
            with handle.db() as conn:
                row = conn.execute(
                    "SELECT COALESCE(finished_at, started_at) AS ts FROM runs "
                    "WHERE kind = 'daily' AND status IN ('succeeded', 'success') "
                    "ORDER BY id DESC LIMIT 1"
                ).fetchone()
        except (OSError, sqlite3.Error):
            row = None
        if row is not None and row["ts"]:
            db_ts = str(row["ts"])
            if _is_newer_iso(db_ts, str(state.get("last_run_at") or "")):
                state["last_run_at"] = db_ts
            if _is_newer_iso(db_ts, str(state.get("last_auto_success_at") or "")):
                state["last_auto_success_at"] = db_ts
    return state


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


def reap_stale_running(
    conn: sqlite3.Connection,
    *,
    kind: Literal["daily", "sync"] | None = "daily",
    stale_after_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
) -> int:
    """Transition orphaned `running` rows older than the timeout window to `timed_out`."""
    if kind is None:
        rows = conn.execute("SELECT id, started_at FROM runs WHERE status = 'running'").fetchall()
    else:
        rows = conn.execute(
            "SELECT id, started_at FROM runs WHERE kind = ? AND status = 'running'",
            (kind,),
        ).fetchall()
    if not rows:
        return 0
    now = datetime.now().astimezone()
    grace = timedelta(seconds=max(1.0, stale_after_seconds + 5.0))
    reaped = 0
    for row in rows:
        try:
            started = datetime.fromisoformat(str(row["started_at"]))
            if started.tzinfo is None:
                started = started.replace(tzinfo=now.tzinfo)
        except ValueError:
            started = now - grace - timedelta(seconds=1)
        if now - started >= grace:
            duration = round(max(0.0, (now - started).total_seconds()), 3)
            cur = conn.execute(
                "UPDATE runs SET status = 'timed_out', finished_at = ?, duration_seconds = ?, "
                "summary = ?, error_code = 'run_stale_timeout' WHERE id = ? AND status = 'running'",
                (
                    now_iso(),
                    duration,
                    "Cycle précédent expiré (nettoyage automatique)",
                    int(row["id"]),
                ),
            )
            reaped += int(cur.rowcount or 0)
    return reaped


_reap_stale_running = reap_stale_running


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
    on_timeout: Callable[[], None] | None = None,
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
            if on_timeout is not None:
                try:
                    on_timeout()
                except (OSError, RuntimeError):
                    LOGGER.warning("on_timeout cleanup failed for run %s", run_id)
        else:
            if exc is not None:
                if not isinstance(exc, Exception):
                    raise exc
                if isinstance(exc, TimeoutError):
                    final_status = "timed_out"
                    final_error_code = "daily_run_timed_out"
                    final_summary = str(exc) or f"Cycle quotidien expiré après {timeout_seconds:g}s"
                    if on_timeout is not None:
                        try:
                            on_timeout()
                        except (OSError, RuntimeError):
                            LOGGER.warning("on_timeout cleanup failed for run %s", run_id)
                else:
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
    on_timeout: Callable[[], None] | None = None,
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
            "on_timeout": on_timeout,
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
