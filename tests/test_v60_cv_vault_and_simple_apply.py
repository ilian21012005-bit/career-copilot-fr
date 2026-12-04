"""Comprehensive tests for v6.0: uploaded PDF CV vault, 1-click offer copy prompt, & letter-only AI."""

from __future__ import annotations

import base64
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfReader

from career_copilot.ai import compose_offer_with_ai
from career_copilot.ai import test_ai_connection as ping_ai_connection
from career_copilot.ai.client import AiCallResult
from career_copilot.api.app import create_app
from career_copilot.cv_vault import (
    delete_uploaded_cv,
    list_uploaded_cvs,
    read_cv_text_for_offer,
    resolve_cv_for_offer,
    resolve_offer_cv_category,
    save_uploaded_cv,
)
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.pdf_render import (
    compile_letter_pdf_typst,
    count_pdf_pages,
    render_letter_preview_png,
)
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.runtime_settings import save_runtime_settings
from career_copilot.sources.rgpd import purge_rgpd_data
from career_copilot.store import DatabaseHandle


def _make_sample_pdf_bytes(tmp_dir: Path, title: str, body: str) -> bytes:
    pdf_path = tmp_dir / f"sample-{abs(hash(title)) % 100000}.pdf"
    compile_letter_pdf_typst(
        pdf_path,
        candidate_name="Alex Martin",
        header_lines=["Lyon (69) | 06 12 34 56 78 | alex.martin@example.org"],
        recipient=title,
        dateline="Lyon",
        subject=title,
        letter_text=body,
        signature="Alex Martin",
        trusted_root=tmp_dir,
    )
    return pdf_path.read_bytes()


def _pdf_fonts(pdf_path: Path) -> set[str]:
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


class CvVaultAndSimpleApplyTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.profile_path = self.data_dir / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(
                preset_id="it_infra_cyber",
                cities=("lyon", "paris"),
                contracts=("stage", "alternance", "job"),
            ),
            path=self.profile_path,
        )
        self.stage_pdf = _make_sample_pdf_bytes(
            self.data_dir,
            "CV Stage DevSecOps",
            (
                "Alex Martin — Master 1 Cybersécurité & Cloud.\n\n"
                "Expériences : Stage Linux, Docker, Ansible, Terraform, Python, GitLab CI, Wazuh.\n\n"
                "Projets : Homelab WireGuard, audit TLS automatisé, sécurité réseau VLAN."
            ),
        )
        self.job_pdf = _make_sample_pdf_bytes(
            self.data_dir,
            "CV Job Etudiant Commerce",
            (
                "Alex Martin — Étudiant disponible jeudis après-midi et samedis.\n\n"
                "Expériences : Vendeur polyvalent en magasin, tenue de caisse, accueil client, "
                "mise en rayon et gestion d'inventaires."
            ),
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cv_vault_upload_security_category_resolution_and_rgpd_purge(self) -> None:
        # Reject invalid magic bytes & invalid category
        with self.assertRaises(ValueError):
            save_uploaded_cv(self.data_dir, "stage", pdf_bytes=b"NOT_A_PDF")
        with self.assertRaises(ValueError):
            save_uploaded_cv(self.data_dir, "invalid_cat", pdf_bytes=self.stage_pdf)
        with self.assertRaises(ValueError):
            save_uploaded_cv(self.data_dir, "stage", pdf_bytes=b"%PDF-" + b"0" * (5 * 1024 * 1024))

        # Upload stage CV -> 0600 permissions + readable text
        saved = save_uploaded_cv(
            self.data_dir,
            "stage",
            pdf_bytes=self.stage_pdf,
            filename="Mon CV Stage 2027.pdf",
            auto_fill_profile=False,
        )
        self.assertTrue(saved["uploaded"])
        self.assertEqual(saved["pages"], 1)
        self.assertTrue(saved["text_readable"])
        stage_file = self.data_dir / "cvs" / f"{saved['id']}.pdf"
        self.assertTrue(stage_file.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(stage_file.stat().st_mode), 0o600)

        # Sole CV serves as fallback for alternance & job offers until specific ones are uploaded
        alt_offer = SimpleNamespace(
            title="Alternance SOC", contract="Alternance", apply_mode="direct"
        )
        job_offer = SimpleNamespace(
            title="Vendeur samedi", contract="job_etudiant", apply_mode="direct"
        )
        self.assertEqual(resolve_offer_cv_category(alt_offer), "alternance")
        self.assertEqual(resolve_offer_cv_category(job_offer), "job")
        resolved_fallback = resolve_cv_for_offer(self.data_dir, job_offer)
        self.assertIsNotNone(resolved_fallback)
        assert resolved_fallback is not None
        self.assertEqual(resolved_fallback[0], "stage")

        # Uploading a job CV makes job offers resolve directly to job.pdf
        save_uploaded_cv(
            self.data_dir,
            "job",
            pdf_bytes=self.job_pdf,
            filename="CV-Job.pdf",
            auto_fill_profile=False,
        )
        resolved_job = resolve_cv_for_offer(self.data_dir, job_offer)
        assert resolved_job is not None
        self.assertEqual(resolved_job[0], "job")
        self.assertIn("accueil client", read_cv_text_for_offer(self.data_dir, job_offer).lower())

        # Delete & re-list
        self.assertTrue(delete_uploaded_cv(self.data_dir, "job"))
        slots = {s["category"]: s for s in list_uploaded_cvs(self.data_dir)}
        self.assertTrue(slots["stage"]["uploaded"])
        self.assertFalse(slots["job"]["uploaded"])

        # RGPD Art. 17 purge removes cvs/ completely
        handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db", data_dir=self.data_dir
        )
        handle.init()
        purge_res = purge_rgpd_data(handle, profile_path=self.profile_path)
        self.assertIn("cvs", purge_res["removed"])
        self.assertFalse((self.data_dir / "cvs").exists())

    def test_api_cv_vault_routes_offer_cv_download_and_copy_prompt(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        token = "v60-test-token-" + ("z" * 24)
        headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}

        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                # Upload custom job CV via PUT /api/v1/cvs/job
                up = client.put(
                    "/api/v1/cvs/job",
                    headers=headers,
                    json={
                        "pdf_base64": base64.b64encode(self.job_pdf).decode("ascii"),
                        "filename": "CV-Alex-Job.pdf",
                        "auto_fill_profile": True,
                    },
                )
                self.assertEqual(up.status_code, 200, up.text)
                self.assertTrue(up.json()["ok"])

                listed = client.get("/api/v1/cvs", headers=headers)
                self.assertEqual(listed.status_code, 200)
                self.assertTrue(listed.json()["any_uploaded"])
                by_cat = {i["category"]: i for i in listed.json()["items"]}
                self.assertTrue(by_cat["stage"]["uploaded"])
                self.assertTrue(by_cat["job"]["uploaded"])

                # Offer CV download serves the exact matching uploaded PDF
                job_pdf_resp = client.get(
                    "/api/v1/offers/demo-job-mediatheque-lyon/cv.pdf", headers=headers
                )
                self.assertEqual(job_pdf_resp.status_code, 200)
                self.assertEqual(job_pdf_resp.content, self.job_pdf)

                # Explicit category override serves stage PDF on a job offer
                override_resp = client.get(
                    "/api/v1/offers/demo-job-mediatheque-lyon/cv.pdf?category=stage",
                    headers=headers,
                )
                self.assertEqual(override_resp.status_code, 200)
                self.assertNotEqual(override_resp.content, self.job_pdf)

                # 1-click Copy Offer + Prompt endpoint (zero PII, clean offer, 4 quick links)
                cp = client.get(
                    "/api/v1/offers/demo-stage-devsecops-lyon/copy-prompt", headers=headers
                )
                self.assertEqual(cp.status_code, 200, cp.text)
                cp_data = cp.json()
                self.assertEqual(cp_data["category"], "stage")
                self.assertTrue(cp_data["has_uploaded_cv"])
                self.assertEqual(len(cp_data["quick_links"]), 4)
                self.assertIn("Helios Infrastructure", cp_data["prompt"])
                self.assertNotIn("alex.martin@example.org", cp_data["prompt"])

                # Letter PNG preview renders cleanly
                prev = client.get(
                    "/api/v1/offers/demo-stage-devsecops-lyon/kit/preview/letter",
                    headers=headers,
                )
                self.assertEqual(prev.status_code, 200)
                self.assertTrue(prev.json()["data_url"].startswith("data:image/png;base64,"))

    def test_letter_typst_autofit_embedded_fonts_and_letter_only_ai(self) -> None:
        long_para = (
            "Actuellement en Master 1 à Université Exemple Lyon, je m'intéresse aux "
            "infrastructures Linux automatisées et à la sécurité des chaînes CI/CD."
        )
        long_letter = "\n\n".join(
            ["Madame, Monsieur,", *(long_para for _ in range(5)), "Cordialement,"]
        )
        out_pdf = self.data_dir / "letter_autofit.pdf"
        res = compile_letter_pdf_typst(
            out_pdf,
            candidate_name="Alex Martin",
            header_lines=["Lyon | 06 12 34 56 78 | alex.martin@example.org"],
            recipient="Helios Infrastructure",
            dateline="Lyon, le 3 décembre 2026",
            subject="Candidature stage DevSecOps",
            letter_text=long_letter,
            signature="Alex Martin",
            trusted_root=self.data_dir,
        )
        self.assertEqual(res["pages"], 1)
        self.assertEqual(count_pdf_pages(out_pdf), 1)
        fonts = " ".join(_pdf_fonts(out_pdf))
        self.assertIn("SourceSans3", fonts)
        self.assertIn("SourceSerif4", fonts)
        png_bytes, png_pages = render_letter_preview_png(
            candidate_name="Alex Martin",
            header_lines=["Lyon | alex.martin@example.org"],
            recipient="Helios Infrastructure",
            dateline="Lyon, le 3 décembre 2026",
            subject="Candidature stage DevSecOps",
            letter_text="Madame, Monsieur,\n\nTest lettre.\n\nBien cordialement,",
        )
        self.assertEqual(png_pages, 1)
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))

        # Letter-only AI composer grounds on uploaded CV text & warns on DISABLE_AI=1
        cfg = load_profile(self.profile_path)
        offer = SimpleNamespace(
            title="Stage DevSecOps Linux",
            company="Helios Infrastructure",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Linux Docker Ansible CI/CD.",
            missions="Automatiser Linux",
            profile="Master 1",
        )
        save_runtime_settings(
            self.data_dir,
            {
                "ai_enabled": True,
                "ai_preset": "groq_free",
                "ai_provider": "openai_compat",
                "ai_model": "llama-3.3-70b-versatile",
                "ai_base_url": "https://api.groq.com/openai/v1",
                "ai_api_key": "demo-placeholder-key-1234",
            },
        )
        ai_letter = (
            "Madame, Monsieur,\n\n"
            "Votre équipe Helios Infrastructure automatise ses environnements Linux et Docker. "
            "Mon CV détaille mon déploiement Ansible et mon homelab WireGuard/Wazuh.\n\n"
            "Disponible dès janvier 2027, je serais ravi d'échanger avec vous.\n\n"
            "Bien cordialement,"
        )
        with (
            patch.dict(os.environ, {"DISABLE_AI": "0"}, clear=False),
            patch(
                "career_copilot.ai.client.post_json",
                return_value=(200, {"choices": [{"message": {"content": ai_letter}}]}),
            ),
        ):
            composed = compose_offer_with_ai(
                offer,
                cfg,
                "Brouillon",
                data_dir=self.data_dir,
                cv_text="Homelab WireGuard Wazuh Ansible Docker Linux",
            )
        self.assertTrue(composed["ok"])
        self.assertIn("WireGuard", composed["letter"])

        with (
            patch.dict(os.environ, {"DISABLE_AI": "1"}, clear=False),
            patch(
                "career_copilot.ai.connection.list_available_models",
                return_value=["llama-3.3-70b-versatile"],
            ),
            patch(
                "career_copilot.ai.connection._invoke_once",
                return_value=AiCallResult(ok=True, text="OK", model_used="llama-3.3-70b-versatile"),
            ),
        ):
            ping = ping_ai_connection(data_dir=self.data_dir)
        self.assertTrue(ping["ok"])
        self.assertIn("DISABLE_AI=1", ping["detail"])


if __name__ == "__main__":
    unittest.main()
