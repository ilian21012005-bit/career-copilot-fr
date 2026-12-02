"""Tests for Career Copilot FR v5.2.0: direct-ATS priority, cross-source deduplication, SmartRecruiters pagination, and ATS employer discovery."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.scoring.models import Score
from career_copilot.sources.ats_discovery import extract_ats_from_url, pick_best_offer_url
from career_copilot.sources.common import NormalizedOffer
from career_copilot.sources.providers import ats_public, francetravail
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle


class V52DirectUrlAndDiscoveryTest(unittest.TestCase):
    def test_extract_ats_and_francetravail_prefers_direct_ats_over_hellowork(self) -> None:
        self.assertEqual(
            extract_ats_from_url("https://jobs.smartrecruiters.com/KIABI/744000149577625"),
            ("smartrecruiters", "KIABI"),
        )
        self.assertEqual(
            extract_ats_from_url("https://boards.greenhouse.io/algolia/jobs/12345"),
            ("greenhouse", "algolia"),
        )
        self.assertIsNone(extract_ats_from_url("https://www.hellowork.com/fr-fr/emplois/8599.html"))

        chosen = pick_best_offer_url(
            [
                "https://www.hellowork.com/fr-fr/emplois/85992101.html",
                "https://candidat.francetravail.fr/offres/recherche/detail/9358926",
                "https://jobs.smartrecruiters.com/KIABI/744000149577625--conseiller",
            ]
        )
        self.assertEqual(
            chosen, "https://jobs.smartrecruiters.com/KIABI/744000149577625--conseiller"
        )

        item = {
            "id": "9358926",
            "intitule": "Conseiller de vente (H/F)",
            "description": "Magasin Villebon",
            "entreprise": {"nom": "Kiabi"},
            "lieuTravail": {"libelle": "91 - Villebon-sur-Yvette"},
            "origineOffre": {
                "urlOrigine": "https://www.hellowork.com/fr-fr/emplois/85992101.html",
                "partenaires": [
                    {"nom": "SMARTRECRUITERS", "url": "https://jobs.smartrecruiters.com/KIABI/744"}
                ],
            },
            "contact": {
                "urlPostulation": "https://candidat.francetravail.fr/offres/recherche/detail/9358926"
            },
        }
        norm = francetravail._normalize_ft_item(item, "job")
        self.assertEqual(norm["url"], "https://jobs.smartrecruiters.com/KIABI/744")
        self.assertEqual(norm["apply_mode"], "smartrecruiters")


class V52DeduplicationAndPaginationTest(unittest.TestCase):
    def test_cross_source_dedup_upgrades_aggregator_url_and_preserves_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handle = DatabaseHandle(lambda: Path(tmp) / "career-copilot.db")
            handle.init()
            score = Score(value=82, parts={}, reasons=["OK"], gaps=[])

            agg_offer = NormalizedOffer(
                id="ft-9358926",
                url="https://www.hellowork.com/fr-fr/emplois/85992101.html",
                title="Conseiller de vente étudiant 25h (H/F)",
                company="Kiabi",
                city="Villebon-sur-Yvette",
                department="91",
                contract="job_etudiant",
                description="Offre courte",
                apply_mode="francetravail",
            )
            self.assertEqual(offers_store.save_offer(handle, agg_offer, score), "new")
            offers_store.set_status(handle, "ft-9358926", "shortlist")

            direct_offer = NormalizedOffer(
                id="sm-kiabi-744",
                url="https://jobs.smartrecruiters.com/KIABI/744000149577625",
                title="Conseiller de vente étudiant 25h (H/F)",
                company="Kiabi",
                city="Villebon-sur-Yvette",
                department="91",
                contract="job_etudiant",
                description="Description complète directe depuis SmartRecruiters Kiabi France.",
                apply_mode="smartrecruiters",
            )
            status_after = offers_store.save_offer(handle, direct_offer, score)
            self.assertEqual(status_after, "shortlist")

            with handle.db() as conn:
                rows = conn.execute("SELECT id, url, status, description FROM offers").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(
                rows[0]["url"], "https://jobs.smartrecruiters.com/KIABI/744000149577625"
            )
            self.assertEqual(rows[0]["status"], "shortlist")
            self.assertIn("Description complète directe", rows[0]["description"])

    def test_smartrecruiters_retail_defaults_and_pagination(self) -> None:
        default_slugs = {slug for slug, _ in ats_public.SMARTRECRUITERS_DEFAULTS}
        self.assertTrue({"KIABI", "Courir", "Boulanger"}.issubset(default_slugs))

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "candidate-profile.json"
            save_profile_payload(build_example_profile_v2(cities=("paris",)), path=cfg_path)
            cfg = load_profile(cfg_path)

        called_offsets: list[str] = []

        def fake_fetch(url: str, _accept: str) -> tuple[int, bytes]:
            called_offsets.append(url)
            if "offset=0" in url:
                content = [
                    {
                        "id": f"c-{i}",
                        "name": "Employé polyvalent étudiant (H/F)",
                        "location": {"city": "Paris", "country": "fr"},
                    }
                    for i in range(100)
                ]
                return 200, json.dumps({"totalFound": 102, "content": content}).encode("utf-8")
            if "offset=100" in url:
                content = [
                    {
                        "id": "c-100",
                        "name": "Conseiller de vente Week-end (H/F)",
                        "location": {"city": "Paris", "country": "fr"},
                    },
                    {
                        "id": "c-101",
                        "name": "Équipier polyvalent job étudiant (H/F)",
                        "location": {"city": "Paris", "country": "fr"},
                    },
                ]
                return 200, json.dumps({"totalFound": 102, "content": content}).encode("utf-8")
            return 404, b""

        offers = ats_public.search(
            {"SMARTRECRUITERS_COMPANIES": "Courir:Courir"},
            "job",
            cfg,
            fetcher=fake_fetch,
        )
        self.assertTrue(any("offset=0" in u for u in called_offsets))
        self.assertTrue(any("offset=100" in u for u in called_offsets))
        self.assertEqual(len(offers), 102)


class V52DiscoveredAtsApiTest(unittest.TestCase):
    def test_discovered_ats_endpoint_breaks_down_hosts_and_surfaces_unconfigured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            token = "D" * 40
            save_profile_payload(
                build_example_profile_v2(cities=("lyon",)),
                path=data_dir / "candidate-profile.json",
            )
            app = create_app(data_dir=data_dir, token=token, enable_radar=False)
            svc = app.state.career_service
            score = Score(value=80, parts={}, reasons=["OK"], gaps=[])
            offers_store.save_offer(
                svc.handle,
                NormalizedOffer(
                    id="o1",
                    url="https://www.hellowork.com/fr-fr/emplois/1.html",
                    title="Technicien Réseau Stage",
                    company="Alpha Corp",
                ),
                score,
            )
            offers_store.save_offer(
                svc.handle,
                NormalizedOffer(
                    id="o2",
                    url="https://jobs.smartrecruiters.com/NouveauGroupeFR/99",
                    title="Stage Cyber Analyste H/F",
                    company="Nouveau Groupe FR",
                ),
                score,
            )
            offers_store.save_offer(
                svc.handle,
                NormalizedOffer(
                    id="o3",
                    url="https://jobs.smartrecruiters.com/KIABI/77",
                    title="Conseiller de vente Kiabi",
                    company="Kiabi",
                ),
                score,
            )

            client = TestClient(app)
            res = client.get(
                "/api/v1/sources/discovered-ats",
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["total_offers_scanned"], 3)
            self.assertEqual(body["direct_ats_offers"], 2)
            self.assertEqual(body["aggregator_offers"], 1)
            self.assertEqual(body["breakdown_by_host"]["hellowork.com"], 1)
            self.assertEqual(body["breakdown_by_host"]["jobs.smartrecruiters.com"], 2)
            by_slug = {it["slug"]: it for it in body["items"]}
            self.assertFalse(by_slug["NouveauGroupeFR"]["already_configured"])
            self.assertTrue(by_slug["KIABI"]["already_configured"])
