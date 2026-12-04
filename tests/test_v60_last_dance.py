"""Regression tests for Career Copilot FR v6.0.0 Sprint 1 fixes and cleanup."""

from __future__ import annotations

import base64
import importlib.util
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from career_copilot.ai.presets import AI_PRESETS
from career_copilot.api.app import create_app
from career_copilot.letters.pdf_render import compile_letter_pdf_typst
from career_copilot.profile import save_profile_payload
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store

REPO_ROOT = Path(__file__).resolve().parents[1]
TOKEN = "v60-sprint1-token-" + ("k" * 30)


class V60Sprint1Test(unittest.TestCase):
    def test_ai_presets_contain_no_fictional_model_ids(self) -> None:
        forbidden_fragments = (
            "gemini-3.5",
            "gemini-3.1",
            "gemini-3.8",
            "gemini-3.6",
            "gemini-4-hydrogen",
            "gpt-6",
            "claude-haiku-5-5",
            "claude-sonnet-5-5",
            "claude-opus-5-5",
            "deepseek-flash",
            "deepseek-v4-pro",
            "qwen3.8",
        )
        for preset in AI_PRESETS:
            all_ids = (preset.default_model, *preset.seed_models)
            for mid in all_ids:
                for bad in forbidden_fragments:
                    self.assertNotIn(bad, mid, f"ID modèle fictif trouvé dans {preset.id}: {mid}")
            if preset.seed_models:
                self.assertIn(preset.default_model, preset.seed_models)

    def test_cv_upload_returns_extracted_draft_even_when_partial_and_dates_stay_blank(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir=data_dir, token=TOKEN, enable_default_runners=False)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {TOKEN}"}

            cv_pdf = data_dir / "cv_partial.pdf"
            compile_letter_pdf_typst(
                cv_pdf,
                candidate_name="Lina Moreau",
                header_lines=["lina.moreau@example.org | 06 00 00 00 00"],
                recipient="CV",
                dateline="2026",
                subject="CV",
                letter_text="Étudiante en droit social et ressources humaines.",
                signature="Lina Moreau",
                trusted_root=data_dir,
            )
            res = client.put(
                "/api/v1/cvs/stage",
                headers=headers,
                json={
                    "filename": "CV-Lina.pdf",
                    "pdf_base64": base64.b64encode(cv_pdf.read_bytes()).decode("ascii"),
                    "auto_fill_profile": True,
                },
            )
            self.assertEqual(res.status_code, 200, res.text)
            body = res.json()
            self.assertFalse(body["profile_updated"])
            self.assertIsNotNone(body["extracted_draft"])
            self.assertEqual(
                body["extracted_draft"]["candidate"]["email"], "lina.moreau@example.org"
            )

            cfg = save_profile_payload(
                {
                    "preset": "it_infra_cyber",
                    "contracts": ["stage"],
                    "zones": [{"name": "Lyon", "lat": 45.764, "lon": 4.8357, "km": 20}],
                    "candidate": {"name": "Lina Moreau"},
                },
                path=data_dir / "candidate-profile.json",
            )
            self.assertIsNone(cfg.candidate["start"])
            self.assertIsNone(cfg.candidate["end"])
            self.assertEqual(cfg.candidate["weeks"], 16)

    def test_kits_total_counts_only_active_offers_and_frontend_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            save_profile_payload(
                {
                    "preset": "it_infra_cyber",
                    "contracts": ["stage"],
                    "zones": [{"name": "Lyon", "lat": 45.764, "lon": 4.8357, "km": 20}],
                    "candidate": {"name": "Alex Martin"},
                },
                path=data_dir / "candidate-profile.json",
            )
            app = create_app(data_dir=data_dir, token=TOKEN, enable_default_runners=False)
            svc = app.state.career_service
            from types import SimpleNamespace

            from career_copilot.scoring import Score

            offers_store.save_offer(
                svc.handle,
                SimpleNamespace(
                    id="kit-active",
                    url="https://example.org/1",
                    title="Stage Linux",
                    company="Alpha SAS",
                    city="Lyon",
                    department="69",
                    contract="Stage",
                    posted_at="",
                    salary="",
                    description="Linux Docker",
                    missions="",
                    profile="",
                    benefits="",
                    apply_mode="direct",
                    latitude=45.76,
                    longitude=4.83,
                    zone="Lyon",
                    distance_km=1.0,
                    location_status="in_zone",
                    first_seen="2026-12-01T10:00:00+01:00",
                    last_seen="2026-12-01T10:00:00+01:00",
                ),
                Score(value=80, parts={}),
            )
            offers_store.save_offer(
                svc.handle,
                SimpleNamespace(
                    id="kit-applied",
                    url="https://example.org/2",
                    title="Stage Réseau",
                    company="Beta SAS",
                    city="Lyon",
                    department="69",
                    contract="Stage",
                    posted_at="",
                    salary="",
                    description="Réseau Linux",
                    missions="",
                    profile="",
                    benefits="",
                    apply_mode="direct",
                    latitude=45.76,
                    longitude=4.83,
                    zone="Lyon",
                    distance_km=1.0,
                    location_status="in_zone",
                    first_seen="2026-12-01T10:00:00+01:00",
                    last_seen="2026-12-01T10:00:00+01:00",
                ),
                Score(value=80, parts={}),
            )
            svc.generate_offer_kit("kit-active", allow_ai=False)
            svc.generate_offer_kit("kit-applied", allow_ai=False)
            offers_store.set_status(svc.handle, "kit-applied", "applied")

            client = TestClient(app)
            headers = {"Authorization": f"Bearer {TOKEN}"}
            st = client.get("/api/v1/status", headers=headers).json()
            self.assertEqual(st["counts"]["kits_total"], 1)
            an = client.get("/api/v1/analytics", headers=headers).json()
            ready_bucket = next(
                b for b in an["application_statuses"] if b["label"] == "Dossiers prêts"
            )
            self.assertEqual(ready_bucket["value"], 1)
            self.assertTrue(kits_store.validation_is_current(svc.handle, "https://example.org/1"))

        row_src = (REPO_ROOT / "frontend/src/components/OfferListRow.tsx").read_text(
            encoding="utf-8"
        )
        self.assertLess(row_src.index('"interview"'), row_src.index("offer.has_kit"))
        self.assertLess(row_src.index('"rejected"'), row_src.index("offer.has_kit"))
        offers_src = (REPO_ROOT / "frontend/src/views/OffersView.tsx").read_text(encoding="utf-8")
        self.assertIn("{isDesktop ? (", offers_src)

    def test_verify_oss_export_image_allowlist_and_blocklist(self) -> None:
        script_path = REPO_ROOT / "scripts" / "verify_oss_export.py"
        spec = importlib.util.spec_from_file_location("verify_oss_export_test", script_path)
        assert spec is not None and spec.loader is not None
        verifier = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(verifier)

        allowed = (
            Path("docs/screenshots/dashboard.png"),
            Path("frontend/public/icon-192.png"),
            Path("src/career_copilot/web/static/icon-512.png"),
            Path("extension/icon-48.png"),
        )
        for rel in allowed:
            self.assertTrue(verifier._is_allowed_image_asset(rel), f"Should allow {rel}")
            self.assertFalse(verifier._should_exclude(rel), f"Should not exclude {rel}")

        blocked = (
            Path("random.png"),
            Path("candidate-profile.json"),
            Path(".env"),
            Path("frontend/dist-demo/index.html"),
        )
        for rel in blocked:
            self.assertTrue(verifier._should_exclude(rel), f"Should exclude {rel}")


if __name__ == "__main__":
    unittest.main()
