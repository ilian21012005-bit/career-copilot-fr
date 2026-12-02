"""Comprehensive quality, font, visual layout, letter & AI-bridge tests (v5.7)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader

from career_copilot.ai import (
    build_bridge_prompt,
    compose_offer_with_ai,
    parse_and_verify_bridge_reply,
    pseudonymize_text,
)
from career_copilot.ai.grounding import audit_letter_quality, validate_cv_overrides
from career_copilot.ai.pseudonymize import build_pseudonym_map
from career_copilot.api.ai_service import apply_offer_bridge_reply
from career_copilot.api.app import create_app
from career_copilot.api.service import CareerApiService
from career_copilot.cv.ats_check import count_pdf_pages, extract_pdf_text, verify_ats_pdf
from career_copilot.cv.payload import build_cv_payload
from career_copilot.cv.typst_engine import build_typst_cv_pdf, compile_letter_pdf_typst
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.bodies import job_body, stage_body
from career_copilot.letters.extraction import lines as extract_lines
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


def _pdf_base_fonts(pdf_path: Path) -> set[str]:
    reader = PdfReader(str(pdf_path))
    fonts: set[str] = set()
    for page in reader.pages:
        res = page.get("/Resources")
        if res is None:
            continue
        fdict = res.get("/Font")
        if hasattr(fdict, "get_object"):
            fdict = fdict.get_object()
        for val in (fdict or {}).values():
            fobj = val.get_object()
            fonts.add(str(fobj.get("/BaseFont", "")))
    return fonts


class V57CvLetterQualityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        self.profile_path = self.data_dir / "candidate-profile.json"
        self.cfg = load_profile(self.profile_path)
        self.svc = CareerApiService(data_dir=self.data_dir, profile_path=self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_embedded_fonts_and_4x4_template_matrix(self) -> None:
        stage_offer = SimpleNamespace(
            id="m-stage",
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Linux Docker Kubernetes Terraform Ansible CI/CD.",
            missions="- Déployer des environnements Linux\n- Renforcer la sécurité CI/CD",
            profile="Master 1 informatique.",
        )
        alt_offer = SimpleNamespace(
            id="m-alt",
            title="Alternance Analyste SOC N1/N2 (H/F)",
            company="Bastion Cyber Défense",
            city="Paris",
            contract="Alternance",
            apply_mode="direct",
            description="Analyse SIEM Wazuh, Linux, Python, réseaux.",
            missions="- Qualifier les alertes de sécurité",
            profile="Master 1/2 cybersécurité.",
        )
        job_offer = SimpleNamespace(
            id="m-job",
            title="Employé commercial polyvalent H/F",
            company="Supermarché Exemple",
            city="Lyon",
            contract="job_etudiant",
            apply_mode="direct",
            description="Tenue de caisse, mise en rayon, accueil client.",
            missions="Encaissement et réassort.",
            profile="Ponctuel.",
        )

        dense = build_example_profile_v2(
            preset_id="it_infra_cyber", cities=("lyon",), contracts=("stage",)
        )
        dense["candidate"].update(
            {
                "name": "Alex-Emmanuel Martin-Delacroix",
                "email": "alex.martin-delacroix@universite-exemple-lyon.example.org",
                "linkedin_url": "https://www.linkedin.com/in/alex-emmanuel-martin-delacroix-cybersecurite-2026",
                "github_url": "https://github.com/alex-emmanuel-martin-delacroix",
            }
        )
        dense["experiences"] = [
            {
                "role": f"Ingénieur Systèmes & Réseaux {idx}",
                "company": f"Entreprise Exemple {idx}",
                "location": "Villeurbanne",
                "dates": f"202{idx} – 202{idx + 1}",
                "tags": ["linux", "devops", "reseau", "soc"],
                "bullets": [
                    f"Déploiement automatisé d'infrastructures Linux {idx} avec Ansible et Docker.",
                    f"Supervision Prometheus/Grafana et durcissement système {idx}.",
                ],
            }
            for idx in range(1, 5)
        ]
        dense["projects"] = [
            {
                "name": f"Plateforme Audit Sécurité & Réseau {idx}",
                "summary": f"Architecture Docker, CI/CD, surveillance réseau et tests TLS {idx}.",
                "url": f"https://github.com/alex-emmanuel-martin-delacroix/plateforme-audit-secops-{idx}",
                "tags": ["docker", "devops", "soc", "python"],
            }
            for idx in range(1, 4)
        ]
        dense_path = self.data_dir / "dense.json"
        save_profile_payload(dense, path=dense_path)
        dense_cfg = load_profile(dense_path)

        minimal = build_example_profile_v2(
            preset_id="it_infra_cyber", cities=("lyon",), contracts=("stage", "job")
        )
        min_path = self.data_dir / "minimal.json"
        save_profile_payload(minimal, path=min_path)
        min_cfg = load_profile(min_path)

        cases = [
            ("stage", stage_offer, self.cfg, "Alex Martin"),
            ("alt", alt_offer, self.cfg, "Alex Martin"),
            ("dense", stage_offer, dense_cfg, "Alex-Emmanuel Martin-Delacroix"),
            ("job_min", job_offer, min_cfg, "Alex Martin"),
        ]
        for tpl in ("bicolonne_fr", "classique_fr", "moderne_ats", "academique_stage"):
            for case_name, offer, cfg_case, expected_name in cases:
                pdf_path = self.data_dir / f"matrix_{tpl}_{case_name}.pdf"
                meta = build_typst_cv_pdf(
                    offer,
                    pdf_path,
                    cfg=cfg_case,
                    get_preset_fn=get_preset,
                    default_start_date=DEFAULT_START_DATE,
                    default_end_date=DEFAULT_END_DATE,
                    default_weeks=DEFAULT_WEEKS,
                    template=tpl,
                    cv_overrides={"cv_title": "Candidat Ciblé Test"},
                    trusted_root=self.data_dir,
                )
                self.assertEqual(meta["pages"], 1, f"{tpl}/{case_name} pages != 1")
                self.assertEqual(count_pdf_pages(pdf_path), 1)
                ats = verify_ats_pdf(pdf_path, expected_name=expected_name)
                self.assertTrue(ats.ok, f"{tpl}/{case_name}: {ats.warnings}")

                fonts = _pdf_base_fonts(pdf_path)
                font_blob = " ".join(fonts)
                self.assertIn(
                    "SourceSans3", font_blob, f"SourceSans3 missing in {tpl}/{case_name}: {fonts}"
                )
                self.assertIn(
                    "SourceSerif4", font_blob, f"SourceSerif4 missing in {tpl}/{case_name}: {fonts}"
                )
                for forbidden_font in ("Libertinus", "OpenSans", "Caladea"):
                    self.assertNotIn(
                        forbidden_font,
                        font_blob,
                        f"Unexpected font {forbidden_font} in {tpl}/{case_name}: {fonts}",
                    )

                txt = extract_pdf_text(pdf_path)
                self.assertNotIn("Mots-clés ciblés", txt)
                self.assertIn("Candidat Ciblé Test", txt, f"cv_title missing in {tpl}/{case_name}")
                if case_name == "job_min":
                    self.assertNotIn("Parcours en cours", txt)
                    self.assertNotIn("Zone d'intervention", txt)
                    self.assertNotIn("Docker", txt)

    def test_letter_pdf_theming_and_single_page_autofit(self) -> None:
        long_para = (
            "Actuellement en Master 1 à Université Exemple Lyon, je m’intéresse de près aux "
            "architectures cloud reproductibles et à la sécurité des chaînes de déploiement. "
            "Vos projets autour de l’automatisation et du durcissement Linux rejoignent ce que "
            "j’ai approfondi lors de mes travaux pratiques et de mon stage précédent."
        )
        very_long_letter = "\n\n".join(
            [
                "Madame, Monsieur,",
                long_para,
                long_para,
                long_para,
                long_para,
                "Disponible de janvier à mai 2027 pour 16 semaines, je serais ravi d’échanger avec vous.",
                "Je vous prie d’agréer, Madame, Monsieur, mes salutations distinguées.",
            ]
        )
        for tpl in ("bicolonne_fr", "classique_fr", "moderne_ats", "academique_stage"):
            out_pdf = self.data_dir / f"letter_{tpl}.pdf"
            res = compile_letter_pdf_typst(
                out_pdf,
                candidate_name="Alex Martin",
                header_lines=["Lyon | 06 00 00 00 00 | alex.martin@example.org"],
                recipient="Helios Infrastructure",
                dateline="Lyon, le 2 décembre 2026",
                subject="Candidature au stage – DevSecOps & Cloud Linux – Helios Infrastructure",
                letter_text=very_long_letter,
                signature="Alex Martin",
                template=tpl,
                trusted_root=self.data_dir,
            )
            self.assertEqual(res["pages"], 1, f"Letter overflowed on {tpl}")
            self.assertEqual(count_pdf_pages(out_pdf), 1)
            fonts = _pdf_base_fonts(out_pdf)
            font_blob = " ".join(fonts)
            self.assertIn("SourceSans3", font_blob)
            self.assertIn("SourceSerif4", font_blob)
            for forbidden_font in ("Libertinus", "OpenSans", "Caladea"):
                self.assertNotIn(forbidden_font, font_blob)
            txt = extract_pdf_text(out_pdf)
            self.assertEqual(txt.lower().count("objet :"), 1)
            self.assertIn("Alex Martin", txt)

    def test_deterministic_letters_natural_non_redundant_and_isolated(self) -> None:
        src_stage = (
            "Rejoignez notre équipe plateforme à Lyon pour automatiser nos pipelines CI/CD.\n"
            "- Automatiser les déploiements Terraform et Ansible sur Linux\n"
            "- Mettre en place des contrôles de sécurité CI/CD"
        )
        stage_ltr = stage_body(
            self.cfg,
            "Alex Martin",
            "Helios Infrastructure",
            " à Lyon",
            "Stage DevSecOps & Cloud Linux (H/F)",
            extract_lines(src_stage),
            src_stage,
            mission_items=[
                "Automatiser les déploiements Terraform et Ansible sur Linux",
                "Mettre en place des contrôles de sécurité CI/CD",
            ],
            campaign="stage",
        )
        self.assertNotIn("notamment travaillé sur", stage_ltr)
        self.assertLessEqual(stage_ltr.lower().count("notamment"), 1)
        self.assertNotIn("mobile sur Lyon", stage_ltr)
        self.assertIn("mobile sur Paris", stage_ltr)

        stage_offer = SimpleNamespace(
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description=src_stage,
            missions="",
            profile="",
        )
        cv_payload, _ = build_cv_payload(
            stage_offer,
            self.cfg,
            get_preset,
            DEFAULT_START_DATE,
            DEFAULT_END_DATE,
            DEFAULT_WEEKS,
        )
        self.assertEqual(
            audit_letter_quality(stage_ltr, cv_payload=cv_payload, cv_mode="stage_alt"),
            [],
        )

        # Job non-IT with retail/caisse offer: no caisse+encaissement duplicate, no sysadmin bleed, clean grammar
        job_ltr = job_body(
            self.cfg,
            "Alex Martin",
            "Supermarché Exemple",
            " à Lyon",
            "Employé commercial polyvalent H/F",
            "Tenue de caisse, encaissement, mise en rayon, accueil client.",
        )
        self.assertNotIn("disponible Temps", job_ltr)
        self.assertNotIn("))", job_ltr)
        self.assertNotIn("l’encaissement", job_ltr)
        self.assertNotIn("Administrateur Systèmes", job_ltr)
        self.assertEqual(job_ltr.lower().count("respect des procédures"), 0)

    def test_pseudonymization_city_safe_and_chatgpt_bridge_cv_plus_letter(self) -> None:
        profile = build_example_profile_v2(cities=("lyon",), contracts=("stage",))
        profile["candidate"].update(
            {
                "name": "Alex Martin",
                "home": "Lyon",
                "mobility": "Lyon, Paris",
                "address": "14 rue des Lilas",
                "postal_code": "69003",
                "phone": "06 12 34 56 78",
                "email": "alex.martin@example.org",
            }
        )
        p_path = self.data_dir / "city-safe.json"
        save_profile_payload(profile, path=p_path)
        cfg_city = load_profile(p_path)
        pmap = build_pseudonym_map(cfg_city)
        self.assertNotIn("villes", pmap.masked_labels)
        masked = pseudonymize_text(
            "Rejoignez notre équipe à Lyon — 14 rue des Lilas, 69003 Lyon — 06 12 34 56 78",
            pmap,
        )
        self.assertIn("Lyon", masked)
        self.assertNotIn("14 rue des Lilas", masked)
        self.assertIn("[CANDIDAT_ADRESSE]", masked)
        self.assertNotIn("69003", masked)
        self.assertNotIn("06 12 34 56 78", masked)

        offer_id = "demo-stage-devsecops-lyon"
        offer = SimpleNamespace(
            id=offer_id,
            url="https://example.org/offres/stage-devsecops-lyon",
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Linux Docker Ansible à Lyon.",
            missions="- Automatiser le déploiement Linux\n- Renforcer la sécurité Docker",
            profile="Master 1 systèmes et sécurité.",
        )
        bridge = build_bridge_prompt(offer, self.cfg)
        self.assertIn("<<<CV_TITRE>>>", bridge["prompt"])
        self.assertIn("<<<LETTRE>>>", bridge["prompt"])
        self.assertIn("Lyon", bridge["prompt"])
        self.assertNotIn("Alex Martin", bridge["prompt"])
        self.assertNotIn("[CANDIDAT_ADRESSE]", bridge["prompt"])

        # Markdown-tolerant delimiter reply from ChatGPT / Le Chat / Claude
        md_reply = (
            "**<<<CV_TITRE>>>**\n"
            "Stagiaire DevSecOps Linux & Docker\n"
            "### <<<CV_ACCROCHE>>>\n"
            "Étudiant Master 1 spécialisé en automatisation Linux, Docker et sécurité CI/CD.\n"
            "<<<LETTRE>>>\n"
            "Madame, Monsieur,\n\n"
            "Votre équipe Helios Infrastructure automatise ses environnements Linux et Docker à Lyon. "
            "Chez [ENT_1], j’ai industrialisé le déploiement Ansible et le durcissement SSH.\n\n"
            "Disponible 16 semaines dès janvier 2027, je serais ravi d’échanger avec vous.\n\n"
            "Bien cordialement,\n"
            "<<<FIN>>>"
        )
        parsed_md = parse_and_verify_bridge_reply(md_reply, offer, self.cfg)
        self.assertTrue(parsed_md["cv_updated"])
        self.assertEqual(
            parsed_md["cv_overrides"]["cv_title"], "Stagiaire DevSecOps Linux & Docker"
        )
        self.assertIn("Rhône Cloud Services", parsed_md["letter"])

        # Legacy structured JSON reply pasted from ChatGPT -> still supported + rejects fake numbers
        chatgpt_json = json.dumps(
            {
                "cv_title": "Stagiaire DevSecOps Linux & Docker",
                "cv_summary": "Étudiant Master 1 spécialisé en automatisation Linux, Docker et sécurité CI/CD.",
                "experience_rewrites": [
                    {
                        "index": 0,
                        "bullets": [
                            "Déploiement automatisé de 12 VM Debian avec Ansible et Terraform.",
                            "Réduction de 99 % des incidents sur 500 serveurs critiques.",
                        ],
                    }
                ],
                "letter": (
                    "Madame, Monsieur,\n\n"
                    "Votre équipe Helios Infrastructure automatise ses environnements Linux et Docker à Lyon. "
                    "Mon passage chez [ENT_1] m’a confronté aux enjeux d’automatisation reproductible et de durcissement.\n\n"
                    "Disponible pour ce stage de 16 semaines dès janvier 2027, je serais ravi d’échanger avec vous.\n\n"
                    "Bien cordialement,"
                ),
            },
            ensure_ascii=False,
        )
        parsed = parse_and_verify_bridge_reply(f"```json\n{chatgpt_json}\n```", offer, self.cfg)
        self.assertTrue(parsed["cv_updated"])
        self.assertEqual(parsed["cv_overrides"]["cv_title"], "Stagiaire DevSecOps Linux & Docker")
        self.assertNotIn("500 serveurs", json.dumps(parsed["cv_overrides"]))
        self.assertIn("Rhône Cloud Services", parsed["letter"])

        applied = apply_offer_bridge_reply(
            self.svc, offer.id, f"```json\n{chatgpt_json}\n```", template="bicolonne_fr"
        )
        self.assertTrue(applied.cv_updated)
        self.assertTrue(applied.pdf_ready)
        cv_bytes, _ = self.svc.get_offer_cv_pdf(offer.id)
        cv_pdf = self.data_dir / "bridge_cv.pdf"
        cv_pdf.write_bytes(cv_bytes)
        self.assertIn("Stagiaire DevSecOps Linux & Docker", extract_pdf_text(cv_pdf))

        # Plain-text letter fallback still works
        plain_reply = (
            "Madame, Monsieur,\n\n"
            "Votre poste de stagiaire DevSecOps chez Helios Infrastructure correspond à mon parcours Master 1. "
            "Lors de ma formation, j’ai développé une pratique solide de Linux, Docker et de l’automatisation.\n\n"
            "Je suis disponible 16 semaines dès janvier 2027 et reste à votre disposition pour un entretien.\n\n"
            "Bien cordialement,"
        )
        applied_plain = apply_offer_bridge_reply(
            self.svc, offer.id, plain_reply, template="classique_fr"
        )
        self.assertFalse(applied_plain.cv_updated)
        self.assertTrue(applied_plain.pdf_ready)

        # Quality audit detects verbatim bullet copy & AI clichés
        cv_payload, _ = build_cv_payload(
            offer,
            self.cfg,
            get_preset,
            DEFAULT_START_DATE,
            DEFAULT_END_DATE,
            DEFAULT_WEEKS,
        )
        bad_warnings = audit_letter_quality(
            "C'est avec un vif intérêt que je postule. "
            "Automatisation du déploiement de 12 VM Linux Debian via Ansible et Terraform. "
            "J'ai aussi configuré Snowflake en production. "
            "Je suis notamment motivé et notamment rigoureux.",
            cv_payload=cv_payload,
            cv_mode="stage_alt",
            cfg=self.cfg,
        )
        self.assertTrue(any("générique" in w for w in bad_warnings))
        self.assertTrue(any("notamment" in w for w in bad_warnings))
        self.assertTrue(any("recopie mot pour mot" in w for w in bad_warnings))
        self.assertTrue(any("snowflake" in w.lower() for w in bad_warnings))

        ov_clean, ov_warns = validate_cv_overrides(
            {
                "cv_summary": "Profil orienté Snowflake et Splunk pour déploiements Linux.",
                "experience_rewrites": [
                    {
                        "index": 0,
                        "bullets": [
                            "Administration Snowflake et orchestration Ansible sur 12 VM Debian."
                        ],
                    }
                ],
            },
            cv_payload,
            pmap,
            offer,
            self.cfg,
        )
        self.assertNotIn("cv_summary", ov_clean)
        self.assertNotIn("experience_rewrites", ov_clean)
        self.assertTrue(any("compétence non vérifiée" in w for w in ov_warns))

    def test_conditional_two_pass_byok_vs_ollama_single_pass(self) -> None:
        offer = SimpleNamespace(
            id="demo-stage-devsecops-lyon",
            title="Stage DevSecOps & Cloud Linux (H/F)",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Linux Docker Ansible à Lyon.",
            missions="- Automatiser Linux",
            profile="Master 1 informatique.",
        )

        # Case 1 : BYOK cloud API executes Pass 1 (JSON CV without letter) then Pass 2 (free prose)
        save_runtime_settings(
            self.data_dir,
            {
                "ai_enabled": True,
                "ai_preset": "gemini_free",
                "ai_provider": "openai_compat",
                "ai_model": "gemini-2.5-flash",
                "ai_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                "ai_api_key": "demo-placeholder-token-1234",
            },
        )
        pass1_json = json.dumps(
            {
                "cv_title": "Stagiaire DevSecOps & Automatisation Linux",
                "cv_summary": "Master 1 cybersécurité orienté Linux, Ansible et conteneurs Docker.",
                "letter_angles": ["Expérience Ansible chez [ENT_1]"],
            },
            ensure_ascii=False,
        )
        pass2_letter = (
            "Madame, Monsieur,\n\n"
            "Votre infrastructure Linux et Docker chez Helios Infrastructure rejoint mes projets "
            "d'automatisation reproductible. Chez [ENT_1], j'ai déployé 12 VM Debian avec Ansible.\n\n"
            "Disponible 16 semaines dès janvier 2027, je serais ravi d'en discuter.\n\n"
            "Bien cordialement,"
        )
        calls: list[dict[str, object]] = []

        def fake_post(
            url: str, payload: dict[str, object], **_kw: object
        ) -> tuple[int, dict[str, object]]:
            calls.append({"url": url, "has_rf": "response_format" in payload})
            content = pass1_json if len(calls) == 1 else pass2_letter
            return 200, {"choices": [{"message": {"content": content}}]}

        with (
            patch.dict(os.environ, {"DISABLE_AI": "0", "STANDALONE_CAREER_MODE": "1"}),
            patch("career_copilot.ai.client.post_json", side_effect=fake_post),
        ):
            composed = compose_offer_with_ai(offer, self.cfg, "Brouillon", data_dir=self.data_dir)

        self.assertTrue(composed["ok"])
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0]["has_rf"])
        self.assertFalse(calls[1]["has_rf"])
        self.assertEqual(
            composed["cv_overrides"]["cv_title"], "Stagiaire DevSecOps & Automatisation Linux"
        )
        self.assertIn("Rhône Cloud Services", composed["letter"])

        # Case 2 : Local Ollama uses 1 single free-prose pass (no json_mode overhead)
        save_runtime_settings(
            self.data_dir,
            {
                "ai_enabled": True,
                "ai_preset": "ollama",
                "ai_provider": "ollama",
                "ai_model": "qwen2.5:3b",
                "ai_ollama_url": "http://127.0.0.1:11434",
            },
        )
        ollama_calls: list[dict[str, object]] = []

        def fake_ollama(_url: str, *, json: dict[str, object], **_kw: object) -> object:
            ollama_calls.append({"format": json.get("format")})
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"message": {"content": pass2_letter}},
            )

        with (
            patch.dict(os.environ, {"DISABLE_AI": "0", "STANDALONE_CAREER_MODE": "1"}),
            patch("career_copilot.ai.client.requests.post", side_effect=fake_ollama),
        ):
            composed_local = compose_offer_with_ai(
                offer, self.cfg, "Brouillon", data_dir=self.data_dir
            )

        self.assertTrue(composed_local["ok"])
        self.assertFalse(composed_local["cv_updated"])
        self.assertEqual(len(ollama_calls), 1)
        self.assertIsNone(ollama_calls[0]["format"])

    def test_preview_png_endpoint_cv_and_letter(self) -> None:
        token = "test-preview-token-00000000000000"
        app = create_app(
            data_dir=self.data_dir,
            profile_path=self.profile_path,
            token=token,
            enable_default_runners=False,
        )
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {token}"}

        for kind, tpl in (
            ("cv", "classique_fr"),
            ("cv", "bicolonne_fr"),
            ("letter", "classique_fr"),
        ):
            resp = client.get(
                f"/api/v1/offers/demo-stage-devsecops-lyon/kit/preview/{kind}?template={tpl}",
                headers=headers,
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            body = resp.json()
            self.assertTrue(body["ok"])
            self.assertEqual(body["kind"], kind)
            self.assertEqual(body["template"], tpl)
            self.assertEqual(body["pages"], 1)
            self.assertTrue(body["data_url"].startswith("data:image/png;base64,"))

        bad_resp = client.get(
            "/api/v1/offers/demo-stage-devsecops-lyon/kit/preview/docx",
            headers=headers,
        )
        self.assertEqual(bad_resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
