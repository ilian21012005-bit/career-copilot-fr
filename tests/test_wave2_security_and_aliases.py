"""Tests Wave 2: rétrocompatibilité extra_stage_queries, sécurité public_network & pseudonymize."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from career_copilot.ai.pseudonymize import (
    build_pseudonym_map,
    pseudonymize_text,
    rehydrate_text,
)
from career_copilot.net import public_network
from career_copilot.net.public_network import NetworkPolicyError, fetch, public_address, target
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.profile.presets_catalog import (
    _build_career_preset,
    _serialize_preset,
    get_preset,
    load_presets_catalog_json,
)


class ExtraStageQueriesAliasTests(unittest.TestCase):
    """Vérifie le renommage canonique extra_stage_queries et l'alias adzuna_stage_queries."""

    def test_profile_legacy_adzuna_stage_queries_loads_into_extra_stage_queries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate-profile.json"
            payload = build_example_profile_v2(
                preset_id="it_infra_cyber",
                cities=("lyon",),
                contracts=("stage",),
            )
            payload["preferences"]["custom_stage_queries"] = ["stage linux"]
            payload["preferences"]["adzuna_stage_queries"] = ["stage soc analyste", "stage linux"]
            save_profile_payload(payload, path=path)

            cfg = load_profile(path)
            self.assertIn("stage soc analyste", cfg.extra_stage_queries)
            self.assertIn("stage linux", cfg.extra_stage_queries)
            self.assertEqual(cfg.extra_stage_queries.count("stage linux"), 1)
            # Alias rétrocompatible Python
            self.assertEqual(cfg.adzuna_stage_queries, cfg.extra_stage_queries)
            # Les requêtes issues du preset canonique sont toujours présentes
            for q in cfg.preset.extra_stage_queries:
                self.assertIn(q, cfg.extra_stage_queries)

    def test_profile_canonical_extra_stage_queries_loads_and_deduplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate-profile.json"
            payload = build_example_profile_v2(
                preset_id="it_infra_cyber",
                cities=("paris",),
                contracts=("stage",),
            )
            payload["preferences"]["custom_stage_queries"] = []
            payload["preferences"]["extra_stage_queries"] = ["stage cloud azure", "stage siem"]
            payload["preferences"]["adzuna_stage_queries"] = ["stage siem", "stage reseaux"]
            save_profile_payload(payload, path=path)

            cfg = load_profile(path)
            self.assertIn("stage cloud azure", cfg.extra_stage_queries)
            self.assertIn("stage siem", cfg.extra_stage_queries)
            self.assertIn("stage reseaux", cfg.extra_stage_queries)
            self.assertEqual(cfg.extra_stage_queries.count("stage siem"), 1)

    def test_raw_profile_file_with_legacy_key_is_accepted_directly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate-profile.json"
            payload = build_example_profile_v2(
                preset_id="it_infra_cyber",
                cities=("lyon",),
                contracts=("stage",),
            )
            payload["preferences"].pop("custom_stage_queries", None)
            payload["preferences"]["adzuna_stage_queries"] = ["stage bastion ssh"]
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            path.chmod(0o600)

            cfg = load_profile(path)
            self.assertEqual(cfg.load_error, "")
            self.assertIn("stage bastion ssh", cfg.extra_stage_queries)
            self.assertEqual(cfg.adzuna_stage_queries, cfg.extra_stage_queries)

    def test_presets_catalog_supports_legacy_and_canonical_keys(self) -> None:
        catalog = load_presets_catalog_json()
        raw_preset = copy.deepcopy(catalog["presets"]["it_infra_cyber"])
        self.assertIn("extra_stage_queries", raw_preset)
        self.assertNotIn("adzuna_stage_queries", raw_preset)

        expected = raw_preset.pop("extra_stage_queries")
        raw_preset["adzuna_stage_queries"] = expected
        built = _build_career_preset("it_infra_cyber", raw_preset)
        self.assertEqual(built.extra_stage_queries, tuple(expected))
        self.assertEqual(built.adzuna_stage_queries, tuple(expected))

        serialized = _serialize_preset(get_preset("it_infra_cyber"))
        self.assertIn("extra_stage_queries", serialized)
        self.assertNotIn("adzuna_stage_queries", serialized)


class PublicNetworkSecurityTests(unittest.TestCase):
    """Tests ciblés SSRF IPv6, limites de redirection, HTTPS sensible et strip d'en-têtes."""

    def test_ipv6_special_and_transition_ranges_are_blocked(self) -> None:
        blocked = (
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.1",
            "::ffff:192.168.1.1",
            "::ffff:169.254.169.254",
            "::",
            "::1",
            "::1.2.3.4",
            "::8.8.8.8",
            "::93.184.216.34",
            "64:ff9b::127.0.0.1",
            "64:ff9b::93.184.216.34",
            "64:ff9b:1::1",
            "2002::",
            "2002:7f00:0001::",
            "2001::",
            "2001:0000:4136:e378:8000:63bf:3fff:fdd2",
            "::ffff:0:127.0.0.1",
            "::ffff:0:93.184.216.34",
        )
        for addr in blocked:
            with self.subTest(addr=addr):
                self.assertFalse(public_address(addr))
                with self.assertRaises(NetworkPolicyError):
                    target(f"http://[{addr}]/")

        # IPv6 publique routable classique autorisée
        self.assertTrue(public_address("2606:2800:220:1:248:1893:25c8:1946"))
        # IPv4 publique mappée IPv6
        self.assertTrue(public_address("::ffff:93.184.216.34"))

    def test_sensitive_requests_rejected_over_plaintext_http(self) -> None:
        cases = (
            ("GET", {"Authorization": "Bearer fake-token"}, "http://example.org/api"),
            ("GET", {"Cookie": "session=abc"}, "http://example.org/api"),
            ("GET", {"X-Api-Key": "secret"}, "http://example.org/api"),
            ("POST", {}, "http://example.org/api"),
            ("GET", {}, "http://example.org/api?token=abc"),
            ("GET", {}, "http://example.org/api?api_key=abc"),
            ("GET", {}, "http://example.org/api?app_key=abc"),
            ("GET", {}, "http://example.org/api?client_id=abc"),
        )
        for method, hdrs, url in cases:
            with (
                self.subTest(method=method, hdrs=hdrs, url=url),
                patch.object(public_network, "connect_public") as mock_connect,
            ):
                with self.assertRaises(NetworkPolicyError):
                    fetch(url, method=method, headers=hdrs)
                mock_connect.assert_not_called()

    def _make_fake_conn(self, responses: list[tuple[int, dict[str, str], bytes]]) -> MagicMock:
        recorded: list[dict[str, object]] = []
        idx = {"n": 0}

        def factory(host: str, port: int, timeout: float = 0) -> MagicMock:
            conn = MagicMock()
            step = responses[idx["n"]]
            idx["n"] += 1
            status, hdrs, body = step

            def request(
                method: str,
                path: str,
                body: bytes | None = None,
                headers: dict[str, str] | None = None,
            ) -> None:
                recorded.append(
                    {
                        "host": host,
                        "port": port,
                        "method": method,
                        "path": path,
                        "headers": dict(headers or {}),
                        "body": body,
                    }
                )

            resp = MagicMock()
            resp.status = status
            resp.getheader.side_effect = lambda name, default=None: hdrs.get(name, default)
            resp.getheaders.return_value = list(hdrs.items())
            resp.read.side_effect = [body, b""]
            conn.request.side_effect = request
            conn.getresponse.return_value = resp
            return conn

        mock_cls = MagicMock(side_effect=factory)
        mock_cls.recorded = recorded
        return mock_cls

    def test_redirect_loop_hits_max_hop_limit(self) -> None:
        responses = [(302, {"Location": "https://example.org/loop"}, b"") for _ in range(6)]
        fake_cls = self._make_fake_conn(responses)
        with (
            patch("career_copilot.net.public_network.connect_public", return_value=MagicMock()),
            patch("career_copilot.net.public_network._build_ssl_context") as mock_ssl,
            patch("career_copilot.net.public_network.http.client.HTTPSConnection", fake_cls),
        ):
            mock_ssl.return_value.wrap_socket.return_value = MagicMock()
            with self.assertRaisesRegex(NetworkPolicyError, "Trop de redirections"):
                fetch("https://example.org/loop")
        self.assertEqual(len(fake_cls.recorded), 6)

    def test_cross_origin_redirect_blocks_sensitive_headers(self) -> None:
        for hdr_name, hdr_val in (
            ("Authorization", "Bearer top-secret"),
            ("Cookie", "sid=xyz"),
        ):
            with self.subTest(header=hdr_name):
                fake_cls = self._make_fake_conn(
                    [(302, {"Location": "https://other.example.net/final"}, b"")]
                )
                with (
                    patch(
                        "career_copilot.net.public_network.connect_public", return_value=MagicMock()
                    ),
                    patch("career_copilot.net.public_network._build_ssl_context") as mock_ssl,
                    patch(
                        "career_copilot.net.public_network.http.client.HTTPSConnection", fake_cls
                    ),
                ):
                    mock_ssl.return_value.wrap_socket.return_value = MagicMock()
                    with self.assertRaisesRegex(NetworkPolicyError, "sensible"):
                        fetch("https://example.org/start", headers={hdr_name: hdr_val})
                self.assertEqual(len(fake_cls.recorded), 1)

    def test_cross_origin_redirect_strips_non_safe_headers_and_preserves_safe_ones(self) -> None:
        fake_cls = self._make_fake_conn(
            [
                (302, {"Location": "https://other.example.net/final"}, b""),
                (200, {"Content-Type": "text/plain"}, b"ok"),
            ]
        )
        with (
            patch("career_copilot.net.public_network.connect_public", return_value=MagicMock()),
            patch("career_copilot.net.public_network._build_ssl_context") as mock_ssl,
            patch("career_copilot.net.public_network.http.client.HTTPSConnection", fake_cls),
        ):
            mock_ssl.return_value.wrap_socket.return_value = MagicMock()
            status, payload, final_url = fetch(
                "https://example.org/start",
                headers={
                    "Accept": "application/json",
                    "Accept-Language": "fr-FR",
                    "User-Agent": "career-copilot-test",
                    "X-Internal-Trace": "leak-me-not",
                    "Referer": "https://example.org/private",
                },
                include_final_url=True,
            )
        self.assertEqual(status, 200)
        self.assertEqual(payload, b"ok")
        self.assertEqual(final_url, "https://other.example.net/final")
        second_headers = fake_cls.recorded[1]["headers"]
        assert isinstance(second_headers, dict)
        self.assertEqual(
            second_headers,
            {
                "Accept": "application/json",
                "Accept-Language": "fr-FR",
                "User-Agent": "career-copilot-test",
            },
        )
        self.assertNotIn("X-Internal-Trace", second_headers)
        self.assertNotIn("Referer", second_headers)

    def test_https_to_http_redirect_downgrade_is_blocked(self) -> None:
        fake_cls = self._make_fake_conn([(301, {"Location": "http://example.org/plain"}, b"")])
        with (
            patch("career_copilot.net.public_network.connect_public", return_value=MagicMock()),
            patch("career_copilot.net.public_network._build_ssl_context") as mock_ssl,
            patch("career_copilot.net.public_network.http.client.HTTPSConnection", fake_cls),
        ):
            mock_ssl.return_value.wrap_socket.return_value = MagicMock()
            with self.assertRaisesRegex(NetworkPolicyError, "HTTPS vers HTTP"):
                fetch("https://example.org/secure")

    def test_post_302_same_origin_switches_to_get_and_drops_body_headers(self) -> None:
        fake_cls = self._make_fake_conn(
            [
                (302, {"Location": "https://example.org/done"}, b""),
                (200, {}, b"done"),
            ]
        )
        with (
            patch("career_copilot.net.public_network.connect_public", return_value=MagicMock()),
            patch("career_copilot.net.public_network._build_ssl_context") as mock_ssl,
            patch("career_copilot.net.public_network.http.client.HTTPSConnection", fake_cls),
        ):
            mock_ssl.return_value.wrap_socket.return_value = MagicMock()
            status, body = fetch(
                "https://example.org/submit",
                method="POST",
                body=b'{"ok":true}',
                headers={"Content-Type": "application/json", "Content-Length": "11"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"done")
        self.assertEqual(fake_cls.recorded[1]["method"], "GET")
        self.assertIsNone(fake_cls.recorded[1]["body"])
        self.assertEqual(fake_cls.recorded[1]["headers"], {})


class PseudonymizeEdgeCasesTests(unittest.TestCase):
    """Tests single-pass sur tokens imbriqués et valeurs courtes."""

    def test_single_pass_nested_and_overlapping_tokens(self) -> None:
        cfg = SimpleNamespace(
            candidate={
                "name": "Camille Laurent",
                "email": "camille.laurent@example.org",
                "phone": "06 12 34 56 78",
                "address": "14 avenue Camille Laurent",
                "postal_code": "33000",
                "school": "IUT Camille Laurent Bordeaux",
            },
            experiences=({"company": "Camille Laurent Lab"},),
            projects=(),
            educations=(),
        )
        pmap = build_pseudonym_map(cfg)
        raw = (
            "Camille Laurent étudie à IUT Camille Laurent Bordeaux "
            "et a travaillé chez Camille Laurent Lab, situé 14 avenue Camille Laurent (33000). "
            "Contact : camille.laurent@example.org / 06.12.34.56.78."
        )
        masked = pseudonymize_text(raw, pmap)
        self.assertNotIn("[[", masked)
        self.assertNotIn("Camille Laurent", masked)
        self.assertIn("[ECOLE_1]", masked)
        self.assertIn("[ENT_1]", masked)
        self.assertIn("[CANDIDAT_ADRESSE]", masked)
        self.assertIn("[CANDIDAT_NOM]", masked)
        self.assertIn("[CANDIDAT_EMAIL]", masked)
        self.assertIn("[CANDIDAT_TEL]", masked)
        self.assertIn("[CANDIDAT_CP]", masked)
        # Rehydration restaure exactement la chaîne initiale
        expected_rehydrated = raw.replace("06.12.34.56.78", "06 12 34 56 78")
        self.assertEqual(rehydrate_text(masked, pmap), expected_rehydrated)

    def test_short_values_do_not_corrupt_substrings_or_leak(self) -> None:
        cfg = SimpleNamespace(
            candidate={
                "name": "Luc Bo",
                "email": "",
                "phone": "",
                "address": "",
                "postal_code": "",
                "school": "IN",
            },
            experiences=({"company": "AI"},),
            projects=(),
            educations=(),
        )
        pmap = build_pseudonym_map(cfg)
        raw = "Luc a vu Lucas et Lucie parler de Bo et bonjour, AI et mais, IN et info."
        masked = pseudonymize_text(raw, pmap)
        # "Luc" (3 chars) est masqué uniquement en mot entier
        self.assertIn("[CANDIDAT_NOM_1] a vu Lucas et Lucie", masked)
        # Les valeurs < 3 chars ("Bo", "AI", "IN") ne sont pas remplacées dans un texte libre
        self.assertIn("parler de Bo et bonjour", masked)
        self.assertIn("AI et mais", masked)
        self.assertIn("IN et info", masked)
        self.assertEqual(rehydrate_text(masked, pmap), raw)


if __name__ == "__main__":
    unittest.main()
