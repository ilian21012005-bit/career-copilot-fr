"""Dedicated tests for runs anti-deadlock, HTTP security headers, auth bootstrap, CLI, RSS, and daemon."""

from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import threading
import tomllib
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from career_copilot import cli as career_cli
from career_copilot.api.app import FASTAPI_AVAILABLE, SECURITY_HEADERS, create_app
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import DailyRunTriggerRequest, SyncRunTriggerRequest
from career_copilot.api.service import CareerApiService
from career_copilot.profile import build_example_profile_v2
from career_copilot.sources.providers import csp as csp_provider
from career_copilot.sources.providers import francetravail as ft_provider

REPO_ROOT = Path(__file__).resolve().parents[1]


class ApiRunsLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_unconfigured_runners_return_503_and_leave_no_running_row(self) -> None:
        service = CareerApiService(data_dir=self.base / "unconfigured")
        with self.assertRaises(ApiServiceError) as daily_ctx:
            service.trigger_daily_run(DailyRunTriggerRequest())
        self.assertEqual(daily_ctx.exception.status_code, 503)
        self.assertEqual(daily_ctx.exception.code, "runner_not_configured")

        with self.assertRaises(ApiServiceError) as sync_ctx:
            service.trigger_sync_run(SyncRunTriggerRequest(source="imap"))
        self.assertEqual(sync_ctx.exception.status_code, 503)
        self.assertEqual(sync_ctx.exception.code, "runner_not_configured")
        self.assertEqual(service.list_runs().runs, [])

    def test_daily_run_success_error_timeout_and_zero_409_deadlock(self) -> None:
        svc_ok = CareerApiService(
            data_dir=self.base / "ok",
            daily_runner=lambda _rid, _auto: {"summary": "OK 5 offres"},
        )
        first = svc_ok.trigger_daily_run(DailyRunTriggerRequest(auto_submit=False))
        self.assertEqual(first.status, "running")
        self.assertTrue(svc_ok.wait_for_runs(timeout=3.0))
        detail = svc_ok.get_run(first.run_id)
        self.assertEqual(detail.status, "succeeded")
        self.assertEqual(detail.summary, "OK 5 offres")
        second = svc_ok.trigger_daily_run(DailyRunTriggerRequest(auto_submit=False))
        self.assertTrue(svc_ok.wait_for_runs(timeout=3.0))
        self.assertEqual(svc_ok.get_run(second.run_id).status, "succeeded")

        def _boom(_rid: int, _auto: bool) -> dict[str, str]:
            raise RuntimeError("runner_boom")

        svc_err = CareerApiService(data_dir=self.base / "err", daily_runner=_boom)
        r_err = svc_err.trigger_daily_run(DailyRunTriggerRequest())
        self.assertTrue(svc_err.wait_for_runs(timeout=3.0))
        d_err = svc_err.get_run(r_err.run_id)
        self.assertEqual(d_err.status, "failed")
        self.assertEqual(d_err.error_code, "daily_run_failed")
        self.assertIn("runner_boom", d_err.summary)
        r_err2 = svc_err.trigger_daily_run(DailyRunTriggerRequest())
        self.assertTrue(svc_err.wait_for_runs(timeout=3.0))
        self.assertEqual(svc_err.get_run(r_err2.run_id).status, "failed")

        release = threading.Event()
        svc_to = CareerApiService(
            data_dir=self.base / "timeout",
            daily_runner=lambda _rid, _auto: (release.wait(timeout=2.0), {"summary": "late"})[1],
            run_timeout_seconds=0.08,
        )
        try:
            r_to = svc_to.trigger_daily_run(DailyRunTriggerRequest())
            self.assertTrue(svc_to.wait_for_runs(timeout=3.0))
            d_to = svc_to.get_run(r_to.run_id)
            self.assertEqual(d_to.status, "timed_out")
            self.assertEqual(d_to.error_code, "daily_run_timed_out")
            r_to2 = svc_to.trigger_daily_run(DailyRunTriggerRequest())
            self.assertTrue(svc_to.wait_for_runs(timeout=3.0))
            self.assertEqual(svc_to.get_run(r_to2.run_id).status, "timed_out")
        finally:
            release.set()

    def test_stale_running_row_is_reaped_and_sync_errors_and_timeouts_recover(self) -> None:
        svc = CareerApiService(
            data_dir=self.base / "stale",
            daily_runner=lambda _rid, _auto: {"summary": "recovered"},
            sync_runner=lambda _src: (_ for _ in ()).throw(ValueError("bad_imap")),
            run_timeout_seconds=0.1,
        )
        old_ts = (datetime.now().astimezone() - timedelta(hours=2)).isoformat(timespec="seconds")
        with svc.handle.db() as conn:
            conn.execute(
                "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'orphan')",
                (old_ts,),
            )
        triggered = svc.trigger_daily_run(DailyRunTriggerRequest())
        self.assertTrue(svc.wait_for_runs(timeout=3.0))
        self.assertEqual(svc.get_run(1).status, "timed_out")
        self.assertEqual(svc.get_run(triggered.run_id).status, "succeeded")

        sync_failed = svc.trigger_sync_run(SyncRunTriggerRequest(source="imap"))
        self.assertEqual(sync_failed.status, "failed")
        self.assertEqual(svc.get_run(sync_failed.run_id).error_code, "sync_failed")


class HttpSecurityHeadersAndRunsHttpTest(unittest.TestCase):
    def test_fastapi_security_headers_host_check_auth_exchange_and_default_runner(self) -> None:
        self.assertTrue(FASTAPI_AVAILABLE, "FastAPI doit être disponible pour ce test HTTP")
        from fastapi.testclient import TestClient

        token = "S" * 40
        with tempfile.TemporaryDirectory() as tmp:
            app_no_runner = create_app(
                data_dir=Path(tmp) / "no-runner",
                token=token,
                enable_default_runners=False,
            )
            client_nr = TestClient(app_no_runner)
            for path in ("/healthz", "/"):
                resp = client_nr.get(path)
                self.assertEqual(resp.status_code, 200)
                for header_name, expected in SECURITY_HEADERS.items():
                    self.assertEqual(resp.headers.get(header_name.lower()), expected)

            headers = {"Authorization": f"Bearer {token}"}
            daily_503 = client_nr.post("/api/v1/runs/daily", json={}, headers=headers)
            self.assertEqual(daily_503.status_code, 503)
            self.assertEqual(daily_503.json()["code"], "runner_not_configured")

            sync_503 = client_nr.post("/api/v1/runs/sync", json={"source": "imap"}, headers=headers)
            self.assertEqual(sync_503.status_code, 503)

            # Anti-DNS-rebinding Host validation
            bad_host = client_nr.get("/healthz", headers={"Host": "evil.attacker.example:8765"})
            self.assertEqual(bad_host.status_code, 400)
            self.assertEqual(bad_host.json()["code"], "invalid_host")

            # Single-use bootstrap code exchange (never reused, rejects expired)
            code = app_no_runner.state.bootstrap_codes.mint_code(ttl_seconds=30.0)
            ex_ok = client_nr.post("/api/v1/auth/exchange", json={"code": code})
            self.assertEqual(ex_ok.status_code, 200)
            self.assertEqual(ex_ok.json()["token"], token)
            ex_replay = client_nr.post("/api/v1/auth/exchange", json={"code": code})
            self.assertEqual(ex_replay.status_code, 401)
            self.assertEqual(ex_replay.json()["code"], "invalid_bootstrap_code")

            # Default subprocess daily runner wired when enable_default_runners=True
            app_default = create_app(data_dir=Path(tmp) / "with-runner", token=token)
            self.assertIsNotNone(app_default.state.career_service._daily_runner)


class CliDataDirTest(unittest.TestCase):
    def test_cli_respects_env_and_forwards_data_dir_to_serve(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp) / "env-data"
            flag_dir = Path(tmp) / "flag-data"

            with mock.patch.dict(
                os.environ, {"CAREER_COPILOT_DATA_DIR": str(env_dir)}, clear=False
            ):
                rc = career_cli.main(["migrate"])
                self.assertEqual(rc, 0)
                self.assertTrue((env_dir / "career-copilot.db").is_file())

                with mock.patch("career_copilot.cli.run_server") as serve_mock:
                    rc_env = career_cli.main(["serve"])
                    self.assertEqual(rc_env, 0)
                    serve_mock.assert_called_once_with(data_dir=env_dir, open_browser=False)

                with mock.patch("career_copilot.cli.run_server") as serve_mock:
                    rc_flag = career_cli.main(["--data-dir", str(flag_dir), "serve", "--open"])
                    self.assertEqual(rc_flag, 0)
                    serve_mock.assert_called_once_with(data_dir=flag_dir, open_browser=True)


class PackagingAndRssSecurityTest(unittest.TestCase):
    def test_csp_provider_rss_parses_synthetic_and_blocks_xxe(self) -> None:
        rss = (
            b"<rss><channel><item>"
            b"<title>REF-42 - Stage Cyber SOC</title>"
            b"<link>https://example.org/offres/42?tracking=1&amp;idOrigine=9</link>"
            b"<category>Numerique</category>"
            b"<category>Stage</category>"
            b"<category>Paris (75)</category>"
            b"<description>Stage analyste SOC</description>"
            b"</item></channel></rss>"
        )
        items = csp_provider.parse_rss_items(rss)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["ref"], "REF-42")
        self.assertEqual(items[0]["url"], "https://example.org/offres/42")

        for xxe in (
            b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><rss/>',
            b"<!ENTITY xxe 'bad'><rss/>",
        ):
            with self.assertRaises(ValueError):
                csp_provider.parse_rss_items(xxe)

    def test_spdx_license_and_internal_audit_exclusion(self) -> None:
        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["license"], "AGPL-3.0-or-later")
        self.assertEqual(pyproject["project"]["license-files"], ["LICENSE"])
        self.assertFalse((REPO_ROOT / "AGY_AUDIT_STATE.md").exists())
        gitignore_lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("AGY_AUDIT_STATE.md", gitignore_lines)

        scripts_dir = str(REPO_ROOT / "scripts")
        added = []
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
            added.append(scripts_dir)
        try:
            verify_mod = importlib.import_module("verify_oss_export")
            self.assertTrue(verify_mod._should_exclude(Path("AGY_AUDIT_STATE.md")))
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)


class FranceTravailAndStandaloneDaemonTest(unittest.TestCase):
    def test_france_travail_handles_204_no_content_and_429_retry_after(self) -> None:
        from career_copilot.profile import validate_and_normalize_profile_payload
        from career_copilot.profile.model import build_config_from_normalized

        norm = validate_and_normalize_profile_payload(build_example_profile_v2())
        cfg = build_config_from_normalized(
            norm, path=Path("/tmp/p.json"), configured=True, source_version=2
        )
        calls: list[str] = []

        def fake_fetch(url: str, **_kwargs: object):
            calls.append(url)
            if "access_token" in url:
                return 200, json.dumps({"access_token": "tok", "expires_in": 600}).encode()
            if len(calls) == 2:
                return 429, b"", url, {"retry-after": "0.1"}
            return 204, b"", url, {}

        with mock.patch("career_copilot.sources.providers.francetravail.time.sleep") as sleep_mock:
            rows = ft_provider.search(
                {"FT_CLIENT_ID": "id", "FT_CLIENT_SECRET": "sec"},
                "stage",
                cfg,
                fetcher=fake_fetch,
            )
        self.assertEqual(rows, [])
        self.assertTrue(
            any(call.args and call.args[0] == 0.1 for call in sleep_mock.call_args_list)
        )

    def test_standalone_daemon_module_and_cli_execution(self) -> None:
        from career_copilot import daemon as standalone_daemon

        help_text = standalone_daemon.build_parser().format_help()
        self.assertIn("--once", help_text)
        self.assertIn("--skip-initial", help_text)
        self.assertEqual(
            standalone_daemon.parse_schedule_times("12:00,06:30,12:00"), ["06:30", "12:00"]
        )

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            with mock.patch(
                "career_copilot.daemon.run_discovery_scan",
                return_value={"added_offers": 0, "errors": []},
            ):
                rc = career_cli.main(
                    ["--data-dir", str(data_dir), "daemon", "--once", "--skip-initial"]
                )
            self.assertEqual(rc, 0)
            self.assertTrue((data_dir / "career-copilot.db").is_file())
            self.assertTrue((data_dir / "last-run.json").is_file())

    def test_daemon_marks_slot_done_only_on_success_and_aligns_wait_timeout(self) -> None:
        from career_copilot import daemon as standalone_daemon

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "daemon-data"
            recorded_timeouts: list[float] = []
            orig_wait = CareerApiService.wait_for_runs

            def spy_wait(svc: CareerApiService, timeout: float = 5.0) -> bool:
                recorded_timeouts.append(timeout)
                return orig_wait(svc, timeout=timeout)

            with mock.patch.object(CareerApiService, "wait_for_runs", spy_wait):
                res = standalone_daemon.run_standalone_cycle(
                    data_dir,
                    cycle_fn=lambda _d, _a: {"summary": "OK"},
                    run_timeout_seconds=900.0,
                )
            self.assertEqual(res["status"], "succeeded")
            self.assertEqual(recorded_timeouts, [905.0])

            class _BoundedEvent(threading.Event):
                def __init__(self) -> None:
                    super().__init__()
                    self._remaining = 5

                def wait(self, timeout: float | None = None) -> bool:
                    del timeout
                    if self._remaining <= 0:
                        self.set()
                        return True
                    self._remaining -= 1
                    return False

            retry_dir = Path(tmp) / "retry-data"
            calls = 0

            def flaky_cycle(_d: Path, _a: bool) -> dict[str, Any]:
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise RuntimeError("transient_failure")
                return {"summary": "recovered"}

            rc = standalone_daemon.main(
                ["--data-dir", str(retry_dir), "--time", "00:00", "--interval-seconds", "0.05"],
                cycle_fn=flaky_cycle,
                stop_event=_BoundedEvent(),
            )
            self.assertEqual(rc, 0)
            self.assertEqual(calls, 2)
            state_payload = json.loads(
                (retry_dir / "daemon-state.json").read_text(encoding="utf-8")
            )
            today_key = datetime.now().date().isoformat()
            self.assertIn("00:00", state_payload["slots_done"][today_key])

            fail_dir = Path(tmp) / "always-fail-data"
            fail_calls = 0

            def always_fail(_d: Path, _a: bool) -> dict[str, Any]:
                nonlocal fail_calls
                fail_calls += 1
                raise RuntimeError("persistent_failure")

            rc_fail = standalone_daemon.main(
                ["--data-dir", str(fail_dir), "--time", "00:00", "--interval-seconds", "0.05"],
                cycle_fn=always_fail,
                stop_event=_BoundedEvent(),
            )
            self.assertEqual(rc_fail, 0)
            self.assertEqual(fail_calls, standalone_daemon.MAX_SLOT_RETRIES)
            self.assertFalse((fail_dir / "daemon-state.json").exists())


if __name__ == "__main__":
    unittest.main()
