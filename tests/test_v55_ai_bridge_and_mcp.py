"""Regression tests for Career Copilot FR v5.5: Zero-PII bridge, presets, model cache, AI compose, MCP stdio."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from career_copilot.ai import (
    build_bridge_prompt,
    build_pseudonym_map,
    clean_and_verify_bridge_reply,
    compose_offer_with_ai,
    generate_text_detailed,
    pseudonymize_text,
    rehydrate_text,
)
from career_copilot.ai import test_ai_connection as ping_ai_connection
from career_copilot.ai.models_cache import discover_models_for_config
from career_copilot.ai.pseudonymize import find_leftover_placeholders
from career_copilot.api.app import create_app
from career_copilot.api.service import CareerApiService
from career_copilot.demo import seed_demo_workspace
from career_copilot.mcp_stdio import handle_rpc_message
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.store.connection import DatabaseHandle


class V55AiBridgeAndMcpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.profile_path = self.data_dir / "candidate-profile.json"
        profile = build_example_profile_v2(
            cities=("lyon", "paris"), contracts=("stage", "alternance")
        )
        profile["candidate"].update(
            {
                "name": "Alex Martin",
                "email": "alex.martin@example.org",
                "phone": "06 12 34 56 78",
                "links": {
                    "linkedin": "https://linkedin.example.org/in/alex-martin",
                    "github": "https://github.example.org/alex-martin",
                    "portfolio": "https://portfolio.example.org/alex",
                },
            }
        )
        profile["experiences"] = [
            {
                "title": "Technicien support IT",
                "company": "Entreprise Demo SARL",
                "period": "2025",
                "highlights": ["Administration Linux"],
            }
        ]
        profile["educations"] = [
            {"degree": "BUT Informatique", "school": "IUT Exemple Lyon", "period": "2024 - 2027"}
        ]
        save_profile_payload(profile, path=self.profile_path)
        self.cfg = load_profile(self.profile_path)
        self.handle = DatabaseHandle.for_path(
            self.data_dir / "career-copilot.db", data_dir=self.data_dir
        )
        self.handle.init()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pseudonymization_roundtrip_and_leftover_detection(self) -> None:
        pmap = build_pseudonym_map(self.cfg)
        raw = (
            "Je suis Alex Martin (alex.martin@example.org, 06 12 34 56 78). "
            "Profil : https://linkedin.example.org/in/alex-martin et "
            "https://github.example.org/alex-martin. "
            "Stage chez Entreprise Demo SARL puis études à IUT Exemple Lyon."
        )
        masked = pseudonymize_text(raw, pmap)
        for pii in (
            "Alex Martin",
            "alex.martin@example.org",
            "06 12 34 56 78",
            "https://linkedin.example.org/in/alex-martin",
            "https://github.example.org/alex-martin",
            "Entreprise Demo SARL",
            "IUT Exemple Lyon",
        ):
            self.assertNotIn(pii, masked)
        self.assertIn("[CANDIDAT_NOM]", masked)

        restored = rehydrate_text(masked, pmap)
        self.assertIn("Alex Martin", restored)
        self.assertIn("alex.martin@example.org", restored)
        self.assertIn("Entreprise Demo SARL", restored)
        self.assertEqual(find_leftover_placeholders(restored), ())
        self.assertEqual(
            find_leftover_placeholders("Bonjour [CANDIDAT_INCONNU] et [ENT_9]"),
            ("[CANDIDAT_INCONNU]", "[ENT_9]"),
        )

    def test_presets_bridge_prompt_and_bridge_apply_endpoints(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        offer_id = "demo-job-mediatheque-lyon"
        token = "v55-test-token-" + ("a" * 24)
        headers = {"Authorization": f"Bearer {token}", "Host": "127.0.0.1:8765"}

        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            app = create_app(
                data_dir=self.data_dir,
                profile_path=self.profile_path,
                token=token,
                enable_radar=False,
            )
            with TestClient(app) as client:
                presets_open = client.get("/api/v1/ai/presets", headers=headers)
                self.assertEqual(presets_open.status_code, 200)
                ids_open = {p["id"]: p for p in presets_open.json()["presets"]}
                self.assertIn("gemini_free", ids_open)
                self.assertIn("mistral", ids_open)
                self.assertFalse(ids_open["gemini_free"]["commercial_allowed"])

                upd = client.put(
                    "/api/v1/settings",
                    headers=headers,
                    json={"commercial_safe": True},
                )
                self.assertEqual(upd.status_code, 200)
                presets_safe = client.get("/api/v1/ai/presets", headers=headers)
                self.assertEqual(presets_safe.status_code, 200)
                self.assertTrue(presets_safe.json()["commercial_safe"])
                ids_safe = [p["id"] for p in presets_safe.json()["presets"]]
                self.assertNotIn("gemini_free", ids_safe)
                self.assertIn("mistral", ids_safe)

                bp = client.post(f"/api/v1/offers/{offer_id}/ai/bridge-prompt", headers=headers)
                self.assertEqual(bp.status_code, 200)
                bp_json = bp.json()
                self.assertNotIn("Alex Martin", bp_json["prompt"])
                self.assertNotIn("alex.martin@example.org", bp_json["prompt"])
                self.assertGreaterEqual(len(bp_json["quick_links"]), 4)

                raw_reply = (
                    "Voici votre lettre :\n\n```markdown\n"
                    "Objet : Candidature\n\n"
                    "Madame, Monsieur,\n\n"
                    "Je suis [CANDIDAT_NOM], passé chez [ENT_1] pendant mes études à [ECOLE_1]. "
                    "Je reste joignable au [CANDIDAT_TEL] et disponible selon mon planning.\n\n"
                    "Cordialement,\n[CANDIDAT_NOM]\n```"
                )
                applied = client.post(
                    f"/api/v1/offers/{offer_id}/ai/bridge-apply",
                    headers=headers,
                    json={"raw_reply": raw_reply, "template": "classique_fr", "compile_pdf": True},
                )
                self.assertEqual(applied.status_code, 200)
                app_json = applied.json()
                self.assertIn("Alex Martin", app_json["letter"])
                self.assertIn("Rhône Cloud Services (Fictif)", app_json["letter"])
                self.assertIn("Université Exemple Lyon", app_json["letter"])
                self.assertNotIn("Voici votre lettre", app_json["letter"])
                self.assertNotIn("[CANDIDAT_NOM]", app_json["letter"])

    def test_runtime_settings_commercial_guard_host_purge_and_radar_gate(self) -> None:
        with self.assertRaises(ValueError):
            save_runtime_settings(
                self.data_dir,
                {"commercial_safe": True, "ai_preset": "gemini_free"},
            )

        save_runtime_settings(
            self.data_dir,
            {
                "commercial_safe": False,
                "ai_preset": "mistral",
                "ai_api_key": "demo-mistral-placeholder-key-0001",
                "ai_enabled": True,
            },
        )
        loaded1 = load_runtime_settings(self.data_dir)
        self.assertTrue(loaded1["has_ai_api_key"])
        self.assertFalse(loaded1["ai_on_radar"])

        save_runtime_settings(
            self.data_dir,
            {
                "ai_preset": "openai",
                "ai_base_url": "https://api.openai.com/v1",
            },
        )
        loaded2 = load_runtime_settings(self.data_dir)
        self.assertFalse(loaded2["has_ai_api_key"])

        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        offer_id = "demo-job-mediatheque-lyon"
        service = CareerApiService(data_dir=self.data_dir, profile_path=self.profile_path)
        with patch("career_copilot.api.kit_generator.compose_offer_with_ai") as mock_compose:
            service.generate_offer_kit(offer_id, template="classique_fr", allow_ai=False)
            mock_compose.assert_not_called()

    def test_compose_retry_on_rate_limit_field_fallback_and_cliche_warning(self) -> None:
        save_runtime_settings(
            self.data_dir,
            {
                "commercial_safe": False,
                "ai_preset": "gemini_free",
                "ai_enabled": True,
                "ai_api_key": "fake-gemini-key-for-mock",
            },
        )
        offer = SimpleNamespace(
            id="offer-mock-1",
            title="Stage Développeur Python & Réseaux",
            company="Atelier Exemple SAS",
            city="Lyon",
            contract="Stage",
            apply_mode="direct",
            description="Automatisation Python et Linux.",
            missions="Scripts de supervision.",
            profile="Étudiant BUT Informatique.",
            skills_matched=["Python", "Linux"],
        )

        calls: list[str] = []

        def fake_post(
            url: str, payload: dict[str, object], **_kwargs: object
        ) -> tuple[int, dict[str, object]]:
            calls.append(f"{url}:{payload.get('model')}")
            if payload.get("model") == "gemini-3.5-flash-lite":
                return (429, {"error": {"message": "Quota minute atteint"}})
            return (
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"cv_headline": "Trop court", '
                                    '"letter": "Madame, Monsieur,\\n\\nC\'est avec un vif intérêt '
                                    "que je propose ma candidature de [CANDIDAT_NOM] chez "
                                    '[ENT_1].\\n\\nCordialement,\\n[CANDIDAT_NOM]"}'
                                )
                            }
                        }
                    ]
                },
            )

        with (
            patch.dict(os.environ, {"DISABLE_AI": "0", "STANDALONE_CAREER_MODE": "1"}),
            patch("career_copilot.ai.client.post_json", side_effect=fake_post),
        ):
            res = compose_offer_with_ai(
                offer,
                self.cfg,
                "Brouillon factuel initial.",
                data_dir=self.data_dir,
            )

        self.assertTrue(res["ok"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(res["model_used"], "gemini-3.1-flash-lite")
        self.assertIn("Alex Martin", res["letter"])
        self.assertEqual(res["cv_headline"], "")
        self.assertTrue(any("formule(s) générique(s)" in w.lower() for w in res["warnings"]))
        self.assertTrue(any("Accroche CV ignorée" in w for w in res["warnings"]))

        with (
            patch.dict(os.environ, {"DISABLE_AI": "0", "STANDALONE_CAREER_MODE": "1"}),
            patch(
                "career_copilot.ai.client.post_json",
                return_value=(401, {}),
            ),
        ):
            bad_auth = generate_text_detailed("sys", "usr", data_dir=self.data_dir)
        self.assertFalse(bad_auth.ok)
        self.assertEqual(bad_auth.error_code, "auth_error")
        self.assertIn("Clé API refusée", bad_auth.detail)

    def test_models_discovery_cache_and_bridge_cleaner(self) -> None:
        cfg_dict = {
            "provider": "openai_compat",
            "base_url": "https://api.mistral.ai/v1",
            "model": "mistral-small-latest",
            "api_key": "demo-mistral-placeholder-key",
            "ollama_url": "http://127.0.0.1:11434",
        }
        get_calls = 0

        def fake_get(_url: str, **_kwargs: object) -> tuple[int, dict[str, object]]:
            nonlocal get_calls
            get_calls += 1
            return (
                200,
                {"data": [{"id": "mistral-small-latest"}, {"id": "mistral-medium-latest"}]},
            )

        with patch("career_copilot.ai.models_cache.get_json", side_effect=fake_get):
            models1 = discover_models_for_config(cfg_dict, data_dir=self.data_dir)
            models2 = discover_models_for_config(cfg_dict, data_dir=self.data_dir)

        self.assertEqual(get_calls, 1)
        self.assertEqual(models1, models2)
        self.assertIn("mistral-medium-latest", models1)
        cache_file = self.data_dir / "ai-models-cache.json"
        self.assertTrue(cache_file.exists())
        self.assertEqual(cache_file.stat().st_mode & 0o777, 0o600)

        # Gemini `models/` stripping + non-chat filtering + Anthropic discovery
        gem_cfg = {
            "provider": "openai_compat",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "model": "gemini-3.5-flash-lite",
            "api_key": "demo-gem-placeholder",
            "ollama_url": "http://127.0.0.1:11434",
        }
        with patch(
            "career_copilot.ai.models_cache.get_json",
            return_value=(
                200,
                {
                    "data": [
                        {"id": "models/gemini-embedding-1"},
                        {"id": "models/gemini-2.5-flash-tts"},
                        {"id": "models/gemini-3.5-flash-lite"},
                    ]
                },
            ),
        ):
            gem_models = discover_models_for_config(
                gem_cfg, data_dir=self.data_dir, force_refresh=True
            )
        self.assertEqual(gem_models[0], "gemini-3.5-flash-lite")
        self.assertNotIn("gemini-embedding-1", gem_models)
        self.assertNotIn("gemini-2.5-flash-tts", gem_models)

        ant_cfg = {
            "provider": "anthropic",
            "base_url": "https://api.anthropic.com/v1/messages",
            "model": "claude-haiku-5-5",
            "api_key": "demo-ant-placeholder",
            "ollama_url": "http://127.0.0.1:11434",
        }
        with patch(
            "career_copilot.ai.models_cache.get_json",
            return_value=(200, {"data": [{"id": "claude-haiku-5-5"}, {"id": "claude-sonnet-5-5"}]}),
        ):
            ant_models = discover_models_for_config(
                ant_cfg, data_dir=self.data_dir, force_refresh=True
            )
        self.assertIn("claude-sonnet-5-5", ant_models)

        # test_ai_connection auto-switches on 404 model_deprecated
        save_runtime_settings(
            self.data_dir,
            {
                "commercial_safe": False,
                "ai_preset": "gemini_free",
                "ai_model": "gemini-2.5-flash-lite",
                "ai_enabled": True,
                "ai_api_key": "demo-gem-placeholder",
            },
        )
        with (
            patch(
                "career_copilot.ai.models_cache.get_json",
                return_value=(200, {"data": [{"id": "models/gemini-3.5-flash-lite"}]}),
            ),
            patch(
                "career_copilot.ai.client.post_json",
                side_effect=[(404, {}), (200, {"choices": [{"message": {"content": "OK"}}]})],
            ),
        ):
            t_res = ping_ai_connection(data_dir=self.data_dir)
        self.assertTrue(t_res["ok"])
        self.assertEqual(t_res["model"], "gemini-3.5-flash-lite")
        self.assertIn("basculé automatiquement", t_res["detail"])

        offer = SimpleNamespace(
            title="Job étudiant",
            company="Librairie Demo",
            city="Lyon",
            contract="Job étudiant",
            apply_mode="direct",
        )
        prompt_res = build_bridge_prompt(offer, self.cfg, "Lettre actuelle Alex Martin")
        self.assertIn("masked_fields", prompt_res)
        with self.assertRaises(ValueError):
            clean_and_verify_bridge_reply("Texte [CANDIDAT_INCONNU] invalide", self.cfg)

    def test_mcp_stdio_protocol_and_safe_tools(self) -> None:
        with patch.dict(os.environ, {"DISABLE_AI": "1", "STANDALONE_CAREER_MODE": "1"}):
            seed_demo_workspace(self.data_dir)
        offer_id = "demo-job-mediatheque-lyon"
        service = CareerApiService(data_dir=self.data_dir, profile_path=self.profile_path)

        init_res = handle_rpc_message(service, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertIsNotNone(init_res)
        assert init_res is not None
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "career-copilot-fr")

        tools_res = handle_rpc_message(service, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert tools_res is not None
        tool_names = [t["name"] for t in tools_res["result"]["tools"]]
        self.assertEqual(
            tool_names,
            ["list_offers", "get_offer", "get_profile_summary", "prepare_offer_kit"],
        )

        prof_res = handle_rpc_message(
            service,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_profile_summary", "arguments": {}},
            },
        )
        assert prof_res is not None
        prof_payload = json.loads(prof_res["result"]["content"][0]["text"])
        self.assertTrue(prof_payload["configured"])
        self.assertNotIn("name", prof_payload)
        self.assertEqual(prof_payload["level"], "Master 1")

        prep_res = handle_rpc_message(
            service,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "prepare_offer_kit",
                    "arguments": {"offer_id": offer_id, "template": "classique_fr"},
                },
            },
        )
        assert prep_res is not None
        self.assertFalse(prep_res["result"]["isError"])
        prep_payload = json.loads(prep_res["result"]["content"][0]["text"])
        self.assertIn("kit", prep_payload)
        detail = service.get_offer(offer_id)
        self.assertIsNotNone(detail)
        assert detail is not None
        self.assertTrue(detail.has_kit)


if __name__ == "__main__":
    unittest.main()
