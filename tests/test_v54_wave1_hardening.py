"""Regression tests for Career Copilot FR v5.4 Wave 1 bug fixes and security hardening."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot import runtime_settings
from career_copilot.api.app import create_app
from career_copilot.api.kit_generator import generate_offer_kit
from career_copilot.fs_privacy import ensure_private_directory
from career_copilot.letters.bodies import job_body
from career_copilot.letters.storage import LetterDeps
from career_copilot.letters.storage import load as load_letter
from career_copilot.letters.storage import save as save_letter
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.scoring.models import Score
from career_copilot.scoring.rules import duration_verdict, parse_duration_range
from career_copilot.sources.catalog import load_runtime_env
from career_copilot.sources.common import NormalizedOffer, ingest_offers, parse_company_slugs
from career_copilot.sources.importer import import_offer_from_url_or_text
from career_copilot.sources.providers.sirene import alternance_aid_details_2026
from career_copilot.sources.rgpd import purge_rgpd_data
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle, is_manual_channel

REPO_ROOT = Path(__file__).resolve().parents[1]


class V54Wave1HardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db",
            data_dir=self.data_dir,
        )
        self.handle.init()
        self.profile_path = self.data_dir / "candidate-profile.json"
        save_profile_payload(
            build_example_profile_v2(
                cities=("lyon", "paris"),
                contracts=("stage", "alternance", "job"),
            ),
            path=self.profile_path,
        )
        self.cfg = load_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cross_source_import_returns_canonical_id_and_preserves_longer_desc(self) -> None:
        existing = NormalizedOffer(
            id="ft-123",
            url="https://candidat.francetravail.fr/offres/recherche/detail/123",
            title="Stage Support Systèmes & Réseaux (H/F)",
            company="Alten",
            city="Lyon",
            department="69",
            contract="Stage",
            description="Courte annonce.",
            source="francetravail",
        )
        offers_store.save_offer(
            self.handle,
            existing,
            Score(
                value=82,
                parts={"contrat": 25, "lieu": 15, "compétences": 30, "niveau": 10, "fraîcheur": 2},
            ),
        )

        res = import_offer_from_url_or_text(
            {
                "url": "https://jobs.smartrecruiters.com/Alten/999",
                "title": "Stage Support Systèmes & Réseaux (H/F)",
                "company": "Alten",
                "city": "Lyon",
                "contract": "stage",
                "text": "Description complète SmartRecruiters avec Linux, Docker et support N1/N2.",
            },
            handle=self.handle,
            profile_path=self.profile_path,
        )
        self.assertEqual(res["offer"]["id"], "ft-123")
        row = offers_store.get(self.handle, "ft-123")
        assert row is not None
        self.assertEqual(row["url"], "https://jobs.smartrecruiters.com/Alten/999")
        self.assertIn("Docker", row["description"])

    def test_kit_ai_letter_sync_and_manual_edit_protection(self) -> None:
        offer_id = "offer-kit-1"
        offer = NormalizedOffer(
            id=offer_id,
            url="https://jobs.ashbyhq.com/alan/123",
            title="Stage Support IT & Cloud",
            company="Alan",
            city="Paris",
            contract="Stage",
            description="Linux Docker support utilisateurs.",
            missions="Assurer le support N1/N2\nAdministrer les postes Linux",
        )
        offers_store.save_offer(
            self.handle,
            offer,
            Score(
                value=88,
                parts={"contrat": 25, "lieu": 15, "compétences": 35, "niveau": 10, "fraîcheur": 3},
            ),
        )

        with (
            patch(
                "career_copilot.api.kit_generator.ai_status",
                return_value={"enabled": True, "provider": "mock", "model": "mock"},
            ),
            patch(
                "career_copilot.api.kit_generator.compose_offer_with_ai",
                return_value={
                    "ok": True,
                    "letter": "Madame, Monsieur,\n\nVersion polie par IA sans hallucination.",
                    "cv_overrides": {},
                    "cv_updated": False,
                    "warnings": [],
                },
            ),
        ):
            _created, summary = generate_offer_kit(
                self.handle,
                data_dir=self.data_dir,
                profile_file=self.profile_path,
                offer_id=offer_id,
            )
        self.assertEqual(summary.offer_id, offer_id)
        letter_file = next((self.data_dir / "lettres").glob("*.json"))
        saved = json.loads(letter_file.read_text(encoding="utf-8"))
        self.assertTrue(saved.get("ai"))
        self.assertIn("Version polie par IA", saved["letter"])

        # Protect "Édité manuellement" from template regeneration unless LM_FORCE=1
        saved["info"] = "Édité manuellement"
        saved["letter"] = "Madame, Monsieur,\n\nLettre rédigée à la main."
        letter_file.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")

        deps = LetterDeps(
            folder=lambda: self.data_dir / "lettres",
            get_profile=lambda: self.cfg,
            ensure_private_directory=lambda p: ensure_private_directory(
                p, trusted_root=self.data_dir
            ),
            protect_private_file=lambda _p: None,
            write_private_text=lambda p, txt: p.write_text(txt, encoding="utf-8"),
            read_offer_page=lambda _u: "Description brute",
            html_to_pdf=lambda _h, _p: None,
            profile_fingerprint=lambda: "fp-test",
            ai_profile=lambda: "",
            name_override=lambda: "",
            sender_name=lambda: "",
        )
        save_letter(
            deps,
            {"url": offer.url, "title": offer.title, "name": "Alan", "city": "Paris"},
            page_text="Description brute",
        )
        after = load_letter(deps, offer.url)
        assert after is not None
        self.assertIn("Lettre rédigée à la main", after["letter"])

    def test_job_body_avoids_fabricated_retail_claims(self) -> None:
        save_profile_payload(
            {
                "schema_version": 2,
                "candidate": {
                    "name": "Alex Martin",
                    "level": "L3 Informatique",
                    "school": "Lyon 1",
                },
                "preset": "student_job_only",
                "contracts": ["job"],
                "zones": [{"name": "Lyon", "lat": 45.76, "lon": 4.83, "km": 15}],
                "experiences": [{"role": "Support IT", "company": "Campus"}],
                "projects": [],
                "job_profile": {
                    "retail_context": "",
                    "confirmed_tasks": [],
                    "summary_sentences": [],
                },
            },
            path=self.profile_path,
        )
        cfg_clean = load_profile(self.profile_path)
        letter = job_body(
            cfg_clean,
            "Alex Martin",
            "Boulangerie Test",
            "Lyon",
            "Équipier polyvalent",
            "accueil des clients",
        )
        self.assertNotIn("magasin", letter.lower())
        self.assertIn("Support IT (Campus)", letter)

    def test_duration_parser_ignores_post_age_and_trial_mentions(self) -> None:
        noisy = (
            "Entreprise créée il y a 6 mois. Période d'essai 2 mois. Expérience 6 mois appréciée."
        )
        lo, hi, _ = parse_duration_range(noisy)
        self.assertIsNone(lo)
        self.assertIsNone(hi)

        rejected, verdict, _notes = duration_verdict(
            NormalizedOffer(
                id="dur-1",
                url="https://example.org/dur-1",
                title="Stage développeur 8 semaines",
                company="Test SAS",
                description="Entreprise créée il y a 6 mois, ambiance startup.",
            ),
            cfg=self.cfg,
        )
        self.assertFalse(rejected)
        self.assertEqual(verdict, "")
        # Verify title takes precedence over longer body duration (6 mois) -> shorter 8 semaines note
        _rej, _verdict, notes_short = duration_verdict(
            NormalizedOffer(
                id="dur-2",
                url="https://example.org/dur-2",
                title="Stage développeur 8 semaines",
                company="Test SAS",
                description="Stage de 8 semaines uniquement.",
            ),
            cfg=self.cfg,
        )
        self.assertIn("8 semaines", " ".join(notes_short))

        # Verify incompatible duration in title overrides post-age text in body and triggers rejection
        rejected_long, verdict_long, _ = duration_verdict(
            NormalizedOffer(
                id="dur-3",
                url="https://example.org/dur-3",
                title="Stage développeur 10 mois",
                company="Test SAS",
                description="Entreprise créée il y a 2 mois.",
            ),
            cfg=self.cfg,
        )
        self.assertTrue(rejected_long)
        self.assertIn("10 mois", verdict_long)

    def test_sirene_unknown_band_and_channel_and_filter_endpoints(self) -> None:
        unknown_aid = alternance_aid_details_2026("", degree_level="bac3_5")
        self.assertFalse(unknown_aid["is_pme"])
        self.assertEqual(unknown_aid["aid_amount_eur"], 0)
        self.assertIn("non précisé", unknown_aid["pitch"])

        self.assertTrue(is_manual_channel("copilot-ashby"))
        self.assertFalse(is_manual_channel("auto-email"))

        token = "T" * 40
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}

                o = NormalizedOffer(
                    id="ashby-1",
                    url="https://jobs.ashbyhq.com/qonto/1",
                    title="Stage IT",
                    company="Qonto",
                    city="Paris",
                    contract="Stage",
                    source="ashby",
                )
                offers_store.save_offer(
                    self.handle,
                    o,
                    Score(
                        value=85,
                        parts={
                            "contrat": 25,
                            "lieu": 15,
                            "compétences": 35,
                            "niveau": 10,
                            "fraîcheur": 0,
                        },
                    ),
                )

                resp = client.post(
                    "/api/v1/applications/manual",
                    headers=headers,
                    json={"offer_id": "ashby-1", "channel": "copilot-ashby", "note": "Extension"},
                )
                self.assertEqual(resp.status_code, 201)
                apps_res = client.get("/api/v1/applications", headers=headers).json()
                self.assertEqual(apps_res["items"][0]["channel"], "copilot-ashby")

                # Update offer status to interview & verify /applications?status=interview
                offers_store.set_status(self.handle, "ashby-1", "interview", "Entretien planifié")
                iv_res = client.get("/api/v1/applications?status=interview", headers=headers)
                self.assertEqual(iv_res.status_code, 200)
                self.assertEqual(iv_res.json()["total"], 1)

                # Bad Host header rejected (DNS rebinding guard)
                bad_host = client.get("/api/v1/status", headers={"Host": "evil.example.org"})
                self.assertEqual(bad_host.status_code, 400)
                # Cache-Control: no-store present on API responses
                st = client.get("/api/v1/status", headers=headers)
                self.assertEqual(st.headers.get("cache-control"), "no-store")
                offers_store.set_status(self.handle, "ashby-1", "replied", "Réponse reçue")
                rep_res = client.get("/api/v1/applications?status=replied", headers=headers)
                self.assertEqual(rep_res.status_code, 200)
                self.assertEqual(rep_res.json()["total"], 1)
                withdraw = client.post(
                    "/api/v1/offers/ashby-1/withdraw-manual",
                    headers=headers,
                    json={},
                )
                self.assertIn(withdraw.status_code, (200, 404))

    def test_env_escaping_ats_slugs_url_scheme_and_rgpd_purge(self) -> None:
        secret_val = 's3cr3t$with"quotes`and\\slash'
        runtime_settings.save_runtime_settings(
            self.data_dir,
            {"ft_client_id": "ft-demo-id", "ft_client_secret": secret_val},
        )
        loaded = load_runtime_env(self.data_dir)
        self.assertEqual(loaded["FT_CLIENT_SECRET"], secret_val)

        parsed_slugs = parse_company_slugs("../evil:Bad, alan:Alan", (("qonto", "Qonto"),))
        self.assertEqual(parsed_slugs, (("alan", "Alan"),))

        added = ingest_offers(
            self.handle,
            self.cfg,
            [{"title": "Stage XSS", "url": "javascript:alert(1)", "company": "Bad"}],
        )
        self.assertEqual(added, 0)

        # fs_privacy enforces 0700 even on pre-existing dirs when trusted_root=None
        existing_dir = self.data_dir / "tight_dir"
        existing_dir.mkdir(mode=0o755)
        if os.name != "nt":
            existing_dir.chmod(0o755)
        ensure_private_directory(existing_dir)
        self.assertTrue(existing_dir.is_dir())
        if os.name != "nt":
            self.assertEqual(existing_dir.stat().st_mode & 0o777, 0o700)

        # RGPD purge removes interviews/, .env, and runtime-settings.json
        iv_dir = self.data_dir / "interviews"
        iv_dir.mkdir()
        (iv_dir / "note.json").write_text("{}", encoding="utf-8")
        purge_rgpd_data(self.handle, profile_path=self.profile_path)
        self.assertFalse(iv_dir.exists())
        self.assertFalse((self.data_dir / ".env").exists())
        self.assertFalse((self.data_dir / "runtime-settings.json").exists())

    def test_frontend_presets_and_extension_icons_integrity(self) -> None:
        presets_path = (
            REPO_ROOT / "src" / "career_copilot" / "profile" / "presets_data" / "presets.json"
        )
        presets_data = json.loads(presets_path.read_text(encoding="utf-8"))
        preset_ids = set(presets_data["presets"].keys())

        crit_tsx = (
            REPO_ROOT / "frontend" / "src" / "components" / "SearchCriteriaSection.tsx"
        ).read_text(encoding="utf-8")
        for pid in (
            "it_infra_cyber",
            "software_data",
            "engineering_industry",
            "business_marketing",
            "student_job_only",
        ):
            self.assertIn(pid, preset_ids)
            self.assertIn(f'id: "{pid}"', crit_tsx)

        ext_dir = REPO_ROOT / "extension"
        manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
        for icon_name in ("icon-16.png", "icon-48.png", "icon-128.png"):
            self.assertTrue((ext_dir / icon_name).is_file())
            self.assertIn(icon_name, json.dumps(manifest))
        self.assertEqual(manifest["icons"]["48"], "icon-48.png")


if __name__ == "__main__":
    unittest.main()
