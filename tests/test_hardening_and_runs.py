"""Dedicated tests for runs anti-deadlock, HTTP security headers, CLI data-dir, report XSS, and catalog."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from career_copilot import cli as career_cli
from career_copilot.api.app import FASTAPI_AVAILABLE, SECURITY_HEADERS, create_app
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import DailyRunTriggerRequest, SyncRunTriggerRequest
from career_copilot.api.service import CareerApiService
from career_copilot.sources.catalog import build_oss_local_only_plugins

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
        # Success path -> running -> succeeded -> next call allowed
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

        # Exception path -> running -> failed -> next call allowed (no 409 deadlock)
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

        # Timeout path -> running -> timed_out -> next call allowed (no 409 deadlock)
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

        release_sync = threading.Event()
        svc_sync_to = CareerApiService(
            data_dir=self.base / "sync_to",
            sync_runner=lambda _src: (release_sync.wait(timeout=2.0), 1)[1],
            run_timeout_seconds=0.08,
        )
        try:
            sync_to = svc_sync_to.trigger_sync_run(SyncRunTriggerRequest(source="imap"))
            self.assertEqual(sync_to.status, "timed_out")
            self.assertEqual(svc_sync_to.get_run(sync_to.run_id).error_code, "sync_timed_out")
        finally:
            release_sync.set()

    def test_custom_domain_exceptions_in_runners_do_not_escape_or_deadlock(self) -> None:
        class _CustomProviderError(Exception):
            pass

        def _daily_fail(_rid: int, _auto: bool) -> dict[str, str]:
            raise _CustomProviderError("provider_down")

        def _sync_fail(_src: str) -> int:
            raise _CustomProviderError("imap_protocol_error")

        svc = CareerApiService(
            data_dir=self.base / "custom_err",
            daily_runner=_daily_fail,
            sync_runner=_sync_fail,
            run_timeout_seconds=1.0,
        )
        daily = svc.trigger_daily_run(DailyRunTriggerRequest())
        self.assertTrue(svc.wait_for_runs(timeout=3.0))
        daily_detail = svc.get_run(daily.run_id)
        self.assertEqual(daily_detail.status, "failed")
        self.assertEqual(daily_detail.error_code, "daily_run_failed")
        self.assertIn("provider_down", daily_detail.summary)

        sync = svc.trigger_sync_run(SyncRunTriggerRequest(source="imap"))
        self.assertEqual(sync.status, "failed")
        self.assertEqual(sync.synced_messages, 0)
        sync_detail = svc.get_run(sync.run_id)
        self.assertEqual(sync_detail.status, "failed")
        self.assertIn("imap_protocol_error", sync_detail.summary)

        # Follow-up triggers remain unblocked (no 409 deadlock)
        sync2 = svc.trigger_sync_run(SyncRunTriggerRequest(source="imap"))
        self.assertEqual(sync2.status, "failed")


class HttpSecurityHeadersAndRunsHttpTest(unittest.TestCase):
    def test_fastapi_security_headers_and_503_runs_over_http(self) -> None:
        self.assertTrue(FASTAPI_AVAILABLE, "FastAPI doit être disponible pour ce test HTTP")
        from fastapi.testclient import TestClient

        token = "S" * 40
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(data_dir=Path(tmp) / "data", token=token)
            client = TestClient(app)

            for path in ("/healthz", "/"):
                resp = client.get(path)
                self.assertEqual(resp.status_code, 200)
                for header_name, expected in SECURITY_HEADERS.items():
                    self.assertEqual(resp.headers.get(header_name.lower()), expected)

            headers = {"Authorization": f"Bearer {token}"}
            daily_503 = client.post("/api/v1/runs/daily", json={}, headers=headers)
            self.assertEqual(daily_503.status_code, 503)
            self.assertEqual(daily_503.json()["code"], "runner_not_configured")

            sync_503 = client.post("/api/v1/runs/sync", json={"source": "imap"}, headers=headers)
            self.assertEqual(sync_503.status_code, 503)
            self.assertEqual(sync_503.json()["code"], "runner_not_configured")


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
                self.assertTrue((env_dir / "hellowork.db").is_file())

                with mock.patch("career_copilot.cli.run_server") as serve_mock:
                    rc_env = career_cli.main(["serve"])
                    self.assertEqual(rc_env, 0)
                    serve_mock.assert_called_once_with(data_dir=env_dir)

                with mock.patch("career_copilot.cli.run_server") as serve_mock:
                    rc_flag = career_cli.main(["--data-dir", str(flag_dir), "serve"])
                    self.assertEqual(rc_flag, 0)
                    serve_mock.assert_called_once_with(data_dir=flag_dir)


class CatalogJoobleKeyTest(unittest.TestCase):
    def test_jooble_plugin_uses_jooble_api_key(self) -> None:
        stub = SimpleNamespace(enabled=lambda _env, **_kw: False, available=lambda: False)
        plugins = build_oss_local_only_plugins(
            lba=stub,
            adzuna=stub,
            wttj=stub,
            apec=stub,
            jobspy_source=stub,
            get_profile_contracts=lambda: ("job",),
            fetch_lba=lambda _env, _c: [],
        )
        jooble = next(p for p in plugins if p.id == "jooble")
        self.assertFalse(jooble.is_enabled({}))
        self.assertFalse(jooble.is_enabled({"JOOBLE_KEY": "legacy-ignored"}))
        self.assertTrue(jooble.is_enabled({"JOOBLE_API_KEY": "synthetic-jooble-token"}))


class BotSecurityHardeningTest(unittest.TestCase):
    def _with_bot_path(self) -> list[str]:
        bot_dir = str(REPO_ROOT / "bot")
        added = bot_dir not in sys.path
        if added:
            sys.path.insert(0, bot_dir)
        return [bot_dir] if added else []

    def test_report_blocks_non_http_urls_and_escapes_row_id_against_xss(self) -> None:
        added = self._with_bot_path()
        try:
            from hellowork import report

            malicious_row = {
                "id": 'offer-1"><img src=x onerror=alert(1)>',
                "position": 1,
                "score": 88,
                "company": "Entreprise <Test>",
                "title": "Stage <Sec>",
                "city": "Lyon",
                "department": "69",
                "zone": "Lyon",
                "distance_km": 3.0,
                "location_status": "verified",
                "status": "new",
                "plan_status": "todo",
                "url": "javascript:alert(1)",
            }
            valid_row = dict(malicious_row, id="safe-42", url="https://example.org/offer/42")

            html_doc = report._html([malicious_row, valid_row], {"offres": 2}, plan=None)
            self.assertNotIn("javascript:alert", html_doc)
            self.assertIn('href="#"', html_doc)
            self.assertIn('href="https://example.org/offer/42"', html_doc)

            with mock.patch("hellowork.store.kit_for", return_value=None):
                plan_section = report._plan_section([malicious_row])
                plan_page = report._plan_html([malicious_row])
                md_doc = report._markdown(
                    [malicious_row, valid_row],
                    {"offres": 2, "dossiers": 0, "candidatures": 0, "aujourd'hui": 0},
                    plan=[malicious_row],
                )
            for rendered in (plan_section, plan_page, md_doc):
                self.assertNotIn("javascript:alert", rendered)
            for rendered in (plan_section, plan_page):
                self.assertNotIn("<img src=x", rendered)
                self.assertIn("&lt;img src=x onerror=alert(1)&gt;", rendered)
                self.assertIn('href="#"', rendered)

            for bad_url in (
                "javascript:alert(1)",
                "data:text/html,<script>",
                "file:///etc/passwd",
                "https://example.org/with space",
                "",
            ):
                self.assertEqual(report._safe_http_url(bad_url), "#")
            self.assertEqual(
                report._safe_http_url("https://example.org/job"), "https://example.org/job"
            )
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)

    def test_gemini_uses_header_not_query_param(self) -> None:
        added = self._with_bot_path()
        try:
            import runtime_hooks

            captured: list[object] = []

            class _FakeResp:
                def __enter__(self) -> _FakeResp:
                    return self

                def __exit__(self, *_args: object) -> bool:
                    return False

                def read(self) -> bytes:
                    return json.dumps(
                        {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
                    ).encode("utf-8")

            with (
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key-value"}),
                mock.patch(
                    "urllib.request.urlopen",
                    side_effect=lambda req, timeout=30: (captured.append(req), _FakeResp())[1],
                ),
            ):
                result = runtime_hooks._StandaloneGeminiAPI().ask("ping")
            self.assertEqual(result, "ok")
            self.assertEqual(len(captured), 1)
            req = captured[0]
            self.assertNotIn("key=", getattr(req, "full_url", ""))
            self.assertEqual(req.get_header("X-goog-api-key"), "synthetic-key-value")  # type: ignore[attr-defined]
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)

    def test_weasyprint_url_fetcher_blocks_file_and_ssrf_and_chrome_disables_js(self) -> None:
        added = self._with_bot_path()
        try:
            spec = importlib.util.spec_from_file_location(
                "career_pdfs_check", REPO_ROOT / "bot" / "pdfs.py"
            )
            assert spec is not None and spec.loader is not None
            pdfs_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pdfs_mod)

            for blocked in (
                "file:///etc/passwd",
                "http://169.254.169.254/latest/meta-data/",
                "https://attacker.example/leak.css",
                "data:text/html,<script>alert(1)</script>",
                "relative/secret.txt",
            ):
                with self.assertRaises(ValueError):
                    pdfs_mod._restricted_url_fetcher(blocked)

            # Verify WeasyPrint >=69 URLFetcher subclass contract
            class _FakeURLFetcher:
                def __init__(
                    self,
                    *,
                    allowed_protocols: tuple[str, ...] | None = None,
                    allow_redirects: bool = True,
                    fail_on_errors: bool = False,
                ) -> None:
                    self._allowed_protocols = allowed_protocols
                    self._allow_redirects = allow_redirects
                    self._fail_on_errors = fail_on_errors

                def fetch(self, url: str, headers: object = None) -> dict[str, object]:
                    return {"url": url, "headers": headers}

            modern_fetcher = pdfs_mod._build_weasyprint_url_fetcher(
                SimpleNamespace(URLFetcher=_FakeURLFetcher)
            )
            self.assertIsInstance(modern_fetcher, _FakeURLFetcher)
            self.assertEqual(modern_fetcher._allowed_protocols, ("data",))
            self.assertFalse(modern_fetcher._allow_redirects)
            self.assertFalse(modern_fetcher._fail_on_errors)
            with self.assertRaises(ValueError):
                modern_fetcher.fetch("file:///etc/passwd")
            allowed_data = (
                "data:image/png;base64,"
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
            )
            self.assertEqual(modern_fetcher.fetch(allowed_data)["url"], allowed_data)

            # If real WeasyPrint is installed, verify end-to-end rendering blocks file:// & SSRF without crashing
            if importlib.util.find_spec("weasyprint") is not None:
                with tempfile.TemporaryDirectory() as tmp:
                    html_file = Path(tmp) / "cv.html"
                    pdf_file = Path(tmp) / "cv.pdf"
                    html_file.write_text(
                        '<html lang="fr"><head>'
                        '<link rel="stylesheet" href="http://169.254.169.254/latest/meta-data/">'
                        "</head><body><h1>CV</h1>"
                        '<img src="file:///etc/passwd" alt="blocked">'
                        f'<img src="{allowed_data}" alt="ok">'
                        "</body></html>",
                        encoding="utf-8",
                    )
                    self.assertTrue(pdfs_mod._render_with_weasyprint(html_file, pdf_file))
                    raw_pdf = pdf_file.read_bytes()
                    self.assertTrue(raw_pdf.startswith(b"%PDF-"))
                    self.assertNotIn(b"root:x:0", raw_pdf)

            src_text = (REPO_ROOT / "bot" / "pdfs.py").read_text(encoding="utf-8")
            self.assertIn("--blink-settings=scriptEnabled=false", src_text)
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)


class PackagingAndBotRssSecurityTest(unittest.TestCase):
    def test_csp_offres_rss_parses_synthetic_and_blocks_xxe(self) -> None:
        bot_dir = str(REPO_ROOT / "bot")
        added = []
        if bot_dir not in sys.path:
            sys.path.insert(0, bot_dir)
            added.append(bot_dir)
        try:
            csp_mod = importlib.import_module("csp_offres")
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
            items = csp_mod.parse_rss_items(rss)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["ref"], "REF-42")
            self.assertEqual(items[0]["url"], "https://example.org/offres/42")

            for xxe in (
                b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><rss/>',
                b"<!ENTITY xxe 'bad'><rss/>",
            ):
                with self.assertRaises(ValueError):
                    csp_mod.parse_rss_items(xxe)
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)

    def test_spdx_license_and_internal_audit_exclusion(self) -> None:
        import tomllib

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["license"], "MIT")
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
        bot_dir = str(REPO_ROOT / "bot")
        added = []
        if bot_dir not in sys.path:
            sys.path.insert(0, bot_dir)
            added.append(bot_dir)
        try:
            offres_mod = importlib.import_module("offres")
            calls: list[str] = []

            def fake_fetch(url: str, **_kwargs: object):
                calls.append(url)
                if "access_token" in url:
                    return (
                        200,
                        json.dumps({"access_token": "tok", "expires_in": 600}).encode(),
                        url,
                        {},
                    )
                if len(calls) == 2:
                    return 429, b"", url, {"retry-after": "0.1"}
                return 204, b"", url, {}

            with (
                mock.patch.object(offres_mod, "_TOKEN", {"value": "", "expires_at": 0.0}),
                mock.patch.object(offres_mod.public_network, "fetch", side_effect=fake_fetch),
                mock.patch("offres.time.sleep") as sleep_mock,
            ):
                rows = offres_mod.search(
                    {"FT_CLIENT_ID": "id", "FT_CLIENT_SECRET": "sec"},
                    "reseau",
                    {"name": "Lyon", "km": 10},
                )
            self.assertEqual(rows, [])
            self.assertTrue(
                any(call.args and call.args[0] == 0.1 for call in sleep_mock.call_args_list)
            )

            # 200 with valid item after 429
            calls.clear()

            def fake_fetch_ok(url: str, **_kwargs: object):
                calls.append(url)
                if len(calls) == 1:
                    return 429, b"", url, {"Retry-After": "0.2"}
                return (
                    200,
                    json.dumps(
                        {
                            "resultats": [
                                {
                                    "id": "ft-1",
                                    "intitule": "Stage Réseau",
                                    "entreprise": {"nom": "Exemple SAS"},
                                    "lieuTravail": {
                                        "libelle": "69 - Lyon",
                                        "latitude": 45.76,
                                        "longitude": 4.83,
                                    },
                                }
                            ]
                        }
                    ).encode("utf-8"),
                    url,
                    {},
                )

            with (
                mock.patch.object(
                    offres_mod, "_TOKEN", {"value": "tok", "expires_at": 9999999999.0}
                ),
                mock.patch.object(offres_mod.public_network, "fetch", side_effect=fake_fetch_ok),
                mock.patch("offres.time.sleep"),
            ):
                items = offres_mod.search(
                    {"FT_CLIENT_ID": "id", "FT_CLIENT_SECRET": "sec"},
                    "reseau",
                    {"name": "Lyon", "km": 10},
                )
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["id"], "ft-1")
        finally:
            for item in added:
                if item in sys.path:
                    sys.path.remove(item)

    def test_standalone_daemon_module_and_cli_fallback_when_bot_absent(self) -> None:
        from career_copilot import daemon as standalone_daemon

        help_text = standalone_daemon.build_parser().format_help()
        self.assertIn("--once", help_text)
        self.assertIn("--skip-initial", help_text)
        self.assertEqual(
            standalone_daemon.parse_schedule_times("12:00,06:30,12:00"), ["06:30", "12:00"]
        )

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            with mock.patch("career_copilot.cli._resolve_daemon_script", return_value=None):
                rc = career_cli.main(
                    ["--data-dir", str(data_dir), "daemon", "--once", "--skip-initial"]
                )
            self.assertEqual(rc, 0)
            self.assertTrue((data_dir / "hellowork.db").is_file())
            self.assertTrue((data_dir / "hellowork" / "last-run.json").is_file())

    def test_cli_data_dir_and_env_standalone_honor_standalone_daemon(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "custom-data"
            bot_script = Path(tmp) / "bot" / "daemon.py"
            bot_script.parent.mkdir(parents=True, exist_ok=True)
            bot_script.write_text("# stub\n", encoding="utf-8")

            with (
                mock.patch("career_copilot.cli._resolve_daemon_script", return_value=bot_script),
                mock.patch("career_copilot.cli.os.execv") as execv_mock,
                mock.patch("career_copilot.cli.run_standalone_daemon", return_value=0) as sd_mock,
            ):
                rc = career_cli.main(
                    ["--data-dir", str(data_dir), "daemon", "--time", "06:30", "--skip-initial"]
                )
            self.assertEqual(rc, 0)
            execv_mock.assert_not_called()
            sd_mock.assert_called_once_with(
                ["--time", "06:30", "--skip-initial", "--data-dir", str(data_dir)]
            )

            with (
                mock.patch.dict(os.environ, {"CAREER_COPILOT_STANDALONE": "1"}, clear=False),
                mock.patch("career_copilot.cli._resolve_daemon_script", return_value=bot_script),
                mock.patch("career_copilot.cli.os.execv") as execv_mock,
                mock.patch("career_copilot.cli.run_standalone_daemon", return_value=0) as sd_mock,
            ):
                rc_env = career_cli.main(["daemon", "--skip-initial"])
            self.assertEqual(rc_env, 0)
            execv_mock.assert_not_called()
            sd_mock.assert_called_once()

    def test_daemon_marks_slot_done_only_on_success_and_aligns_wait_timeout(self) -> None:
        from career_copilot import daemon as standalone_daemon

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "daemon-data"

            # 1) wait_for_runs timeout is aligned with run_timeout_seconds (> 120s)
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

            # 2) Failed attempt does NOT mark slot done; retry succeeds and then persists slot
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

            # 3) Always-failing cycle retries up to MAX_SLOT_RETRIES and never marks slot done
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
