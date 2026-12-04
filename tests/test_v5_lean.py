"""Tests for Career Copilot FR v5.0 lean: web settings 0600, continuous radar, SIRENE PME 2026, PWA, CLI."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from career_copilot.ai import client as ai_client
from career_copilot.api.app import create_app
from career_copilot.cli import _build_parser
from career_copilot.daemon import build_parser as build_daemon_parser
from career_copilot.profile import build_example_profile_v2, save_profile_payload
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.sources.providers import sirene


class V5RuntimeSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_save_and_load_runtime_settings_0600_masks_secrets_and_strips_crlf(self) -> None:
        saved = save_runtime_settings(
            self.data_dir,
            {
                "radar_enabled": True,
                "radar_interval_minutes": 15,
                "radar_prepare_kits": True,
                "commercial_safe": True,
                "ai_enabled": True,
                "ai_provider": "openai_compat",
                "ai_model": "gpt-4o-mini",
                "ft_client_id": "PAR_test_client_1234\nINJECT=bad",
                "ft_client_secret": "super_secret_ft_val\r\nBAD=1",
                "ai_api_key": "tok_test_value_9999",
            },
        )
        self.assertTrue(saved["radar_enabled"])
        self.assertEqual(saved["radar_interval_minutes"], 15)
        self.assertTrue(saved["commercial_safe"])
        self.assertTrue(saved["has_ft_credentials"])
        self.assertTrue(saved["ft_client_id_hint"].startswith("••••"))
        self.assertTrue(saved["has_ai_api_key"])
        self.assertNotIn("ft_client_secret", saved)
        self.assertNotIn("ai_api_key", saved)

        env_path = self.data_dir / ".env"
        cfg_path = self.data_dir / "runtime-settings.json"
        self.assertTrue(env_path.is_file())
        self.assertTrue(cfg_path.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(env_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(cfg_path.stat().st_mode), 0o600)

        env_text = env_path.read_text(encoding="utf-8")
        self.assertNotIn("\nINJECT=bad", env_text)
        self.assertNotIn("\nBAD=1", env_text)

        # Process env DISABLE_AI=1 MUST override .env DISABLE_AI=0
        with mock.patch.dict(os.environ, {"DISABLE_AI": "1"}, clear=False):
            status = ai_client.ai_status(data_dir=self.data_dir)
            self.assertFalse(status["enabled"])
            self.assertTrue(status["disable_ai"])

        cleared = save_runtime_settings(
            self.data_dir,
            {"clear_ft_credentials": True, "clear_ai_api_key": True},
        )
        self.assertFalse(cleared["has_ft_credentials"])
        self.assertEqual(cleared["ft_client_id_hint"], "")
        self.assertFalse(cleared["has_ai_api_key"])
        self.assertFalse(load_runtime_settings(self.data_dir)["has_ft_credentials"])


class V5ApiPwaAndRadarTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.token = "V" * 40
        self.headers = {"Authorization": f"Bearer {self.token}"}
        save_profile_payload(
            build_example_profile_v2(cities=("lyon",)),
            path=self.data_dir / "candidate-profile.json",
        )
        self.captured_auto_flags: list[bool] = []

        def fake_runner(_run_id: int, auto_submit: bool) -> dict[str, str]:
            self.captured_auto_flags.append(auto_submit)
            return {"summary": "Scan radar OK"}

        self.app = create_app(
            data_dir=self.data_dir,
            token=self.token,
            daily_runner=fake_runner,
            enable_radar=False,
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmp.cleanup()

    def test_settings_and_radar_endpoints_never_leak_secrets_and_never_auto_submit(self) -> None:
        put_res = self.client.put(
            "/api/v1/settings",
            json={
                "radar_enabled": True,
                "radar_interval_minutes": 15,
                "ft_client_id": "FT_CLIENT_9876",
                "ft_client_secret": "SECRET_DO_NOT_LEAK",
            },
            headers=self.headers,
        )
        self.assertEqual(put_res.status_code, 200)
        body = put_res.json()
        self.assertTrue(body["radar_enabled"])
        self.assertEqual(body["radar_interval_minutes"], 15)
        self.assertTrue(body["has_ft_credentials"])
        self.assertEqual(body["ft_client_id_hint"], "••••9876")
        self.assertNotIn("SECRET_DO_NOT_LEAK", put_res.text)

        get_res = self.client.get("/api/v1/settings", headers=self.headers)
        self.assertEqual(get_res.status_code, 200)
        self.assertNotIn("SECRET_DO_NOT_LEAK", get_res.text)

        st_res = self.client.get("/api/v1/radar/status", headers=self.headers)
        self.assertEqual(st_res.status_code, 200)
        self.assertTrue(st_res.json()["enabled"])
        self.assertEqual(st_res.json()["interval_minutes"], 15)

        tick_res = self.client.post("/api/v1/radar/tick", headers=self.headers)
        self.assertEqual(tick_res.status_code, 200)
        tick_json = tick_res.json()
        self.assertTrue(tick_json["triggered"])
        self.app.state.career_service.wait_for_runs(timeout=5.0)
        self.assertEqual(self.captured_auto_flags, [False])

    def test_pwa_manifest_service_worker_and_share_target_routes(self) -> None:
        manifest_res = self.client.get("/manifest.webmanifest")
        self.assertEqual(manifest_res.status_code, 200)
        manifest = manifest_res.json()
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["share_target"]["action"], "/share")

        sw_res = self.client.get("/sw.js")
        self.assertEqual(sw_res.status_code, 200)
        self.assertIn("javascript", sw_res.headers.get("content-type", ""))
        self.assertIn("/api/", sw_res.text)

        share_res = self.client.get("/share?url=https://example.org/offre&title=Stage+Dev")
        self.assertEqual(share_res.status_code, 200)
        self.assertIn("script-src 'self'", share_res.headers.get("Content-Security-Policy", ""))


class V5SireneDecree2026AndCliTest(unittest.TestCase):
    def test_decret_2026_168_pme_vs_large_company_and_pme_only_filter(self) -> None:
        pme_bac3 = sirene.alternance_aid_details_2026("12", degree_level="bac3_5")
        self.assertTrue(pme_bac3["is_pme"])
        self.assertEqual(pme_bac3["aid_amount_eur"], 2000)
        self.assertEqual(pme_bac3["net_aid_eur"], 1250)

        pme_bac2 = sirene.alternance_aid_details_2026("12", degree_level="bac2")
        self.assertEqual(pme_bac2["aid_amount_eur"], 4500)
        self.assertEqual(pme_bac2["net_aid_eur"], 4500)

        large_bac3 = sirene.alternance_aid_details_2026("42", degree_level="bac3_5")
        self.assertFalse(large_bac3["is_pme"])
        self.assertEqual(large_bac3["aid_amount_eur"], 750)
        self.assertEqual(large_bac3["net_aid_eur"], 0)

        fake_payload = {
            "results": [
                {
                    "siren": "111222333",
                    "nom_complet": "Mega Corp SA",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "nature_juridique": "5599",
                    "tranche_effectif_salarie": "42",
                    "siege": {
                        "siret": "11122233300011",
                        "libelle_commune": "Lyon",
                        "departement": "69",
                    },
                },
                {
                    "siren": "444555666",
                    "nom_complet": "Atelier Tech PME SAS",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "nature_juridique": "5710",
                    "tranche_effectif_salarie": "12",
                    "siege": {
                        "siret": "44455566600011",
                        "libelle_commune": "Lyon",
                        "departement": "69",
                    },
                },
            ]
        }
        pme_rows = sirene.search_companies(
            query="tech",
            department="69",
            pme_only=True,
            degree_level="bac3_5",
            fetcher=lambda _u: (200, json.dumps(fake_payload).encode("utf-8")),
        )
        self.assertEqual(len(pme_rows), 1)
        self.assertEqual(pme_rows[0]["name"], "Atelier Tech PME SAS")
        self.assertTrue(pme_rows[0]["is_pme"])
        self.assertEqual(pme_rows[0]["net_aid_eur"], 1250)
        self.assertEqual(
            pme_rows[0]["annuaire_url"],
            "https://annuaire-entreprises.data.gouv.fr/entreprise/444555666",
        )
        self.assertIn("duckduckgo.com", pme_rows[0]["website_search_url"])
        self.assertIn("linkedin.com", pme_rows[0]["linkedin_search_url"])
        self.assertIn("1250 €", pme_rows[0]["contact_script"])

    def test_cli_start_and_daemon_every_minutes_parsers(self) -> None:
        cli_args = _build_parser().parse_args(["start", "--no-open", "--port", "8790"])
        self.assertEqual(cli_args.command, "start")
        self.assertTrue(cli_args.no_open)
        self.assertEqual(cli_args.port, 8790)

        d_args = build_daemon_parser().parse_args(["--every-minutes", "30", "--once"])
        self.assertEqual(d_args.every_minutes, 30)
        self.assertTrue(d_args.once)
