"""Tests for separate stage/job zones, student-job filters, and scoring engine."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from career_copilot.geo.distance import locate_coordinates
from career_copilot.profile import (
    build_example_profile_v2,
    reload_profile,
    save_profile_payload,
    validate_and_normalize_profile_payload,
)
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.job_filters import job_candidate_ok, keep_offer_target
from career_copilot.sources.common import NormalizedOffer


class JobZonesAndFilteringTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.profile_path = Path(self._tmp.name) / "candidate-profile.json"
        payload = build_example_profile_v2(cities=("paris", "bordeaux"))
        payload["zones"] = [
            {
                "name": "BassinAlpha",
                "department": "91",
                "insee": "91000",
                "lat": 48.7003,
                "lon": 2.2266,
                "km": 30.0,
                "label": "BassinAlpha (91)",
            },
            {
                "name": "BassinBeta",
                "department": "33",
                "insee": "33000",
                "lat": 44.8067,
                "lon": -0.6311,
                "km": 30.0,
                "label": "BassinBeta (33)",
            },
        ]
        payload["job_zones"] = [
            {
                "name": "BassinAlpha",
                "department": "91",
                "insee": "91000",
                "lat": 48.7003,
                "lon": 2.2266,
                "km": 12.0,
                "label": "BassinAlpha (91)",
            }
        ]
        payload["job_radius_km"] = 12.0
        payload["job_availability"] = {
            "exclude_sunday": True,
            "part_time_only": True,
            "allow_seasonal_full_time": True,
            "max_weekly_hours": 24,
            "exclude_long_weekday_shifts": True,
            "extra_reject_keywords": ["teleprospection"],
        }
        save_profile_payload(payload, path=self.profile_path)
        self.cfg = reload_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        reload_profile()

    def test_profile_separates_stage_and_job_zones(self) -> None:
        self.assertEqual(len(self.cfg.zones), 2)
        self.assertEqual(len(self.cfg.job_zones), 1)
        self.assertEqual(self.cfg.effective_job_zones[0]["name"], "BassinAlpha")
        self.assertEqual(self.cfg.effective_job_zones[0]["km"], 12.0)

        stage_loc = locate_coordinates(44.81, -0.63, self.cfg.zones, default_radius_km=30.0)
        job_loc = locate_coordinates(
            44.81, -0.63, self.cfg.effective_job_zones, default_radius_km=12.0
        )
        self.assertEqual(stage_loc["status"], "in_zone")
        self.assertEqual(job_loc["status"], "out_zone")

        far_job_loc = locate_coordinates(
            48.826, 2.2266, self.cfg.effective_job_zones, default_radius_km=12.0
        )
        self.assertEqual(far_job_loc["status"], "out_zone")

    def test_student_job_filters_institutional_sunday_and_weekday_shifts(self) -> None:
        self.assertFalse(job_candidate_ok("Assistance hôpitaux de Paris - Accueil", cfg=self.cfg))
        self.assertFalse(job_candidate_ok("Fonction publique Territoriale - Agent", cfg=self.cfg))
        self.assertFalse(job_candidate_ok("Assistant ADV H/F - Commandes", cfg=self.cfg))
        self.assertFalse(job_candidate_ok("Employé polyvalent téléprospection", cfg=self.cfg))

        self.assertTrue(
            job_candidate_ok(
                "Employé libre-service alimentaire H/F",
                "Temps partiel 15h samedi.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur rayon primeur - Part-time",
                "Contrat étudiant 12h.",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            job_candidate_ok(
                "Vendeur polyvalent H/F",
                "Temps partiel 15h, travail le dimanche obligatoire.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur polyvalent H/F",
                "Temps partiel samedi, fermé le dimanche (pas le dimanche).",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            job_candidate_ok(
                "Vendeur polyvalent H/F",
                "CDI 35h temps plein, travail du mardi au samedi.",
                "CDI",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            job_candidate_ok(
                "Préparateur de commandes H/F",
                "Horaires du lundi au vendredi 8h-16h.",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            job_candidate_ok(
                "Employé de rayon H/F",
                "Contrat 30h par semaine.",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            job_candidate_ok(
                "Employé de rayon H/F",
                "Contrat 25h-35h/semaine.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur saisonnier Noël H/F",
                "Contrat saisonnier vacances de Noël 35h.",
                cfg=self.cfg,
            )
        )

        job_in_beta = NormalizedOffer(
            id="j-beta",
            url="https://example.org/j1",
            title="Vendeur polyvalent temps partiel H/F",
            company="Boutique Exemple",
            city="Bordeaux",
            contract="job_etudiant",
            description="Temps partiel samedi 12h.",
            latitude=44.8067,
            longitude=-0.6311,
        )
        score_beta = evaluate(job_in_beta, cfg=self.cfg)
        self.assertTrue(score_beta.rejected)
        self.assertEqual(score_beta.location_status, "out_zone")

    def test_filters_keep_enforces_zone_radius_for_jobs(self) -> None:
        target_in = {
            "title": "Équipier polyvalent temps partiel",
            "text": "Temps partiel samedi",
            "source": "manual",
            "latitude": 48.71,
            "longitude": 2.23,
            "origin_lat": 48.7003,
            "origin_lon": 2.2266,
            "origin_km": 12.0,
        }
        target_out = {**target_in, "latitude": 48.83, "longitude": 2.23}
        self.assertTrue(keep_offer_target(target_in, "job", cfg=self.cfg))
        self.assertFalse(keep_offer_target(target_out, "job", cfg=self.cfg))

    def test_validation_defaults_job_zone_km_to_job_radius(self) -> None:
        normalized = validate_and_normalize_profile_payload(
            {
                "schema_version": 2,
                "preset": "it_infra_cyber",
                "contracts": ["stage", "job"],
                "zone_preset": "standalone_example",
                "job_radius_km": 10.0,
                "job_zones": [{"name": "Paris", "lat": 48.8566, "lon": 2.3522}],
                "job_availability": {"max_weekly_hours": None},
            }
        )
        self.assertEqual(normalized["job_zones"][0]["km"], 10.0)
        self.assertEqual(normalized["job_availability"]["max_weekly_hours"], 24)


if __name__ == "__main__":
    unittest.main()
