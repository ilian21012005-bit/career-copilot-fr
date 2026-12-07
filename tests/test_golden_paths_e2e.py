"""Executable golden-path registry and 7 seeded-workspace end-to-end tests."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.api.daily_runner import build_subprocess_daily_runner
from career_copilot.api.runs_service import SubprocessTracker
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.pdf_render import compile_letter_pdf_typst
from career_copilot.profile import build_example_profile_v2
from career_copilot.store import applications as apps_store
from career_copilot.store import offers as offers_store
from career_copilot.store import plan as plan_store

GOLDEN_PATHS: tuple[dict[str, Any], ...] = (
    {
        "id": "gp1_auth_setup",
        "title": "Bootstrap #code, auth locale, profil v2 & rescore",
        "entry_points": (
            "GET /healthz",
            "POST /api/v1/auth/exchange",
            "GET /api/v1/setup",
            "PUT /api/v1/setup",
            "GET /api/v1/status",
            "GET /api/v1/copilot/profile",
        ),
        "owners": (
            "src/career_copilot/api/app.py",
            "src/career_copilot/api/auth.py",
            "src/career_copilot/api/service.py",
            "src/career_copilot/profile/validation.py",
            "src/career_copilot/scoring/rescore.py",
        ),
        "e2e_test": "test_gp1_auth_bootstrap_and_setup_rescore",
    },
    {
        "id": "gp2_discovery_import_dedup_search",
        "title": "Import 1-clic anti-SSRF, déduplication ATS, scoring & FTS5",
        "entry_points": (
            "POST /api/v1/offers/import",
            "POST /api/v1/offers/rescore",
            "GET /api/v1/offers",
            "GET /api/v1/sources/discovered-ats",
            "GET /api/v1/geo/cities",
            "GET /api/v1/rome/search",
        ),
        "owners": (
            "src/career_copilot/sources/importer.py",
            "src/career_copilot/sources/common.py",
            "src/career_copilot/store/offers_dedup.py",
            "src/career_copilot/store/offers_search.py",
            "src/career_copilot/scoring/tracks.py",
            "src/career_copilot/net/public_network.py",
        ),
        "e2e_test": "test_gp2_discovery_import_dedup_scoring_and_fts5",
    },
    {
        "id": "gp3_cv_vault",
        "title": "Coffre CV PDF 0600, CRUD multi-CV, aperçus & auto-fill",
        "entry_points": (
            "POST /api/v1/cvs",
            "GET /api/v1/cvs",
            "PATCH /api/v1/cvs/item/{cv_id}",
            "GET /api/v1/cvs/item/{cv_id}.pdf",
            "GET /api/v1/cvs/item/{cv_id}/preview",
            "GET /api/v1/cvs/{category}.pdf",
            "DELETE /api/v1/cvs/item/{cv_id}",
        ),
        "owners": (
            "src/career_copilot/cv_vault.py",
            "src/career_copilot/cv_vault_store.py",
            "src/career_copilot/cv_vault_pdf.py",
            "src/career_copilot/api/routes_cvs.py",
        ),
        "e2e_test": "test_gp3_cv_vault_crud_preview_and_autofill_rescore",
    },
    {
        "id": "gp4_kit_bridge_ai_interview",
        "title": "Kit Typst 1 page, Prompt Bridge, AI enhance & brief entretien",
        "entry_points": (
            "POST /api/v1/offers/{offer_id}/kit",
            "GET /api/v1/offers/{offer_id}/dossier",
            "GET /api/v1/offers/{offer_id}/copy-prompt",
            "POST /api/v1/offers/{offer_id}/ai/bridge-apply",
            "POST /api/v1/offers/{offer_id}/ai/enhance",
            "PUT /api/v1/offers/{offer_id}/letter",
            "GET /api/v1/offers/{offer_id}/letter.pdf",
            "GET /api/v1/interview-prep/{offer_id}",
        ),
        "owners": (
            "src/career_copilot/api/kit_generator.py",
            "src/career_copilot/api/ai_service.py",
            "src/career_copilot/ai/bridge.py",
            "src/career_copilot/letters/storage.py",
            "src/career_copilot/interview/storage.py",
        ),
        "e2e_test": "test_gp4_kit_bridge_ai_enhance_letter_pdf_and_interview",
    },
    {
        "id": "gp5_offer_app_plan_withdrawal",
        "title": "Cycle Offre <-> Candidature <-> Plan <-> Relances <-> Retrait",
        "entry_points": (
            "PATCH /api/v1/offers/{offer_id}/status",
            "POST /api/v1/applications/manual",
            "DELETE /api/v1/applications/manual/{offer_id}",
            "GET /api/v1/followups",
            "POST /api/v1/followups/{offer_id}/ack",
            "GET /api/v1/analytics",
            "GET /api/v1/quality/summary",
        ),
        "owners": (
            "src/career_copilot/store/offers.py",
            "src/career_copilot/store/applications.py",
            "src/career_copilot/store/submissions.py",
            "src/career_copilot/store/plan.py",
            "src/career_copilot/api/applications_service.py",
        ),
        "e2e_test": "test_gp5_offer_application_plan_followup_withdrawal_lifecycle",
    },
    {
        "id": "gp6_daily_run_radar_mcp",
        "title": "Cycle quotidien sous-processus borné, Radar & serveur MCP stdio",
        "entry_points": (
            "POST /api/v1/runs/daily",
            "GET /api/v1/runs",
            "GET /api/v1/runs/{run_id}",
            "POST /api/v1/radar/tick",
            "career-copilot-mcp (stdio)",
        ),
        "owners": (
            "src/career_copilot/api/runs_service.py",
            "src/career_copilot/api/daily_runner.py",
            "src/career_copilot/api/radar.py",
            "src/career_copilot/mcp_stdio.py",
        ),
        "e2e_test": "test_gp6_bounded_daily_run_subprocess_radar_and_mcp_stdio",
    },
    {
        "id": "gp7_rgpd_export_purge",
        "title": "Portabilité RGPD Art. 20, effacement Art. 17 & réutilisation",
        "entry_points": (
            "GET /api/v1/rgpd/export",
            "POST /api/v1/rgpd/purge",
        ),
        "owners": (
            "src/career_copilot/sources/rgpd.py",
            "src/career_copilot/api/discovery_service.py",
            "src/career_copilot/api/routes_discovery.py",
        ),
        "e2e_test": "test_gp7_rgpd_export_purge_zero_residue_and_reuse",
    },
)


def _make_sample_pdf(tmp_dir: Path, name: str, body: str) -> bytes:
    out_path = tmp_dir / name
    compile_letter_pdf_typst(
        out_path,
        candidate_name="Alex Martin",
        header_lines=["Lyon (69) | alex.martin@example.org | 06 00 00 00 00"],
        recipient="Recrutement",
        dateline="Lyon",
        subject="Curriculum Vitae",
        letter_text=body,
        signature="Alex Martin",
        trusted_root=tmp_dir,
    )
    return out_path.read_bytes()


class GoldenPathsE2ETest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.token = "golden-path-e2e-synthetic-token-01234567"
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_gp1_auth_bootstrap_and_setup_rescore(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        hz = client.get("/healthz")
        self.assertEqual(hz.status_code, 200)
        self.assertEqual(hz.json()["status"], "ok")
        self.assertIn("content-security-policy", {k.lower() for k in hz.headers})

        # Unauthenticated API call rejected
        self.assertEqual(client.get("/api/v1/status").status_code, 401)

        # Single-use bootstrap code exchange (+ replay blocked + cross-origin blocked)
        code = app.state.bootstrap_codes.mint_code()
        cross = client.post(
            "/api/v1/auth/exchange",
            json={"code": code},
            headers={"Origin": "https://evil.example.org"},
        )
        self.assertEqual(cross.status_code, 403)

        exchanged = client.post("/api/v1/auth/exchange", json={"code": code})
        self.assertEqual(exchanged.status_code, 200)
        bearer = exchanged.json()["token"]
        self.assertEqual(bearer, self.token)

        replay = client.post("/api/v1/auth/exchange", json={"code": code})
        self.assertEqual(replay.status_code, 401)

        auth_h = {"Authorization": f"Bearer {bearer}"}
        setup_before = client.get("/api/v1/setup", headers=auth_h)
        self.assertEqual(setup_before.status_code, 200)
        self.assertTrue(setup_before.json()["configured"])

        # Updating setup triggers rescore on seeded offers and updates copilot profile
        updated_profile = build_example_profile_v2(cities=("bordeaux",))
        updated_profile["candidate"]["name"] = "Camille Laurent"
        updated_profile["candidate"]["email"] = "camille.laurent@example.org"
        put_setup = client.put("/api/v1/setup", headers=auth_h, json=updated_profile)
        self.assertEqual(put_setup.status_code, 200)

        st_after = client.get("/api/v1/status", headers=auth_h).json()
        self.assertEqual(st_after["candidate_name"], "Camille Laurent")
        copilot = client.get("/api/v1/copilot/profile", headers=auth_h).json()
        self.assertEqual(copilot["full_name"], "Camille Laurent")
        # Lyon seeded offer was rescored after switching zone to Bordeaux
        lyon_offer = client.get("/api/v1/offers/demo-stage-devsecops-lyon", headers=auth_h).json()
        self.assertEqual(lyon_offer["location_status"], "out_zone")

    def test_gp2_discovery_import_dedup_scoring_and_fts5(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        # SSRF private URL blocked cleanly (400)
        ssrf = client.post(
            "/api/v1/offers/import",
            headers=self.headers,
            json={"url": "http://127.0.0.1:8765/internal", "fetch_remote": True},
        )
        self.assertEqual(ssrf.status_code, 400)

        # Remote JSON-LD import + ATS discovery + dedup on canonicalized URL
        html_doc = (
            b'<html><head><script type="application/ld+json">'
            b'{"@type":"JobPosting","title":"Stage Kubernetes & Linux (H/F)",'
            b'"hiringOrganization":{"name":"CloudNord SAS"},'
            b'"jobLocation":{"address":{"addressLocality":"Lyon","postalCode":"69002"}},'
            b'"employmentType":"INTERN",'
            b'"description":"Stage 16 semaines Linux Docker Ansible Kubernetes CI/CD."}'
            b"</script></head><body></body></html>"
        )

        with patch(
            "career_copilot.sources.importer.public_network.fetch",
            return_value=(200, html_doc),
        ):
            imp1 = client.post(
                "/api/v1/offers/import",
                headers=self.headers,
                json={
                    "url": "https://boards.eu.greenhouse.io/cloudnord/jobs/777?utm_source=demo",
                    "fetch_remote": True,
                },
            )
        self.assertEqual(imp1.status_code, 201)
        oid1 = imp1.json()["offer"]["id"]

        # Re-importing same ATS URL with different tracking params deduplicates cleanly
        imp2 = client.post(
            "/api/v1/offers/import",
            headers=self.headers,
            json={
                "url": "https://boards.eu.greenhouse.io/cloudnord/jobs/777?utm_medium=email",
                "title": "Stage Kubernetes & Linux (H/F)",
                "company": "CloudNord SAS",
                "city": "Lyon",
                "text": "Stage 16 semaines Linux Docker Ansible Kubernetes CI/CD.",
                "fetch_remote": False,
            },
        )
        self.assertEqual(imp2.status_code, 201)
        self.assertEqual(imp2.json()["offer"]["id"], oid1)

        ats = client.get("/api/v1/sources/discovered-ats", headers=self.headers).json()
        self.assertTrue(any(it["slug"] == "cloudnord" for it in ats["items"]))

        # Rescore + FTS5 + multi-status + track + geo + ROME offline search
        rescore = client.post("/api/v1/offers/rescore", headers=self.headers)
        self.assertEqual(rescore.status_code, 200)
        self.assertGreaterEqual(rescore.json()["total_offers"], 8)

        fts = client.get(
            "/api/v1/offers?q=Kubernetes&track=stage&status=new,prepared&sort=priority&limit=5&offset=0",
            headers=self.headers,
        )
        self.assertEqual(fts.status_code, 200)
        self.assertTrue(any(o["id"] == oid1 for o in fts.json()["items"]))

        cities = client.get("/api/v1/geo/cities?q=Lyon", headers=self.headers).json()
        self.assertEqual(cities["items"][0]["name"], "Lyon")
        rome = client.get("/api/v1/rome/search?q=systeme", headers=self.headers).json()
        self.assertGreaterEqual(len(rome["items"]), 1)

    def test_gp3_cv_vault_crud_preview_and_autofill_rescore(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        pdf_stage = _make_sample_pdf(
            self.data_dir,
            "src-cv-stage.pdf",
            "Alex Martin — BUT Réseaux & Télécoms à Lyon. "
            "Compétences : Linux, Docker, Ansible, Python, Wireshark, Kubernetes, Terraform. "
            "Expérience : Technicien systèmes junior, déploiement CI/CD et supervision Prometheus.",
        )
        b64 = base64.b64encode(pdf_stage).decode("ascii")

        # Create multi-CV item with auto_fill_profile=True
        c1 = client.post(
            "/api/v1/cvs",
            headers=self.headers,
            json={
                "category": "stage",
                "name": "CV Infra Linux",
                "is_default": True,
                "pdf_base64": b64,
                "filename": "cv-infra.pdf",
                "auto_fill_profile": True,
            },
        )
        self.assertEqual(c1.status_code, 200)
        cv1_id = c1.json()["id"]
        self.assertTrue(c1.json()["text_readable"])
        self.assertIsNotNone(c1.json()["extracted_draft"])
        # Profile was auto-filled with skills from the uploaded PDF
        setup_after_cv = client.get("/api/v1/setup", headers=self.headers).json()
        self.assertTrue(setup_after_cv["configured"])

        c2 = client.post(
            "/api/v1/cvs",
            headers=self.headers,
            json={
                "category": "stage",
                "name": "CV Cyber SOC",
                "is_default": False,
                "pdf_base64": b64,
                "filename": "cv-soc.pdf",
                "auto_fill_profile": False,
            },
        )
        self.assertEqual(c2.status_code, 200)
        cv2_id = c2.json()["id"]

        # Patch rename + promote default
        patched = client.patch(
            f"/api/v1/cvs/item/{cv2_id}",
            headers=self.headers,
            json={"name": "CV SOC Principal", "is_default": True},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["name"], "CV SOC Principal")
        self.assertTrue(patched.json()["is_default"])

        # Download PDFs (item, category, and offer-resolved)
        pdf_item = client.get(f"/api/v1/cvs/item/{cv2_id}.pdf", headers=self.headers)
        self.assertEqual(pdf_item.status_code, 200)
        self.assertTrue(pdf_item.content.startswith(b"%PDF"))

        pdf_cat = client.get("/api/v1/cvs/stage.pdf", headers=self.headers)
        self.assertEqual(pdf_cat.status_code, 200)
        self.assertTrue(pdf_cat.content.startswith(b"%PDF"))

        pdf_offer = client.get(
            "/api/v1/offers/demo-stage-devsecops-lyon/cv.pdf", headers=self.headers
        )
        self.assertEqual(pdf_offer.status_code, 200)
        self.assertTrue(pdf_offer.content.startswith(b"%PDF"))

        # Preview routes return PNG (200) or clean 404 cv_preview_unavailable when pdftoppm is absent
        for url in (f"/api/v1/cvs/item/{cv2_id}/preview", "/api/v1/cvs/stage/preview"):
            prev = client.get(url, headers=self.headers)
            self.assertIn(prev.status_code, (200, 404))
            if prev.status_code == 404:
                self.assertEqual(prev.json()["code"], "cv_preview_unavailable")
        with (
            patch(
                "career_copilot.api.routes_cvs.render_uploaded_cv_preview_png_by_id",
                return_value=(b"\x89PNG\r\n\x1a\nfake", 1),
            ),
            patch(
                "career_copilot.api.routes_cvs.render_uploaded_cv_preview_png",
                return_value=(b"\x89PNG\r\n\x1a\nfake", 1),
            ),
        ):
            for url in (f"/api/v1/cvs/item/{cv2_id}/preview", "/api/v1/cvs/stage/preview"):
                ok_prev = client.get(url, headers=self.headers)
                self.assertEqual(ok_prev.status_code, 200)
                self.assertTrue(ok_prev.json()["data_url"].startswith("data:image/png;base64,"))

        # Delete item + legacy category delete
        del_item = client.delete(f"/api/v1/cvs/item/{cv1_id}", headers=self.headers)
        self.assertEqual(del_item.status_code, 200)
        self.assertTrue(del_item.json()["removed"])

        del_cat = client.delete("/api/v1/cvs/stage", headers=self.headers)
        self.assertEqual(del_cat.status_code, 200)

    def test_gp4_kit_bridge_ai_enhance_letter_pdf_and_interview(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)
        oid = "demo-stage-sysadmin-villeurbanne"

        # 1. Generate deterministic kit + inspect dossier + copy prompt
        kit_res = client.post(f"/api/v1/offers/{oid}/kit?allow_ai=false", headers=self.headers)
        self.assertIn(kit_res.status_code, (200, 201))

        dossier = client.get(f"/api/v1/offers/{oid}/dossier", headers=self.headers)
        self.assertEqual(dossier.status_code, 200)
        self.assertTrue(dossier.json())

        cp = client.get(f"/api/v1/offers/{oid}/copy-prompt", headers=self.headers)
        self.assertEqual(cp.status_code, 200)
        self.assertEqual(len(cp.json()["quick_links"]), 4)

        # 2. Apply Prompt Bridge reply -> verifies cleaning & PDF compilation
        bridge_reply = (
            "=== DEBUT LETTRE ===\n"
            "Madame, Monsieur,\n\n"
            "Votre offre de stage en administration systèmes à Villeurbanne correspond directement "
            "à mon parcours en BUT Réseaux & Télécoms à Lyon. Mes projets Linux, Docker et Ansible "
            "m'ont permis d'automatiser des déploiements fiables et documentés.\n\n"
            "Cordialement,\nAlex Martin\n"
            "=== FIN LETTRE ==="
        )
        applied = client.post(
            f"/api/v1/offers/{oid}/ai/bridge-apply",
            headers=self.headers,
            json={"raw_reply": bridge_reply, "compile_pdf": True},
        )
        self.assertEqual(applied.status_code, 200)
        self.assertTrue(applied.json()["pdf_ready"])

        # 3. POST /api/v1/offers/{id}/ai/enhance (404 invalid cv_id + mocked nominal success)
        bad_cv = client.post(
            f"/api/v1/offers/{oid}/ai/enhance",
            headers=self.headers,
            json={"cv_id": "missing-cv-id"},
        )
        self.assertEqual(bad_cv.status_code, 404)

        enhanced_text = (
            "Madame, Monsieur,\n\n"
            "Je propose ma candidature pour ce stage d'administration systèmes à Villeurbanne. "
            "J'ai pratiqué Linux, Docker et Ansible sur des environnements de laboratoire "
            "et je souhaite contribuer à la stabilité de vos services.\n\n"
            "Cordialement,\nAlex Martin"
        )
        with patch(
            "career_copilot.api.ai_service.compose_offer_with_ai",
            return_value={
                "ok": True,
                "letter": enhanced_text,
                "model_used": "synthetic-local-test",
                "warnings": [],
                "detail": "OK",
            },
        ):
            enh = client.post(f"/api/v1/offers/{oid}/ai/enhance", headers=self.headers, json={})
        self.assertEqual(enh.status_code, 200)
        self.assertTrue(enh.json()["ok"])
        self.assertEqual(enh.json()["model_used"], "synthetic-local-test")

        # 4. Manual PUT letter + PDF download + preview + interview prep
        put_l = client.put(
            f"/api/v1/offers/{oid}/letter",
            headers=self.headers,
            json={"subject": "Candidature au stage Sysadmin", "letter": enhanced_text},
        )
        self.assertEqual(put_l.status_code, 200)

        pdf = client.get(f"/api/v1/offers/{oid}/letter.pdf", headers=self.headers)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        prev = client.get(f"/api/v1/offers/{oid}/kit/preview/letter", headers=self.headers)
        self.assertIn(prev.status_code, (200, 503))

        prep = client.get(f"/api/v1/interview-prep/{oid}", headers=self.headers)
        self.assertEqual(prep.status_code, 200)
        self.assertTrue(prep.json()["pitch_2min"])

    def test_gp5_offer_application_plan_followup_withdrawal_lifecycle(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)
        handle = app.state.career_service.handle
        oid = "demo-stage-sysadmin-villeurbanne"
        other_oid = "demo-stage-devsecops-lyon"

        # 1. Shortlist -> kit (prepared) -> daily plan queue (`store/plan.py`)
        self.assertEqual(
            client.patch(
                f"/api/v1/offers/{oid}/status", headers=self.headers, json={"status": "shortlist"}
            ).status_code,
            200,
        )
        self.assertIn(
            client.post(
                f"/api/v1/offers/{oid}/kit?allow_ai=false", headers=self.headers
            ).status_code,
            (200, 201),
        )
        plan_store.set_plan(handle, [oid, other_oid])
        self.assertEqual(plan_store.plan_count(handle), 2)
        self.assertEqual([str(r["id"]) for r in plan_store.plan_for(handle)], [oid, other_oid])

        # 2. Declare manual application (201) + idempotent replay (200) -> plan updated to `applied`
        decl1 = client.post(
            "/api/v1/applications/manual",
            headers=self.headers,
            json={"offer_id": oid, "channel": "site-entreprise", "note": "Envoyé"},
        )
        self.assertEqual(decl1.status_code, 201)
        self.assertTrue(decl1.json()["changed"])

        decl2 = client.post(
            "/api/v1/applications/manual",
            headers=self.headers,
            json={"offer_id": oid, "channel": "site-entreprise"},
        )
        self.assertEqual(decl2.status_code, 200)
        self.assertFalse(decl2.json()["changed"])

        plan_map = {str(r["id"]): str(r["plan_status"]) for r in plan_store.plan_for(handle)}
        self.assertEqual(plan_map[oid], "applied")

        # 3. Backdate application 10 days -> due followup -> HTTP ACK clears queue
        old_ts = (datetime.now().astimezone() - timedelta(days=10)).isoformat(timespec="seconds")
        with handle.db() as conn:
            conn.execute("UPDATE applications SET applied_at = ? WHERE offer_id = ?", (old_ts, oid))
        fu_before = client.get("/api/v1/followups?due_only=true", headers=self.headers).json()
        self.assertIn(oid, {c["offer_id"] for c in fu_before["candidates"]})

        ack = client.post(
            f"/api/v1/followups/{oid}/ack", headers=self.headers, json={"note": "Relance envoyée"}
        )
        self.assertEqual(ack.status_code, 200)
        self.assertTrue(ack.json()["ok"])
        fu_after = client.get("/api/v1/followups?due_only=true", headers=self.headers).json()
        self.assertNotIn(oid, {c["offer_id"] for c in fu_after["candidates"]})

        # 4. Post-application status transitions work; downgrading to `new`/`ignored` is blocked (409)
        self.assertEqual(
            client.patch(
                f"/api/v1/offers/{oid}/status", headers=self.headers, json={"status": "interview"}
            ).status_code,
            200,
        )
        sent_only = client.get("/api/v1/applications?status=sent", headers=self.headers).json()
        self.assertNotIn(oid, {it["offer_id"] for it in sent_only["items"]})
        interviews = client.get(
            "/api/v1/applications?status=interview", headers=self.headers
        ).json()
        self.assertIn(oid, {it["offer_id"] for it in interviews["items"]})

        downgrade = client.patch(
            f"/api/v1/offers/{oid}/status", headers=self.headers, json={"status": "new"}
        )
        self.assertEqual(downgrade.status_code, 409)
        self.assertEqual(downgrade.json()["code"], "application_active")

        # Analytics & quality summary stay coherent
        an = client.get("/api/v1/analytics", headers=self.headers).json()
        self.assertLessEqual(an["kpis"]["reply_total"], an["kpis"]["applications_total"])
        self.assertEqual(
            client.get("/api/v1/quality/summary", headers=self.headers).status_code, 200
        )

        # 5. Withdraw manual application via HTTP DELETE -> restores `prepared` + plan `planned`
        wd = client.delete(f"/api/v1/applications/manual/{oid}", headers=self.headers)
        self.assertEqual(wd.status_code, 200)
        self.assertEqual(wd.json()["status"], "prepared")
        plan_after = {str(r["id"]): str(r["plan_status"]) for r in plan_store.plan_for(handle)}
        self.assertEqual(plan_after[oid], "planned")

        # 6. Non-manual proved application cannot be withdrawn manually (409)
        apps_store.confirm(
            handle,
            other_oid,
            channel="email-auto",
            proof_kind="ats_receipt",
            proof_reference="receipt-gp5",
        )
        wd_blocked = client.delete(f"/api/v1/applications/manual/{other_oid}", headers=self.headers)
        self.assertEqual(wd_blocked.status_code, 409)

        # 7. Skip + cleanup_stale_planned aligns plan
        offers_store.skip(handle, oid, "Ignorée en E2E")
        plan_store.cleanup_stale_planned(handle)
        plan_final = {str(r["id"]): str(r["plan_status"]) for r in plan_store.plan_for(handle)}
        self.assertEqual(plan_final[oid], "skipped")
        self.assertEqual(plan_final[other_oid], "applied")

    def test_gp6_bounded_daily_run_subprocess_radar_and_mcp_stdio(self) -> None:
        seed_demo_workspace(self.data_dir)

        # 1. Real SubprocessTracker termination on a sleeping subprocess
        tracker = SubprocessTracker()
        sleeper = subprocess.Popen(  # noqa: S603
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        tracker.register(sleeper)
        tracker.terminate_all(grace_seconds=1.0)
        self.assertIsNotNone(sleeper.poll())
        tracker.unregister(sleeper)

        # 2. Real build_subprocess_daily_runner invoked with mocked Popen output (JSON + failure)
        runner = build_subprocess_daily_runner(self.data_dir, timeout_seconds=5.0)
        with patch("career_copilot.api.daily_runner.subprocess.Popen") as mock_popen:
            proc_ok = mock_popen.return_value
            proc_ok.communicate.return_value = ('{"summary":"2 nouvelles offres"}', "")
            proc_ok.returncode = 0
            out = runner(1, False)
            self.assertEqual(out["summary"], "2 nouvelles offres")

            proc_fail = mock_popen.return_value
            proc_fail.communicate.return_value = ("", "boom_cli_error")
            proc_fail.returncode = 2
            with self.assertRaises(RuntimeError):
                runner(2, False)

        # 3. HTTP /runs/daily (202 + concurrent 409) + polling + /radar/tick
        gate = threading.Event()

        def _controlled_runner(_rid: int, _auto: bool) -> dict[str, Any]:
            gate.wait(timeout=3.0)
            return {"summary": "Collecte E2E OK"}

        app = create_app(
            data_dir=self.data_dir,
            token=self.token,
            daily_runner=_controlled_runner,
            enable_default_runners=False,
            enable_radar=False,
        )
        client = TestClient(app)

        r1 = client.post("/api/v1/runs/daily", headers=self.headers, json={"auto_submit": False})
        self.assertEqual(r1.status_code, 202)
        run_id = r1.json()["run_id"]

        r_conflict = client.post("/api/v1/runs/daily", headers=self.headers, json={})
        self.assertEqual(r_conflict.status_code, 409)

        gate.set()
        app.state.career_service.wait_for_runs(timeout=3.0)
        detail = client.get(f"/api/v1/runs/{run_id}", headers=self.headers).json()
        self.assertEqual(detail["status"], "succeeded")

        runs_list = client.get("/api/v1/runs", headers=self.headers).json()
        self.assertTrue(any(r["id"] == run_id for r in runs_list["runs"]))

        tick = client.post("/api/v1/radar/tick", headers=self.headers)
        self.assertEqual(tick.status_code, 200)
        self.assertTrue(tick.json()["triggered"])
        app.state.career_service.wait_for_runs(timeout=3.0)

        # 4. Real subprocess MCP stdio protocol (`python -m career_copilot.mcp_stdio`)
        rpc_lines = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "list_offers", "arguments": {"eligible": False, "limit": 5}},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "get_offer", "arguments": {"offer_id": "unknown-404"}},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {"name": "get_profile_summary", "arguments": {}},
                }
            ),
            "{not-json",
            json.dumps({"jsonrpc": "2.0", "id": 7, "method": "unknown/method"}),
        ]
        env = {
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
            "DISABLE_AI": "1",
            "STANDALONE_CAREER_MODE": "1",
        }
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "career_copilot.mcp_stdio", "--data-dir", str(self.data_dir)],
            input="\n".join(rpc_lines) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=15,
            check=True,
        )
        responses = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip()]
        by_id = {r.get("id"): r for r in responses if "id" in r}
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "career-copilot-fr")
        self.assertEqual(by_id[2]["result"], {})
        self.assertEqual(len(by_id[3]["result"]["tools"]), 4)
        self.assertFalse(by_id[4]["result"]["isError"])
        self.assertTrue(by_id[5]["result"]["isError"])
        self.assertFalse(by_id[6]["result"]["isError"])
        self.assertEqual(by_id[7]["error"]["code"], -32601)
        self.assertTrue(any(r.get("error", {}).get("code") == -32700 for r in responses))

    def test_gp7_rgpd_export_purge_zero_residue_and_reuse(self) -> None:
        seed_demo_workspace(self.data_dir)
        app = create_app(data_dir=self.data_dir, token=self.token, enable_default_runners=False)
        client = TestClient(app)

        # Populate CV, settings, kit, and manual application before export/purge
        pdf_bytes = _make_sample_pdf(
            self.data_dir,
            "rgpd-cv.pdf",
            "Alex Martin — CV Stage Linux Docker Ansible Lyon 69001.",
        )
        up_cv = client.post(
            "/api/v1/cvs",
            headers=self.headers,
            json={
                "category": "stage",
                "name": "CV RGPD",
                "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
                "filename": "cv.pdf",
                "auto_fill_profile": False,
            },
        )
        self.assertEqual(up_cv.status_code, 200)
        put_set = client.put(
            "/api/v1/settings", headers=self.headers, json={"radar_interval_minutes": 45}
        )
        self.assertEqual(put_set.status_code, 200)
        decl_app = client.post(
            "/api/v1/applications/manual",
            headers=self.headers,
            json={"offer_id": "demo-stage-devsecops-lyon", "channel": "site-entreprise"},
        )
        self.assertEqual(decl_app.status_code, 201)

        # 1. Art. 20 export contains profile, offers, and applications (2 seeded + 1 declared)
        exported = client.get("/api/v1/rgpd/export", headers=self.headers)
        self.assertEqual(exported.status_code, 200)
        exp_data = exported.json()
        self.assertTrue(exp_data["ok"])
        self.assertIsNotNone(exp_data["profile"])
        self.assertGreaterEqual(exp_data["offers_count"], 8)
        self.assertGreaterEqual(exp_data["applications_count"], 3)

        # 2. Art. 17 purge rejects bad confirm (422) and active run (409)
        bad_confirm = client.post(
            "/api/v1/rgpd/purge", headers=self.headers, json={"confirm": "NON"}
        )
        self.assertEqual(bad_confirm.status_code, 422)

        with app.state.career_service.handle.db() as conn:
            conn.execute(
                "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'live')",
                (datetime.now().astimezone().isoformat(timespec="seconds"),),
            )
        blocked = client.post(
            "/api/v1/rgpd/purge", headers=self.headers, json={"confirm": "SUPPRIMER"}
        )
        self.assertEqual(blocked.status_code, 409)

        with app.state.career_service.handle.db() as conn:
            conn.execute("UPDATE runs SET status = 'succeeded' WHERE status = 'running'")

        # 3. Purge succeeds and leaves zero personal data across every HTTP endpoint & directory
        purged = client.post(
            "/api/v1/rgpd/purge", headers=self.headers, json={"confirm": "SUPPRIMER"}
        )
        self.assertEqual(purged.status_code, 200)
        self.assertTrue(purged.json()["ok"])

        self.assertFalse(client.get("/api/v1/setup", headers=self.headers).json()["configured"])
        self.assertEqual(client.get("/api/v1/offers", headers=self.headers).json()["total"], 0)
        self.assertEqual(
            client.get("/api/v1/applications", headers=self.headers).json()["total"], 0
        )
        self.assertFalse(client.get("/api/v1/cvs", headers=self.headers).json()["any_uploaded"])
        self.assertEqual(client.get("/api/v1/kits", headers=self.headers).json()["total"], 0)
        st = client.get("/api/v1/status", headers=self.headers).json()
        self.assertEqual(st["counts"]["offers_total"], 0)
        self.assertEqual(st["applications_total"], 0)
        for residual in ("cvs", "kits", "lettres", "interviews", "runtime-settings.json"):
            self.assertFalse((self.data_dir / residual).exists(), f"Résidu RGPD: {residual}")

        # 4. Workspace is immediately reusable after purge
        reuse = client.post(
            "/api/v1/offers/import",
            headers=self.headers,
            json={
                "url": "https://jobs.example.org/post-purge-1",
                "title": "Stage Linux Post-Purge",
                "company": "Nouvelle Exemple",
                "city": "Lyon",
                "text": "Linux Docker",
                "fetch_remote": False,
            },
        )
        self.assertEqual(reuse.status_code, 201)
        self.assertEqual(client.get("/api/v1/offers", headers=self.headers).json()["total"], 1)
        time.sleep(0.01)


if __name__ == "__main__":
    unittest.main()
