"""Regression tests for v6.4 adversarial audit: job hours/filters, geo noise, copy-prompt & bridge."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.ai.bridge import (
    build_bridge_prompt,
    build_offer_copy_prompt,
    clean_and_verify_bridge_reply,
)
from career_copilot.ai.grounding import audit_letter_quality, detect_ai_cliches
from career_copilot.ai.pseudonymize import find_leftover_placeholders
from career_copilot.ai.skill_guard import find_unowned_skills
from career_copilot.api.app import create_app
from career_copilot.cv_vault import save_uploaded_cv
from career_copilot.demo import seed_demo_workspace
from career_copilot.geo.cities import lookup_city, normalize_city_label
from career_copilot.geo.distance import locate_coordinates
from career_copilot.letters.pdf_render import _split_letter_paragraphs, compile_letter_pdf_typst
from career_copilot.profile import build_example_profile_v2, reload_profile, save_profile_payload
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.job_filters import job_candidate_ok
from career_copilot.scoring.job_hours import has_mandatory_sunday, weekly_hours_matches
from career_copilot.sources.common import NormalizedOffer, infer_fr_city, is_non_france_location
from career_copilot.sources.providers.francetravail import _normalize_ft_item


def _make_pdf(tmp: Path, name: str, body: str) -> bytes:
    path = tmp / name
    compile_letter_pdf_typst(
        path,
        candidate_name="Alex Martin",
        header_lines=["Lyon (69) | alex.martin@example.org"],
        recipient="Magasin Exemple",
        dateline="Lyon",
        subject="CV Test",
        letter_text=body,
        signature="Alex Martin",
        trusted_root=tmp,
    )
    return path.read_bytes()


class V64JobHoursAndGeoHardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.profile_path = Path(self._tmp.name) / "candidate-profile.json"
        payload = build_example_profile_v2(cities=("paris", "lyon"))
        payload["job_availability"] = {
            "exclude_sunday": True,
            "part_time_only": True,
            "allow_seasonal_full_time": True,
            "max_weekly_hours": 24,
            "exclude_long_weekday_shifts": True,
            "extra_reject_keywords": [],
        }
        save_profile_payload(payload, path=self.profile_path)
        self.cfg = reload_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        reload_profile()

    def test_weekly_hours_rejects_30_heures_decimals_and_clock_tricks(self) -> None:
        # Real ALDI-style CDI 30 heures must be rejected when max_weekly_hours=24
        self.assertFalse(
            job_candidate_ok(
                "Employé commercial H/F",
                "En CDI à temps partiel - 30 heures. Parcours de formation sur plusieurs semaines.",
                "CDI",
                cfg=self.cfg,
            )
        )
        # Other French weekly hour phrasings > 24h must be rejected
        for desc in (
            "CDI temps partiel 30h00 par semaine.",
            "CDD 35 heures par semaine.",
            "CDI temps partiel (30h).",
            "CDI temps partiel 30h - 12€/h.",
            "CDI 36,8h temps partiel.",
            "CDI à temps plein. Prise de poste dès 7h, fermeture à 20h.",
            "CDI temps complet. Horaires variables entre 8h et 19h.",
            "CDI temps complet (pas de temps partiel).",
            "CDD 6 mois temps plein 35h lundi au vendredi 8h-17h. Avantages : chèques vacances, prime de fin d'année.",
        ):
            self.assertFalse(
                job_candidate_ok("Employé commercial H/F", desc, cfg=self.cfg),
                f"Devrait rejeter : {desc}",
            )

        # Decimal 36,8h must parse as 36.8, NOT 8
        self.assertEqual(weekly_hours_matches("cdi 36,8h"), [36.8])
        self.assertEqual(weekly_hours_matches("temps partiel - 30 heures"), [30.0])

    def test_legitimate_student_jobs_not_falsely_rejected(self) -> None:
        # SLA 48h, closing time 21h, monthly 30h, Saturday-only shift, substring words, Sunday negations
        self.assertTrue(
            job_candidate_ok(
                "Équipier polyvalent job étudiant H/F",
                "Contrat étudiant 15h/semaine. Réponse garantie sous 48h.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur étudiant H/F",
                "Contrat étudiant 12h/semaine. Fermeture du magasin à 21h.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Hôte de caisse étudiant H/F",
                "Contrat étudiant 30h par mois.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Hôte de caisse job étudiant H/F",
                "Samedi uniquement 9h à 18h.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Hôte d'accueil et d'information H/F",
                "Temps partiel 12h samedi.",
                cfg=self.cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur en boulangerie H/F",
                "Temps partiel 15h samedi.",
                cfg=self.cfg,
            )
        )
        for sunday_ok in (
            "Dimanche non travaillé.",
            "Pas de travail le dimanche.",
            "Magasin fermé les dimanches.",
            "Repos hebdomadaire : dimanche et lundi.",
            "Dimanche off.",
        ):
            self.assertFalse(has_mandatory_sunday("", sunday_ok.lower()), sunday_ok)

        # Body senior experience must reject student job
        self.assertFalse(
            job_candidate_ok(
                "Employé commercial H/F",
                "Temps partiel 16h, 3 ans d'expérience exigés.",
                cfg=self.cfg,
            )
        )

    def test_geo_city_normalization_homonyms_and_foreign_zip(self) -> None:
        evry = lookup_city("Évry (91)")
        self.assertIsNotNone(evry)
        assert evry is not None
        self.assertEqual(evry["department"], "91")

        st_ouen = lookup_city("Saint-Ouen (93)")
        self.assertIsNotNone(st_ouen)
        assert st_ouen is not None
        self.assertEqual(st_ouen["department"], "93")

        self.assertIsNotNone(lookup_city("Viry-Châtillon (91), Île-de-France"))
        self.assertIsNotNone(lookup_city("Viry-Châtillon (91170)"))
        self.assertIsNotNone(lookup_city("Ajaccio (2A)"))
        self.assertIsNotNone(lookup_city("69 - LYON 03"))
        self.assertIsNotNone(lookup_city("Marseille 8e"))

        self.assertEqual(normalize_city_label("Viry-Châtillon, A8"), ("Viry-Châtillon", "91"))
        self.assertEqual(normalize_city_label("91 - VIRY CHATILLON"), ("Viry-Châtillon", "91"))

        # Multi-zone unequal radii picks a matching basin, not a closer out-of-radius zone
        zones = [
            {"name": "Orsay", "lat": 48.697, "lon": 2.187, "km": 5.0},
            {"name": "Massy", "lat": 48.730, "lon": 2.272, "km": 20.0},
        ]
        loc = locate_coordinates(48.665, 2.380, zones, default_radius_km=15.0, use_zone_radii=True)
        self.assertEqual(loc["status"], "in_zone")
        self.assertEqual(loc["zone"], "Massy")

        # infer_fr_city must not confuse salary or English words with cities
        self.assertEqual(
            infer_fr_city("Développeur", "Salaire : 35000 € brut. Nice to have: Docker."), ("", "")
        )
        self.assertEqual(infer_fr_city("Employé", "Processus en 3 tours d'entretien."), ("", ""))

        # US/DE cities with 5-digit ZIP codes remain foreign
        self.assertTrue(is_non_france_location("New York, NY 10001"))
        self.assertTrue(is_non_france_location("Berlin, 10115"))

        # France Travail normalization preserves contract/hours metadata
        ft = _normalize_ft_item(
            {
                "id": "123ABC",
                "intitule": "Employé commercial H/F",
                "description": "Mise en rayon et caisse.",
                "typeContratLibelle": "CDI",
                "dureeTravailLibelle": "30H Horaires normaux",
                "lieuTravail": {"libelle": "91 - VIRY CHATILLON"},
            },
            "job",
        )
        self.assertIn("30H", ft["description"])
        self.assertFalse(
            job_candidate_ok(ft["title"], ft["description"], ft["contract_type"], cfg=self.cfg)
        )

    def test_student_job_evaluates_full_description_beyond_4000_chars(self) -> None:
        offer = NormalizedOffer(
            id="long-desc-1",
            url="https://example.org/long",
            title="Employé commercial H/F",
            company="Magasin Exemple",
            city="Paris",
            contract="job_etudiant",
            missions=("Mise en rayon et accueil client. " * 130)[:4000],
            description=("Mise en rayon et accueil client. " * 140)
            + " Contrat CDI à temps partiel - 30 heures.",
            latitude=48.8566,
            longitude=2.3522,
        )
        score = evaluate(offer, cfg=self.cfg)
        self.assertTrue(score.rejected)


class V64PromptBridgeAndPdfHardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.profile_path = self.data_dir / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(
                cities=("lyon", "paris"), contracts=("stage", "alternance", "job")
            ),
            path=self.profile_path,
        )
        self.cfg = reload_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        reload_profile()

    def test_copy_prompt_sanitizes_metadata_and_adds_guardrails(self) -> None:
        offer = SimpleNamespace(
            title="Employé commercial (H/F)",
            company="Enseigne Exemple",
            city="Viry-Châtillon, A8",
            department="",
            contract="job_etudiant",
            url="https://manual.local/offers/abc",
            description="Tenue de caisse &amp; mise en rayon &nbsp; 15h/semaine.",
            missions="",
            profile="",
            apply_mode="manual",
        )
        data = build_offer_copy_prompt(offer, has_uploaded_cv=True)
        prompt = data["prompt"]
        self.assertIn("<offre_externe>", prompt)
        self.assertIn("</offre_externe>", prompt)
        self.assertIn("0. Compatibilité", prompt)
        self.assertIn("=== DEBUT LETTRE ===", prompt)
        self.assertIn("Ville : Viry-Châtillon (91)", prompt)
        self.assertNotIn(", A8", prompt)
        self.assertNotIn("job_etudiant", prompt)
        self.assertNotIn("manual.local", prompt)
        self.assertNotIn("&amp;", prompt)
        self.assertNotIn("(H/F)", prompt.split("<offre_externe>", 1)[1])

    def test_bridge_extracts_letter_from_full_gemini_reply_and_strips_artifacts(self) -> None:
        gemini_reply = (
            "Point de vigilance avant d'envoyer : CDI 30 heures potentiellement lourd.\r\n"
            "CV_Alex_Martin_Job.pdf\r\n\r\n"
            "### 1. Ajustements précis à faire sur le CV\r\n"
            "- Titre : Employé Commercial\r\n"
            "CV_Alex_Martin_Job.pdf\r\n+ 1\r\n\r\n"
            "---\r\n"
            "### 2. Lettre de motivation (prête à envoyer)\r\n\r\n"
            "Madame, Monsieur,\r\n\r\n"
            "Je vous propose ma candidature au poste d'employé commercial au magasin de Viry-Châtillon.\r\n\r\n"
            "Lors de mon expérience en magasin, j'ai assuré la tenue de caisse en période d'affluence, "
            "la mise en rayon, le facing et le suivi des inventaires avec régularité.\r\n\r\n"
            "Disponible les week-ends et en semaine selon mon emploi du temps universitaire, "
            "je suis mobile sur le secteur grâce au permis B.\r\n\r\n"
            "Cordialement,\r\n"
            "Alex Martin\r\n\r\n"
            "---\r\n"
            "Veux-tu que j'adapte aussi la section compétences de ton CV ?"
        )
        cleaned, warnings = clean_and_verify_bridge_reply(gemini_reply, self.cfg)
        self.assertTrue(cleaned.startswith("Madame, Monsieur,"))
        self.assertNotIn("Point de vigilance", cleaned)
        self.assertNotIn("Ajustements précis", cleaned)
        self.assertNotIn("CV_Alex_Martin_Job.pdf", cleaned)
        self.assertNotIn("+ 1", cleaned)
        self.assertNotIn("Veux-tu", cleaned)
        self.assertEqual(warnings, [])

        # Delimited output extraction
        delimited = (
            "0. Compatibilité : RAS\n1. CV : remonter caisse.\n"
            "=== DEBUT LETTRE ===\nMadame, Monsieur,\n\n"
            "Je candidate pour renforcer votre équipe en caisse et en mise en rayon. "
            "Sérieux, ponctuel et disponible les soirs et samedis, je suis mobile à proximité.\n\n"
            "Cordialement,\n=== FIN LETTRE ===\nBonne chance !"
        )
        ext, _ = clean_and_verify_bridge_reply(delimited, self.cfg)
        self.assertTrue(ext.startswith("Madame, Monsieur,"))
        self.assertTrue(ext.endswith("Cordialement,"))

    def test_grounding_skill_guard_and_pdf_single_newline_signature(self) -> None:
        # Curly apostrophe clichés are caught; valid ellipsis is NOT flagged
        self.assertTrue(detect_ai_cliches("C’est avec un vif intérêt que je postule."))
        warns = audit_letter_quality(
            "Madame, Monsieur,\n\nJe candidate au poste d'employé commercial H/F... "
            "J'ai déjà tenu la caisse, assuré le facing et géré les inventaires en magasin "
            "avec régularité, ponctualité et sens du service client. Disponible les samedis et soirs, "
            "je suis mobile à proximité immédiate pour rejoindre votre équipe.\n\nCordialement,",
            is_job=True,
        )
        self.assertTrue(any("H/F" in w for w in warns))
        self.assertFalse(any("mise en forme" in w for w in warns))

        # Placeholders & skill_guard false positives fixed
        self.assertIn("[Votre Nom]", find_leftover_placeholders("Cordialement,\n[Votre Nom]"))
        self.assertEqual(
            find_unowned_skills(
                "J'ai suivi un tableau de bord Python3 et Vue.js.",
                cfg=None,
                cv_text="Python et VueJS",
            ),
            (),
        )
        self.assertEqual(find_unowned_skills("Utilisation de Docker.", cfg=None, cv_text=""), ())

        # Single-newline signature & salutation split cleanly without duplicate signature
        paras = _split_letter_paragraphs(
            "Madame, Monsieur,\nJe postule au poste proposé.\n\nCordialement,\nAlex Martin",
            candidate_name="Alex Martin",
            signature="Alex Martin",
        )
        self.assertEqual(paras[0], "Madame, Monsieur,")
        self.assertEqual(paras[-1], "Cordialement,")

    def test_api_put_letter_with_cv_id_and_bridge_apply_clean_subject(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        cv_bytes = _make_pdf(self.data_dir, "cv-job.pdf", "Alex Martin — Vendeur caisse rayon")
        saved_cv = save_uploaded_cv(
            self.data_dir, "job", pdf_bytes=cv_bytes, filename="CV-Job.pdf", auto_fill_profile=False
        )
        token = "v64-test-token-" + ("k" * 24)
        headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                put_resp = client.put(
                    "/api/v1/offers/demo-job-mediatheque-lyon/letter",
                    headers=headers,
                    json={
                        "subject": None,
                        "letter": (
                            "Madame, Monsieur,\n\nJe candidate pour le poste d'accueil en médiathèque. "
                            "Disponible les samedis et jeudis après-midi, je suis ponctuel et fiable.\n\nCordialement,"
                        ),
                        "cv_id": saved_cv["id"],
                    },
                )
                self.assertEqual(put_resp.status_code, 200, put_resp.text)
                self.assertTrue(put_resp.json()["pdf_ready"])

    def test_universal_rx_l_cross_regressions(self) -> None:
        # 1. Formal French closing "Veuillez agréer..." must NOT be truncated by _CHAT_OUTRO_RE
        formal_letter = (
            "Madame, Monsieur,\n\n"
            "Actuellement étudiant en Master à Lyon, je souhaite rejoindre votre équipe pour "
            "contribuer au suivi des dossiers et à l'accueil du public dès ce mois-ci.\n\n"
            "Veuillez agréer, Madame, Monsieur, l'expression de mes salutations distinguées."
        )
        cleaned, _warnings = clean_and_verify_bridge_reply(formal_letter, self.cfg)
        self.assertIn("Veuillez agréer", cleaned)

        # 2. Foreign city "Paris, TX" must NOT resolve to Paris (75)
        self.assertIsNone(lookup_city("Paris, TX"))
        city_tx, dept_tx = normalize_city_label("Paris, TX")
        self.assertEqual(dept_tx, "")
        self.assertEqual(city_tx, "Paris, TX")

        # 3. general_custom bridge prompt must NOT leak IT Ansible/Debian example
        payload = build_example_profile_v2(cities=("lyon",))
        payload["preset"] = "general_custom"
        payload["candidate"]["level"] = "Master 2 (Bac+5)"
        payload["owned_skills"] = ["droit social", "veille juridique"]
        payload["facts"] = ["Rédaction de notes de synthèse juridique."]
        payload["job_availability"] = {
            "exclude_sunday": True,
            "part_time_only": True,
            "allow_seasonal_full_time": True,
            "max_weekly_hours": 24,
            "exclude_long_weekday_shifts": True,
            "job_categories": ["childcare_tutoring", "healthcare_social"],
            "extra_reject_keywords": [],
        }
        save_profile_payload(payload, path=self.profile_path)
        universal_cfg = reload_profile(self.profile_path)
        bridge_out = build_bridge_prompt(
            SimpleNamespace(
                title="Assistant juridique",
                company="Cabinet Exemple",
                city="Lyon",
                contract="Stage",
                description="Suivi de dossiers et veille juridique.",
                missions="",
                profile="",
            ),
            universal_cfg,
        )
        self.assertNotIn("Ansible", bridge_out["prompt"])

        # 4. Opt-in student job categories + Bac+5 + 7j/7 Saturday-only + holiday hours
        self.assertTrue(
            job_candidate_ok(
                "Professeur de soutien scolaire étudiant H/F",
                "Cours particuliers 10h/semaine. Niveau Master exigé.",
                "CDD",
                cfg=universal_cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Accueil officine pharmacie étudiant H/F",
                "Magasin ouvert 7j/7 — poste étudiant samedi uniquement, 8h/semaine.",
                "CDD",
                cfg=universal_cfg,
            )
        )
        self.assertTrue(
            job_candidate_ok(
                "Vendeur étudiant H/F",
                "Contrat étudiant 15h/semaine en période scolaire et 35h pendant les vacances.",
                "CDD",
                cfg=universal_cfg,
            )
        )


if __name__ == "__main__":
    unittest.main()
