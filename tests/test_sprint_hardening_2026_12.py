"""Regression tests for Sprint 2026-12-25 security & Zero-PII hardening."""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from career_copilot.ai.bridge import build_bridge_prompt
from career_copilot.ai.client import _call_ollama
from career_copilot.ai.models_cache import _query_live_models
from career_copilot.ai.pseudonymize import (
    build_pseudonym_map,
    find_leftover_placeholders,
    pseudonymize_text,
    rehydrate_text,
)
from career_copilot.api.app import create_app
from career_copilot.net.public_network import NetworkPolicyError, fetch, public_address, target
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.store.offers_search import fts_match_expression


class SprintHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.profile_path = self.data_dir / "candidate-profile.json"
        profile = build_example_profile_v2(cities=("lyon",), contracts=("stage",))
        profile["candidate"].update(
            {
                "name": "Alex Martin",
                "email": "alex.martin@example.org",
                "phone": "06 12 34 56 78",
                "address": "Bâtiment Nord",
                "postal_code": "69001",
            }
        )
        profile["skills"] = {"owned": ["Python", "Alex Martin Lab"]}
        save_profile_payload(profile, path=self.profile_path)
        self.cfg = load_profile(self.profile_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_zero_pii_external_offer_never_cross_substitutes_candidate_contact(self) -> None:
        pmap = build_pseudonym_map(self.cfg)
        offer_text = (
            "Contact recruteur: jobs@acme-recrutement.example / 01 42 00 00 00 (75008). "
            "Lieu mentionnant Bâtiment Nord."
        )
        masked = pseudonymize_text(offer_text, pmap, is_external_offer=True)
        self.assertNotIn("jobs@acme-recrutement.example", masked)
        self.assertNotIn("01 42 00 00 00", masked)
        self.assertNotIn("75008", masked)
        self.assertNotIn("Bâtiment Nord", masked)
        self.assertIn("[OFFRE_EMAIL]", masked)
        self.assertIn("[OFFRE_TEL]", masked)
        self.assertIn("[OFFRE_CP]", masked)
        # Rehydration MUST NOT substitute candidate's own contact for external offer tokens
        rehydrated = rehydrate_text(masked, pmap)
        self.assertNotIn("alex.martin@example.org", rehydrated)
        self.assertNotIn("06 12 34 56 78", rehydrated)
        self.assertNotIn("69001", rehydrated)
        leftovers = find_leftover_placeholders(rehydrated)
        self.assertIn("[OFFRE_EMAIL]", leftovers)
        self.assertIn("[OFFRE_TEL]", leftovers)
        self.assertIn("[OFFRE_CP]", leftovers)
        self.assertEqual(find_leftover_placeholders("Lien [OFFRE_LIEN]"), ("[OFFRE_LIEN]",))

    def test_zero_pii_single_pass_prevents_placeholder_rescan_and_boundary_bleed(self) -> None:
        cfg = SimpleNamespace(
            candidate={
                "name": "Alice Candidat",
                "email": "alice@example.org",
                "phone": "06 11 22 33 44",
                "address": "12 rue",
                "postal_code": "69001",
                "school": "",
            },
            experiences=(),
            projects=(),
            educations=(),
        )
        pmap = build_pseudonym_map(cfg)
        text = "Alice Candidat (alice@example.org) habite 12 rue, pas 12 rueBis ni 112 rue (69001)."
        masked = pseudonymize_text(text, pmap)
        self.assertNotIn("[[", masked)
        self.assertIn("[CANDIDAT_NOM]", masked)
        self.assertIn("[CANDIDAT_EMAIL]", masked)
        self.assertIn("[CANDIDAT_ADRESSE]", masked)
        self.assertIn("12 rueBis", masked)
        self.assertIn("112 rue", masked)
        self.assertEqual(rehydrate_text(masked, pmap), text)

        ext = pseudonymize_text(
            "Poste basé 69001, écrire à alice@recruiter.example.",
            pmap,
            is_external_offer=True,
        )
        self.assertIn("[OFFRE_CP]", ext)
        self.assertNotIn("[CANDIDAT_CP]", ext)
        self.assertIn("[OFFRE_EMAIL]", ext)
        self.assertNotIn("[CANDIDAT_NOM_1]", ext)

    def test_bridge_prompt_masks_skills_and_offer_meta_and_disables_get_prefill(self) -> None:
        offer = SimpleNamespace(
            title="Stage avec Alex Martin",
            company="Société 75008",
            city="Bâtiment Nord",
            contract="Stage",
            description="Écrire à rh@recruiter.example ou 01 44 55 66 77.",
            missions="",
            profile="",
        )
        res = build_bridge_prompt(offer, self.cfg)
        self.assertNotIn("Alex Martin", res["prompt"])
        self.assertNotIn("Bâtiment Nord", res["prompt"])
        self.assertNotIn("rh@recruiter.example", res["prompt"])
        for link in res["quick_links"]:
            self.assertFalse(link["prefills"])
            self.assertNotIn("?q=", link["url"])

    def test_auth_exchange_rejects_userinfo_origin_spoof_and_missing_json_ctype(self) -> None:
        token = "sprint-test-token-" + ("b" * 24)
        app = create_app(data_dir=self.data_dir, token=token, enable_default_runners=False)
        client = TestClient(app)

        spoofed = client.post(
            "/api/v1/auth/exchange",
            json={"code": "a" * 32},
            headers={"Origin": "http://127.0.0.1:8765@evil.example"},
        )
        self.assertEqual(spoofed.status_code, 403)

        missing_ctype = client.post(
            "/api/v1/auth/exchange",
            content='{"code":"' + ("a" * 32) + '"}',
            headers={"Content-Type": ""},
        )
        self.assertEqual(missing_ctype.status_code, 403)

        evil_ctype = client.post(
            "/api/v1/auth/exchange",
            content='{"code":"' + ("a" * 32) + '"}',
            headers={"Content-Type": "application/json-evil"},
        )
        self.assertEqual(evil_ctype.status_code, 403)

        ipv6_ok = client.post(
            "/api/v1/auth/exchange",
            json={"code": "a" * 32},
            headers={
                "Host": "[::1]:8765",
                "Origin": "http://[::1]:8765",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        self.assertEqual(ipv6_ok.status_code, 401)

        with patch.dict(os.environ, {"CAREER_COPILOT_ALLOWED_HOSTS": "[2001:db8::1]"}):
            custom_ipv6 = client.post(
                "/api/v1/auth/exchange",
                json={"code": "a" * 32},
                headers={
                    "Host": "[2001:db8::1]:8765",
                    "Origin": "http://[2001:db8::1]:8765",
                },
            )
        self.assertEqual(custom_ipv6.status_code, 401)

    def test_public_network_blocks_uppercase_localhost_and_plaintext_sensitive_requests(
        self,
    ) -> None:
        with self.assertRaises(NetworkPolicyError):
            target("http://LOCALHOST/admin")
        with self.assertRaises(NetworkPolicyError):
            fetch("http://example.org/v1/models", headers={"Authorization": "Bearer secret"})
        for bad_ip in ("::127.0.0.1", "::8.8.8.8", "::ffff:0:127.0.0.1", "::ffff:0:93.184.216.34"):
            self.assertFalse(public_address(bad_ip), msg=f"bad_ip={bad_ip}")
            with self.assertRaises(NetworkPolicyError, msg=f"bad_ip={bad_ip}"):
                target(f"http://[{bad_ip}]/")

    def test_models_cache_rejects_non_https_openai_base_url(self) -> None:
        with patch("career_copilot.ai.models_cache.get_json") as mock_get:
            models = _query_live_models(
                "openai_compat",
                "http://api.example.org/v1",
                "dummy-key",
                "http://127.0.0.1:11434",
            )
        self.assertEqual(models, [])
        mock_get.assert_not_called()

    def test_ollama_streaming_aborts_oversized_response(self) -> None:
        fake_resp = MagicMock(status_code=200)
        fake_resp.iter_content.return_value = iter([b"x" * 1024, b"y" * 1024])
        cfg = {"ollama_url": "http://127.0.0.1:11434"}
        with (
            patch("career_copilot.ai.client.requests.post", return_value=fake_resp),
            patch("career_copilot.ai.client._MAX_OLLAMA_BYTES", 1500),
        ):
            res = _call_ollama(cfg, "llama3", "sys", "usr", timeout=5.0)
        self.assertFalse(res.ok)
        self.assertEqual(res.error_code, "http_error")
        fake_resp.close.assert_called_once()

    def test_fts_match_expression_caps_tokens(self) -> None:
        expr = fts_match_expression(" ".join(f"tok{i}" for i in range(40)))
        assert expr is not None
        self.assertEqual(len(expr.split(" AND ")), 16)
        long_expr = fts_match_expression(("a" * 600) + " tailtoken")
        assert long_expr is not None
        self.assertNotIn("tailtoken", long_expr)

    def test_verify_oss_export_catches_expanded_secrets_and_personal_domains(self) -> None:
        script = Path(__file__).resolve().parents[1] / "scripts" / "verify_oss_export.py"
        spec = importlib.util.spec_from_file_location("verify_oss_export_sprint", script)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "leak.txt").write_text(
                "AKIA" + "0123456789ABCDEF\nuser@" + "orange.fr\ngithub_" + "pat_1234567890\n",
                encoding="utf-8",
            )
            (root / "cert.pem").write_text("dummy", encoding="utf-8")
            findings = "\n".join(mod.scan_tree(root))
            self.assertIn("jeton cloud/API", findings)
            self.assertIn("adresse email personnelle", findings)
            self.assertIn("jeton GitHub", findings)
            self.assertIn("extension interdite", findings)


if __name__ == "__main__":
    unittest.main()
