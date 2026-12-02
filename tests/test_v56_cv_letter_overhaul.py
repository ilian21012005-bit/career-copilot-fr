"""Regression & measurable quality checks for Career Copilot FR v5.6 CV/LM overhaul."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from career_copilot.ai import compose_offer_with_ai, pseudonymize_text
from career_copilot.ai.pseudonymize import build_pseudonym_map, find_leftover_placeholders
from career_copilot.api.service import CareerApiService
from career_copilot.cv.ats_check import count_pdf_pages, extract_pdf_text, verify_ats_pdf
from career_copilot.cv.routing import resolve_cv_mode
from career_copilot.cv.typst_engine import build_typst_cv_pdf
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.bodies import job_body, stage_body
from career_copilot.profile import (
    DEFAULT_END_DATE,
    DEFAULT_START_DATE,
    DEFAULT_WEEKS,
    build_example_profile_v2,
    load_profile,
    save_profile_payload,
)
from career_copilot.profile.presets_catalog import get_preset
from career_copilot.runtime_settings import save_runtime_settings
from career_copilot.sources.common import ingest_offers
from career_copilot.store.connection import DatabaseHandle


class V56CvLetterOverhaulTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        self.profile_path = self.data_dir / "candidate-profile.json"
        self.cfg = load_profile(self.profile_path)
        self.handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db",
            data_dir=self.data_dir,
        )
        self.handle.init()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_job_non_it_isolation_and_job_it_routing(self) -> None:
        commerce_offer = SimpleNamespace(
            id="demo-job-commerce-lyon",
            url="https://example.org/offres/employe-commercial",
            title="Employé commercial H/F",
            company="Supermarché Exemple",
            city="Lyon",
            contract="job_etudiant",
            apply_mode="direct",
            description="Tenue de caisse, mise en rayon, accueil client en magasin.",
            missions="Encaissement et réassort des rayons frais.",
            profile="Ponctuel et souriant.",
        )
        self.assertEqual(resolve_cv_mode(commerce_offer, self.cfg), "job_non_it")

        pdf_out = self.data_dir / "job_non_it_cv.pdf"
        build_typst_cv_pdf(
            commerce_offer,
            pdf_out,
            cfg=self.cfg,
            get_preset_fn=get_preset,
            default_start_date=DEFAULT_START_DATE,
            default_end_date=DEFAULT_END_DATE,
            default_weeks=DEFAULT_WEEKS,
            template="classique_fr",
            trusted_root=self.data_dir,
        )
        self.assertEqual(count_pdf_pages(pdf_out), 1)
        pdf_txt = extract_pdf_text(pdf_out)
        for forbidden in (
            "PROJETS TECHNIQUES",
            "Kubernetes",
            "DevOps",
            "Docker",
            "github.com",
            "Wazuh",
        ):
            self.assertNotIn(forbidden, pdf_txt)
        skills_part = pdf_txt.split("COMPÉTENCES", 1)[-1]
        for tech_skill in ("Ansible", "Terraform", "Python", "Linux"):
            self.assertNotIn(tech_skill, skills_part)
        self.assertLessEqual(pdf_txt.lower().count("savoir-être"), 1)
        self.assertLessEqual(pdf_txt.lower().count("qualités"), 1)

        it_job_offer = SimpleNamespace(
            id="demo-job-mediatheque-lyon",
            title="Job étudiant Support IT & Médiathèque Numérique",
            company="Médiathèque Lumière",
            city="Lyon",
            contract="job_etudiant",
            apply_mode="direct",
            description="Assistance informatique postes Linux et Windows, dépannage réseau.",
            missions="Accompagner les usagers et administrer les postes.",
            profile="Notions systèmes Linux et réseau.",
        )
        self.assertEqual(resolve_cv_mode(it_job_offer, self.cfg), "job_it")

    def test_ai_grounding_rejects_invented_numbers_and_persists_overrides(self) -> None:
        save_runtime_settings(
            self.data_dir,
            {
                "commercial_safe": False,
                "ai_preset": "gemini_free",
                "ai_enabled": True,
                "ai_api_key": "demo-gem-placeholder-key",
            },
        )
        offer = SimpleNamespace(
            id="demo-stage-devsecops-lyon",
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Linux, Ansible, Docker et CI/CD.",
            missions="Déployer 12 VM Linux via Ansible.",
            profile="Étudiant Master 1 systèmes et sécurité.",
        )
        ai_payload = {
            "cv_title": "Stagiaire DevSecOps & Cloud Linux",
            "cv_summary": "Étudiant Master 1 spécialisé en automatisation Linux, Docker et sécurité CI/CD.",
            "experience_rewrites": [
                {
                    "index": 0,
                    "bullets": [
                        "Automatisation de 12 VM Linux Debian avec Ansible et durcissement SSH.",
                        "Réduction de +45 % des incidents ServiceNow sur 900 serveurs critiques.",
                    ],
                }
            ],
            "project_rewrites": [
                {
                    "index": 0,
                    "summary": "Lab SecOps avec WireGuard, Wazuh SIEM et CI GitHub Actions.",
                }
            ],
            "letter": (
                "Madame, Monsieur,\n\n"
                "Votre équipe Helios Infrastructure automatise ses déploiements Linux et Docker. "
                "Lors de mon passage chez [ENT_1], j'ai déployé 12 VM Debian avec Ansible et réduit "
                "les alertes superflues.\n\n"
                "Je suis disponible pour le stage prévu et serais ravi d'en échanger.\n\n"
                "Bien cordialement,"
            ),
        }
        with (
            patch.dict(os.environ, {"DISABLE_AI": "0", "STANDALONE_CAREER_MODE": "1"}),
            patch(
                "career_copilot.ai.client.post_json",
                return_value=(200, {"choices": [{"message": {"content": json.dumps(ai_payload)}}]}),
            ),
        ):
            composed = compose_offer_with_ai(offer, self.cfg, "Brouillon", data_dir=self.data_dir)

        self.assertTrue(composed["ok"])
        self.assertTrue(composed["cv_updated"])
        overrides = composed["cv_overrides"]
        self.assertEqual(overrides["cv_title"], "Stagiaire DevSecOps & Cloud Linux")
        rewritten_bullets = overrides["experience_rewrites"][0]["bullets"]
        self.assertIn("12 VM Linux Debian", rewritten_bullets[0])
        self.assertNotIn("+45 %", " ".join(rewritten_bullets))
        self.assertTrue(any("chiffre non sourcé" in w for w in composed["warnings"]))

        svc = CareerApiService(data_dir=self.data_dir, profile_path=self.profile_path)
        svc.generate_offer_kit(
            "demo-stage-devsecops-lyon",
            template="classique_fr",
            allow_ai=False,
            cv_overrides=overrides,
        )
        dossier_path = self.data_dir / "kits" / "demo-stage-devsecops-lyon" / "dossier.json"
        dossier1 = json.loads(dossier_path.read_text(encoding="utf-8"))
        self.assertEqual(dossier1["cv_overrides"]["cv_title"], "Stagiaire DevSecOps & Cloud Linux")

        # Switching CV template preserves persisted overrides in dossier.json
        svc.generate_offer_kit("demo-stage-devsecops-lyon", template="moderne_ats", allow_ai=False)
        dossier2 = json.loads(dossier_path.read_text(encoding="utf-8"))
        self.assertEqual(dossier2["template"], "moderne_ats")
        self.assertEqual(dossier2["cv_overrides"]["cv_title"], "Stagiaire DevSecOps & Cloud Linux")

    def test_dense_profile_fits_single_page_across_all_templates(self) -> None:
        dense = build_example_profile_v2(
            preset_id="it_infra_cyber", cities=("lyon",), contracts=("stage",)
        )
        dense["experiences"] = [
            {
                "role": f"Technicien Systèmes & Réseaux {idx}",
                "company": f"Société Exemple {idx}",
                "location": "Lyon",
                "dates": f"202{idx} – 202{idx + 1}",
                "tags": ["linux", "devops", "reseau", "soc"],
                "bullets": [
                    f"Déploiement et automatisation d'infrastructures Linux multi-sites numéro {idx} avec Ansible et Docker.",
                    f"Supervision Prometheus et Grafana avec suivi des journaux réseau et durcissement système {idx}.",
                    f"Rédaction de procédures d'exploitation détaillées et transfert de compétences équipe {idx}.",
                    f"Administration Active Directory, sauvegardes automatisées et tests de reprise après incident {idx}.",
                ],
            }
            for idx in range(1, 6)
        ]
        dense["projects"] = [
            {
                "name": f"Projet Technique Sécurité {idx}",
                "summary": f"Architecture complète automatisée Docker, CI/CD, surveillance réseau et tests TLS avancés {idx}.",
                "url": f"https://github.com/alex-martin-example/proj-{idx}",
                "tags": ["docker", "devops", "soc", "python"],
            }
            for idx in range(1, 6)
        ]
        dense_path = self.data_dir / "dense-profile.json"
        save_profile_payload(dense, path=dense_path)
        dense_cfg = load_profile(dense_path)
        offer = SimpleNamespace(
            id="dense-offer",
            title="Stage Ingénieur Systèmes Linux & DevSecOps",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Linux Docker Ansible DevSecOps.",
            missions="Automatisation infrastructure.",
            profile="Master Informatique.",
        )
        for tpl in ("bicolonne_fr", "classique_fr", "moderne_ats", "academique_stage"):
            pdf_out = self.data_dir / f"dense_{tpl}.pdf"
            build_typst_cv_pdf(
                offer,
                pdf_out,
                cfg=dense_cfg,
                get_preset_fn=get_preset,
                default_start_date=DEFAULT_START_DATE,
                default_end_date=DEFAULT_END_DATE,
                default_weeks=DEFAULT_WEEKS,
                template=tpl,
                trusted_root=self.data_dir,
            )
            self.assertEqual(count_pdf_pages(pdf_out), 1)

    def test_deterministic_letters_clean_and_pseudonymization_hardened(self) -> None:
        stage_ltr = stage_body(
            self.cfg,
            "Alex Martin",
            "Helios Infrastructure",
            " à Lyon",
            "Stage DevSecOps & Cloud Linux",
            [
                "Mission : automatiser les déploiements Terraform",
                "Configurer la supervision Prometheus",
            ],
            "Automatisation Linux et Docker.",
            campaign="stage",
        )
        self.assertNotIn("Je les traiterai dans l’ordre", stage_ltr)
        self.assertNotIn("à partir de dès maintenant", stage_ltr)

        job_ltr = job_body(
            self.cfg,
            "Alex Martin",
            "Enseigne Exemple",
            " à Lyon",
            "Job étudiant Employé commercial H/F",
            "Tenue de caisse et accueil client.",
        )
        self.assertNotIn("))", job_ltr)

        ingest_offers(
            self.handle,
            self.cfg,
            [
                {
                    "id": "demo-stage-prefix-test",
                    "url": "https://example.org/offres/stage-prefix",
                    "title": "Stage Analyste SOC H/F",
                    "company": "Cyber Demo",
                    "city": "Lyon",
                    "contract": "stage",
                    "description": "Analyse SOC SIEM.",
                }
            ],
            campaign="stage",
        )
        svc = CareerApiService(data_dir=self.data_dir, profile_path=self.profile_path)
        _created, summary = svc.generate_offer_kit("demo-stage-prefix-test", allow_ai=False)
        self.assertNotIn("Stage – Stage", summary.subject)

        # Hardened pseudonymization checks (dot-phone, address, postal_code, variant placeholders)
        profile = build_example_profile_v2(cities=("lyon",), contracts=("stage",))
        profile["candidate"].update(
            {
                "name": "Alex Martin",
                "email": "alex.martin@example.org",
                "phone": "06 12 34 56 78",
                "address": "14 rue des Lilas",
                "postal_code": "69003",
            }
        )
        p_path = self.data_dir / "pii-profile.json"
        save_profile_payload(profile, path=p_path)
        pmap = build_pseudonym_map(load_profile(p_path))
        masked = pseudonymize_text(
            "14 rue des Lilas, 69003 Lyon — tél 06.12.34.56.78 — mail other.user@example.org",
            pmap,
        )
        for leak in ("14 rue des Lilas", "69003", "06.12.34.56.78", "other.user@example.org"):
            self.assertNotIn(leak, masked)
        self.assertEqual(
            find_leftover_placeholders("Bonjour [CANDIDAT NOM] chez [Entreprise 1]"),
            ("[CANDIDAT NOM]", "[Entreprise 1]"),
        )

    def test_bicolonne_fr_ats_and_job_non_it_enrichment(self) -> None:
        stage_offer = SimpleNamespace(
            id="demo-stage-devsecops-lyon",
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Linux Ansible Docker Kubernetes CI/CD.",
            missions="Déployer des environnements sécurisés.",
            profile="Master 1 informatique.",
        )
        stage_pdf = self.data_dir / "bicolonne_stage.pdf"
        stage_res = build_typst_cv_pdf(
            stage_offer,
            stage_pdf,
            cfg=self.cfg,
            get_preset_fn=get_preset,
            default_start_date=DEFAULT_START_DATE,
            default_end_date=DEFAULT_END_DATE,
            default_weeks=DEFAULT_WEEKS,
            template="bicolonne_fr",
            trusted_root=self.data_dir,
        )
        self.assertEqual(stage_res["pages"], 1)
        stage_ats = verify_ats_pdf(stage_pdf, expected_name="Alex Martin")
        self.assertTrue(stage_ats.ok, stage_ats.warnings)
        self.assertTrue(stage_ats.has_contact)
        self.assertGreaterEqual(len(stage_ats.sections_found), 4)

        job_offer = SimpleNamespace(
            id="demo-job-commerce-bicolonne",
            title="Employé commercial H/F",
            company="Supermarché Exemple",
            city="Lyon",
            contract="job_etudiant",
            apply_mode="direct",
            description="Tenue de caisse, mise en rayon, accueil client.",
            missions="Encaissement et réassort.",
            profile="Ponctuel et dynamique.",
        )

        # Cas 1 : profil job étudiant sans expériences ni tâches confirmées -> zéro hallucination, zéro fuite IT
        minimal = build_example_profile_v2(
            preset_id="it_infra_cyber", cities=("lyon",), contracts=("stage", "job")
        )
        minimal["educations"] = [
            {
                "degree": "Master 1 Informatique",
                "school": "Université Exemple Lyon",
                "period": "2024 – 2026",
                "details": "",
            },
            {
                "degree": "Baccalauréat Général",
                "school": "Lycée Exemple",
                "period": "2021",
                "details": "",
            },
        ]
        min_path = self.data_dir / "minimal-job.json"
        save_profile_payload(minimal, path=min_path)
        min_pdf = self.data_dir / "bicolonne_job_minimal.pdf"
        build_typst_cv_pdf(
            job_offer,
            min_pdf,
            cfg=load_profile(min_path),
            get_preset_fn=get_preset,
            default_start_date=DEFAULT_START_DATE,
            default_end_date=DEFAULT_END_DATE,
            default_weeks=DEFAULT_WEEKS,
            template="bicolonne_fr",
            trusted_root=self.data_dir,
        )
        min_txt = extract_pdf_text(min_pdf)
        self.assertEqual(count_pdf_pages(min_pdf), 1)
        self.assertIn("Compétences transversales", min_txt)
        self.assertIn("Baccalauréat Général", min_txt)
        for forbidden in (
            "HACCP",
            "Kubernetes",
            "DevOps",
            "Docker",
            "github.com",
            "Wazuh",
            "Ansible",
            "Terraform",
        ):
            self.assertNotIn(forbidden, min_txt)

        # Cas 2 : profil avec tâches confirmées + summary_sentences -> visibles sans doublon
        rich = dict(minimal)
        rich["job_profile"] = {
            "confirmed_tasks": ["accueil des clients", "tenue de caisse", "mise en rayon"],
            "retail_context": "en magasin",
            "summary_sentences": [
                "Habitué à l'accueil public avec ponctualité et esprit d'équipe."
            ],
        }
        rich_path = self.data_dir / "rich-job.json"
        save_profile_payload(rich, path=rich_path)
        rich_pdf = self.data_dir / "bicolonne_job_rich.pdf"
        build_typst_cv_pdf(
            job_offer,
            rich_pdf,
            cfg=load_profile(rich_path),
            get_preset_fn=get_preset,
            default_start_date=DEFAULT_START_DATE,
            default_end_date=DEFAULT_END_DATE,
            default_weeks=DEFAULT_WEEKS,
            template="bicolonne_fr",
            trusted_root=self.data_dir,
        )
        rich_txt = extract_pdf_text(rich_pdf)
        rich_ats = verify_ats_pdf(rich_pdf, expected_name="Alex Martin")
        self.assertTrue(rich_ats.ok, rich_ats.warnings)
        self.assertIn("Tenue de caisse", rich_txt)
        self.assertIn("Habitué à l'accueil public", rich_txt)
        self.assertIn("Baccalauréat Général", rich_txt)
        self.assertLessEqual(rich_txt.lower().count("savoir-être"), 1)
        self.assertLessEqual(rich_txt.lower().count("qualités"), 1)
        self.assertEqual(rich_txt.upper().count("LANGUES"), 1)


if __name__ == "__main__":
    unittest.main()
