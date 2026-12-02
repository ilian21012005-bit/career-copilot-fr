"""Regression tests for Career Copilot FR v5.3.0: job filter precision, France-only ATS geo, department backfill, and LBA API v3."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.scoring.job_filters import job_candidate_ok
from career_copilot.scoring.models import Score
from career_copilot.sources.common import NormalizedOffer, ingest_offers, is_non_france_location
from career_copilot.sources.providers import ats_public, lba_nonprofit
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle


class V53FilterAndGeoQualityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        cfg_path = Path(self._tmp.name) / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(
                cities=("paris", "lyon"),
                contracts=("stage", "alternance", "job"),
            ),
            path=cfg_path,
        )
        self.cfg = load_profile(cfg_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_job_candidate_rejects_senior_consultant_lead_and_keeps_student_retail(self) -> None:
        rejected_titles = (
            "H/F/N: Expert Logistique Clients & Opérations France",
            "Consultant SAP Senior/Expert Logistique H/F",
            "Consultant SAP Logistique / Production H/F",
            "Lead Projects - Customer Care and Success (Interim)",
        )
        for title in rejected_titles:
            self.assertFalse(
                job_candidate_ok(title, "Temps partiel ou mission logistique.", cfg=self.cfg),
                f"Devrait être rejeté comme poste cadre/senior : {title}",
            )

        accepted_titles = (
            "JOB ETUDIANT - CONSEILLER(E) DE VENTE Kiabi Beynost",
            "Hôtesse de Caisse / Hôte de Caisse - F/H",
            "Serveur Petit Déjeuner H/F",
            "Préparateur de commandes temps partiel H/F",
        )
        for title in accepted_titles:
            self.assertTrue(
                job_candidate_ok(title, "Contrat étudiant temps partiel 15h.", cfg=self.cfg),
                f"Devrait être accepté comme job étudiant : {title}",
            )

    def test_ats_bounded_stage_tokens_and_non_france_filter(self) -> None:
        self.assertTrue(is_non_france_location("London, UK"))
        self.assertTrue(is_non_france_location("Berlin, Germany"))
        self.assertFalse(is_non_france_location("Paris, France / London, UK"))
        self.assertFalse(is_non_france_location("Beynost"))

        self.assertFalse(
            ats_public._matches_campaign(
                "Go Backend Engineer - Internal Systems",
                "Linux Python Cloud infrastructure systems",
                "stage",
                self.cfg,
            )
        )
        self.assertTrue(
            ats_public._matches_campaign(
                "Security Associate - Internship",
                "Cybersécurité cloud audit SOC",
                "stage",
                self.cfg,
            )
        )
        self.assertTrue(
            ats_public._matches_campaign(
                "Growth Operations Apprentice",
                "Automatisation data systèmes Linux",
                "alternance",
                self.cfg,
            )
        )

        def fake_fetch(url: str, _accept: str) -> tuple[int, bytes]:
            if "api.ashbyhq.com" in url:
                payload = {
                    "jobs": [
                        {
                            "id": "j-uk",
                            "title": "Go Backend Engineer - Internal Systems",
                            "location": "London",
                            "address": {"postalAddress": {"addressCountry": "United Kingdom"}},
                            "jobUrl": "https://jobs.ashbyhq.com/qonto/j-uk",
                            "descriptionPlain": "Python Linux stage systems intern",
                        },
                        {
                            "id": "j-de",
                            "title": "Security Internship - Berlin",
                            "location": "Berlin, Germany",
                            "jobUrl": "https://jobs.ashbyhq.com/qonto/j-de",
                            "descriptionPlain": "Security Linux Cloud intern",
                        },
                        {
                            "id": "j-fr",
                            "title": "Security Associate - Internship",
                            "location": "Paris",
                            "jobUrl": "https://jobs.ashbyhq.com/qonto/j-fr",
                            "descriptionPlain": "Linux Cloud SecOps stage",
                        },
                        {
                            "id": "j-hybrid",
                            "title": "Cloud Support Internship",
                            "location": "Paris, France / London, UK",
                            "jobUrl": "https://jobs.ashbyhq.com/qonto/j-hybrid",
                            "descriptionPlain": "Linux Cloud support",
                        },
                    ]
                }
                return 200, json.dumps(payload).encode("utf-8")
            return 404, b""

        offers = ats_public.search(
            {
                "SMARTRECRUITERS_COMPANIES": "-",
                "GREENHOUSE_COMPANIES": "-",
                "LEVER_COMPANIES": "-",
                "ASHBY_COMPANIES": "qonto:Qonto",
                "RECRUITEE_SLUGS": "-",
                "TEAMTAILOR_SLUGS": "-",
            },
            "stage",
            self.cfg,
            fetcher=fake_fetch,
        )
        urls = {o["url"] for o in offers}
        self.assertNotIn("https://jobs.ashbyhq.com/qonto/j-uk", urls)
        self.assertNotIn("https://jobs.ashbyhq.com/qonto/j-de", urls)
        self.assertIn("https://jobs.ashbyhq.com/qonto/j-fr", urls)
        self.assertIn("https://jobs.ashbyhq.com/qonto/j-hybrid", urls)

    def test_ingest_offers_backfills_department_when_lat_lon_present(self) -> None:
        handle = DatabaseHandle(lambda: Path(self._tmp.name) / "career-copilot.db")
        raw_offers = [
            {
                "id": "sub-1",
                "url": "https://jobs.smartrecruiters.com/KIABI/1",
                "title": "JOB ETUDIANT - CONSEILLER(E) DE VENTE Kiabi Beynost",
                "company": "Kiabi",
                "city": "Beynost",
                "latitude": 45.84,
                "longitude": 5.0,
                "contract": "job_etudiant",
                "description": "Temps partiel 15h samedi.",
            },
            {
                "id": "sub-2",
                "url": "https://jobs.smartrecruiters.com/Courir/2",
                "title": "Hôtesse de Caisse - F/H",
                "company": "Courir",
                "city": "ECULLY",
                "latitude": 45.77,
                "longitude": 4.77,
                "contract": "job_etudiant",
                "description": "Temps partiel étudiant.",
            },
            {
                "id": "sub-3",
                "url": "https://jobs.smartrecruiters.com/Accor/3",
                "title": "Serveur Petit Déjeuner H/F",
                "company": "Accor",
                "city": "Saint-Ouen-sur-Seine",
                "latitude": 48.91,
                "longitude": 2.33,
                "contract": "job_etudiant",
                "description": "Week-end étudiant.",
            },
        ]
        added = ingest_offers(handle, self.cfg, raw_offers, campaign="job")
        self.assertEqual(added, 3)

        with handle.db() as conn:
            depts = {
                row["city"]: row["department"]
                for row in conn.execute("SELECT city, department FROM offers").fetchall()
            }
        self.assertEqual(depts["Beynost"], "01")
        self.assertEqual(depts["ECULLY"], "69")
        self.assertEqual(depts["Saint-Ouen-sur-Seine"], "93")

    def test_lba_requires_api_key_and_parses_v3_payload(self) -> None:
        self.assertFalse(lba_nonprofit.enabled({}, ("alternance",)))
        self.assertTrue(lba_nonprofit.enabled({"LBA_API_KEY": "secret-lba-key"}, ("alternance",)))
        self.assertFalse(
            lba_nonprofit.enabled(
                {"LBA_API_KEY": "secret-lba-key", "COMMERCIAL_SAFE": "1"},
                ("alternance",),
            )
        )

        called_headers: list[dict[str, str]] = []
        called_urls: list[str] = []

        def fake_lba_fetch(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
            called_urls.append(url)
            called_headers.append(headers)
            payload = {
                "jobs": [
                    {
                        "id": "lba-v3-1",
                        "appellation": "Technicien support systèmes & réseaux (H/F)",
                        "description": "Alternance infrastructure Linux cloud.",
                        "url": "https://candidat.francetravail.fr/offres/123",
                        "workplace": {
                            "company_enseigne": "Cloud Lyon SAS",
                            "company_name": "CLOUD LYON SAS",
                            "address": {
                                "city": "Lyon",
                                "department": "69",
                                "geopoint": {"coordinates": [4.8357, 45.764]},
                            },
                        },
                    }
                ]
            }
            return 200, json.dumps(payload).encode("utf-8")

        offers = lba_nonprofit.search(
            {"LBA_API_KEY": "secret-lba-key"},
            "alternance",
            self.cfg,
            fetcher=fake_lba_fetch,
        )
        self.assertTrue(called_urls)
        self.assertTrue(
            all("api.apprentissage.beta.gouv.fr/api/job/v1/search" in u for u in called_urls)
        )
        self.assertEqual(called_headers[0]["Authorization"], "Bearer secret-lba-key")
        self.assertGreaterEqual(len(offers), 1)
        first = offers[0]
        self.assertEqual(first["title"], "Technicien support systèmes & réseaux (H/F)")
        self.assertEqual(first["company"], "Cloud Lyon SAS")
        self.assertEqual(first["city"], "Lyon")
        self.assertEqual(first["department"], "69")
        self.assertAlmostEqual(float(first["latitude"]), 45.764, places=3)
        self.assertAlmostEqual(float(first["longitude"]), 4.8357, places=3)

    def test_offers_api_sort_priority_recent_and_location_filter(self) -> None:
        data_dir = Path(self._tmp.name) / "api-data"
        token = "E" * 40
        save_profile_payload(
            build_example_profile_v2(cities=("paris",)),
            path=data_dir / "candidate-profile.json",
        )
        app = create_app(data_dir=data_dir, token=token, enable_radar=False)
        svc = app.state.career_service
        headers = {"Authorization": f"Bearer {token}"}

        rows = [
            ("o-out", "2026-12-01T10:00:00", "out_zone", 95),
            ("o-unk", "2026-12-03T10:00:00", "unknown", 80),
            ("o-in-low", "2026-12-02T10:00:00", "in_zone", 60),
            ("o-in-high", "2026-11-30T10:00:00", "in_zone", 88),
        ]
        for oid, seen, loc_status, sc in rows:
            offer = NormalizedOffer(
                id=oid,
                url=f"https://example.org/{oid}",
                title=f"Stage {oid}",
                company="Corp",
                city="Paris",
                location_status=loc_status,
            )
            offers_store.save_offer(
                svc.handle, offer, Score(value=sc, parts={}, reasons=["OK"], gaps=[])
            )
            with svc.handle.db() as conn:
                conn.execute(
                    "UPDATE offers SET first_seen = ?, location_status = ? WHERE id = ?",
                    (seen, loc_status, oid),
                )

        client = TestClient(app)
        prio = client.get("/api/v1/offers?sort=priority", headers=headers)
        self.assertEqual(prio.status_code, 200)
        self.assertEqual(
            [item["id"] for item in prio.json()["items"]],
            ["o-in-high", "o-in-low", "o-unk", "o-out"],
        )

        recent = client.get("/api/v1/offers?sort=recent", headers=headers)
        self.assertEqual(recent.status_code, 200)
        self.assertEqual(
            [item["id"] for item in recent.json()["items"]],
            ["o-unk", "o-in-low", "o-out", "o-in-high"],
        )

        only_in = client.get("/api/v1/offers?location=in_zone", headers=headers)
        self.assertEqual(only_in.status_code, 200)
        self.assertEqual(
            {item["id"] for item in only_in.json()["items"]}, {"o-in-high", "o-in-low"}
        )

        bad_sort = client.get("/api/v1/offers?sort=bogus", headers=headers)
        self.assertEqual(bad_sort.status_code, 400)
        bad_loc = client.get("/api/v1/offers?location=mars", headers=headers)
        self.assertEqual(bad_loc.status_code, 400)

    def test_build_followups_excludes_stale_374_day_applications(self) -> None:
        from datetime import datetime, timedelta

        from career_copilot.api.analytics_service import build_followups
        from career_copilot.store import applications as apps_store

        handle = DatabaseHandle(lambda: Path(self._tmp.name) / "followups.db")
        handle.init()
        score = Score(value=80, parts={}, reasons=["OK"], gaps=[])
        now = datetime.now().astimezone()
        d10 = (now - timedelta(days=10)).isoformat(timespec="seconds")
        d374 = (now - timedelta(days=374)).isoformat(timespec="seconds")

        for oid, applied_at in (("o-10d", d10), ("o-374d", d374)):
            offer = NormalizedOffer(
                id=oid,
                url=f"https://example.org/{oid}",
                title=f"Poste {oid}",
                company="Corp",
                city="Lyon",
            )
            offers_store.save_offer(handle, offer, score)
            apps_store.add_application(handle, oid, "Corp", f"Poste {oid}", "manual")
            with handle.db() as conn:
                conn.execute(
                    "UPDATE applications SET applied_at = ? WHERE offer_id = ?",
                    (applied_at, oid),
                )

        res = build_followups(handle, due_only=False)
        self.assertEqual(res.count_due, 1)
        self.assertEqual([c.offer_id for c in res.candidates], ["o-10d"])
