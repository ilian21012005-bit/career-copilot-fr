"""Regression tests for v6.2 pipeline hardening (LDM bridge, PDF naming, dedup, followups, ext)."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from career_copilot.ai.bridge import clean_and_verify_bridge_reply
from career_copilot.api.ai_service import apply_offer_bridge_reply
from career_copilot.api.schemas import ApplicationCreateRequest, OfferStatusUpdate
from career_copilot.api.service import CareerApiService
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.text_utils import url_key
from career_copilot.profile import (
    build_config_from_normalized,
    build_example_profile_v2,
    save_profile_payload,
    validate_and_normalize_profile_payload,
)
from career_copilot.scoring.engine import evaluate
from career_copilot.sources.common import NormalizedOffer
from career_copilot.sources.importer import import_offer_from_url_or_text
from career_copilot.store import offers as offers_store
from career_copilot.store.offers_dedup import canonicalize_offer_url

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_cfg():
    raw = build_example_profile_v2(preset_id="it_infra_cyber", cities=("lyon",))
    normalized = validate_and_normalize_profile_payload(raw)
    return build_config_from_normalized(normalized, path=None, configured=True, source_version=2)


class V62PipelineHardeningTest(unittest.TestCase):
    def test_bridge_preserves_french_closing_and_strips_assistant_chatter(self) -> None:
        cfg = _make_cfg()
        raw = (
            "### Proposition de lettre de motivation\n\n"
            "Voici une version adaptée à l'offre.\n\n"
            "Madame, Monsieur,\n\n"
            "Votre équipe automatise ses environnements Linux à Lyon. "
            "Lors de mon stage chez Rhône Cloud Services, j'ai déployé 12 VM Debian avec Ansible.\n\n"
            "N'hésitez pas à me contacter pour convenir d'un entretien à votre convenance.\n\n"
            "Je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées.\n\n"
            "Souhaitez-vous que je raccourcisse un paragraphe ?"
        )
        cleaned, _warnings = clean_and_verify_bridge_reply(raw, cfg)
        self.assertNotIn("Proposition de lettre", cleaned)
        self.assertNotIn("Voici une version", cleaned)
        self.assertNotIn("Souhaitez-vous", cleaned)
        self.assertIn("N'hésitez pas à me contacter pour convenir d'un entretien", cleaned)
        self.assertIn("salutations distinguées", cleaned)

    def test_apply_bridge_reply_without_compile_and_is_customized_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)
            offers = svc.list_offers(limit=10).items
            fresh_offer = next(o for o in offers if not o.has_kit)

            svc.generate_offer_kit(fresh_offer.id, allow_ai=False)
            draft_res = svc.get_offer_letter(fresh_offer.id)
            self.assertFalse(draft_res.is_customized)

            pasted = (
                "Bien sûr, voici la lettre prête à envoyer :\n\n"
                "Madame, Monsieur,\n\n"
                "C'est avec un vif intérêt que je candidate au poste proposé à Lyon. "
                "J'ai administré des serveurs Linux et automatisé des déploiements avec Ansible et Docker.\n\n"
                "Je reste à votre disposition pour échanger lors d'un entretien.\n\n"
                "Cordialement,"
            )
            applied = apply_offer_bridge_reply(svc, fresh_offer.id, pasted, compile_pdf=False)
            self.assertFalse(applied.pdf_ready)
            self.assertNotIn("Bien sûr", applied.letter)
            self.assertTrue(
                any(
                    "générique" in w.lower() or "vif intérêt" in w.lower() for w in applied.warnings
                )
            )

            after_res = svc.get_offer_letter(fresh_offer.id)
            self.assertTrue(after_res.is_customized)

    def test_letter_pdf_download_filename_uses_candidate_and_company_slug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)
            prepared = next(o for o in svc.list_offers(limit=10).items if o.has_kit)
            pdf_bytes, filename = svc.get_offer_letter_pdf(prepared.id)
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
            self.assertTrue(filename.startswith("Lettre-Alex-Martin-"))
            self.assertTrue(filename.endswith(".pdf"))
            self.assertNotIn(prepared.id, filename)

    def test_canonical_url_and_cross_source_dedup_preserve_letter_and_refresh_score(self) -> None:
        self.assertEqual(
            canonicalize_offer_url(
                "https://boards.greenhouse.io/capgemini/jobs/999/apply/?utm_source=linkedin&gh_src=abc#form"
            ),
            "https://boards.greenhouse.io/capgemini/jobs/999",
        )
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            prof_path = data_dir / "candidate-profile.json"
            save_profile_payload(build_example_profile_v2(cities=("lyon",)), path=prof_path)
            svc = CareerApiService(data_dir=data_dir)
            cfg = _make_cfg()

            old_url = "https://agg.example.org/offers/cap-1"
            first = NormalizedOffer(
                id="agg-cap-1",
                url=old_url,
                title="Stage Administrateur Systèmes Linux (H/F)",
                company="Capgemini SAS",
                city="Lyon",
                department="69",
                contract="Stage",
                description="Stage IT Lyon.",
                zone="Lyon",
                location_status="in_zone",
            )
            score1 = evaluate(first, cfg=cfg)
            offers_store.save_offer(svc.handle, first, score1)

            lettres_dir = data_dir / "lettres"
            lettres_dir.mkdir(parents=True, exist_ok=True)
            (lettres_dir / f"{url_key(old_url)}.json").write_text(
                json.dumps(
                    {
                        "url": old_url,
                        "subject": "Candidature – Linux",
                        "letter": "Madame, Monsieur,\nMa lettre personnalisée pour Capgemini.",
                        "info": "Édité manuellement",
                    }
                ),
                encoding="utf-8",
            )

            ats_url = "https://boards.greenhouse.io/capgemini/jobs/999"
            second = NormalizedOffer(
                id="gh-cap-999",
                url=ats_url,
                title="Stage - Administrateur Systèmes Linux F/H",
                company="Capgemini Engineering",
                city="Lyon",
                department="69",
                contract="Stage",
                description=(
                    "Stage de 16 semaines administration Linux, Docker, Ansible, Terraform, "
                    "réseau, supervision Prometheus/Grafana et cybersécurité CI/CD à Lyon."
                ),
                zone="Lyon",
                location_status="in_zone",
                apply_mode="greenhouse",
            )
            score2 = evaluate(second, cfg=cfg)
            offers_store.save_offer(svc.handle, second, score2)

            with svc.handle.db() as conn:
                total = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
            self.assertEqual(total, 1)

            upgraded = offers_store.get(svc.handle, "agg-cap-1")
            assert upgraded is not None
            self.assertEqual(upgraded["url"], ats_url)
            self.assertGreaterEqual(int(upgraded["score"]), score1.value)

            # Prepared letter must NOT be orphaned after URL upgrade
            letter = svc.get_offer_letter("agg-cap-1")
            self.assertIn("lettre personnalisée pour Capgemini", letter.letter)
            self.assertTrue(letter.is_customized)
            if os.name != "nt":
                copied_mode = stat.S_IMODE(
                    (lettres_dir / f"{url_key(ats_url)}.json").stat().st_mode
                )
                self.assertEqual(copied_mode, 0o600)

            # Re-importing from extension on /apply?utm_source=... reuses existing offer
            imported = import_offer_from_url_or_text(
                {
                    "url": f"{ats_url}/apply?utm_source=extension",
                    "title": "Stage Administrateur Systèmes Linux",
                    "company": "Capgemini",
                    "text": "Formulaire candidature",
                    "fetch_remote": False,
                },
                handle=svc.handle,
                profile_path=prof_path,
            )
            self.assertEqual(imported["offer"]["id"], "agg-cap-1")

    def test_rejected_status_and_followup_acknowledgement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)
            offers = svc.list_offers(status="new,shortlist,prepared", limit=10).items
            off_a, off_b = offers[0].id, offers[1].id

            svc.create_application(ApplicationCreateRequest(offer_id=off_a, note="Envoyé A"))
            svc.create_application(ApplicationCreateRequest(offer_id=off_b, note="Envoyé B"))
            ten_days_ago = (datetime.now().astimezone() - timedelta(days=10)).isoformat(
                timespec="seconds"
            )
            with svc.handle.db() as conn:
                conn.execute(
                    "UPDATE applications SET applied_at = ? WHERE offer_id IN (?, ?)",
                    (ten_days_ago, off_a, off_b),
                )

            fu_before = svc.list_followups(due_only=True)
            due_ids = {c.offer_id for c in fu_before.candidates}
            self.assertIn(off_a, due_ids)
            self.assertIn(off_b, due_ids)

            svc.update_offer_status(off_a, OfferStatusUpdate(status="rejected"))
            rejected_apps = svc.list_applications(status="rejected").items
            self.assertEqual([a.offer_id for a in rejected_apps], [off_a])

            fu_after_rej = svc.list_followups(due_only=True)
            self.assertNotIn(off_a, {c.offer_id for c in fu_after_rej.candidates})
            self.assertIn(off_b, {c.offer_id for c in fu_after_rej.candidates})

            ack = svc.acknowledge_followup(off_b)
            self.assertTrue(ack.ok)
            fu_after_ack = svc.list_followups(due_only=True)
            self.assertNotIn(off_b, {c.offer_id for c in fu_after_ack.candidates})

    def test_extension_manifests_have_scripting_and_idempotent_iife(self) -> None:
        for fname in ("manifest.json", "manifest.firefox.json"):
            data = json.loads((REPO_ROOT / "extension" / fname).read_text(encoding="utf-8"))
            perms = set(data.get("permissions") or [])
            self.assertTrue({"storage", "activeTab", "scripting"}.issubset(perms), fname)
            host_perms = set(data.get("host_permissions") or [])
            self.assertNotIn("<all_urls>", host_perms)
            self.assertNotIn("https://*/*", host_perms)
        content_js = (REPO_ROOT / "extension" / "content.js").read_text(encoding="utf-8")
        popup_js = (REPO_ROOT / "extension" / "popup.js").read_text(encoding="utf-8")
        bg_js = (REPO_ROOT / "extension" / "background.js").read_text(encoding="utf-8")
        self.assertIn("__careerCopilotContentLoaded", content_js)
        self.assertIn("__careerCopilotContentLoaded", popup_js)
        self.assertIn("IFRAME_CAREER_HOST_RE.test(parsed.hostname)", content_js)
        self.assertNotIn("^(?:jobs|careers?", content_js)
        self.assertIn(".some(", content_js)
        self.assertIn("{ frameId: targetFrameId }", popup_js)
        self.assertIn("{ frameId: targetFrameId }", bg_js)

    def test_cold_marketing_cv_upload_does_not_leak_it_skills_and_status_syncs_apps(self) -> None:
        from career_copilot.api.discovery_service import update_offer_letter
        from career_copilot.api.schemas_discovery import OfferLetterUpdateRequest
        from career_copilot.cv_vault import save_uploaded_cv
        from career_copilot.letters.pdf_render import compile_letter_pdf_typst

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            svc = CareerApiService(data_dir=data_dir)
            pdf_tmp = data_dir / "cv_mkt.pdf"
            compile_letter_pdf_typst(
                pdf_tmp,
                candidate_name="Camille Dupont",
                header_lines=[
                    "Master 1 Marketing Digital | IAE Lyon",
                    "Lyon | 06 11 22 33 44 | camille@example.org",
                ],
                recipient="CV",
                dateline="Lyon",
                subject="CV Marketing",
                letter_text="Expérience marketing digital SEO SEA CRM HubSpot Google Analytics.",
                signature="Camille Dupont",
                trusted_root=data_dir,
            )
            save_uploaded_cv(
                data_dir,
                "stage",
                pdf_bytes=pdf_tmp.read_bytes(),
                filename="CV-Camille.pdf",
                auto_fill_profile=True,
                profile_path=svc.profile_file,
            )
            st = svc.get_setup()
            self.assertTrue(st.configured)
            self.assertEqual(st.preset, "business_marketing")
            self.assertEqual(st.min_score, 45)
            self.assertNotIn("ansible", st.owned_skills)
            self.assertNotIn("active directory", st.owned_skills)
            self.assertEqual([z["name"] for z in st.zones], ["Lyon"])

            # URL-less offer preserves is_customized=True after update_offer_letter
            imp = import_offer_from_url_or_text(
                {
                    "title": "Stage Marketing Digital",
                    "company": "Maison Lumière",
                    "city": "Lyon",
                    "text": "Campagnes SEO SEA et suivi CRM.",
                    "fetch_remote": False,
                },
                handle=svc.handle,
                profile_path=svc.profile_file,
            )
            oid = str(imp["offer"]["id"])
            with svc.handle.db() as conn:
                conn.execute("UPDATE offers SET url = '' WHERE id = ?", (oid,))
            body = (
                "Madame, Monsieur,\n\nJe candidate au stage Marketing Digital chez Maison Lumière "
                "à Lyon pour contribuer aux campagnes SEO et SEA.\n\nCordialement,\nCamille Dupont"
            )
            saved_letter = update_offer_letter(svc, oid, OfferLetterUpdateRequest(letter=body))
            self.assertTrue(saved_letter.is_customized)
            reloaded = svc.get_offer_letter(oid)
            self.assertTrue(reloaded.is_customized)
            self.assertNotIn("Objet :", reloaded.letter)

            # Updating status to interview auto-creates a tracked application and allows withdrawal
            svc.update_offer_status(oid, OfferStatusUpdate(status="interview"))
            apps = svc.list_applications().items
            self.assertEqual([a.offer_id for a in apps], [oid])
            withdrawn = svc.withdraw_manual_application(oid)
            self.assertTrue(withdrawn.changed)

    def test_save_letter_without_prior_kit_creates_kit_and_analytics_never_exceeds_100pct(
        self,
    ) -> None:
        from career_copilot.api.discovery_service import update_offer_letter
        from career_copilot.api.schemas_discovery import OfferLetterUpdateRequest

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)

            # Fresh offer with no prior kit
            fresh = svc.list_offers(status="new", limit=10).items[0]
            self.assertFalse(fresh.has_kit)

            body = (
                "Madame, Monsieur,\n\n"
                "Je candidate avec enthousiasme pour ce poste à Lyon. Mon expérience "
                "en Linux, Docker et automatisation correspond directement à vos besoins.\n\n"
                "Cordialement,\nAlex Martin"
            )
            update_offer_letter(svc, fresh.id, OfferLetterUpdateRequest(letter=body))
            refreshed = svc.get_offer(fresh.id)
            assert refreshed is not None
            self.assertTrue(refreshed.has_kit)
            pdf_bytes, fname = svc.get_offer_letter_pdf(fresh.id)
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))
            self.assertTrue(fname.endswith(".pdf"))

            # Switching an untracked offer to interview must NOT push reply_total > applications_total
            svc.update_offer_status(fresh.id, OfferStatusUpdate(status="interview"))
            analytics = svc.analytics()
            self.assertLessEqual(analytics.kpis.reply_total, analytics.kpis.applications_total)

    def test_bridge_redos_linear_and_alternance_interview_pitch_clean(self) -> None:
        import time

        from career_copilot.interview.storage import generate_deterministic_prep

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)
            cfg = svc._profile()

            # Adversarial whitespace/newline payloads must complete near-instantly (no O(N²) ReDoS)
            # and reject 2-char whitespace-padded junk cleanly with ValueError instead of crashing.
            t0 = time.monotonic()
            for payload in ("a" + "\n" * 11900 + "a", "a" + " " * 11900 + "a"):
                with self.assertRaises(ValueError):
                    clean_and_verify_bridge_reply(payload, cfg)
            valid_padded = (
                "Madame, Monsieur,\n\n"
                "Je candidate avec sérieux au poste proposé et je suis disponible dès cette semaine "
                "pour rejoindre votre équipe sur le terrain.\n" + "\n" * 11000 + "Cordialement,"
            )
            cleaned_padded, _ = clean_and_verify_bridge_reply(valid_padded, cfg)
            self.assertGreaterEqual(len(cleaned_padded), 100)
            self.assertLess(time.monotonic() - t0, 0.5)

            # Alternance interview pitch must NOT leak stage weeks or '.; ' punctuation
            prep = generate_deterministic_prep(
                {
                    "url": "https://example.org/offres/alt-soc",
                    "title": "Alternance Analyste SOC",
                    "company": "Bastion Cyber",
                    "city": "Lyon",
                    "campaign": "alternance",
                },
                lambda: cfg,
            )
            pitch = str(prep["pitch_2min"])
            self.assertNotIn("16 semaines", pitch)
            self.assertNotIn(". ;", pitch)
            self.assertIn("3 semaines entreprise", pitch)

            # Dockerfile must not hard-lock DISABLE_AI=1 (breaks Docker UI activation)
            dockerfile_txt = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
            self.assertNotIn("DISABLE_AI=1", dockerfile_txt)


if __name__ == "__main__":
    unittest.main()
