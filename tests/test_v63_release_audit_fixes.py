"""Regression tests for final v5.5.0 release audit fixes (runs, scanned PDF, SIRENE, RGPD, SW, Host)."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from career_copilot import __version__
from career_copilot.api.app import create_app
from career_copilot.cv_vault import save_uploaded_cv
from career_copilot.sources.cv_parser import extract_text_from_pdf_bytes
from career_copilot.sources.providers import sirene
from career_copilot.store import now_iso

REPO_ROOT = Path(__file__).resolve().parents[1]
TOKEN = "a" * 40


def _build_scanned_like_pdf_bytes() -> bytes:
    """Create a valid PDF with 0 selectable text but long parenthesized metadata strings."""
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.add_metadata(
        {
            "/Title": "ScanDocumentImageOnly " + ("MetadataNoiseChunk " * 12),
            "/Producer": "ScannerFirmware v4.2 (" + ("BinaryStreamChunk " * 8) + ")",
        }
    )
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class V63ReleaseAuditFixesTest(unittest.TestCase):
    def test_lifespan_startup_reaps_orphaned_running_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app1 = create_app(data_dir=data_dir, token=TOKEN, enable_default_runners=False)
            svc1 = app1.state.career_service
            with svc1.handle.db() as conn:
                conn.execute(
                    "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'orphan')",
                    (now_iso(),),
                )

            called: list[int] = []
            app2 = create_app(
                data_dir=data_dir,
                token=TOKEN,
                daily_runner=lambda run_id, _auto: called.append(run_id) or {"summary": "ok"},
                enable_default_runners=False,
            )
            with TestClient(app2) as client:
                res = client.post(
                    "/api/v1/runs/daily",
                    json={"auto_submit": False},
                    headers={"Authorization": f"Bearer {TOKEN}"},
                )
                self.assertEqual(res.status_code, 202, res.text)
                app2.state.career_service.wait_for_runs(timeout=3.0)
                runs = client.get(
                    "/api/v1/runs?limit=5",
                    headers={"Authorization": f"Bearer {TOKEN}"},
                ).json()["runs"]
                statuses = [r["status"] for r in runs]
                self.assertIn("failed", statuses)
                self.assertIn("succeeded", statuses)

    def test_scanned_pdf_never_falls_back_to_binary_regex_noise(self) -> None:
        pdf_bytes = _build_scanned_like_pdf_bytes()
        extracted = extract_text_from_pdf_bytes(pdf_bytes)
        self.assertEqual(extracted, "")

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            slot = save_uploaded_cv(
                data_dir,
                "stage",
                pdf_bytes=pdf_bytes,
                filename="CV-Scan.pdf",
                auto_fill_profile=True,
                profile_path=data_dir / "candidate-profile.json",
            )
            self.assertFalse(slot["text_readable"])
            self.assertEqual(slot["text_chars"], 0)
            self.assertFalse(slot["profile_updated"])

    def test_sirene_contact_script_matches_target_contract(self) -> None:
        sample = json.dumps(
            {
                "results": [
                    {
                        "siren": "123456789",
                        "nom_complet": "Atelier Exemple SAS",
                        "etat_administratif": "A",
                        "statut_diffusion": "O",
                        "tranche_effectif_salarie": "12",
                        "activite_principale": "47.61Z",
                        "siege": {
                            "siret": "12345678900011",
                            "libelle_commune": "Lyon",
                            "code_postal": "69002",
                            "departement": "69",
                            "adresse": "10 Rue Exemple 69002 Lyon",
                        },
                    }
                ]
            }
        ).encode("utf-8")

        def _fake_fetch(_url: str) -> tuple[int, bytes]:
            return 200, sample

        job_res = sirene.search_companies(
            query="librairie", department="69", contract="job_etudiant", fetcher=_fake_fetch
        )
        stage_res = sirene.search_companies(
            query="librairie", department="69", contract="stage", fetcher=_fake_fetch
        )
        alt_res = sirene.search_companies(
            query="librairie", department="69", contract="alternance", fetcher=_fake_fetch
        )
        self.assertEqual(len(job_res), 1)
        self.assertNotIn("2026-168", job_res[0]["contact_script"])
        self.assertNotIn("aide à l'embauche", job_res[0]["contact_script"])
        self.assertIn("job étudiant", job_res[0]["contact_script"])
        self.assertNotIn("2026-168", stage_res[0]["contact_script"])
        self.assertIn("stage", stage_res[0]["contact_script"])
        self.assertIn("2026-168", alt_res[0]["contact_script"])

    def test_rgpd_purge_blocks_when_run_active_and_cleans_legacy_files_when_idle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir=data_dir, token=TOKEN, enable_default_runners=False)
            svc = app.state.career_service
            legacy_dir = data_dir / "hellowork"
            legacy_dir.mkdir(parents=True, exist_ok=True)
            legacy_run = legacy_dir / "last-run.json"
            legacy_run.write_text('{"ok": true}', encoding="utf-8")

            with svc.handle.db() as conn:
                conn.execute(
                    "INSERT INTO runs (kind, status, started_at, summary) VALUES ('daily', 'running', ?, 'busy')",
                    (now_iso(),),
                )

            client = TestClient(app)
            headers = {"Authorization": f"Bearer {TOKEN}"}
            try:
                blocked = client.post(
                    "/api/v1/rgpd/purge", json={"confirm": "SUPPRIMER"}, headers=headers
                )
                self.assertEqual(blocked.status_code, 409)
                self.assertEqual(blocked.json()["code"], "run_already_active")
                self.assertTrue(legacy_run.is_file())

                with svc.handle.db() as conn:
                    conn.execute("UPDATE runs SET status = 'succeeded' WHERE status = 'running'")

                purged = client.post(
                    "/api/v1/rgpd/purge", json={"confirm": "SUPPRIMER"}, headers=headers
                )
                self.assertEqual(purged.status_code, 200, purged.text)
                self.assertFalse(legacy_run.exists())
                self.assertIn("hellowork/last-run.json", purged.json()["removed"])
            finally:
                client.close()

    def test_host_testserver_rejected_without_env_and_sw_versioned_with_offline_fallback(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(data_dir=Path(tmp), token=TOKEN, enable_default_runners=False)
            with patch.dict(os.environ, {"CAREER_COPILOT_ALLOWED_HOSTS": ""}, clear=False):
                client = TestClient(app)
                try:
                    blocked = client.get("/healthz")
                    self.assertEqual(blocked.status_code, 400)
                    self.assertEqual(blocked.json()["code"], "invalid_host")

                    ok = client.get("/healthz", headers={"Host": "127.0.0.1:8765"})
                    self.assertEqual(ok.status_code, 200)

                    sw = client.get("/sw.js", headers={"Host": "127.0.0.1:8765"})
                    self.assertEqual(sw.status_code, 200)
                    self.assertIn(f"career-copilot-shell-v{__version__}", sw.text)
                    self.assertIn("status: 503", sw.text)

                    # Oversized exchange payload without Content-Length triggers bounded stream 413
                    def _oversized_chunks():
                        yield b'{"code":"' + (b"x" * 5000) + b'"}'

                    too_big = client.post(
                        "/api/v1/auth/exchange",
                        content=_oversized_chunks(),
                        headers={
                            "Host": "127.0.0.1:8765",
                            "Content-Type": "application/json",
                        },
                    )
                    self.assertEqual(too_big.status_code, 413)
                finally:
                    client.close()

    def test_frontend_release_hardening_guards_present(self) -> None:
        setup_src = (REPO_ROOT / "frontend/src/views/SetupView.tsx").read_text(encoding="utf-8")
        self.assertIn("purgeVersion", setup_src)
        self.assertNotIn('"it_infra_cyber"', setup_src)

        app_src = (REPO_ROOT / "frontend/src/App.tsx").read_text(encoding="utf-8")
        self.assertIn("ErrorBoundary", app_src)
        self.assertIn("UNAUTHORIZED_EVENT", app_src)

        row_src = (REPO_ROOT / "frontend/src/components/OfferListRow.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("scrollIntoView", row_src)

        offers_src = (REPO_ROOT / "frontend/src/views/OffersView.tsx").read_text(encoding="utf-8")
        self.assertIn("AbortController", offers_src)

        api_src = (REPO_ROOT / "frontend/src/lib/api.ts").read_text(encoding="utf-8")
        self.assertIn("_inflightBootstrap", api_src)
        self.assertIn("_authSessionEpoch", api_src)

        sirene_src = (REPO_ROOT / "frontend/src/components/SirenePanel.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("searchedContract", sirene_src)
        self.assertIn("contractTouched", sirene_src)

    def test_pass2_corrupted_pdf_pages_cold_start_cityless_cv_lbb_contract_and_radar_reset(
        self,
    ) -> None:
        import base64

        from career_copilot.letters.pdf_render import compile_letter_pdf_typst
        from career_copilot.sources.providers import labonneboite

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir=data_dir, token=TOKEN, enable_default_runners=False)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {TOKEN}"}
            try:
                # 1. PDF with valid header & trailer but missing /Pages in /Root -> HTTP 400 (not 500)
                broken_pages_pdf = (
                    b"%PDF-1.4\n"
                    b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
                    b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \n"
                    b"trailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n45\n%%EOF\n"
                )
                resp = client.put(
                    "/api/v1/cvs/stage",
                    headers=headers,
                    json={
                        "pdf_base64": base64.b64encode(broken_pages_pdf).decode("ascii"),
                        "filename": "broken.pdf",
                        "auto_fill_profile": False,
                    },
                )
                self.assertEqual(resp.status_code, 400, resp.text)

                # 2. Blank profile + CV without recognized city must NOT silently inject Paris/Lyon/Bordeaux
                cityless_pdf = data_dir / "cv_nocity.pdf"
                compile_letter_pdf_typst(
                    cityless_pdf,
                    candidate_name="Samira Benali",
                    header_lines=["Étudiante Marketing | samira@example.org"],
                    recipient="CV",
                    dateline="2026",
                    subject="CV",
                    letter_text="Marketing digital SEO SEA CRM HubSpot Google Analytics.",
                    signature="Samira Benali",
                    trusted_root=data_dir,
                )
                slot = save_uploaded_cv(
                    data_dir,
                    "stage",
                    pdf_bytes=cityless_pdf.read_bytes(),
                    filename="CV-Samira.pdf",
                    auto_fill_profile=True,
                    profile_path=data_dir / "candidate-profile.json",
                )
                self.assertFalse(slot["profile_updated"])
                self.assertFalse(app.state.career_service.get_setup().configured)

                # 3. La Bonne Boite contact_script honors target contract
                lbb_job = labonneboite._normalize_lbb_item(
                    {
                        "siret": "12345678900011",
                        "company_name": "Librairie Test",
                        "city": "Rennes",
                        "postcode": "35000",
                        "headcount_min": 10,
                        "headcount_max": 20,
                    },
                    contract="job_etudiant",
                )
                assert lbb_job is not None
                self.assertIn("job étudiant", lbb_job["contact_script"])
                self.assertNotIn("2026-168", lbb_job["contact_script"])

                # 4. RGPD purge resets in-memory radar telemetry
                radar = app.state.radar
                radar._last_run_id = 42
                radar._last_status = "succeeded"
                purged = client.post(
                    "/api/v1/rgpd/purge", json={"confirm": "SUPPRIMER"}, headers=headers
                )
                self.assertEqual(purged.status_code, 200)
                self.assertIsNone(radar.status()["last_run_id"])
                self.assertEqual(radar.status()["last_status"], "idle")
            finally:
                client.close()

    def test_ux_safety_guards_and_release_parity(self) -> None:
        header_src = (REPO_ROOT / "frontend/src/components/OfferDetailHeader.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn('"rejected", "ignored"', header_src)

        vault_src = (REPO_ROOT / "frontend/src/components/CvVaultCard.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("ConfirmModal", vault_src)

        panel_src = (REPO_ROOT / "frontend/src/components/OfferDetailPanel.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("letterText !== savedLetter && !(await handleSaveLetter())", panel_src)

        lock_data = json.loads(
            (REPO_ROOT / "frontend/package-lock.json").read_text(encoding="utf-8")
        )
        self.assertEqual(lock_data["version"], __version__)
        self.assertEqual(lock_data["packages"][""]["version"], __version__)

        with tempfile.TemporaryDirectory() as route_tmp:
            app = create_app(data_dir=Path(route_tmp), token="r" * 40)
            route_paths = {getattr(route, "path", "") for route in app.routes}
            self.assertNotIn("/api/v1/settings/runtime", route_paths)
            self.assertIn("/api/v1/settings", route_paths)
        arch_path = REPO_ROOT / "ARCHITECTURE.md"
        if arch_path.is_file():
            arch_txt = arch_path.read_text(encoding="utf-8")
            self.assertNotIn("/api/v1/settings/runtime", arch_txt)
            self.assertIn("/api/v1/settings", arch_txt)


if __name__ == "__main__":
    unittest.main()
