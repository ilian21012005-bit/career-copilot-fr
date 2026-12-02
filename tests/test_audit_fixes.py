"""Regression tests for audit fixes: letter PDF dedup, contract isolation, FT env aliases, setup."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.api.service import CareerApiService
from career_copilot.cli import main as cli_main
from career_copilot.cv.ats_check import extract_pdf_text
from career_copilot.cv.typst_engine import _split_letter_paragraphs
from career_copilot.demo import seed_demo_workspace
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.scoring.engine import evaluate
from career_copilot.sources.importer import import_offer_from_url_or_text
from career_copilot.sources.providers import francetravail as ft_provider
from career_copilot.store import DatabaseHandle
from career_copilot.store import applications as apps_store
from career_copilot.store import offers as offers_store


def _make_offer(title: str, contract: str, desc: str) -> SimpleNamespace:
    return SimpleNamespace(
        id="audit-offer",
        url="https://example.org/offres/audit",
        title=title,
        company="Exemple SAS",
        city="Lyon",
        department="69",
        contract=contract,
        posted_days=1,
        description=desc,
        missions="",
        profile="",
        benefits="",
        apply_mode="direct",
        latitude=45.764,
        longitude=4.8357,
    )


class AuditFixesTest(unittest.TestCase):
    def test_typst_letter_pdf_has_no_duplicate_header_objet_or_signature(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)

            for offer_id in (
                "demo-stage-devsecops-lyon",
                "demo-alt-devops-lyon",
                "demo-job-mediatheque-lyon",
            ):
                svc.generate_offer_kit(offer_id, template="classique_fr")
                pdf_bytes, _name = svc.get_offer_letter_pdf(offer_id)
                pdf_file = data_dir / f"{offer_id}-check.pdf"
                pdf_file.write_bytes(pdf_bytes)
                text = extract_pdf_text(pdf_file)
                self.assertEqual(
                    text.count("Objet :"), 1, f"Objet dupliqué pour {offer_id}:\n{text}"
                )
                self.assertEqual(
                    text.count("Alex Martin"),
                    2,
                    f"Nom/signature dupliqué pour {offer_id} (attendu 2: en-tête + signature):\n{text}",
                )
                self.assertNotIn("Alex Martin | Lyon", text)

            # Manual edit with subject=None must preserve the existing letter subject.
            app = create_app(data_dir=data_dir, token="a" * 40)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {'a' * 40}"}
            put_resp = client.put(
                "/api/v1/offers/demo-stage-devsecops-lyon/letter",
                json={
                    "subject": None,
                    "letter": (
                        "Madame, Monsieur,\n\n"
                        "Je confirme mon vif intérêt pour le poste DevSecOps à Lyon.\n\n"
                        "Cordialement,\n\nAlex Martin"
                    ),
                },
                headers=headers,
            )
            self.assertEqual(put_resp.status_code, 200)
            edited_pdf, _ = svc.get_offer_letter_pdf("demo-stage-devsecops-lyon")
            edited_file = data_dir / "edited-letter.pdf"
            edited_file.write_bytes(edited_pdf)
            edited_text = extract_pdf_text(edited_file)
            self.assertIn("Candidature au stage", edited_text)
            self.assertEqual(edited_text.count("Objet :"), 1)
            self.assertEqual(edited_text.count("Alex Martin"), 2)

    def test_independent_contract_modes_reject_unselected_tracks(self) -> None:
        stage_offer = _make_offer(
            "Stage Analyste SOC Linux Python",
            "Stage",
            "Stage 16 semaines Linux Python Docker",
        )
        alt_offer = _make_offer(
            "Alternance Analyste SOC Linux Python",
            "Alternance",
            "Alternance 12 mois Linux Python Docker",
        )
        job_offer = _make_offer(
            "Job étudiant Assistant Médiathèque (Samedis)",
            "job_etudiant",
            "Temps partiel 10h/semaine samedi accueil étudiant",
        )

        with tempfile.TemporaryDirectory() as tmp:
            p_stage = Path(tmp) / "stage_only.json"
            save_profile_payload(
                build_example_profile_v2(cities=("lyon",), contracts=("stage",)),
                path=p_stage,
            )
            cfg_stage = load_profile(p_stage)
            self.assertFalse(evaluate(stage_offer, cfg=cfg_stage).rejected)
            self.assertTrue(evaluate(alt_offer, cfg=cfg_stage).rejected)
            self.assertTrue(evaluate(job_offer, cfg=cfg_stage).rejected)

            p_alt = Path(tmp) / "alt_only.json"
            save_profile_payload(
                build_example_profile_v2(cities=("lyon",), contracts=("alternance",)),
                path=p_alt,
            )
            cfg_alt = load_profile(p_alt)
            self.assertTrue(evaluate(stage_offer, cfg=cfg_alt).rejected)
            self.assertFalse(evaluate(alt_offer, cfg=cfg_alt).rejected)
            self.assertTrue(evaluate(job_offer, cfg=cfg_alt).rejected)

            p_job = Path(tmp) / "job_only.json"
            save_profile_payload(
                build_example_profile_v2(cities=("lyon",), contracts=("job",)),
                path=p_job,
            )
            cfg_job = load_profile(p_job)
            self.assertTrue(evaluate(stage_offer, cfg=cfg_job).rejected)
            self.assertTrue(evaluate(alt_offer, cfg=cfg_job).rejected)
            self.assertFalse(evaluate(job_offer, cfg=cfg_job).rejected)

    def test_france_travail_accepts_both_ft_and_france_travail_env_aliases(self) -> None:
        self.assertTrue(ft_provider.enabled({"FT_CLIENT_ID": "id", "FT_CLIENT_SECRET": "sec"}))
        self.assertTrue(
            ft_provider.enabled(
                {"FRANCE_TRAVAIL_CLIENT_ID": "id2", "FRANCE_TRAVAIL_CLIENT_SECRET": "sec2"}
            )
        )
        self.assertFalse(ft_provider.enabled({}))

        captured_bodies: list[bytes] = []

        def fake_fetch(url: str, **kwargs: object):
            if "access_token" in url:
                captured_bodies.append(bytes(kwargs.get("body") or b""))  # type: ignore[arg-type]
                return 200, json.dumps({"access_token": "tok"}).encode()
            return 204, b"", url, {}

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.json"
            save_profile_payload(build_example_profile_v2(cities=("lyon",)), path=p)
            cfg = load_profile(p)
            ft_provider.search(
                {
                    "FRANCE_TRAVAIL_CLIENT_ID": "alias-id",
                    "FRANCE_TRAVAIL_CLIENT_SECRET": "alias-sec",
                },
                "stage",
                cfg,
                fetcher=fake_fetch,
            )
        self.assertTrue(captured_bodies)
        self.assertIn(b"client_id=alias-id", captured_bodies[0])
        self.assertIn(b"client_secret=alias-sec", captured_bodies[0])

    def test_setup_roundtrip_exposes_schedule_and_preserves_experiences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            token = "b" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            before = client.get("/api/v1/setup", headers=headers)
            self.assertEqual(before.status_code, 200)
            cand = before.json()["candidate"]
            self.assertEqual(cand["name"], "Alex Martin")
            self.assertEqual(cand["email"], "alex.martin@example.org")
            self.assertEqual(cand["weeks"], "16")
            self.assertTrue(cand["start"])

            put_resp = client.put(
                "/api/v1/setup",
                json={
                    "contracts": ["stage", "job"],
                    "job_radius_km": 12.0,
                    "job_zones": [
                        {"name": "Villeurbanne", "lat": 45.7667, "lon": 4.8833, "km": 12.0}
                    ],
                    "job_availability": {
                        "exclude_sunday": True,
                        "part_time_only": True,
                        "max_weekly_hours": 18,
                    },
                    "candidate": {"weeks": 20},
                },
                headers=headers,
            )
            self.assertEqual(put_resp.status_code, 200)
            body = put_resp.json()
            self.assertEqual(body["contracts"], ["stage", "job"])
            self.assertEqual(body["job_radius_km"], 12.0)
            self.assertEqual(body["job_zones"][0]["name"], "Villeurbanne")
            self.assertEqual(body["job_availability"]["max_weekly_hours"], 18)
            self.assertEqual(body["candidate"]["weeks"], "20")

            # Verify experiences and projects were preserved by partial merge!
            reloaded = load_profile(data_dir / "candidate-profile.json")
            self.assertGreaterEqual(len(reloaded.experiences), 2)
            self.assertGreaterEqual(len(reloaded.projects), 2)

    def test_split_letter_paragraphs_strict_metadata_and_body_preservation(self) -> None:
        # Minimal header + "Fait le ..." dateline + Objet must all be stripped.
        stripped = _split_letter_paragraphs(
            "Alex Martin\n\nFait le 1 décembre 2026\n\nObjet : Stage\n\nMadame, Monsieur,\n\nCorps.",
            candidate_name="Alex Martin",
        )
        self.assertEqual(stripped, ["Madame, Monsieur,", "Corps."])

        # Single-newline metadata before body must keep greeting/body intact.
        single_nl = _split_letter_paragraphs(
            "Objet : Candidature\nMadame, Monsieur,\n\nPremier paragraphe.",
            candidate_name="Alex Martin",
        )
        self.assertEqual(single_nl, ["Madame, Monsieur,", "Premier paragraphe."])

        # Normal French body sentences with ", le " or "|" must NEVER be deleted.
        body_comma_le = _split_letter_paragraphs(
            "Étudiant en M1, le poste proposé correspond à mon parcours.\n\nCordialement.",
            candidate_name="Alex Martin",
        )
        self.assertEqual(
            body_comma_le,
            ["Étudiant en M1, le poste proposé correspond à mon parcours.", "Cordialement."],
        )

        body_pipe = _split_letter_paragraphs(
            "Passionné par Linux | Docker | Sécurité, je postule chez vous.\n\nCordialement.",
            candidate_name="Alex Martin",
        )
        self.assertEqual(
            body_pipe,
            ["Passionné par Linux | Docker | Sécurité, je postule chez vous.", "Cordialement."],
        )

    def test_applications_status_sync_and_total_count_beyond_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)

            # demo-alt-soc-paris has offer status "interview" -> applications list must reflect it.
            all_apps = svc.list_applications(limit=10)
            by_oid = {a.offer_id: a for a in all_apps.items}
            self.assertEqual(by_oid["demo-alt-soc-paris"].status, "interview")
            self.assertEqual(by_oid["demo-alt-infra-lyon"].status, "sent")

            # Total must reflect SQL COUNT(*), not len(items) when limit < total.
            limited = svc.list_applications(limit=1)
            self.assertEqual(len(limited.items), 1)
            self.assertEqual(limited.total, 2)

            # Updating an offer to replied must reflect on subsequent list_applications.
            offers_store.set_status(svc.handle, "demo-alt-infra-lyon", "replied")
            after_reply = {a.offer_id: a.status for a in svc.list_applications(limit=10).items}
            self.assertEqual(after_reply["demo-alt-infra-lyon"], "replied")

            # Confirm extra app count stays exact even with >2 entries.
            apps_store.confirm(svc.handle, "demo-stage-reseau-lyon", channel="candidature-manuelle")
            self.assertEqual(svc.list_applications(limit=1).total, 3)

    def test_importer_dual_zone_job_fallback_and_track_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            prof = build_example_profile_v2(cities=("paris",), contracts=("stage", "job"))
            prof["job_zones"] = [
                {"name": "Lyon", "lat": 45.764, "lon": 4.8357, "km": 15.0, "department": "69"}
            ]
            p_path = data_dir / "candidate-profile.json"
            save_profile_payload(prof, path=p_path)
            handle = DatabaseHandle.for_path(data_dir / "career-copilot.db", data_dir=data_dir)

            # Job import without city must fall back to job_zones[0] (Lyon), not Paris.
            job_res = import_offer_from_url_or_text(
                {"title": "Employé polyvalent temps partiel étudiant", "contract": "job_etudiant"},
                handle=handle,
                profile_path=p_path,
            )
            self.assertEqual(job_res["offer"]["city"], "Lyon")
            self.assertEqual(job_res["offer"]["location_status"], "in_zone")
            self.assertFalse(job_res["offer"]["rejected"])

            # Alternant & Internship track classification and SQL filter alignment.
            alt_res = import_offer_from_url_or_text(
                {"title": "Alternant SOC Linux", "city": "Paris"},
                handle=handle,
                profile_path=p_path,
            )
            self.assertEqual(alt_res["offer"]["contract"], "Alternance")
            import_offer_from_url_or_text(
                {"title": "Cybersecurity Internship", "city": "Paris", "contract": ""},
                handle=handle,
                profile_path=p_path,
            )
            svc = CareerApiService(data_dir=data_dir, profile_path=p_path)
            alt_titles = [o.title for o in svc.list_offers(track="alternance").items]
            stage_titles = [o.title for o in svc.list_offers(track="stage").items]
            job_titles = [o.title for o in svc.list_offers(track="job").items]
            self.assertIn("Alternant SOC Linux", alt_titles)
            self.assertIn("Cybersecurity Internship", stage_titles)
            self.assertIn("Employé polyvalent temps partiel étudiant", job_titles)
            self.assertNotIn("Alternant SOC Linux", stage_titles)

    def test_france_travail_alternance_strips_stage_prefix_and_uses_job_radius(self) -> None:
        captured_urls: list[str] = []

        def fake_fetch(url: str, **kwargs: object):
            if "access_token" in url:
                return 200, json.dumps({"access_token": "tok"}).encode()
            captured_urls.append(url)
            return 200, json.dumps({"resultats": []}).encode(), url, {}

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.json"
            prof = build_example_profile_v2(cities=("lyon",), contracts=("alternance", "job"))
            prof["job_radius_km"] = 12.0
            save_profile_payload(prof, path=p)
            cfg = load_profile(p)
            env = {"FT_CLIENT_ID": "id", "FT_CLIENT_SECRET": "sec"}
            ft_provider.search(env, "alternance", cfg, fetcher=fake_fetch)
            self.assertTrue(captured_urls)
            for u in captured_urls:
                self.assertNotIn("alternance+stage", u.lower())
                self.assertIn("alternance", u.lower())

            captured_urls.clear()
            ft_provider.search(env, "job", cfg, fetcher=fake_fetch)
            self.assertTrue(captured_urls)
            self.assertTrue(all("distance=12" in u for u in captured_urls))

    def test_rescore_endpoint_cli_and_letter_update_preserves_dossier_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            token = "c" * 40
            app = create_app(data_dir=data_dir, token=token)
            client = TestClient(app)
            headers = {"Authorization": f"Bearer {token}"}

            # Switch to stage-only and rescore via API.
            put_setup = client.put("/api/v1/setup", json={"contracts": ["stage"]}, headers=headers)
            self.assertEqual(put_setup.status_code, 200)
            rescore = client.post("/api/v1/offers/rescore", headers=headers)
            self.assertEqual(rescore.status_code, 200)
            body = rescore.json()
            self.assertEqual(body["total_offers"], 8)
            self.assertGreaterEqual(body["rejected_offers"], 4)

            # Alternance & Job offers must now be rejected (score <= 20), while lifecycle statuses stay intact!
            soc_alt = client.get("/api/v1/offers/demo-alt-soc-paris", headers=headers).json()
            job_med = client.get("/api/v1/offers/demo-job-mediatheque-lyon", headers=headers).json()
            stage_dev = client.get(
                "/api/v1/offers/demo-stage-devsecops-lyon", headers=headers
            ).json()
            self.assertLessEqual(soc_alt["score"], 20)
            self.assertEqual(soc_alt["status"], "interview")
            self.assertLessEqual(job_med["score"], 20)
            self.assertGreaterEqual(stage_dev["score"], 75)

            # Verify CLI `rescore` exits 0 cleanly.
            self.assertEqual(cli_main(["--data-dir", str(data_dir), "rescore", "--json"]), 0)

            # Editing letter must preserve `template` and `ats_check` in dossier.json and 0600 mode.
            put_letter = client.put(
                "/api/v1/offers/demo-stage-devsecops-lyon/letter",
                json={
                    "subject": None,
                    "letter": (
                        "Madame, Monsieur,\n\n"
                        "Étudiant en M1, le poste proposé correspond à mon parcours Linux | Docker.\n\n"
                        "Cordialement,\n\nAlex Martin"
                    ),
                },
                headers=headers,
            )
            self.assertEqual(put_letter.status_code, 200)
            dossier_path = data_dir / "kits" / "demo-stage-devsecops-lyon" / "dossier.json"
            dossier = json.loads(dossier_path.read_text(encoding="utf-8"))
            self.assertEqual(dossier.get("template"), "classique_fr")
            self.assertIsNotNone(dossier.get("ats_check"))
            letter_pdf = Path(dossier["files"]["letter"])
            self.assertTrue(letter_pdf.is_file())
            if os.name != "nt":
                self.assertEqual(letter_pdf.stat().st_mode & 0o777, 0o600)
            extracted = extract_pdf_text(letter_pdf)
            self.assertIn("Linux | Docker", extracted)


if __name__ == "__main__":
    unittest.main()
