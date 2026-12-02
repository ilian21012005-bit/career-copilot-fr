"""Tests ciblés v5.4 : planning granulaire, accord, CV Typst et réglages LM."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.api.service import CareerApiService
from career_copilot.cv.ats_check import extract_pdf_text, verify_ats_pdf
from career_copilot.cv.payload import build_cv_payload
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.bodies import job_body, stage_body
from career_copilot.letters.storage import profile_digest
from career_copilot.profile import (
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    DEFAULT_WEEKS,
    format_job_availability_cv,
    format_job_availability_letter,
    load_profile,
)
from career_copilot.profile.availability import VALID_AVAILABILITY_SLOTS, compress_slots_fr
from career_copilot.profile.presets_catalog import get_preset
from career_copilot.scoring.student_job import evaluate_student_job_contract
from career_copilot.scoring.text import fold


def _make_job_offer(
    title: str, description: str, contract: str = "job_etudiant"
) -> SimpleNamespace:
    return SimpleNamespace(
        id="v54-job-test",
        url="https://example.org/offres/v54-job",
        title=title,
        company="Enseigne Exemple",
        city="Lyon",
        department="69",
        contract=contract,
        posted_days=1,
        description=description,
        missions="",
        profile="",
        benefits="",
        apply_mode="manual",
        latitude=45.764,
        longitude=4.8357,
    )


class ProfileCvLmSettingsTest(unittest.TestCase):
    def test_granular_weekly_slots_and_sunday_included_across_scoring_cv_and_letter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            token = "b" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            avail_payload = {
                "exclude_sunday": False,
                "part_time_only": True,
                "max_weekly_hours": 24,
                "exclude_long_weekday_shifts": False,
                "allow_seasonal_full_time": True,
                "slots": [
                    "samedi",
                    "dimanche",
                    "mardi_aprem",
                    "jeudi_aprem",
                    "soirs_semaine",
                ],
                "flexible_with_timetable": True,
                "availability_note": "Adaptable chaque semestre",
                "extra_reject_keywords": ["nuit"],
            }
            resp = client.put(
                "/api/v1/setup",
                json={"job_availability": avail_payload},
                headers=headers,
            )
            self.assertEqual(resp.status_code, 200, resp.text)

            setup_resp = client.get("/api/v1/setup", headers=headers)
            self.assertEqual(setup_resp.status_code, 200, setup_resp.text)
            body = setup_resp.json()
            got_avail = body["job_availability"]
            self.assertFalse(got_avail["exclude_sunday"])
            self.assertEqual(got_avail["max_weekly_hours"], 24)
            self.assertTrue(got_avail["flexible_with_timetable"])
            self.assertEqual(got_avail["extra_reject_keywords"], ["nuit"])
            self.assertCountEqual(
                got_avail["slots"],
                ["mardi_aprem", "jeudi_aprem", "samedi", "dimanche", "soirs_semaine"],
            )

            cfg = load_profile(data_dir / "candidate-profile.json")
            sunday_offer = _make_job_offer(
                "Équipier polyvalent week-end & dimanche (20h)",
                "Accueil client et mise en rayon samedi et dimanche obligatoire, contrat étudiant 20h.",
            )
            _pts, reason, rejected = evaluate_student_job_contract(
                sunday_offer,
                f"{sunday_offer.title} {sunday_offer.description}",
                fold(sunday_offer.title),
                fold(f"{sunday_offer.title} {sunday_offer.description}"),
                fold(sunday_offer.contract),
                cfg=cfg,
            )
            self.assertFalse(rejected, f"Offre dimanche injustement rejetée : {reason}")

            night_offer = _make_job_offer(
                "Employé logistique de nuit (20h)",
                "Préparation de commandes en horaire de nuit week-end.",
            )
            _pts_n, _reason_n, rejected_night = evaluate_student_job_contract(
                night_offer,
                f"{night_offer.title} {night_offer.description}",
                fold(night_offer.title),
                fold(f"{night_offer.title} {night_offer.description}"),
                fold(night_offer.contract),
                cfg=cfg,
            )
            self.assertTrue(rejected_night)

            cv_avail = format_job_availability_cv(cfg)
            lm_avail = format_job_availability_letter(cfg)
            for snippet in (
                "24 h",
                "mardi et jeudi après-midi",
                "week-ends",
                "soirs en semaine",
                "emploi du temps",
                "Adaptable chaque semestre",
            ):
                self.assertIn(snippet.lower(), cv_avail.lower())
                self.assertIn(snippet.lower(), lm_avail.lower())

            payload, track_key = build_cv_payload(
                sunday_offer,
                cfg,
                get_preset,
                DEFAULT_START_DATE,
                DEFAULT_END_DATE,
                DEFAULT_WEEKS,
            )
            self.assertIn(
                track_key,
                ("restauration", "commerce_rayon", "accueil_admin", "logistique_prep"),
            )
            avail_items = {it["label"]: it["value"] for it in payload["availability"]["items"]}
            self.assertIn("week-ends", avail_items["Disponibilité"].lower())
            self.assertIn("mardi et jeudi après-midi", avail_items["Disponibilité"].lower())

            letter_text = job_body(
                cfg,
                "Alex Martin",
                "Enseigne Exemple",
                " à Lyon",
                sunday_offer.title,
                f"{sunday_offer.title} {sunday_offer.description}",
            )
            for snippet in (
                "24 h",
                "mardi et jeudi après-midi",
                "week-ends",
                "soirs en semaine",
                "emploi du temps",
            ):
                self.assertIn(snippet.lower(), letter_text.lower())

            svc = CareerApiService(data_dir=data_dir)
            svc.generate_offer_kit("demo-job-mediatheque-lyon", template="classique_fr")
            pdf_bytes, _pdf_name = svc.get_offer_cv_pdf("demo-job-mediatheque-lyon")
            cv_pdf_path = data_dir / "v54-avail-cv.pdf"
            cv_pdf_path.write_bytes(pdf_bytes)
            pdf_text = " ".join(extract_pdf_text(cv_pdf_path).split())
            for snippet in (
                "24 h",
                "mardi et jeudi après-midi",
                "week-ends",
                "soirs en semaine",
            ):
                self.assertIn(snippet.lower(), pdf_text.lower(), f"Absent du PDF CV:\n{pdf_text}")
            self.assertNotIn("mots-clés offre maîtrisés", pdf_text.lower())
            self.assertNotIn("offre :", pdf_text.lower())

    def test_exclude_sunday_true_strips_dimanche_slot_and_rejects_sunday_offer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            token = "c" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            resp = client.put(
                "/api/v1/setup",
                json={
                    "job_availability": {
                        "exclude_sunday": True,
                        "slots": ["samedi", "dimanche", "mardi_aprem"],
                    }
                },
                headers=headers,
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            got = client.get("/api/v1/setup", headers=headers).json()["job_availability"]
            self.assertTrue(got["exclude_sunday"])
            self.assertNotIn("dimanche", got["slots"])
            self.assertIn("samedi", got["slots"])

            cfg = load_profile(data_dir / "candidate-profile.json")
            sunday_offer = _make_job_offer(
                "Hôte d'accueil dimanche (16h)",
                "Poste en magasin le dimanche uniquement, contrat étudiant.",
            )
            _pts, _reason, rejected = evaluate_student_job_contract(
                sunday_offer,
                f"{sunday_offer.title} {sunday_offer.description}",
                fold(sunday_offer.title),
                fold(f"{sunday_offer.title} {sunday_offer.description}"),
                fold(sunday_offer.contract),
                cfg=cfg,
            )
            self.assertTrue(rejected)

    def test_universal_document_prefs_gender_alternance_educations_and_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            cfg_before = load_profile(data_dir / "candidate-profile.json")
            digest_before = profile_digest(cfg_before)

            token = "d" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            update_payload = {
                "candidate": {
                    "grammatical_gender": "feminin",
                    "driving_license": "Permis B · véhiculée",
                    "languages": "Français (natif), Anglais C1, Espagnol B1",
                    "alternance_rhythm": "2 semaines entreprise / 1 semaine école",
                    "period": "Avril – Août 2026",
                },
                "skills": {"owned": ["Python", "Linux", "Docker", "Kubernetes"]},
                "facts": [
                    "Administration de services Linux et durcissement SSH en projet académique.",
                    "Déploiement d'un pipeline CI/CD reproductible avec tests automatisés.",
                ],
                "educations": [
                    {
                        "degree": "Master 1 Cybersécurité & Cloud",
                        "school": "Université Lyon 1",
                        "period": "2025 – 2027",
                        "details": "Sécurité systèmes, réseaux & automatisation",
                    },
                    {
                        "degree": "Licence Informatique",
                        "school": "Université Lyon 1",
                        "period": "2022 – 2025",
                        "details": "Mention Bien",
                    },
                ],
                "document_prefs": {
                    "cv_template": "moderne_ats",
                    "cv_headline": "Étudiante cybersécurité & DevSecOps orientée automatisation",
                    "cv_qualities": ["Rigueur", "Autonomie", "Esprit d'équipe"],
                    "cv_show_keywords": False,
                    "cv_show_qualities": True,
                    "letter_tone": "dynamique",
                    "letter_start_mode": "immediate",
                    "letter_closing_note": "Je reste joignable en fin d'après-midi.",
                },
                "preferences": {
                    "custom_exclude_keywords": ["freelance"],
                },
                "job_profile": {
                    "confirmed_tasks": ["Accueil et renseignement du public", "Tenue de caisse"],
                    "retail_context": "en librairie et médiathèque",
                    "summary_sentences": ["Expérience associative d'accueil lors d'événements."],
                },
            }
            resp = client.put("/api/v1/setup", json=update_payload, headers=headers)
            self.assertEqual(resp.status_code, 200, resp.text)

            got = client.get("/api/v1/setup", headers=headers).json()
            self.assertEqual(got["candidate"]["grammatical_gender"], "feminin")
            self.assertEqual(got["candidate"]["driving_license"], "Permis B · véhiculée")
            self.assertEqual(
                got["candidate"]["alternance_rhythm"],
                "2 semaines entreprise / 1 semaine école",
            )
            self.assertEqual(got["document_prefs"]["cv_template"], "moderne_ats")
            self.assertFalse(got["document_prefs"]["cv_show_keywords"])
            self.assertEqual(len(got["educations"]), 2)
            self.assertIn("kubernetes", got["owned_skills"])
            self.assertEqual(got["custom_exclude_keywords"], ["freelance"])

            cfg_after = load_profile(data_dir / "candidate-profile.json")
            self.assertNotEqual(profile_digest(cfg_after), digest_before)

            alt_offer = SimpleNamespace(
                id="demo-alt-devops-lyon",
                url="https://example.org/offres/alt-devops",
                title="Alternance DevSecOps & Linux",
                company="Cloud Lyon",
                city="Lyon",
                department="69",
                contract="Alternance",
                posted_days=1,
                description="Linux Docker Python sécurité automatisation.",
                missions="",
                profile="",
                benefits="",
                apply_mode="direct",
                latitude=45.764,
                longitude=4.8357,
            )
            with patch.dict(os.environ, {"DISABLE_AI": "1"}, clear=False):
                stage_letter = stage_body(
                    cfg_after,
                    "Alex Martin",
                    "Cloud Lyon",
                    " à Lyon",
                    alt_offer.title,
                    ["Linux Docker Python sécurité automatisation."],
                    "Linux Docker automatisation",
                    campaign="alternance",
                )
            self.assertTrue(stage_letter.startswith("Bonjour,"))
            self.assertIn("dès maintenant", stage_letter.lower())
            self.assertIn("2 semaines entreprise / 1 semaine école", stage_letter.lower())
            self.assertIn("permis b · véhiculée", stage_letter.lower())
            self.assertIn("fin d'après-midi", stage_letter.lower())
            self.assertIn("basée", stage_letter.lower())
            self.assertIn("heureuse", stage_letter.lower())

            job_letter = job_body(
                cfg_after,
                "Alex Martin",
                "Médiathèque Lyon",
                " à Lyon",
                "Agent d'accueil week-end",
                "Accueil du public et tenue de caisse en médiathèque",
            )
            self.assertIn("étudiante", job_letter.lower())
            self.assertIn("ravie", job_letter.lower())
            self.assertIn("en librairie et médiathèque", job_letter.lower())

            cv_payload, _track = build_cv_payload(
                alt_offer,
                cfg_after,
                get_preset,
                DEFAULT_START_DATE,
                DEFAULT_END_DATE,
                DEFAULT_WEEKS,
            )
            self.assertEqual(
                cv_payload["profile"]["summary"],
                "Étudiante cybersécurité & DevSecOps orientée automatisation",
            )
            self.assertEqual(cv_payload["profile"]["owned_keywords"], [])
            skills_by_cat = {row["category"]: row["items"] for row in cv_payload["skills"]}
            self.assertEqual(
                skills_by_cat["Qualités"],
                ["Rigueur", "Autonomie", "Esprit d'équipe"],
            )
            self.assertIn("Anglais C1", " ".join(skills_by_cat["Langues"]))
            self.assertEqual(len(cv_payload["education"]), 2)
            alt_avail = {it["label"]: it["value"] for it in cv_payload["availability"]["items"]}
            self.assertIn("Permis B · véhiculée", alt_avail["Mobilité"])

            svc = CareerApiService(data_dir=data_dir)
            _created, summary = svc.generate_offer_kit("demo-alt-devops-lyon")
            self.assertTrue(summary.has_cv)
            dossier = json.loads(
                (data_dir / "kits" / "demo-alt-devops-lyon" / "dossier.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(dossier["template"], "moderne_ats")
            pdf_bytes, _fname = svc.get_offer_cv_pdf("demo-alt-devops-lyon")
            alt_pdf_path = data_dir / "v54-alt-cv.pdf"
            alt_pdf_path.write_bytes(pdf_bytes)
            alt_pdf_text = extract_pdf_text(alt_pdf_path)
            self.assertIn("Cybersécurité & Cloud".lower(), alt_pdf_text.lower())
            self.assertIn("Licence Informatique".lower(), alt_pdf_text.lower())
            self.assertIn("mention bien", alt_pdf_text.lower())
            self.assertIn("Rigueur".lower(), alt_pdf_text.lower())
            self.assertNotIn("offre :", alt_pdf_text.lower())

            for tpl_id in ("classique_fr", "moderne_ats", "academique_stage"):
                svc.generate_offer_kit("demo-alt-devops-lyon", template=tpl_id)
                tpl_bytes, _name = svc.get_offer_cv_pdf("demo-alt-devops-lyon")
                tpl_pdf = data_dir / f"v54-{tpl_id}.pdf"
                tpl_pdf.write_bytes(tpl_bytes)
                ats = verify_ats_pdf(tpl_pdf, expected_name="Alex Martin")
                self.assertTrue(ats.ok, f"{tpl_id}: {ats.warnings}")
                self.assertEqual(ats.pages, 1)
                self.assertTrue(ats.has_contact)
                self.assertGreaterEqual(ats.ats_score, 90, f"{tpl_id}: {ats}")
                self.assertGreaterEqual(len(ats.sections_found), 3, f"{tpl_id}: {ats}")

    def test_availability_compression_all_universal_cases(self) -> None:
        all_text_cv, has_ft = compress_slots_fr(VALID_AVAILABILITY_SLOTS, compact_cv=True)
        self.assertTrue(has_ft)
        self.assertEqual(all_text_cv, "7j/7 (soirs & vacances inclus)")
        all_cfg = SimpleNamespace(
            job_availability={
                "slots": list(VALID_AVAILABILITY_SLOTS),
                "max_weekly_hours": 24,
                "flexible_with_timetable": True,
                "part_time_only": True,
            },
            job_form_answers={},
        )
        cv_all = format_job_availability_cv(all_cfg)
        lm_all = format_job_availability_letter(all_cfg)
        self.assertLess(len(cv_all), 110)
        self.assertIn("7j/7 (soirs & vacances inclus)", cv_all)
        self.assertIn("7j/7 (soirs et vacances scolaires inclus)", lm_all)

        mon_txt, _ = compress_slots_fr(("lundi_matin", "lundi_aprem"), compact_cv=True)
        self.assertEqual(mon_txt, "lundi")

        weekdays = (
            "lundi_matin",
            "lundi_aprem",
            "mardi_matin",
            "mardi_aprem",
            "mercredi_matin",
            "mercredi_aprem",
            "jeudi_matin",
            "jeudi_aprem",
            "vendredi_matin",
            "vendredi_aprem",
        )
        wk_cv, _ = compress_slots_fr(weekdays, compact_cv=True)
        wk_lm, _ = compress_slots_fr(weekdays, compact_cv=False)
        self.assertEqual(wk_cv, "en semaine (lun–ven)")
        self.assertEqual(wk_lm, "du lundi au vendredi")

        ft_cfg = SimpleNamespace(
            job_availability={
                "slots": ["temps_plein_dispo"],
                "max_weekly_hours": 35,
                "flexible_with_timetable": False,
                "part_time_only": False,
            },
            job_form_answers={},
        )
        self.assertEqual(format_job_availability_cv(ft_cfg), "Temps plein (35 h/sem.)")
        self.assertEqual(
            format_job_availability_letter(ft_cfg),
            "Je suis disponible à temps plein (35 h par semaine).",
        )


if __name__ == "__main__":
    unittest.main()
