"""Tests for separate stage/job zones, student-job filters, and structured recap emails."""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path

JOB_ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = JOB_ROOT / "bot"
SRC_DIR = JOB_ROOT / "src"
for entry in (str(BOT_DIR), str(SRC_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from career_copilot.profile import (  # noqa: E402
    build_example_profile_v2,
    reload_profile,
    save_profile_payload,
    validate_and_normalize_profile_payload,
)
from career_copilot.scoring.engine import evaluate  # noqa: E402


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

        basins = importlib.import_module("hellowork.basins")
        geo = importlib.import_module("hellowork.geo")
        self.assertEqual(len(basins.ZONES), 2)
        self.assertEqual(len(basins.JOB_ZONES), 1)

        # Point at BassinBeta (33): in_zone for stage, out_zone for job!
        stage_loc = geo.locate(44.81, -0.63, campaign="stage")
        job_loc = geo.locate(44.81, -0.63, campaign="job")
        self.assertEqual(stage_loc["status"], "in_zone")
        self.assertEqual(job_loc["status"], "out_zone")

        # Point 14 km away from BassinAlpha: within 30 km stage radius, outside 12 km job radius
        far_job_loc = geo.locate(48.826, 2.2266, campaign="job")
        self.assertEqual(far_job_loc["status"], "out_zone")

    def test_student_job_filters_institutional_sunday_and_weekday_shifts(self) -> None:
        filters = importlib.import_module("filters")
        offer_cls = importlib.import_module("hellowork.offer").Offer

        # Non-student institutional / B2B titles rejected
        self.assertFalse(
            filters.job_candidate_ok("Assistance hôpitaux de Paris - Accueil", cfg=self.cfg)
        )
        self.assertFalse(
            filters.job_candidate_ok("Fonction publique Territoriale - Agent", cfg=self.cfg)
        )
        self.assertFalse(filters.job_candidate_ok("Assistant ADV H/F - Commandes", cfg=self.cfg))
        self.assertFalse(
            filters.job_candidate_ok("Employé polyvalent téléprospection", cfg=self.cfg)
        )
        # Valid retail/food student jobs must NOT be blocked by bounded acronyms ("ime", etc.)
        self.assertTrue(
            filters.job_candidate_ok(
                "Employé libre-service alimentaire H/F",
                "Temps partiel 15h samedi.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            filters.job_candidate_ok(
                "Vendeur rayon primeur - Part-time",
                "Contrat étudiant 12h.",
                cfg=self.cfg,
            )
        )

        # Mandatory Sunday rejected, negated Sunday allowed
        self.assertFalse(
            filters.job_candidate_ok(
                "Vendeur polyvalent H/F",
                "Temps partiel 15h, travail le dimanche obligatoire.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            filters.job_candidate_ok(
                "Vendeur polyvalent H/F",
                "Temps partiel samedi, fermé le dimanche (pas le dimanche).",
                cfg=self.cfg,
            )
        )

        # Day mention ("samedi") must NOT suppress CDI / 35h rejection
        self.assertFalse(
            filters.job_candidate_ok(
                "Vendeur polyvalent H/F",
                "CDI 35h temps plein, travail du mardi au samedi.",
                "CDI",
                cfg=self.cfg,
            )
        )

        # Long weekday shift & >24h rejected when exclude_long_weekday_shifts=True
        self.assertFalse(
            filters.job_candidate_ok(
                "Préparateur de commandes H/F",
                "Horaires du lundi au vendredi 8h-16h.",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            filters.job_candidate_ok(
                "Employé de rayon H/F",
                "Contrat 30h par semaine.",
                cfg=self.cfg,
            )
        )
        self.assertFalse(
            filters.job_candidate_ok(
                "Employé de rayon H/F",
                "Contrat 25h-35h/semaine.",
                cfg=self.cfg,
            )
        )
        # Seasonal holiday 35h still allowed
        self.assertTrue(
            filters.job_candidate_ok(
                "Vendeur saisonnier Noël H/F",
                "Contrat saisonnier vacances de Noël 35h.",
                cfg=self.cfg,
            )
        )

        # Scoring respects separate JOB_ZONES (point in BassinBeta must be rejected as job)
        job_in_beta = offer_cls(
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
        score_beta = evaluate(job_in_beta)
        self.assertTrue(score_beta.rejected)
        self.assertEqual(score_beta.location_status, "out_zone")

    def test_filters_keep_enforces_zone_radius_for_jobs(self) -> None:
        filters = importlib.import_module("filters")
        target_in = {
            "title": "Équipier polyvalent temps partiel",
            "text": "Temps partiel samedi",
            "source": "adzuna",
            "latitude": 48.71,
            "longitude": 2.23,
            "origin_lat": 48.7003,
            "origin_lon": 2.2266,
            "origin_km": 12.0,
        }
        target_out = {**target_in, "latitude": 48.83, "longitude": 2.23}  # ~14.4 km
        self.assertTrue(filters.keep(target_in, "job"))
        self.assertFalse(filters.keep(target_out, "job"))

    def test_structured_summary_groups_campaigns_and_escapes_html(self) -> None:
        recap_mod = importlib.import_module("recap_format")
        digest = [
            {
                "campaign": "job",
                "name": "Magasin <Test>",
                "title": "Vendeur samedi",
                "city": "Massy",
                "zone": "BassinAlpha",
                "distance_km": 3.4,
                "source": "adzuna",
                "url": "https://example.org/job-1",
            },
            {
                "campaign": "stage",
                "name": "CyberCorp",
                "title": "Stage Analyste SOC",
                "city": "Orsay",
                "zone": "BassinAlpha",
                "distance_km": 5.1,
                "source": "francetravail",
                "url": "javascript:alert(1)",
            },
        ]
        txt = recap_mod.format_summary_text([], digest, [], [], [])
        self.assertIn("[Stages ciblés : 1]", txt)
        self.assertIn("[Jobs étudiants ciblés : 1]", txt)
        self.assertIn("Stage Analyste SOC", txt)
        self.assertIn("3.4 km", txt)

        html_out = recap_mod.format_summary_html(
            [], digest, [], [], [], pending_count=2, new_rows=2
        )
        self.assertIn("Stages ciblés (1)", html_out)
        self.assertIn("Jobs étudiants ciblés (1)", html_out)
        self.assertIn("Magasin &lt;Test&gt;", html_out)
        self.assertNotIn("javascript:alert(1)", html_out)
        self.assertIn('href="https://example.org/job-1"', html_out)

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
