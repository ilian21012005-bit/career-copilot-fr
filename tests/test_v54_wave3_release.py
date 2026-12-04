"""Regression tests for Career Copilot FR v5.4 Wave 3: interview engine wiring, dossier export, bundle slimming, and version parity."""

from __future__ import annotations

import json
import os
import re
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot import __version__
from career_copilot.api.app import create_app
from career_copilot.profile import build_example_profile_v2, save_profile_payload
from career_copilot.scoring.models import Score
from career_copilot.sources.common import NormalizedOffer
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle

REPO_ROOT = Path(__file__).resolve().parents[1]


class V54Wave3ReleaseTest(unittest.TestCase):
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

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_interview_prep_wiring_dossier_and_quality_manual_channels(self) -> None:
        token = "W" * 40
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}
                offer = NormalizedOffer(
                    id="iv-offer-1",
                    url="https://jobs.ashbyhq.com/qonto/iv-1",
                    title="Stage Administrateur Systèmes Linux & Cyber (H/F)",
                    company="Qonto",
                    city="Paris",
                    contract="Stage",
                    description="Linux Docker Ansible supervision réseau.",
                    source="ashby",
                )
                offers_store.save_offer(
                    self.handle,
                    offer,
                    Score(
                        value=89,
                        parts={
                            "contrat": 25,
                            "lieu": 15,
                            "compétences": 35,
                            "niveau": 10,
                            "fraîcheur": 4,
                        },
                    ),
                )

                prep_res = client.get("/api/v1/interview-prep/iv-offer-1", headers=headers)
                self.assertEqual(prep_res.status_code, 200)
                prep = prep_res.json()
                self.assertTrue(prep["pitch_2min"])
                self.assertTrue(prep["technical_questions"])
                self.assertTrue(prep["rh_questions"])
                self.assertTrue(prep["questions_for_recruiter"])
                iv_files = list((self.data_dir / "interviews").glob("*.json"))
                self.assertEqual(len(iv_files), 1)
                if os.name != "nt":
                    self.assertEqual(iv_files[0].stat().st_mode & 0o777, 0o600)

                dossier_res = client.get("/api/v1/offers/iv-offer-1/dossier", headers=headers)
                self.assertEqual(dossier_res.status_code, 200)
                self.assertEqual(dossier_res.json()["offer_id"], "iv-offer-1")

                manual = client.post(
                    "/api/v1/applications/manual",
                    headers=headers,
                    json={
                        "offer_id": "iv-offer-1",
                        "channel": "copilot-ashby",
                        "note": "Extension",
                    },
                )
                self.assertEqual(manual.status_code, 201)
                qual = client.get("/api/v1/quality/summary", headers=headers).json()
                proof_issues = [i for i in qual["issues"] if i["kind"] == "application_proof"]
                self.assertEqual(proof_issues, [])

    def test_version_parity_and_trimmed_font_assets_and_dead_code_removed(self) -> None:
        self.assertEqual(__version__, "6.0.0")
        pyproj = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproj["project"]["version"], "6.0.0")
        pkg_json = json.loads((REPO_ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg_json["version"], "6.0.0")
        for manifest_name in ("manifest.json", "manifest.firefox.json"):
            manifest = json.loads(
                (REPO_ROOT / "extension" / manifest_name).read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["version"], "6.0.0")

        assets_dir = REPO_ROOT / "src" / "career_copilot" / "web" / "static" / "assets"
        ibm_plex_files = [p.name for p in assets_dir.glob("ibm-plex-*")]
        self.assertTrue(ibm_plex_files)
        for name in ibm_plex_files:
            self.assertIsNone(
                re.search(r"cyrillic|greek|vietnamese", name), f"Unused font subset: {name}"
            )

        self.assertFalse((REPO_ROOT / "src" / "career_copilot" / "cv" / "render.py").exists())
        self.assertFalse((REPO_ROOT / "src" / "career_copilot" / "store" / "alerts.py").exists())


if __name__ == "__main__":
    unittest.main()
