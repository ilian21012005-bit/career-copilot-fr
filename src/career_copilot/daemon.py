"""Standalone scheduled daemon runner for Career Copilot FR (zero bot/ coupling)."""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import signal
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from career_copilot.api.runs_service import DEFAULT_RUN_TIMEOUT_SECONDS, ApiServiceError
from career_copilot.api.schemas import DailyRunTriggerRequest
from career_copilot.api.service import CareerApiService
from career_copilot.fs_privacy import ensure_private_directory, write_private_text
from career_copilot.paths import default_data_dir, last_run_state_path
from career_copilot.sources.catalog import run_discovery_scan
from career_copilot.store import now_iso
from career_copilot.store import offers as offers_store

DEFAULT_SCHEDULE = "06:30,12:00,18:00"
MAX_SCHEDULE_SLOTS = 8
MAX_SLOT_RETRIES = 3
DEFAULT_RETRY_COOLDOWN_SECONDS = 120.0


def _default_data_dir() -> Path:
    return default_data_dir()


def parse_schedule_times(raw: str | None) -> list[str]:
    """Parse ``HH:MM`` or ``HH:MM,HH:MM,...`` into sorted unique slots."""
    text = (raw or "").strip() or DEFAULT_SCHEDULE
    slots: list[str] = []
    seen: set[str] = set()
    for part in text.replace(";", ",").split(","):
        piece = part.strip()
        if ":" not in piece:
            continue
        chunks = piece.split(":", 1)
        try:
            hour, minute = int(chunks[0]), int(chunks[1])
        except ValueError:
            continue
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            continue
        label = f"{hour:02d}:{minute:02d}"
        if label not in seen:
            seen.add(label)
            slots.append(label)
        if len(slots) >= MAX_SCHEDULE_SLOTS:
            break
    slots.sort()
    return slots or ["06:30"]


def _slot_reached(now: datetime.datetime, slot: str) -> bool:
    hour, minute = (int(p) for p in slot.split(":", 1))
    return now.hour > hour or (now.hour == hour and now.minute >= minute)


def _state_path(data_dir: Path) -> Path:
    return data_dir / "daemon-state.json"


def _load_slots_done(data_dir: Path, day: datetime.date) -> list[str]:
    path = _state_path(data_dir)
    if path.is_symlink() or not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    raw = (data.get("slots_done") or {}).get(day.isoformat()) or []
    return [str(item) for item in raw if isinstance(item, str)]


def _mark_slot_done(data_dir: Path, day: datetime.date, slot: str) -> None:
    path = _state_path(data_dir)
    try:
        data = (
            json.loads(path.read_text(encoding="utf-8"))
            if (path.is_file() and not path.is_symlink())
            else {}
        )
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    slots_done = dict(data.get("slots_done") or {})
    key = day.isoformat()
    current = list(slots_done.get(key) or [])
    if slot not in current:
        current.append(slot)
    slots_done[key] = current
    if len(slots_done) > 14:
        for old in sorted(slots_done.keys())[:-14]:
            slots_done.pop(old, None)
    data["slots_done"] = slots_done
    data["last_run_date"] = key
    data["last_slot"] = slot
    write_private_text(
        path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", trusted_root=data_dir
    )


def _acquire_lock(data_dir: Path) -> Any:
    ensure_private_directory(data_dir, trusted_root=data_dir)
    lock_path = data_dir / "daemon.lock"
    if lock_path.is_symlink():
        raise ValueError("Fichier de verrou daemon symbolique interdit")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    lock_fd = os.open(lock_path, flags, 0o600)
    if os.name != "nt":
        os.fchmod(lock_fd, 0o600)
    lock_fh = os.fdopen(lock_fd, "w+", encoding="utf-8")
    try:
        import fcntl

        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        return lock_fh
    except BlockingIOError:
        lock_fh.close()
        return None
    return lock_fh


def _release_lock(lock_fh: Any) -> None:
    try:
        import fcntl

        with contextlib.suppress(OSError):
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    except ImportError:
        pass
    finally:
        lock_fh.close()


def _record_last_run(data_dir: Path, summary: dict[str, Any]) -> None:
    target_path = last_run_state_path(data_dir)
    ensure_private_directory(target_path.parent, trusted_root=data_dir)
    payload = {
        "last_run_at": now_iso(),
        "last_auto_success_at": now_iso(),
        "last_summary": summary,
    }
    write_private_text(
        target_path,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        trusted_root=data_dir,
    )


def run_standalone_cycle(
    data_dir: Path,
    *,
    auto_submit: bool = False,
    prepare_kits: bool = True,
    cycle_fn: Callable[[Path, bool], dict[str, Any]] | None = None,
    run_timeout_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Execute one bounded standalone career cycle recorded in SQLite `runs`."""
    ensure_private_directory(data_dir, trusted_root=data_dir)

    def _runner(_run_id: int, auto: bool) -> dict[str, Any]:
        if cycle_fn is not None:
            return cycle_fn(data_dir, auto)
        scan = run_discovery_scan(service.handle, profile_path=service.profile_file)
        cfg = service._profile()
        eligible = offers_store.list_offers(
            service.handle,
            eligible=True,
            min_score=cfg.min_score,
            limit=cfg.daily_target,
        )
        prepared = 0
        errors: list[str] = list(scan.get("errors") or [])
        if prepare_kits and cfg.configured:
            from career_copilot.runtime_settings import load_runtime_settings

            allow_ai = bool(load_runtime_settings(service.data_dir).get("ai_on_radar", False))
            for row in eligible:
                if row["status"] in ("new", "shortlist"):
                    try:
                        service.generate_offer_kit(str(row["id"]), allow_ai=allow_ai)
                        prepared += 1
                    except (
                        ApiServiceError,
                        OSError,
                        ValueError,
                        RuntimeError,
                        sqlite3.Error,
                    ) as exc:
                        errors.append(f"{row['id']}: {type(exc).__name__}")
        summary_data = {
            "added_offers": int(scan.get("added_offers") or 0),
            "eligible": len(eligible),
            "kits_generated": prepared,
            "auto_submit": bool(auto),
            "errors": errors,
        }
        _record_last_run(data_dir, summary_data)
        return {
            "summary": (
                f"Cycle standalone OK ({summary_data['added_offers']} ajoutée(s), "
                f"{len(eligible)} éligible(s), {prepared} dossier(s) généré(s))"
            ),
            **summary_data,
        }

    service = CareerApiService(
        data_dir=data_dir,
        daily_runner=_runner,
        run_timeout_seconds=run_timeout_seconds,
    )
    triggered = service.trigger_daily_run(DailyRunTriggerRequest(auto_submit=auto_submit))
    service.wait_for_runs(timeout=max(120.0, float(run_timeout_seconds) + 5.0))
    detail = service.get_run(triggered.run_id)
    return {
        "run_id": detail.run_id,
        "status": detail.status,
        "summary": detail.summary,
        "error_code": detail.error_code,
    }


def _process_due_slots(
    data_dir: Path,
    *,
    schedule: list[str],
    now: datetime.datetime,
    auto_submit: bool,
    cycle_fn: Callable[[Path, bool], dict[str, Any]] | None,
    attempts: dict[tuple[datetime.date, str], int],
    last_attempt_at: dict[tuple[datetime.date, str], float],
    cooldown_seconds: float,
    max_retries: int = MAX_SLOT_RETRIES,
) -> None:
    """Run due slots first and persist them as done only when the cycle succeeds."""
    today = now.date()
    for key in list(attempts):
        if key[0] != today:
            attempts.pop(key, None)
            last_attempt_at.pop(key, None)
    done = _load_slots_done(data_dir, today)
    now_mono = time.monotonic()
    due = [
        slot
        for slot in schedule
        if slot not in done
        and _slot_reached(now, slot)
        and attempts.get((today, slot), 0) < max_retries
        and (
            (today, slot) not in last_attempt_at
            or (now_mono - last_attempt_at[(today, slot)]) >= cooldown_seconds
        )
    ]
    if not due:
        return
    res = run_standalone_cycle(data_dir, auto_submit=auto_submit, cycle_fn=cycle_fn)
    if res.get("status") == "succeeded":
        for slot in due:
            _mark_slot_done(data_dir, today, slot)
            attempts.pop((today, slot), None)
            last_attempt_at.pop((today, slot), None)
        return
    finished_mono = time.monotonic()
    for slot in due:
        key = (today, slot)
        attempts[key] = attempts.get(key, 0) + 1
        last_attempt_at[key] = finished_mono


def build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for `career-copilot daemon` standalone runner."""
    parser = argparse.ArgumentParser(
        prog="career-copilot-daemon",
        description="Daemon standalone Career Copilot FR (planification périodique sans bot/).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Répertoire de données local (défaut : CAREER_COPILOT_DATA_DIR ou ./data).",
    )
    parser.add_argument(
        "--prepare-kits",
        action="store_true",
        help="Pré-génère les dossiers PDF lors des cycles planifiés (zéro envoi automatique).",
    )
    parser.add_argument(
        "--time",
        default=os.getenv("SCHEDULE_TIME", DEFAULT_SCHEDULE),
        help="Créneau(x) quotidien(s) HH:MM ou HH:MM,HH:MM,...",
    )
    parser.add_argument(
        "--skip-initial",
        action="store_true",
        help="Ne pas exécuter de cycle immédiat au démarrage.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Exécuter un cycle unique puis quitter proprement.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=30.0,
        help="Intervalle de vérification des créneaux en secondes (défaut : 30).",
    )
    parser.add_argument(
        "--every-minutes",
        type=int,
        default=0,
        help="Mode radar continu : exécuter un cycle toutes les N minutes (ex. 15 ou 30).",
    )
    return parser


def _run_continuous_loop(
    data_dir: Path,
    *,
    every_minutes: int,
    auto_submit: bool,
    skip_initial: bool,
    cycle_fn: Callable[[Path, bool], dict[str, Any]] | None,
    stop_event: threading.Event,
) -> None:
    interval_sec = max(60.0, float(min(max(every_minutes, 1), 240) * 60))
    if not skip_initial and not stop_event.is_set():
        run_standalone_cycle(data_dir, auto_submit=auto_submit, cycle_fn=cycle_fn)
    while not stop_event.is_set():
        stop_event.wait(timeout=interval_sec)
        if stop_event.is_set():
            break
        run_standalone_cycle(data_dir, auto_submit=auto_submit, cycle_fn=cycle_fn)


def main(
    argv: Sequence[str] | None = None,
    *,
    cycle_fn: Callable[[Path, bool], dict[str, Any]] | None = None,
    retry_cooldown_seconds: float | None = None,
    stop_event: threading.Event | None = None,
) -> int:
    """Run the standalone scheduled daemon with clean SIGINT/SIGTERM shutdown."""
    args = build_parser().parse_args(argv)
    data_dir = args.data_dir.expanduser() if args.data_dir is not None else _default_data_dir()
    auto_submit = bool(args.prepare_kits)
    schedule = parse_schedule_times(args.time)

    lock_fh = _acquire_lock(data_dir)
    if lock_fh is None:
        print("[career-copilot-daemon] Une autre instance tourne déjà.", flush=True)
        return 1

    active_stop_event = stop_event if stop_event is not None else threading.Event()
    in_main_thread = threading.current_thread() is threading.main_thread()
    prev_sigint = signal.getsignal(signal.SIGINT) if in_main_thread else None
    prev_sigterm = signal.getsignal(signal.SIGTERM) if in_main_thread else None

    def _on_signal(signum: int, _frame: Any) -> None:
        sig_name = signal.Signals(signum).name
        print(f"\n[career-copilot-daemon] Signal {sig_name} reçu, arrêt propre.", flush=True)
        active_stop_event.set()

    if in_main_thread:
        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)

    try:
        if args.once:
            res = run_standalone_cycle(data_dir, auto_submit=auto_submit, cycle_fn=cycle_fn)
            print(json.dumps(res, ensure_ascii=False), flush=True)
            return 0 if res.get("status") == "succeeded" else 1

        if int(getattr(args, "every_minutes", 0) or 0) > 0:
            _run_continuous_loop(
                data_dir,
                every_minutes=int(args.every_minutes),
                auto_submit=auto_submit,
                skip_initial=bool(args.skip_initial),
                cycle_fn=cycle_fn,
                stop_event=active_stop_event,
            )
            return 0

        tick = max(0.05, float(args.interval_seconds))
        cooldown = (
            max(0.0, float(retry_cooldown_seconds))
            if retry_cooldown_seconds is not None
            else (DEFAULT_RETRY_COOLDOWN_SECONDS if tick >= 30.0 else 0.0)
        )
        attempts: dict[tuple[datetime.date, str], int] = {}
        last_attempt_at: dict[tuple[datetime.date, str], float] = {}

        now = datetime.datetime.now()
        today = now.date()
        if args.skip_initial:
            for slot in schedule:
                if _slot_reached(now, slot):
                    _mark_slot_done(data_dir, today, slot)
        else:
            _process_due_slots(
                data_dir,
                schedule=schedule,
                now=now,
                auto_submit=auto_submit,
                cycle_fn=cycle_fn,
                attempts=attempts,
                last_attempt_at=last_attempt_at,
                cooldown_seconds=cooldown,
            )

        while not active_stop_event.is_set():
            active_stop_event.wait(timeout=tick)
            if active_stop_event.is_set():
                break
            _process_due_slots(
                data_dir,
                schedule=schedule,
                now=datetime.datetime.now(),
                auto_submit=auto_submit,
                cycle_fn=cycle_fn,
                attempts=attempts,
                last_attempt_at=last_attempt_at,
                cooldown_seconds=cooldown,
            )
    finally:
        if in_main_thread and prev_sigint is not None and prev_sigterm is not None:
            signal.signal(signal.SIGINT, prev_sigint)
            signal.signal(signal.SIGTERM, prev_sigterm)
        _release_lock(lock_fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
