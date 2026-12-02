"""Regression tests for Career Copilot FR v5.4 Wave 2: France Travail APIs, freshness, LBB v2, ROMEO v2, SmartRecruiters."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.scoring.engine import evaluate
from career_copilot.sources.common import NormalizedOffer, compute_posted_days, ingest_offers
from career_copilot.sources.providers import ats_public, francetravail, labonneboite, romeo
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle


class V54Wave2ApisTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db",
            data_dir=self.data_dir,
        )
        self.handle.init()
        self.profile_path = self.data_dir / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(
                cities=("lyon", "paris"),
                contracts=("stage", "alternance", "job"),
            ),
            path=self.profile_path,
        )
        self.cfg = load_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_freshness_compute_posted_days_and_score_impact(self) -> None:
        recent_iso = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        old_iso = (datetime.now(UTC) - timedelta(days=45)).isoformat()
        self.assertEqual(compute_posted_days(recent_iso), 1)
        self.assertEqual(compute_posted_days(old_iso), 45)
        self.assertIsNotNone(compute_posted_days("Mon, 01 Dec 2025 10:00:00 GMT"))
        ms_recent = str(int((datetime.now(UTC) - timedelta(days=2)).timestamp() * 1000))
        self.assertEqual(compute_posted_days(ms_recent), 2)
        self.assertIsNone(compute_posted_days("not-a-date"))

        added = ingest_offers(
            self.handle,
            self.cfg,
            [
                {
                    "id": "fresh-1",
                    "url": "https://jobs.ashbyhq.com/alan/fresh-1",
                    "title": "Stage Support Linux & Réseaux",
                    "company": "Alan",
                    "city": "Paris",
                    "posted_at": recent_iso,
                    "description": "Stage Linux Docker Ansible.",
                },
                {
                    "id": "stale-1",
                    "url": "https://jobs.ashbyhq.com/alan/stale-1",
                    "title": "Stage Administrateur Systèmes Linux",
                    "company": "Alan",
                    "city": "Paris",
                    "posted_at": old_iso,
                    "description": "Stage Linux Docker Ansible.",
                },
            ],
        )
        self.assertEqual(added, 2)
        row_fresh = offers_store.get(self.handle, "fresh-1")
        row_stale = offers_store.get(self.handle, "stale-1")
        assert row_fresh is not None and row_stale is not None
        self.assertGreater(int(row_fresh["score"]), int(row_stale["score"]))

        ev_fresh = evaluate(
            NormalizedOffer(
                id="f",
                url="https://example.org/f",
                title="Stage Linux",
                company="Test",
                posted_days=1,
            ),
            cfg=self.cfg,
        )
        self.assertEqual(ev_fresh.parts["fraîcheur"], 10)

    def test_france_travail_v2_params_429_retry_and_metadata(self) -> None:
        calls: list[str] = []
        search_attempts = 0

        def fake_fetch(url: str, **kwargs):  # type: ignore[no-untyped-def]
            nonlocal search_attempts
            if "access_token" in url:
                return 200, json.dumps({"access_token": "tok-ft"}).encode("utf-8")
            calls.append(url)
            search_attempts += 1
            if search_attempts == 1:
                return 429, b"", url, {"retry-after": "0.1"}
            payload = {
                "resultats": [
                    {
                        "id": "FT-429-OK",
                        "intitule": "Alternance Support Cloud & Cyber",
                        "description": "Linux Kubernetes sécurité.",
                        "dateCreation": "2026-11-30T10:00:00Z",
                        "salaire": {"libelle": "1 600 EUR / mois", "complement1": "Tickets resto"},
                        "competences": [{"libelle": "Linux"}, {"libelle": "Docker"}],
                        "formations": [{"domaineLibelle": "Informatique systèmes"}],
                        "entreprise": {"nom": "Exemple Cyber"},
                        "lieuTravail": {"libelle": "69 - Lyon"},
                    }
                ]
            }
            if kwargs.get("include_headers"):
                return 200, json.dumps(payload).encode("utf-8"), url, {}
            return 200, json.dumps(payload).encode("utf-8")

        env = {"FT_CLIENT_ID": "PAR_test", "FT_CLIENT_SECRET": "sec_test"}
        with patch("career_copilot.sources.providers.francetravail.time.sleep"):
            alt_offers = francetravail.search(env, "alternance", self.cfg, fetcher=fake_fetch)
            job_offers = francetravail.search(env, "job", self.cfg, fetcher=fake_fetch)

        self.assertGreaterEqual(len(alt_offers), 1)
        self.assertEqual(alt_offers[0]["posted_at"], "2026-11-30T10:00:00Z")
        self.assertIn("1 600 EUR", alt_offers[0]["salary"])
        self.assertIn("Linux", alt_offers[0]["profile"])
        self.assertIn("range=0-149", calls[0])
        self.assertIn("publieeDepuis=31", calls[0])
        self.assertIn("experience=0%2C1", calls[0])
        self.assertIn("natureContrat=E2%2CFS", calls[0])
        self.assertIn("codeROME=", calls[0])
        self.assertTrue(any("tempsPlein=false" in u for u in calls))
        self.assertGreaterEqual(len(job_offers), 1)

    def test_labonneboite_and_romeo_integration_and_fallbacks(self) -> None:
        env = {"FT_CLIENT_ID": "PAR_test", "FT_CLIENT_SECRET": "sec_test"}

        def fake_403_fetch(url: str, **_kwargs):  # type: ignore[no-untyped-def]
            if "access_token" in url:
                return 200, json.dumps({"access_token": "tok"}).encode("utf-8")
            return 403, b""

        self.assertEqual(
            labonneboite.search_companies(
                env, romes=["M1802"], city="Lyon", fetcher=fake_403_fetch
            ),
            [],
        )
        self.assertEqual(
            romeo.predict_metiers(env, title="Admin systèmes Linux", fetcher=fake_403_fetch),
            [],
        )

        # Check zero-PII sanitization strips email & phone before ROMEO call
        sent_bodies: list[dict] = []

        def fake_romeo_ok(url: str, **kwargs):  # type: ignore[no-untyped-def]
            if "access_token" in url:
                return 200, json.dumps({"access_token": "tok"}).encode("utf-8")
            sent_bodies.append(json.loads(kwargs["body"].decode("utf-8")))
            return 200, json.dumps(
                [
                    {
                        "metiersRome": [
                            {
                                "codeRome": "M1802",
                                "libelleRome": "Expertise et support en systèmes d'information",
                                "scorePrediction": 0.91,
                            }
                        ]
                    }
                ]
            ).encode("utf-8")

        preds = romeo.predict_metiers(
            env,
            title="Support Réseaux test@example.org 06 12 34 56 78",
            context="Docker Linux contact@example.org",
            fetcher=fake_romeo_ok,
        )
        self.assertEqual(len(preds), 1)
        self.assertEqual(preds[0]["code_rome"], "M1802")
        serialized_req = json.dumps(sent_bodies[0])
        self.assertNotIn("test@example.org", serialized_req)
        self.assertNotIn("06 12 34 56 78", serialized_req)

        # Test LBB v2 search + merge inside /api/v1/spontaneous/search & /api/v1/romeo/predict
        token = "R" * 40
        lbb_rows = [
            {
                "source": "labonneboite",
                "siren": "443061841",
                "siret": "44306184100047",
                "name": "Exemple Tech PME",
                "naf": "6202A",
                "city": "Lyon",
                "department": "69",
                "postal_code": "69003",
                "address": "10 rue de la République",
                "employees_label": "20–49 salariés",
                "lat": 45.76,
                "lon": 4.83,
                "is_pme": True,
                "aid_amount_eur": 2000,
                "net_aid_eur": 1250,
                "hiring_potential": 88.0,
                "alternance_pitch": "Aide PME",
                "attribution": "LBB v2",
            }
        ]
        sirene_rows = [
            {
                "source": "sirene",
                "siren": "443061841",
                "siret": "44306184100047",
                "name": "Exemple Tech PME",
                "naf": "6202A",
                "city": "Lyon",
                "department": "69",
                "postal_code": "69003",
                "address": "10 rue de la République",
                "employees_label": "20–49 salariés",
                "is_pme": True,
                "aid_amount_eur": 2000,
                "net_aid_eur": 1250,
                "alternance_pitch": "Aide PME",
                "attribution": "SIRENE",
            }
        ]
        with (
            patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}),
            patch(
                "career_copilot.sources.providers.sirene.search_companies", return_value=sirene_rows
            ),
            patch("career_copilot.sources.providers.labonneboite.enabled", return_value=True),
            patch(
                "career_copilot.sources.providers.labonneboite.search_companies",
                return_value=lbb_rows,
            ),
            patch("career_copilot.sources.providers.romeo.enabled", return_value=False),
        ):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}
                spont = client.post(
                    "/api/v1/spontaneous/search",
                    headers=headers,
                    json={"query": "informatique", "city": "Lyon", "include_lba": False},
                )
                self.assertEqual(spont.status_code, 200)
                data = spont.json()
                self.assertEqual(data["total"], 1)
                self.assertEqual(data["items"][0]["hiring_potential"], 88.0)

                romeo_res = client.post(
                    "/api/v1/romeo/predict",
                    headers=headers,
                    json={"title": "Administrateur systèmes"},
                )
                self.assertEqual(romeo_res.status_code, 200)
                self.assertEqual(romeo_res.json()["source"], "preset_fallback")
                self.assertTrue(romeo_res.json()["items"])

    def test_smartrecruiters_en_queries_and_detail_description_fetch(self) -> None:
        called_urls: list[str] = []

        def fake_fetch(url: str, _accept: str) -> tuple[int, bytes]:
            called_urls.append(url)
            if "/postings?" in url:
                if "q=intern" in url:
                    return 200, json.dumps(
                        {
                            "content": [
                                {
                                    "id": "sr-intern-1",
                                    "name": "Helpdesk & Linux Support Intern - Paris",
                                    "releasedDate": "2026-11-29T08:00:00Z",
                                    "location": {"city": "Paris", "country": "fr"},
                                }
                            ]
                        }
                    ).encode("utf-8")
                return 200, json.dumps({"content": []}).encode("utf-8")
            if url.endswith("/postings/sr-intern-1"):
                return 200, json.dumps(
                    {
                        "jobAd": {
                            "sections": {
                                "jobDescription": {
                                    "text": "<p>Support N1/N2 postes Linux et macOS.</p>"
                                },
                                "qualifications": {
                                    "text": "<p>Connaissances TCP/IP et Active Directory.</p>"
                                },
                            }
                        }
                    }
                ).encode("utf-8")
            return 404, b""

        offers = ats_public.search(
            {
                "SMARTRECRUITERS_COMPANIES": "Devoteam:Devoteam",
                "GREENHOUSE_COMPANIES": "nonexistent:None",
            },
            "stage",
            self.cfg,
            fetcher=fake_fetch,
        )
        self.assertTrue(any("q=stage" in u for u in called_urls))
        self.assertTrue(any("q=intern" in u for u in called_urls))
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["posted_at"], "2026-11-29T08:00:00Z")
        self.assertIn("Active Directory", offers[0]["description"])


if __name__ == "__main__":
    unittest.main()
