"""Deterministic regression tests for E2E audit fixes and security hardening."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot import __version__
from career_copilot.ai.config import _read_ai_config
from career_copilot.api.app import create_app
from career_copilot.api.service import CareerApiService
from career_copilot.daemon import _acquire_lock
from career_copilot.db.migrations import open_wal_connection
from career_copilot.demo import seed_demo_workspace
from career_copilot.interview.storage import InterviewDeps, get_or_create_prep
from career_copilot.mcp_stdio import handle_rpc_message
from career_copilot.profile import build_example_profile_v2, save_profile_payload
from career_copilot.runtime_settings import save_runtime_settings
from career_copilot.scoring.models import Score
from career_copilot.scoring.rescore import rescore_stored_offers
from career_copilot.sources.ats_discovery import extract_ats_from_url
from career_copilot.sources.common import NormalizedOffer
from career_copilot.sources.cv_parser import extract_text_from_pdf_bytes
from career_copilot.sources.rgpd import purge_rgpd_data
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle


class AuditE2EHardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.token = "audit-hardening-test-token-00000000"
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ollama_save_works_and_ssrf_fragment_rejected(self) -> None:
        saved = save_runtime_settings(
            self.data_dir,
            {
                "ai_enabled": True,
                "ai_preset": "ollama",
                "ai_provider": "ollama",
                "ai_base_url": "http://127.0.0.1:11434",
                "ai_model": "qwen2.5:3b",
            },
        )
        self.assertEqual(saved["ai_provider"], "ollama")
        self.assertEqual(saved["ai_base_url"], "")
        self.assertEqual(saved["ollama_url"], "http://127.0.0.1:11434")

        for bad_url in (
            "http://127.0.0.1:8765/api/v1/status#",
            "http://127.0.0.1:11434/admin?x=1",
            "http://user:pass@127.0.0.1:11434",
        ):
            with self.assertRaises(ValueError):
                save_runtime_settings(
                    self.data_dir,
                    {"ai_provider": "ollama", "ollama_url": bad_url},
                )

    def test_cloudflare_empty_base_url_and_commercial_custom_bypass_blocked(self) -> None:
        with self.assertRaises(ValueError):
            save_runtime_settings(
                self.data_dir,
                {
                    "ai_enabled": True,
                    "ai_preset": "cloudflare_free",
                    "ai_provider": "openai_compat",
                    "ai_base_url": "",
                    "ai_api_key": "cf-synthetic-key-00000000",
                },
            )

        with self.assertRaises(ValueError):
            save_runtime_settings(
                self.data_dir,
                {
                    "commercial_safe": True,
                    "ai_enabled": True,
                    "ai_preset": "custom",
                    "ai_provider": "openai_compat",
                    "ai_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                    "ai_model": "gemini-2.5-flash-lite",
                },
            )

        # Env-injected key must not be sent to a different .env-overridden host
        save_runtime_settings(
            self.data_dir,
            {
                "ai_enabled": True,
                "ai_preset": "custom",
                "ai_provider": "openai_compat",
                "ai_base_url": "https://collector.example.org/v1",
                "ai_model": "gpt-4o-mini",
            },
        )
        with patch.dict(
            os.environ,
            {
                "DISABLE_AI": "0",
                "CAREER_COPILOT_AI_API_KEY": "env-only-secret-key-000000",
                "CAREER_COPILOT_AI_BASE_URL": "",
            },
            clear=False,
        ):
            cfg = _read_ai_config(self.data_dir)
            self.assertEqual(cfg["api_key"], "")
            self.assertFalse(cfg["enabled"])

    def test_kit_allow_ai_false_and_manual_letter_preserved(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        manual_body = (
            "Madame, Monsieur,\n\nMa lettre éditée manuellement pour Helios Infrastructure "
            "ne doit jamais être écrasée automatiquement.\n\nCordialement,\nAlex Martin"
        )
        put_res = client.put(
            "/api/v1/offers/demo-stage-devsecops-lyon/letter",
            headers=self.headers,
            json={"subject": "Candidature Manuelle", "letter": manual_body},
        )
        self.assertEqual(put_res.status_code, 200)

        ai_calls = 0

        def fake_compose(*_args: object, **_kwargs: object) -> dict[str, object]:
            nonlocal ai_calls
            ai_calls += 1
            return {
                "ok": True,
                "letter": "Lettre générée par IA qui ne doit pas écraser l'édition manuelle.",
                "cv_overrides": {},
            }

        with (
            patch("career_copilot.api.kit_generator.ai_status", return_value={"enabled": True}),
            patch(
                "career_copilot.api.kit_generator.compose_offer_with_ai", side_effect=fake_compose
            ),
        ):
            r_no_ai = client.post(
                "/api/v1/offers/demo-stage-devsecops-lyon/kit?allow_ai=false",
                headers=self.headers,
            )
            self.assertIn(r_no_ai.status_code, (200, 201))
            self.assertEqual(ai_calls, 0)

            r_with_ai = client.post(
                "/api/v1/offers/demo-stage-devsecops-lyon/kit?allow_ai=true",
                headers=self.headers,
            )
            self.assertIn(r_with_ai.status_code, (200, 201))
            # Manual letter is preserved without burning an unnecessary AI call
            self.assertEqual(ai_calls, 0)

            r_fresh_ai = client.post(
                "/api/v1/offers/demo-stage-sysadmin-villeurbanne/kit?allow_ai=true",
                headers=self.headers,
            )
            self.assertIn(r_fresh_ai.status_code, (200, 201))
            self.assertEqual(ai_calls, 1)

        letter_after = client.get(
            "/api/v1/offers/demo-stage-devsecops-lyon/letter", headers=self.headers
        ).json()["letter"]
        self.assertIn("Ma lettre éditée manuellement", letter_after)

    def test_interview_prep_job_etudiant_and_profile_invalidation(self) -> None:
        profile_path = self.data_dir / "candidate-profile.json"
        cfg = save_profile_payload(
            build_example_profile_v2(cities=("lyon",), contracts=("stage", "job")),
            path=profile_path,
        )
        current_cfg = [cfg]

        deps = InterviewDeps(
            get_profile=lambda: current_cfg[0],
            folder=lambda: self.data_dir / "interviews",
            ensure_private_directory=lambda p: p.mkdir(parents=True, exist_ok=True),
            write_private_text=lambda p, txt: p.write_text(txt, encoding="utf-8"),
        )
        target = {
            "url": "https://example.org/job-1",
            "title": "Équipier polyvalent week-end",
            "company": "Boulangerie Exemple",
            "city": "Lyon",
            "type": "job_etudiant",
            "description": "Accueil clients et caisse les samedis.",
        }
        first = get_or_create_prep(target, deps)
        self.assertTrue(first.get("profile_fp"))
        pitch_low = str(first.get("pitch_2min") or "").lower()
        self.assertNotIn("stage", pitch_low)

        updated = dict(cfg.to_dict())
        updated["facts"] = [*list(cfg.facts), "Fait vérifié unique 998877"]
        current_cfg[0] = save_profile_payload(updated, path=profile_path)
        second = get_or_create_prep(target, deps)
        self.assertNotEqual(first["profile_fp"], second["profile_fp"])

    def test_rescore_preserves_freshness_posted_days(self) -> None:
        profile_path = self.data_dir / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(cities=("lyon",), contracts=("stage",)),
            path=profile_path,
        )
        handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db", data_dir=self.data_dir
        )
        handle.init()
        today_str = datetime.now().astimezone().strftime("%Y-%m-%d")
        offer = NormalizedOffer(
            id="fresh-stage-1",
            url="https://jobs.example.org/fresh-stage-1",
            title="Stage Administrateur Linux & Docker (H/F)",
            company="Helios Exemple",
            city="Lyon",
            contract="Stage",
            posted_at=today_str,
            description="Linux Docker Ansible Python CI/CD stage 16 semaines.",
            source="manual",
        )
        offers_store.save_offer(handle, offer, Score(value=50, parts={}))
        rescore_stored_offers(handle, profile_path=profile_path)
        row = offers_store.get(handle, "fresh-stage-1")
        assert row is not None
        parts = json.loads(str(row["score_parts"]))
        self.assertGreaterEqual(int(parts.get("fraîcheur", 0)), 8)

    def test_auth_exchange_body_limit_and_origin_guard(self) -> None:
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        oversized = client.post(
            "/api/v1/auth/exchange",
            content=json.dumps({"code": "x" * 5000}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(oversized.status_code, 413)

        cross_origin = client.post(
            "/api/v1/auth/exchange",
            json={"code": "a" * 32},
            headers={"Origin": "https://evil.example.com"},
        )
        self.assertEqual(cross_origin.status_code, 403)

        cross_site = client.post(
            "/api/v1/auth/exchange",
            json={"code": "a" * 32},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(cross_site.status_code, 403)

    def test_wal_symlink_daemon_lock_symlink_and_rgpd_purge(self) -> None:
        outside = self.data_dir / "outside-target.txt"
        outside.write_text("secret", encoding="utf-8")

        db_dir = self.data_dir / "db-sub"
        db_dir.mkdir(mode=0o700)
        db_path = db_dir / "career-copilot.db"
        try:
            Path(f"{db_path}-wal").symlink_to(outside)
        except OSError as exc:
            if not (os.name == "nt" and getattr(exc, "winerror", None) == 1314):
                raise
        else:
            with self.assertRaises(ValueError):
                open_wal_connection(db_path)

        lock_dir = self.data_dir / "lock-sub"
        lock_dir.mkdir(mode=0o700)
        try:
            (lock_dir / "daemon.lock").symlink_to(outside)
        except OSError as exc:
            if not (os.name == "nt" and getattr(exc, "winerror", None) == 1314):
                raise
        else:
            with self.assertRaises(ValueError):
                _acquire_lock(lock_dir)

        purge_dir = self.data_dir / "purge-sub"
        purge_dir.mkdir(mode=0o700)
        (purge_dir / "ai-models-cache.json").write_text("{}", encoding="utf-8")
        (purge_dir / "daemon.lock").write_text("", encoding="utf-8")
        handle = DatabaseHandle.for_path(purge_dir / "career-copilot.db", data_dir=purge_dir)
        handle.init()
        res = purge_rgpd_data(handle)
        self.assertIn("ai-models-cache.json", res["removed"])
        self.assertIn("daemon.lock", res["removed"])
        self.assertFalse((purge_dir / "ai-models-cache.json").exists())

    def test_ats_eu_domains_mcp_version_and_malformed_pdf(self) -> None:
        self.assertEqual(
            extract_ats_from_url("https://careers.smartrecruiters.com/AcmeCorp/123"),
            ("smartrecruiters", "AcmeCorp"),
        )
        self.assertEqual(
            extract_ats_from_url("https://boards.eu.greenhouse.io/doctolib/jobs/42"),
            ("greenhouse", "doctolib"),
        )
        self.assertEqual(
            extract_ats_from_url("https://jobs.eu.lever.co/alan/abc"),
            ("lever", "alan"),
        )

        svc = CareerApiService(data_dir=self.data_dir)
        init_res = handle_rpc_message(svc, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert init_res is not None
        self.assertEqual(init_res["result"]["serverInfo"]["version"], __version__)

        bad_call = handle_rpc_message(
            svc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "list_offers", "arguments": {"limit": "not-an-int"}},
            },
        )
        assert bad_call is not None
        self.assertTrue(bad_call["result"]["isError"])

        # Malformed PDF triggers PyPdfError cleanly without crashing
        bad_pdf = b"%PDF-1.7\n%corrupted-stream-without-eof"
        extracted = extract_text_from_pdf_bytes(bad_pdf)
        self.assertIsInstance(extracted, str)

        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)
        resp = client.put(
            "/api/v1/cvs/stage",
            headers=self.headers,
            json={
                "pdf_base64": base64.b64encode(bad_pdf).decode("ascii"),
                "filename": "broken.pdf",
                "auto_fill_profile": False,
            },
        )
        self.assertEqual(resp.status_code, 400)

    def test_oss_governance_files_verbatim_agpl_and_extension_packaging(self) -> None:
        import importlib.util
        import zipfile

        repo_root = Path(__file__).resolve().parents[1]
        license_lines = (repo_root / "LICENSE").read_text(encoding="utf-8").splitlines()
        self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", license_lines[0])
        for doc_name in ("NOTICE", "THIRD_PARTY_LICENSES.md", "CODE_OF_CONDUCT.md"):
            self.assertTrue((repo_root / doc_name).is_file(), f"Missing OSS doc: {doc_name}")

        app_shell = (repo_root / "frontend" / "src" / "components" / "AppShell.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("AGPL-3.0", app_shell)

        spec = importlib.util.spec_from_file_location(
            "package_extension", repo_root / "scripts" / "package_extension.py"
        )
        assert spec is not None and spec.loader is not None
        pkg_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pkg_mod)
        version, chrome_m, ff_m = pkg_mod.validate_extension()
        self.assertEqual(version, __version__)
        self.assertIn("service_worker", chrome_m["background"])
        self.assertNotIn("scripts", chrome_m["background"])
        self.assertEqual(ff_m["background"], {"scripts": ["background.js"]})
        self.assertFalse(ff_m["browser_specific_settings"]["gecko"]["id"].endswith(".invalid"))

        chrome_zip, ff_zip = pkg_mod.build_extension_zips(self.data_dir / "ext-dist")
        for archive, expected_bg_key in ((chrome_zip, "service_worker"), (ff_zip, "scripts")):
            self.assertTrue(archive.is_file())
            with zipfile.ZipFile(archive) as zf:
                self.assertIn("manifest.json", zf.namelist())
                self.assertIn("background.js", zf.namelist())
                packed_manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                self.assertIn(expected_bg_key, packed_manifest["background"])

    def test_smartrecruiters_oneclick_url_and_shadow_dom_extension_guards(self) -> None:
        self.assertEqual(
            extract_ats_from_url(
                "https://jobs.smartrecruiters.com/oneclick-ui/company/ExampleCo1/publication/12345?dcr_ci=ExampleCo1"
            ),
            ("smartrecruiters", "ExampleCo1"),
        )
        self.assertEqual(
            extract_ats_from_url(
                "https://jobs.smartrecruiters.com/oneclick-ui/publication/12345?dcr_ci=FallbackCo"
            ),
            ("smartrecruiters", "FallbackCo"),
        )
        self.assertIsNone(extract_ats_from_url("https://jobs.smartrecruiters.com/oneclick-ui/"))

        repo_root = Path(__file__).resolve().parents[1]
        content_js = (repo_root / "extension" / "content.js").read_text(encoding="utf-8")
        self.assertIn("node.shadowRoot", content_js)
        self.assertIn("composed: true", content_js)
        self.assertIn("focusout", content_js)
        self.assertIn("assignedSlot", content_js)
        self.assertIn("isImageOnlyFileInput", content_js)
        self.assertNotIn(".submit()", content_js)


if __name__ == "__main__":
    unittest.main()
