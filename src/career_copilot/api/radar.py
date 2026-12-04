"""Background continuous radar scheduler for Career Copilot FR (HITL only, auto_submit=False)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any

from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import DailyRunTriggerRequest
from career_copilot.api.service import CareerApiService
from career_copilot.runtime_settings import load_runtime_settings

LOGGER = logging.getLogger(__name__)


def _iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _iso_in(minutes: int) -> str:
    return (datetime.now().astimezone() + timedelta(minutes=minutes)).isoformat(timespec="seconds")


class ContinuousRadar:
    """In-process continuous polling loop running on user-configured intervals (15–240 min)."""

    def __init__(self, service: CareerApiService) -> None:
        self._service = service
        self._stop = threading.Event()
        self._wakeup = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._last_tick_at: str | None = None
        self._next_tick_at: str | None = None
        self._last_run_id: int | None = None
        self._last_status: str = "idle"
        self._last_error: str = ""

    def start(self) -> None:
        """Start the daemon background radar thread (idempotent)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._wakeup.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="career-copilot-radar",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        """Signal the radar thread to exit and wait briefly."""
        self._stop.set()
        self._wakeup.set()
        with self._lock:
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def notify_config_changed(self) -> None:
        """Wake the radar loop immediately after web runtime settings change."""
        self._wakeup.set()

    def reset_telemetry(self) -> None:
        """Clear in-memory radar run telemetry after an RGPD erasure."""
        with self._lock:
            self._last_tick_at = None
            self._next_tick_at = None
            self._last_run_id = None
            self._last_status = "idle"
            self._last_error = ""
        self._wakeup.set()

    def status(self) -> dict[str, Any]:
        """Return non-sensitive continuous radar configuration and runtime telemetry."""
        cfg_rt = load_runtime_settings(self._service.data_dir)
        profile_ok = bool(self._service._profile().configured)
        with self._lock:
            alive = bool(self._thread is not None and self._thread.is_alive())
            return {
                "enabled": bool(cfg_rt["radar_enabled"]),
                "interval_minutes": int(cfg_rt["radar_interval_minutes"]),
                "prepare_kits": bool(cfg_rt["radar_prepare_kits"]),
                "thread_active": alive,
                "profile_configured": profile_ok,
                "last_tick_at": self._last_tick_at,
                "next_tick_at": self._next_tick_at if cfg_rt["radar_enabled"] else None,
                "last_run_id": self._last_run_id,
                "last_status": self._last_status,
                "last_error": self._last_error,
            }

    def tick_now(self) -> dict[str, Any]:
        """Trigger one continuous-radar cycle right now (strictly HITL: auto_submit=False)."""
        cfg = self._service._profile()
        if not cfg.configured:
            with self._lock:
                self._last_status = "waiting_profile"
                self._last_error = "Profil candidat non configuré"
            return {
                "triggered": False,
                "run_id": None,
                "detail": "Configure ton profil avant de lancer la veille automatique.",
                "status": self.status(),
            }
        try:
            # Always keep auto_submit=False (never auto-apply without explicit human click)
            res = self._service.trigger_daily_run(DailyRunTriggerRequest(auto_submit=False))
            with self._lock:
                self._last_tick_at = _iso_now()
                self._last_run_id = res.run_id
                self._last_status = res.status
                self._last_error = ""
            return {
                "triggered": True,
                "run_id": res.run_id,
                "detail": f"Cycle radar #{res.run_id} démarré.",
                "status": self.status(),
            }
        except ApiServiceError as exc:
            with self._lock:
                self._last_status = exc.code
                self._last_error = exc.detail
            return {
                "triggered": False,
                "run_id": None,
                "detail": exc.detail,
                "status": self.status(),
            }

    def _run_loop(self) -> None:
        was_enabled = False
        next_tick_mono: float | None = None
        while not self._stop.is_set():
            cfg_rt = load_runtime_settings(self._service.data_dir)
            enabled_now = bool(cfg_rt["radar_enabled"])
            if not enabled_now:
                was_enabled = False
                next_tick_mono = None
                with self._lock:
                    self._next_tick_at = None
                self._wakeup.wait(timeout=5.0)
                self._wakeup.clear()
                continue

            interval = int(cfg_rt["radar_interval_minutes"])
            now_mono = time.monotonic()
            if not was_enabled or next_tick_mono is None or now_mono >= next_tick_mono:
                was_enabled = True
                with self._lock:
                    self._next_tick_at = _iso_in(interval)
                self.tick_now()
                next_tick_mono = time.monotonic() + float(interval * 60)
            else:
                was_enabled = True
                remaining_sec = max(1.0, next_tick_mono - now_mono)
                next_tick_mono = min(next_tick_mono, now_mono + float(interval * 60))
                rem_min = max(1, round((next_tick_mono - now_mono) / 60))
                with self._lock:
                    self._next_tick_at = _iso_in(rem_min)
                self._wakeup.wait(timeout=min(remaining_sec, float(interval * 60)))
                self._wakeup.clear()
                continue
            self._wakeup.wait(timeout=float(interval * 60))
            self._wakeup.clear()


__all__ = ["ContinuousRadar"]
