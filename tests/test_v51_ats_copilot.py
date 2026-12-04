"""Tests for Career Copilot FR v5.1.0: direct-to-source ATS upgrade, Copilot profile API, and MV3 extension."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.sources.providers import ats_public, francetravail

JOB_ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = JOB_ROOT / "extension"


class V51AtsDirectTest(unittest.TestCase):
    def test_smartrecruiters_queries_country_fr_q_and_parses_enriched_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "candidate-profile.json"
            save_profile_payload(build_example_profile_v2(cities=("lyon",)), path=cfg_path)
            cfg = load_profile(cfg_path)

        called_urls: list[str] = []

        def fake_fetch(url: str, _accept: str) -> tuple[int, bytes]:
            called_urls.append(url)
            if "api.smartrecruiters.com" in url:
                payload = {
                    "content": [
                        {
                            "id": "sr-stage-1",
                            "name": "Stage Ingénieur Cloud & Cybersécurité (H/F)",
                            "location": {
                                "city": "Lyon",
                                "country": "fr",
                                "region": "Auvergne-Rhône-Alpes",
                            },
                            "department": {"label": "Cloud & SecOps"},
                            "typeOfEmployment": {"label": "Stage"},
                        },
                        {
                            "id": "sr-us-skip",
                            "name": "Stage Cloud US",
                            "location": {"city": "Austin", "country": "us"},
                        },
                    ]
                }
                return 200, json.dumps(payload).encode("utf-8")
            return 404, b""

        offers = ats_public.search(
            {"SMARTRECRUITERS_COMPANIES": "Alten:Alten"},
            "stage",
            cfg,
            fetcher=fake_fetch,
        )
        sr_urls = [u for u in called_urls if "api.smartrecruiters.com" in u]
        list_urls = [u for u in sr_urls if "/postings?" in u]
        self.assertEqual(len(list_urls), 2)
        self.assertIn("limit=100", list_urls[0])
        self.assertIn("country=fr", list_urls[0])
        self.assertIn("q=stage", list_urls[0])
        self.assertTrue(any("q=intern" in u for u in list_urls))
        self.assertTrue(any(u.endswith("/postings/sr-stage-1") for u in sr_urls))
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["company"], "Alten")
        self.assertIn("Cloud & SecOps", offers[0]["description"])

    def test_runtime_settings_syncs_and_clears_ats_boards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            saved = save_runtime_settings(
                data_dir,
                {
                    "ats_boards": {
                        "smartrecruiters": "Alten:Alten, Ubisoft2:Ubisoft\nBAD=1",
                        "greenhouse": "algolia:Algolia",
                    }
                },
            )
            self.assertEqual(
                saved["ats_boards"]["smartrecruiters"],
                "Alten:Alten, Ubisoft2:UbisoftBAD=1",
            )
            self.assertIn("Alten:Alten", saved["ats_defaults"]["smartrecruiters"])
            env_text = (data_dir / ".env").read_text(encoding="utf-8")
            self.assertIn("SMARTRECRUITERS_COMPANIES=", env_text)
            self.assertIn("GREENHOUSE_COMPANIES=", env_text)

            reset = save_runtime_settings(data_dir, {"ats_boards": {}})
            self.assertEqual(reset["ats_boards"], {})
            env_after = (data_dir / ".env").read_text(encoding="utf-8")
            self.assertNotIn("SMARTRECRUITERS_COMPANIES=", env_after)
            self.assertEqual(load_runtime_settings(data_dir)["ats_boards"], {})


class V51CopilotApiAndExtensionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.token = "C" * 40
        self.headers = {"Authorization": f"Bearer {self.token}"}
        save_profile_payload(
            build_example_profile_v2(cities=("lyon",)),
            path=self.data_dir / "candidate-profile.json",
        )
        self.app = create_app(data_dir=self.data_dir, token=self.token, enable_radar=False)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmp.cleanup()

    def test_copilot_profile_endpoint_requires_auth_and_splits_identity(self) -> None:
        unauth = self.client.get("/api/v1/copilot/profile")
        self.assertEqual(unauth.status_code, 401)

        res = self.client.get("/api/v1/copilot/profile", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["configured"])
        self.assertEqual(body["first_name"], "Alex")
        self.assertEqual(body["last_name"], "Martin")
        self.assertEqual(body["full_name"], "Alex Martin")
        self.assertIn("@example.org", body["email"])

        put_res = self.client.put(
            "/api/v1/settings",
            json={"ats_boards": {"smartrecruiters": "Devoteam:Devoteam"}},
            headers=self.headers,
        )
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(put_res.json()["ats_boards"]["smartrecruiters"], "Devoteam:Devoteam")

    def test_extension_manifest_loopback_only_and_hitl_safe(self) -> None:
        manifest_path = EXT_DIR / "manifest.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["manifest_version"], 3)
        self.assertEqual(
            manifest["host_permissions"],
            ["http://127.0.0.1/*", "http://localhost/*"],
        )
        for rel in (
            "background.js",
            "content.js",
            "popup.html",
            "popup.css",
            "popup.js",
            "icon.svg",
        ):
            self.assertTrue((EXT_DIR / rel).is_file(), f"Extension asset manquant: {rel}")

        for js_name in ("background.js", "content.js", "popup.js"):
            code = (EXT_DIR / js_name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"innerHTML|outerHTML|eval\s*\(|new\s+Function", code))
            self.assertNotIn(".submit()", code)
            self.assertNotIn("fonts.googleapis", code)


class FranceTravail206AndZoneResolutionTest(unittest.TestCase):
    def test_search_handles_http_206_and_resolves_missing_insee_without_orphan_distance(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg_path = data_dir / "candidate-profile.json"
            payload = build_example_profile_v2(cities=("lyon",))
            payload["zones"] = [{"name": "Lyon", "lat": 45.76, "lon": 4.83, "km": 25}]
            save_profile_payload(payload, path=cfg_path)
            cfg = load_profile(cfg_path)

            captured_urls: list[str] = []

            def fake_fetch(url: str, **kwargs):  # type: ignore[no-untyped-def]
                if "access_token" in url:
                    return 200, json.dumps({"access_token": "tok-test"}).encode("utf-8")
                captured_urls.append(url)
                res_body = {
                    "resultats": [
                        {
                            "id": "9358926",
                            "intitule": "Stage Administrateur Systèmes Linux (H/F)",
                            "description": "Stage Linux Debian Ansible à Lyon",
                            "entreprise": {"nom": "Exemple SAS"},
                            "lieuTravail": {"libelle": "69 - Lyon"},
                            "origineOffre": {
                                "urlOrigine": "https://jobs.smartrecruiters.com/KIABI/1"
                            },
                        }
                    ]
                }
                if kwargs.get("include_headers"):
                    return 206, json.dumps(res_body).encode("utf-8"), url, {}
                return 206, json.dumps(res_body).encode("utf-8")

            env = {"FT_CLIENT_ID": "PAR_test", "FT_CLIENT_SECRET": "sec_test"}
            offers = francetravail.search(env, "stage", cfg, fetcher=fake_fetch)
            self.assertEqual(len(offers), 1)
            self.assertEqual(offers[0]["id"], "ft-9358926")
            self.assertTrue(captured_urls)
            self.assertIn("commune=69123", captured_urls[0])
            self.assertIn("distance=25", captured_urls[0])

            conn_res = francetravail.test_connection(env, cfg, fetcher=fake_fetch)
            self.assertTrue(conn_res["ok"])
            self.assertEqual(conn_res["http_status"], 206)
            self.assertEqual(conn_res["sample_count"], 1)

            app = create_app(data_dir=data_dir, token="F" * 40, enable_radar=False)
            client = TestClient(app)
            unconf = client.post(
                "/api/v1/sources/test-francetravail",
                headers={"Authorization": f"Bearer {'F' * 40}"},
            )
            self.assertEqual(unconf.status_code, 200)
            self.assertFalse(unconf.json()["ok"])
