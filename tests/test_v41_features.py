"""v4.1 feature tests: setup experiences/projects & zone radii, RGPD export/purge, bookmarklet."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, save_profile_payload


class V41FeaturesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.token = "v41-test-token-" + ("x" * 32)
        self.headers = {"Authorization": f"Bearer {self.token}"}
        save_profile_payload(
            build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",)),
            path=self.data_dir / "candidate-profile.json",
        )
        self.app = create_app(data_dir=self.data_dir, token=self.token)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_setup_roundtrips_experiences_projects_and_zone_km(self) -> None:
        put_res = self.client.put(
            "/api/v1/setup",
            json={
                "zones": [{"name": "Lyon", "lat": 45.764, "lon": 4.8357, "km": 42}],
                "experiences": [
                    {
                        "company": "HeliosSec SAS",
                        "location": "Lyon",
                        "dates": "2026",
                        "role": "Analyste SOC Junior",
                        "bullets": ["Déploiement Wazuh et durcissement Linux Debian."],
                        "tags": ["soc", "linux"],
                    }
                ],
                "projects": [
                    {
                        "name": "VaultAudit CLI",
                        "summary": "Audit TLS et pare-feu automatisé en Python.",
                        "url": "https://github.com/alex-martin-example/vault-audit",
                        "tags": ["python", "soc"],
                    }
                ],
            },
            headers=self.headers,
        )
        self.assertEqual(put_res.status_code, 200)
        body = put_res.json()
        self.assertEqual(body["zones"][0]["km"], 42)
        self.assertEqual(body["experiences"][0]["company"], "HeliosSec SAS")
        self.assertEqual(body["projects"][0]["name"], "VaultAudit CLI")

        imp = self.client.post(
            "/api/v1/offers/import",
            json={
                "title": "Stage Analyste SOC Linux",
                "company": "Lyra Cyber",
                "city": "Lyon",
                "contract": "stage",
                "text": "Stage Linux Wazuh Python à Lyon.",
            },
            headers=self.headers,
        )
        self.assertEqual(imp.status_code, 201)
        oid = imp.json()["offer"]["id"]

        kit = self.client.post(f"/api/v1/offers/{oid}/kit", headers=self.headers)
        self.assertEqual(kit.status_code, 201)
        # Sans CV déposé dans le coffre, /cv.pdf retourne 404 cv_not_uploaded
        missing_pdf = self.client.get(f"/api/v1/offers/{oid}/cv.pdf", headers=self.headers)
        self.assertEqual(missing_pdf.status_code, 404)

        # Dépôt d'un CV PDF dans le coffre stage puis récupération via l'offre
        writer = PdfWriter()
        writer.add_blank_page(width=595, height=842)
        buf = io.BytesIO()
        writer.write(buf)
        raw_pdf = buf.getvalue()
        up = self.client.put(
            "/api/v1/cvs/stage",
            json={
                "filename": "CV-Alex-Stage.pdf",
                "pdf_base64": base64.b64encode(raw_pdf).decode("ascii"),
                "auto_fill_profile": False,
            },
            headers=self.headers,
        )
        self.assertEqual(up.status_code, 200, up.text)

        pdf_res = self.client.get(f"/api/v1/offers/{oid}/cv.pdf", headers=self.headers)
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(len(PdfReader(io.BytesIO(pdf_res.content)).pages), 1)
        letter_res = self.client.get(f"/api/v1/offers/{oid}/letter.pdf", headers=self.headers)
        self.assertEqual(letter_res.status_code, 200)
        self.assertEqual(len(PdfReader(io.BytesIO(letter_res.content)).pages), 1)

    def test_rgpd_export_and_purge_require_confirmation(self) -> None:
        self.client.post(
            "/api/v1/offers/import",
            json={
                "title": "Stage DevOps",
                "company": "DemoCorp",
                "city": "Lyon",
                "contract": "stage",
                "text": "Docker Linux Python.",
            },
            headers=self.headers,
        )

        exp = self.client.get("/api/v1/rgpd/export", headers=self.headers)
        self.assertEqual(exp.status_code, 200)
        exp_data = exp.json()
        self.assertTrue(exp_data["ok"])
        self.assertIsNotNone(exp_data["profile"])
        self.assertEqual(exp_data["offers_count"], 1)

        bad_purge = self.client.post(
            "/api/v1/rgpd/purge",
            json={"confirm": "NON"},
            headers=self.headers,
        )
        self.assertEqual(bad_purge.status_code, 422)

        ok_purge = self.client.post(
            "/api/v1/rgpd/purge",
            json={"confirm": "SUPPRIMER"},
            headers=self.headers,
        )
        self.assertEqual(ok_purge.status_code, 200)
        self.assertTrue(ok_purge.json()["ok"])
        self.assertFalse((self.data_dir / "candidate-profile.json").exists())

        after = self.client.get("/api/v1/setup", headers=self.headers)
        self.assertEqual(after.status_code, 200)
        self.assertFalse(after.json()["configured"])

    def test_bookmarklet_allows_loopback_and_rejects_external_origin(self) -> None:
        ok = self.client.get(
            "/api/v1/bookmarklet?origin=http://127.0.0.1:8888",
            headers=self.headers,
        )
        self.assertEqual(ok.status_code, 200)
        code = ok.json()["code"]
        self.assertIn("http://127.0.0.1:8888/#import=", code)

        bad = self.client.get(
            "/api/v1/bookmarklet?origin=https://evil.example",
            headers=self.headers,
        )
        self.assertEqual(bad.status_code, 400)
