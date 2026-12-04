"""Tests for Multi-CV named vault, keyword auto-matching, explicit cv_id & telemetry guard."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.cv_vault import (
    create_uploaded_cv,
    get_uploaded_cv_bytes_by_id,
    list_cv_items,
    resolve_cv_entry_for_offer,
    save_uploaded_cv,
)
from career_copilot.cv_vault_store import MAX_TOTAL_CVS, safe_vault_file
from career_copilot.demo import seed_demo_workspace
from career_copilot.letters.pdf_render import compile_letter_pdf_typst
from career_copilot.profile import build_example_profile_v2, save_profile_payload


def _sample_pdf(tmp_dir: Path, slug: str, title: str, body: str) -> bytes:
    out = tmp_dir / f"_gen_{slug}.pdf"
    compile_letter_pdf_typst(
        out,
        candidate_name="Alex Martin",
        header_lines=["Lyon (69) | 06 00 00 00 00 | alex.martin@example.org"],
        recipient=title,
        dateline="Lyon",
        subject=title,
        letter_text=body,
        signature="Alex Martin",
        trusted_root=tmp_dir,
    )
    data = out.read_bytes()
    out.unlink(missing_ok=True)
    return data


class MultiCvVaultTest(unittest.TestCase):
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
        self.pdf_devsecops = _sample_pdf(
            self.data_dir,
            "devsecops",
            "CV Stage DevSecOps Cloud",
            "Docker, Terraform, Ansible, GitLab CI/CD, Kubernetes, automatisation Cloud Linux.",
        )
        self.pdf_soc = _sample_pdf(
            self.data_dir,
            "soc",
            "CV Stage Analyste SOC Cyber",
            "Wazuh SIEM, détection d'intrusion, analyse logs sécurité, SOC niveau 1 et réponse incident.",
        )
        self.pdf_reseau = _sample_pdf(
            self.data_dir,
            "reseau",
            "CV Stage Réseaux Supervision",
            "Administration réseau VLAN, routage BGP, supervision Prometheus Grafana, pare-feu.",
        )
        self.pdf_job = _sample_pdf(
            self.data_dir,
            "job",
            "CV Job Etudiant Week-end",
            "Accueil public, médiathèque, vente magasin, tenue de caisse et disponibilité samedis.",
        )
        self.token = "v61-multi-cv-token-" + ("k" * 24)
        self.headers = {"Authorization": f"Bearer {self.token}", "Host": "127.0.0.1:8765"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _b64(self, raw: bytes) -> str:
        return base64.b64encode(raw).decode("ascii")

    def test_multi_cv_crud_four_cvs_rename_move_and_default_invariants(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=self.token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                c1 = client.post(
                    "/api/v1/cvs",
                    headers=self.headers,
                    json={
                        "category": "stage",
                        "name": "Stage DevSecOps & Cloud",
                        "filename": "CV-DevSecOps.pdf",
                        "pdf_base64": self._b64(self.pdf_devsecops),
                    },
                )
                self.assertEqual(c1.status_code, 200, c1.text)
                id_dev = c1.json()["id"]
                self.assertTrue(c1.json()["is_default"])

                c2 = client.post(
                    "/api/v1/cvs",
                    headers=self.headers,
                    json={
                        "category": "stage",
                        "name": "Stage Analyste SOC",
                        "filename": "CV-SOC.pdf",
                        "pdf_base64": self._b64(self.pdf_soc),
                    },
                )
                self.assertEqual(c2.status_code, 200, c2.text)
                id_soc = c2.json()["id"]
                self.assertFalse(c2.json()["is_default"])

                c3 = client.post(
                    "/api/v1/cvs",
                    headers=self.headers,
                    json={
                        "category": "stage",
                        "name": "Stage Réseaux & Linux",
                        "filename": "CV-Reseau.pdf",
                        "pdf_base64": self._b64(self.pdf_reseau),
                    },
                )
                self.assertEqual(c3.status_code, 200, c3.text)
                id_net = c3.json()["id"]

                c4 = client.post(
                    "/api/v1/cvs",
                    headers=self.headers,
                    json={
                        "category": "job",
                        "name": "Job étudiant Week-end",
                        "filename": "CV-Job.pdf",
                        "pdf_base64": self._b64(self.pdf_job),
                    },
                )
                self.assertEqual(c4.status_code, 200, c4.text)
                self.assertTrue(c4.json()["is_default"])

                listed = client.get("/api/v1/cvs", headers=self.headers).json()
                self.assertEqual(listed["max_items"], MAX_TOTAL_CVS)
                self.assertEqual(len(listed["items"]), 4)
                stage_defaults = [
                    it for it in listed["items"] if it["category"] == "stage" and it["is_default"]
                ]
                self.assertEqual([it["id"] for it in stage_defaults], [id_dev])

                # Rename + promote id_soc as stage default
                p1 = client.patch(
                    f"/api/v1/cvs/item/{id_soc}",
                    headers=self.headers,
                    json={"name": "Stage SOC & SIEM", "is_default": True},
                )
                self.assertEqual(p1.status_code, 200, p1.text)
                self.assertEqual(p1.json()["name"], "Stage SOC & SIEM")
                self.assertTrue(p1.json()["is_default"])

                # Move id_net to alternance (empty) -> becomes alternance default
                p2 = client.patch(
                    f"/api/v1/cvs/item/{id_net}",
                    headers=self.headers,
                    json={"category": "alternance"},
                )
                self.assertEqual(p2.status_code, 200, p2.text)
                self.assertEqual(p2.json()["category"], "alternance")
                self.assertTrue(p2.json()["is_default"])

                # Moving a default CV (id_net) into non-empty job must NOT steal job's default
                job_id = next(
                    it["id"]
                    for it in listed["items"]
                    if it["category"] == "job" and it["is_default"]
                )
                p3 = client.patch(
                    f"/api/v1/cvs/item/{id_net}",
                    headers=self.headers,
                    json={"category": "job"},
                )
                self.assertEqual(p3.status_code, 200, p3.text)
                self.assertFalse(p3.json()["is_default"])
                mid_items = client.get("/api/v1/cvs", headers=self.headers).json()["items"]
                job_defaults = [
                    it["id"] for it in mid_items if it["category"] == "job" and it["is_default"]
                ]
                self.assertEqual(job_defaults, [job_id])

                # Download by item ID returns exact PDF bytes
                dl = client.get(f"/api/v1/cvs/item/{id_soc}.pdf", headers=self.headers)
                self.assertEqual(dl.status_code, 200)
                self.assertEqual(dl.content, self.pdf_soc)

                # Delete stage default (id_soc) -> remaining stage CV (id_dev) auto-promoted
                d1 = client.delete(f"/api/v1/cvs/item/{id_soc}", headers=self.headers)
                self.assertEqual(d1.status_code, 200, d1.text)
                self.assertTrue(d1.json()["removed"])
                after = client.get("/api/v1/cvs", headers=self.headers).json()["items"]
                stage_after = [it for it in after if it["category"] == "stage"]
                self.assertEqual(len(stage_after), 1)
                self.assertEqual(stage_after[0]["id"], id_dev)
                self.assertTrue(stage_after[0]["is_default"])

    def test_multi_cv_limit_20_and_legacy_put_replaces_default(self) -> None:
        for idx in range(MAX_TOTAL_CVS):
            cat = ("stage", "alternance", "job")[idx % 3]
            create_uploaded_cv(
                self.data_dir,
                category=cat,
                name=f"CV Variant {idx + 1}",
                pdf_bytes=self.pdf_devsecops,
                filename=f"CV-{idx + 1}.pdf",
            )
        self.assertEqual(len(list_cv_items(self.data_dir)), MAX_TOTAL_CVS)

        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=self.token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                too_many = client.post(
                    "/api/v1/cvs",
                    headers=self.headers,
                    json={
                        "category": "stage",
                        "name": "CV 21 interdit",
                        "filename": "CV-21.pdf",
                        "pdf_base64": self._b64(self.pdf_soc),
                    },
                )
                self.assertEqual(too_many.status_code, 400)
                self.assertIn("20 CV maximum", too_many.json()["detail"])
                self.assertEqual(len(list_cv_items(self.data_dir)), MAX_TOTAL_CVS)

                # Legacy PUT replaces the stage default even at limit 20
                legacy_put = client.put(
                    "/api/v1/cvs/stage",
                    headers=self.headers,
                    json={
                        "filename": "CV-Stage-Remplace.pdf",
                        "pdf_base64": self._b64(self.pdf_soc),
                    },
                )
                self.assertEqual(legacy_put.status_code, 200, legacy_put.text)
                self.assertEqual(len(list_cv_items(self.data_dir)), MAX_TOTAL_CVS)

    def test_keyword_auto_selection_explicit_cv_id_and_strict_404(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        # Clear seeded demo CV to control exact vault contents
        for item in list_cv_items(self.data_dir):
            from career_copilot.cv_vault import delete_uploaded_cv_by_id

            delete_uploaded_cv_by_id(self.data_dir, item["id"])

        dev_cv = create_uploaded_cv(
            self.data_dir,
            category="stage",
            name="Stage DevSecOps & Cloud",
            is_default=True,
            pdf_bytes=self.pdf_devsecops,
            filename="CV-DevSecOps.pdf",
        )
        soc_cv = create_uploaded_cv(
            self.data_dir,
            category="stage",
            name="Stage Analyste SOC",
            pdf_bytes=self.pdf_soc,
            filename="CV-SOC.pdf",
        )
        net_cv = create_uploaded_cv(
            self.data_dir,
            category="stage",
            name="Stage Réseaux Supervision",
            pdf_bytes=self.pdf_reseau,
            filename="CV-Reseau.pdf",
        )
        create_uploaded_cv(
            self.data_dir,
            category="job",
            name="Job étudiant Week-end",
            pdf_bytes=self.pdf_job,
            filename="CV-Job.pdf",
        )

        # Tie-break with zero keyword overlap -> picks stage default (dev_cv)
        neutral_offer = SimpleNamespace(
            title="Stage Assistant Projet",
            contract="Stage",
            description="Mission polyvalente organisation.",
            missions="",
            profile="",
            apply_mode="direct",
        )
        neutral_resolved = resolve_cv_entry_for_offer(self.data_dir, neutral_offer)
        self.assertIsNotNone(neutral_resolved)
        assert neutral_resolved is not None
        self.assertEqual(neutral_resolved["id"], dev_cv["id"])

        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=self.token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                # Auto-match DevSecOps offer -> dev_cv
                cp_dev = client.get(
                    "/api/v1/offers/demo-stage-devsecops-lyon/copy-prompt",
                    headers=self.headers,
                )
                self.assertEqual(cp_dev.status_code, 200, cp_dev.text)
                self.assertEqual(cp_dev.json()["resolved_cv_id"], dev_cv["id"])

                # Auto-match Réseau offer -> net_cv
                cp_net = client.get(
                    "/api/v1/offers/demo-stage-reseau-lyon/copy-prompt",
                    headers=self.headers,
                )
                self.assertEqual(cp_net.status_code, 200, cp_net.text)
                self.assertEqual(cp_net.json()["resolved_cv_id"], net_cv["id"])

                # Auto-match Job offer -> job_cv
                dl_job = client.get(
                    "/api/v1/offers/demo-job-mediatheque-lyon/cv.pdf",
                    headers=self.headers,
                )
                self.assertEqual(dl_job.status_code, 200)
                self.assertEqual(dl_job.content, self.pdf_job)

                # Explicit ?cv_id override on DevSecOps offer -> serves SOC PDF & updates prompt
                dl_override = client.get(
                    f"/api/v1/offers/demo-stage-devsecops-lyon/cv.pdf?cv_id={soc_cv['id']}",
                    headers=self.headers,
                )
                self.assertEqual(dl_override.status_code, 200)
                self.assertEqual(dl_override.content, self.pdf_soc)

                cp_override = client.get(
                    f"/api/v1/offers/demo-stage-devsecops-lyon/copy-prompt?cv_id={soc_cv['id']}",
                    headers=self.headers,
                )
                self.assertEqual(cp_override.status_code, 200)
                self.assertEqual(cp_override.json()["resolved_cv_id"], soc_cv["id"])
                self.assertEqual(cp_override.json()["resolved_cv_name"], "Stage Analyste SOC")

                kit_override = client.post(
                    f"/api/v1/offers/demo-stage-devsecops-lyon/kit?allow_ai=false&cv_id={soc_cv['id']}",
                    headers=self.headers,
                )
                self.assertEqual(kit_override.status_code, 200, kit_override.text)

                bridge_override = client.post(
                    "/api/v1/offers/demo-stage-devsecops-lyon/ai/bridge-apply",
                    headers=self.headers,
                    json={
                        "raw_reply": (
                            "Madame, Monsieur,\n\n"
                            "Votre offre DevSecOps correspond à mon parcours Linux et sécurité "
                            "Wazuh SIEM. Je suis disponible dès janvier 2027 pour échanger.\n\n"
                            "Bien cordialement,"
                        ),
                        "cv_id": soc_cv["id"],
                    },
                )
                self.assertEqual(bridge_override.status_code, 200, bridge_override.text)

                # Invalid cv_id on kit generation with allow_ai=true fails fast with 400 (never 500)
                bad_kit = client.post(
                    "/api/v1/offers/demo-stage-devsecops-lyon/kit?allow_ai=true&cv_id=INVALID!!",
                    headers=self.headers,
                )
                self.assertEqual(bad_kit.status_code, 400, bad_kit.text)
                self.assertEqual(bad_kit.json().get("code"), "invalid_cv_id")

                # Strict 404 cv_not_found when explicit cv_id does not exist (never silent fallback)
                for method, path, payload in (
                    ("GET", "/api/v1/cvs/item/cv_deadbeef.pdf", None),
                    (
                        "GET",
                        "/api/v1/offers/demo-stage-devsecops-lyon/cv.pdf?cv_id=cv_deadbeef",
                        None,
                    ),
                    (
                        "GET",
                        "/api/v1/offers/demo-stage-devsecops-lyon/copy-prompt?cv_id=cv_deadbeef",
                        None,
                    ),
                    (
                        "GET",
                        "/api/v1/offers/demo-stage-devsecops-lyon/kit/preview/cv?cv_id=cv_deadbeef",
                        None,
                    ),
                    (
                        "POST",
                        "/api/v1/offers/demo-stage-devsecops-lyon/kit?allow_ai=false&cv_id=cv_deadbeef",
                        None,
                    ),
                    (
                        "POST",
                        "/api/v1/offers/demo-stage-devsecops-lyon/ai/bridge-apply",
                        {
                            "raw_reply": (
                                "Madame, Monsieur,\n\n"
                                "Votre offre DevSecOps correspond à mon parcours Linux et sécurité "
                                "Wazuh SIEM. Je suis disponible dès janvier 2027 pour échanger.\n\n"
                                "Bien cordialement,"
                            ),
                            "cv_id": "cv_deadbeef",
                        },
                    ),
                ):
                    resp = (
                        client.get(path, headers=self.headers)
                        if method == "GET"
                        else client.post(path, headers=self.headers, json=payload)
                    )
                    self.assertEqual(resp.status_code, 404, f"{method} {path}: {resp.text}")
                    self.assertEqual(resp.json().get("code"), "cv_not_found")

    def test_legacy_v1_manifest_orphan_pdf_and_security_guards(self) -> None:
        vdir = self.data_dir / "cvs"
        vdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        (vdir / "stage.pdf").write_bytes(self.pdf_devsecops)
        (vdir / "stage.txt").write_text("Docker Terraform Ansible", encoding="utf-8")
        (vdir / "job.pdf").write_bytes(self.pdf_job)
        (vdir / "manifest.json").write_text(
            json.dumps(
                {
                    "stage": {
                        "filename": "Ancien-CV-Stage.pdf",
                        "size_bytes": len(self.pdf_devsecops),
                        "pages": 1,
                        "text_chars": 24,
                        "text_readable": False,
                        "uploaded_at": "2026-10-01T10:00:00+02:00",
                    }
                }
            ),
            encoding="utf-8",
        )

        items = list_cv_items(self.data_dir)
        by_id = {it["id"]: it for it in items}
        self.assertIn("legacy-stage", by_id)
        self.assertIn("legacy-job", by_id)
        self.assertEqual(by_id["legacy-stage"]["name"], "CV Stage")
        self.assertEqual(by_id["legacy-stage"]["filename"], "Ancien-CV-Stage.pdf")
        self.assertTrue(by_id["legacy-stage"]["is_default"])
        self.assertTrue(by_id["legacy-job"]["is_default"])

        found = get_uploaded_cv_bytes_by_id(self.data_dir, "legacy-stage")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found[0], self.pdf_devsecops)

        # Symlink refusal
        if os.name != "nt":
            target = self.data_dir / "outside.pdf"
            target.write_bytes(self.pdf_soc)
            link = vdir / "cv_symlink.pdf"
            link.symlink_to(target)
            self.assertIsNone(safe_vault_file(self.data_dir, "cv_symlink", ".pdf"))

        # Invalid/traversal cv_id rejected with 400
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=self.token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                bad = client.patch(
                    "/api/v1/cvs/item/bad.id",
                    headers=self.headers,
                    json={"name": "Hack"},
                )
                self.assertEqual(bad.status_code, 400)
                save_uploaded_cv(
                    self.data_dir,
                    "alternance",
                    pdf_bytes=self.pdf_reseau,
                    filename="CV-Alt.pdf",
                )
                status = client.get("/api/v1/status", headers=self.headers)
                self.assertEqual(status.status_code, 200)


if __name__ == "__main__":
    unittest.main()
