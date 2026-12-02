"""Wave 2 (v3.3) tests: Typst PDF templates, injection safety, pypdf ATS check, optional AI, demo CLI."""

from __future__ import annotations

import json
import os
import socket
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from career_copilot.ai import client as ai_client
from career_copilot.api.app import _resolve_bind_port, create_app
from career_copilot.cli import main as cli_main
from career_copilot.cv.ats_check import extract_pdf_text, verify_ats_pdf
from career_copilot.cv.typst_engine import (
    CV_TEMPLATES,
    build_typst_cv_pdf,
    compile_letter_pdf_typst,
)
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.profile.presets_catalog import get_preset


def _sample_offer(
    *, title: str = "Stage DevSecOps & Cloud Linux", company: str = "Helios Cloud"
) -> SimpleNamespace:
    return SimpleNamespace(
        id="offer-typst-1",
        url="https://example.org/offres/1",
        title=title,
        company=company,
        city="Lyon",
        contract="Stage",
        apply_mode="direct",
        description="Automatisation Python, Linux Debian, Docker, Kubernetes et CI/CD.",
        missions="Automatiser les déploiements\nDurcir les conteneurs",
        profile="Bac+4/5 systèmes ou cybersécurité.",
    )


class TypstEngineAndAtsTest(unittest.TestCase):
    def test_all_three_cv_templates_and_ats_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pfile = tdir / "candidate-profile.json"
            payload = build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",))
            save_profile_payload(payload, path=pfile)
            cfg = load_profile(pfile)
            offer = _sample_offer()

            for tpl_id in CV_TEMPLATES:
                dest_pdf = tdir / f"cv-{tpl_id}.pdf"
                res = build_typst_cv_pdf(
                    offer,
                    dest_pdf,
                    cfg=cfg,
                    get_preset_fn=get_preset,
                    default_start_date=date(2026, 4, 1),
                    default_end_date=date(2026, 9, 1),
                    default_weeks=20,
                    template=tpl_id,
                    trusted_root=tdir,
                )
                self.assertEqual(res["pages"], 1)
                self.assertEqual(res["template"], tpl_id)
                self.assertTrue(res["ats_check"]["ok"])
                self.assertGreaterEqual(res["ats_check"]["char_count"], 120)
                ats = verify_ats_pdf(
                    dest_pdf,
                    expected_name="Alex Martin",
                    expected_keywords=("Python", "Linux"),
                )
                self.assertTrue(ats.ok)
                self.assertTrue(ats.name_found)

    def test_typst_injection_renders_literally_without_code_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pfile = tdir / "candidate-profile.json"
            payload = build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",))
            payload["candidate"]["name"] = 'Alex Martin #read("/etc/passwd") #[evil]'
            save_profile_payload(payload, path=pfile)
            cfg = load_profile(pfile)
            offer = _sample_offer(title='Stage #import "@preview/hack:0.1.0" DevOps')

            dest_pdf = tdir / "cv-injection.pdf"
            res = build_typst_cv_pdf(
                offer,
                dest_pdf,
                cfg=cfg,
                get_preset_fn=get_preset,
                default_start_date=date(2026, 4, 1),
                default_end_date=date(2026, 9, 1),
                default_weeks=20,
                template="classique_fr",
                trusted_root=tdir,
            )
            extracted = extract_pdf_text(dest_pdf)
            self.assertEqual(res["pages"], 1)
            self.assertIn('#read("/etc/passwd")', extracted)
            self.assertNotIn("root:x:0:0", extracted)

    def test_overloaded_profile_triggers_compact_single_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            pfile = tdir / "candidate-profile.json"
            payload = build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",))
            payload["experiences"] = [
                {
                    "company": f"Entreprise Synthétique {i}",
                    "location": "Lyon",
                    "dates": "2025 – 2026",
                    "role": f"Ingénieur Infrastructure Linux & Sécurité {i}",
                    "tags": ["sysadmin", "devops", "linux"],
                    "bullets": [
                        f"Automatisation Ansible et Terraform de serveurs Debian critiques multi-zones avec tests d'intégration continue, durcissement avancé et validation sécurité complète ({i}.1).",
                        f"Déploiement Docker Compose et supervision Prometheus/Grafana détaillée avec tableau de bord haute disponibilité et alerting automatisé sur incidents d'infrastructure ({i}.2).",
                        f"Durcissement SSH, pare-feu UFW, segmentation VLAN multi-environnements et gestion quotidienne des sauvegardes chiffrées multi-sites vérifiées automatiquement ({i}.3).",
                        f"Rédaction complète de procédures d'exploitation documentées, rotation d'astreintes techniques hebdomadaires et accompagnement des utilisateurs finaux ({i}.4).",
                    ],
                }
                for i in range(6)
            ]
            payload["projects"] = [
                {
                    "name": f"Projet Plateforme {i}",
                    "summary": f"Architecture complète haute disponibilité Python, Docker, WireGuard et analyse de journaux automatisée multi-services avec validation continue ({i}).",
                    "url": f"https://github.com/alex-martin-example/proj-{i}",
                    "tags": ["devops", "soc"],
                }
                for i in range(5)
            ]
            payload["education"] = [
                {
                    "degree": "Master 1 Cybersécurité, Systèmes & Cloud",
                    "school": "Université Exemple Lyon",
                    "period": "2026 – 2027",
                    "details": "Spécialité architecture réseau, automatisation DevSecOps et supervision avancée.",
                },
                {
                    "degree": "BUT Informatique — Parcours Déploiement",
                    "school": "IUT Exemple Lyon",
                    "period": "2023 – 2026",
                    "details": "Projets systèmes Linux, bases de données, virtualisation et développement Python.",
                },
            ]
            save_profile_payload(payload, path=pfile)
            cfg = load_profile(pfile)
            offer = _sample_offer()

            dest_pdf = tdir / "cv-overloaded.pdf"
            res = build_typst_cv_pdf(
                offer,
                dest_pdf,
                cfg=cfg,
                get_preset_fn=get_preset,
                default_start_date=date(2026, 4, 1),
                default_end_date=date(2026, 9, 1),
                default_weeks=20,
                template="classique_fr",
                trusted_root=tdir,
            )
            self.assertEqual(res["pages"], 1)
            self.assertEqual(res["mode"], "compact")

    def test_letter_typst_compilation_produces_readable_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            dest_pdf = tdir / "lettre.pdf"
            res = compile_letter_pdf_typst(
                dest_pdf,
                candidate_name="Alex Martin",
                header_lines=["Lyon (69)", "alex.martin@example.org"],
                recipient="Helios Infrastructure",
                dateline="Lyon, le 1er décembre 2026",
                subject="Candidature stage DevSecOps",
                letter_text="Madame, Monsieur,\n\nMotivé par votre équipe Linux.\n\nCordialement,\nAlex Martin",
                trusted_root=tdir,
            )
            self.assertEqual(res["pages"], 1)
            extracted = extract_pdf_text(dest_pdf)
            self.assertIn("Candidature stage DevSecOps", extracted)
            self.assertIn("Helios Infrastructure", extracted)


class ApiTypstAndAiRoutesTest(unittest.TestCase):
    def test_templates_kit_generation_and_ai_status_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            profile_file = data_dir / "candidate-profile.json"
            save_profile_payload(
                build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",)),
                path=profile_file,
            )
            token = "c" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            imp_resp = client.post(
                "/api/v1/offers/import",
                json={
                    "title": "Stage Cloud DevSecOps",
                    "company": "RhoneOps",
                    "city": "Lyon",
                    "contract": "stage",
                    "text": "Stage 20 semaines Python Linux Docker Kubernetes à Lyon.",
                },
                headers=headers,
            )
            self.assertEqual(imp_resp.status_code, 201)
            offer_id = imp_resp.json()["offer"]["id"]

            tpl_resp = client.get("/api/v1/cv/templates", headers=headers)
            self.assertEqual(tpl_resp.status_code, 200)
            tpl_items = tpl_resp.json()["items"]
            self.assertEqual(len(tpl_items), 4)
            defaults = [t["id"] for t in tpl_items if t["default"]]
            self.assertEqual(defaults, ["classique_fr"])

            kit_resp = client.post(
                f"/api/v1/offers/{offer_id}/kit?template=moderne_ats",
                headers=headers,
            )
            self.assertEqual(kit_resp.status_code, 201)
            kit_json = kit_resp.json()
            self.assertTrue(kit_json["has_cv"])
            self.assertTrue(kit_json["has_letter"])

            dossiers = list((data_dir / "kits").rglob("dossier.json"))
            self.assertEqual(len(dossiers), 1)
            dossier_data = json.loads(dossiers[0].read_text(encoding="utf-8"))
            self.assertEqual(dossier_data["template"], "moderne_ats")
            self.assertTrue(dossier_data["ats_check"]["ok"])

            bad_resp = client.post(
                f"/api/v1/offers/{offer_id}/kit?template=inconnu",
                headers=headers,
            )
            self.assertEqual(bad_resp.status_code, 400)

            with mock.patch.dict(
                os.environ,
                {
                    "DISABLE_AI": "1",
                    "CAREER_COPILOT_AI_PROVIDER": "openai_compat",
                    "CAREER_COPILOT_AI_MODEL": "gpt-4o-mini",
                    "CAREER_COPILOT_AI_API_KEY": "dummy-test-credential-value",
                },
                clear=False,
            ):
                ai_resp = client.get("/api/v1/ai/status", headers=headers)
                self.assertEqual(ai_resp.status_code, 200)
                self.assertFalse(ai_resp.json()["enabled"])
                self.assertNotIn("dummy-test-credential", ai_resp.text)


class OptionalAiClientTest(unittest.TestCase):
    def test_disabled_by_default_zero_network(self) -> None:
        with (
            mock.patch.dict(os.environ, {"DISABLE_AI": "1"}, clear=False),
            mock.patch("career_copilot.ai.client.post_json") as post_mock,
            mock.patch("career_copilot.ai.client.requests.post") as req_mock,
        ):
            self.assertIsNone(ai_client.generate_text("sys", "user"))
            self.assertEqual(
                ai_client.polish_letter_draft(
                    "Brouillon original",
                    offer_title="Stage",
                    company="Acme",
                    offer_excerpt="Texte offre",
                    candidate_facts=["Fait 1"],
                ),
                "Brouillon original",
            )
            post_mock.assert_not_called()
            req_mock.assert_not_called()

    def test_ollama_rejects_non_loopback_and_supports_loopback(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "DISABLE_AI": "0",
                "CAREER_COPILOT_AI_PROVIDER": "ollama",
                "CAREER_COPILOT_AI_MODEL": "llama3.2:3b",
                "CAREER_COPILOT_OLLAMA_URL": "http://169.254.169.254:11434",
            },
            clear=False,
        ):
            self.assertIsNone(ai_client.generate_text("sys", "user"))

        fake_resp = mock.MagicMock(status_code=200)
        fake_resp.json.return_value = {"message": {"content": "Réponse Ollama locale"}}
        with (
            mock.patch.dict(
                os.environ,
                {
                    "DISABLE_AI": "0",
                    "CAREER_COPILOT_AI_PROVIDER": "ollama",
                    "CAREER_COPILOT_AI_MODEL": "llama3.2:3b",
                    "CAREER_COPILOT_OLLAMA_URL": "http://127.0.0.1:11434",
                },
                clear=False,
            ),
            mock.patch("career_copilot.ai.client.requests.post", return_value=fake_resp),
        ):
            self.assertEqual(ai_client.generate_text("sys", "user"), "Réponse Ollama locale")

    def test_openai_compat_anthropic_and_placeholder_fallback(self) -> None:
        with (
            mock.patch.dict(
                os.environ,
                {
                    "DISABLE_AI": "0",
                    "CAREER_COPILOT_AI_PROVIDER": "openai_compat",
                    "CAREER_COPILOT_AI_MODEL": "mistral-small-latest",
                    "CAREER_COPILOT_AI_API_KEY": "secret-key",
                    "CAREER_COPILOT_AI_BASE_URL": "https://api.mistral.ai/v1",
                },
                clear=False,
            ),
            mock.patch(
                "career_copilot.ai.client.post_json",
                return_value=(200, {"choices": [{"message": {"content": "Texte valide " * 20}}]}),
            ),
        ):
            polished = ai_client.polish_letter_draft(
                "Brouillon",
                offer_title="Stage",
                company="Acme",
                offer_excerpt="Linux",
                candidate_facts=["Python"],
            )
            self.assertIn("Texte valide", polished)

        with (
            mock.patch.dict(
                os.environ,
                {
                    "DISABLE_AI": "0",
                    "CAREER_COPILOT_AI_PROVIDER": "anthropic",
                    "CAREER_COPILOT_AI_MODEL": "claude-3-5-haiku-latest",
                    "CAREER_COPILOT_AI_API_KEY": "ant-key",
                },
                clear=False,
            ),
            mock.patch(
                "career_copilot.ai.client.post_json",
                return_value=(
                    200,
                    {"content": [{"type": "text", "text": "[TODO] Texte à compléter " * 15}]},
                ),
            ),
        ):
            self.assertEqual(
                ai_client.polish_letter_draft(
                    "Brouillon sûr",
                    offer_title="Stage",
                    company="Acme",
                    offer_excerpt="Linux",
                    candidate_facts=["Python"],
                ),
                "Brouillon sûr",
            )


class DemoCliTest(unittest.TestCase):
    def test_demo_seed_only_creates_eight_offers_and_two_kits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "demo-space"
            rc = cli_main(["--data-dir", str(data_dir), "demo", "--seed-only"])
            self.assertEqual(rc, 0)
            self.assertTrue((data_dir / "candidate-profile.json").is_file())
            self.assertTrue((data_dir / "career-copilot.db").is_file())
            cvs = list((data_dir / "kits").rglob("CV-*.pdf"))
            letters = list((data_dir / "kits").rglob("Lettre-*.pdf"))
            self.assertEqual(len(cvs), 2)
            self.assertEqual(len(letters), 2)
            for cv in cvs:
                self.assertTrue(verify_ats_pdf(cv, expected_name="Alex Martin").ok)

    def test_resolve_bind_port_handles_occupied_port(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen(1)
            busy_port = int(occupied.getsockname()[1])
            with self.assertRaises(SystemExit) as ctx:
                _resolve_bind_port("127.0.0.1", busy_port, auto_port=False)
            self.assertIn(str(busy_port), str(ctx.exception))
            fallback_port = _resolve_bind_port("127.0.0.1", busy_port, auto_port=True)
            self.assertGreater(fallback_port, busy_port)
