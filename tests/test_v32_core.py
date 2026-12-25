"""Wave 1 (v3.2) unit tests: SSRF net, offline geo, SIRENE RGPD, API v1 discovery, plugins, WAL migration."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app
from career_copilot.db.data_migration import migrate_data_directory
from career_copilot.geo.cities import lookup_city, search_cities
from career_copilot.geo.distance import haversine_km
from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import build_example_profile_v2, save_profile_payload
from career_copilot.sources.deps import SourcePlugin
from career_copilot.sources.plugins import load_external_source_plugins
from career_copilot.sources.providers import sirene


class PublicNetworkSsrfTest(unittest.TestCase):
    def test_blocks_private_loopback_and_ipv4_mapped_ipv6_targets(self) -> None:
        for bad_url in (
            "http://127.0.0.1/admin",
            "http://10.0.0.1/internal",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::ffff:127.0.0.1]/",
            "http://localhost:8080/api",
            "https://internal.local/secret",
            "file:///etc/passwd",
        ):
            with self.assertRaises(NetworkPolicyError):
                public_network.target(bad_url)

    def test_connect_public_rejects_dns_resolving_to_private_ip(self) -> None:
        fake_addr = [(2, 1, 6, "", ("127.0.0.1", 443))]
        with (
            mock.patch(
                "career_copilot.net.public_network.socket.getaddrinfo", return_value=fake_addr
            ),
            self.assertRaises(NetworkPolicyError),
        ):
            public_network.connect_public("example.org", 443)

    def test_build_ssl_context_is_cached(self) -> None:
        public_network._build_ssl_context.cache_clear()
        self.addCleanup(public_network._build_ssl_context.cache_clear)
        sentinel = mock.MagicMock()
        sentinel.cert_store_stats.return_value = {"x509_ca": 1}
        with mock.patch(
            "career_copilot.net.public_network.ssl.create_default_context",
            return_value=sentinel,
        ) as create_ctx:
            first = public_network._build_ssl_context()
            second = public_network._build_ssl_context()
        self.assertIs(first, sentinel)
        self.assertIs(first, second)
        create_ctx.assert_called_once()

    def test_post_same_origin_redirect_downgrade_strips_content_headers(self) -> None:
        class _FakeResponse:
            def __init__(self, status: int, location: str | None = None) -> None:
                self.status = status
                self._location = location
                self._done = False

            def getheader(self, name: str) -> str | None:
                if name.lower() == "location":
                    return self._location
                return None

            def read(self, _n: int = -1) -> bytes:
                if self._done:
                    return b""
                self._done = True
                return b'{"ok": true}'

        def _make_conn_cls(
            recorded_list: list[tuple[str, str, bytes | None, dict[str, str]]],
            resp_list: list[_FakeResponse],
        ) -> type:
            resp_iter = iter(resp_list)

            class _FakeConn:
                def __init__(self, host: str, port: int, timeout: float = 12) -> None:
                    self.sock = mock.MagicMock()

                def request(
                    self,
                    method: str,
                    path: str,
                    body: bytes | None = None,
                    headers: dict[str, str] | None = None,
                ) -> None:
                    recorded_list.append((method, path, body, dict(headers or {})))

                def getresponse(self) -> _FakeResponse:
                    return next(resp_iter)

                def close(self) -> None:
                    pass

            return _FakeConn

        for status_code in (301, 302, 303):
            with self.subTest(status_code=status_code):
                recorded: list[tuple[str, str, bytes | None, dict[str, str]]] = []
                conn_cls = _make_conn_cls(
                    recorded,
                    [_FakeResponse(status_code, "/done"), _FakeResponse(200)],
                )

                caller_headers = {
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Content-Length": "11",
                    "Authorization": "Bearer test-token",
                }
                fake_ssl = mock.MagicMock()
                fake_ssl.wrap_socket.side_effect = lambda sock, server_hostname=None: sock
                with (
                    mock.patch(
                        "career_copilot.net.public_network.connect_public",
                        return_value=mock.MagicMock(),
                    ),
                    mock.patch(
                        "career_copilot.net.public_network._build_ssl_context",
                        return_value=fake_ssl,
                    ),
                    mock.patch(
                        "career_copilot.net.public_network.http.client.HTTPSConnection",
                        conn_cls,
                    ),
                ):
                    status, body = public_network.fetch(
                        "https://example.org/submit",
                        method="POST",
                        body=b'{"a":true }',
                        headers=caller_headers,
                    )

                self.assertEqual(status, 200)
                self.assertEqual(body, b'{"ok": true}')
                self.assertEqual(len(recorded), 2)
                self.assertEqual(recorded[0][0], "POST")
                self.assertEqual(recorded[0][1], "/submit")
                self.assertEqual(recorded[0][2], b'{"a":true }')
                self.assertEqual(recorded[1][0], "GET")
                self.assertEqual(recorded[1][1], "/done")
                self.assertIsNone(recorded[1][2])
                hop2_lower = {k.lower() for k in recorded[1][3]}
                self.assertNotIn("content-type", hop2_lower)
                self.assertNotIn("content-length", hop2_lower)
                self.assertIn("accept", hop2_lower)
                self.assertIn("authorization", hop2_lower)
                self.assertIn("Content-Type", caller_headers)
                self.assertIn("Content-Length", caller_headers)


class OfflineGeoTest(unittest.TestCase):
    def test_search_cities_and_lookup_offline(self) -> None:
        lyon_hits = search_cities("Lyon", limit=5)
        self.assertTrue(lyon_hits)
        self.assertEqual(lyon_hits[0]["name"], "Lyon")
        self.assertEqual(lyon_hits[0]["department"], "69")

        orleans = lookup_city("Orleans")
        self.assertIsNotNone(orleans)
        assert orleans is not None
        self.assertEqual(orleans["name"], "Orléans")
        self.assertEqual(orleans["department"], "45")

        paris_zip = search_cities("75001", limit=3)
        self.assertTrue(any(c["name"] == "Paris" for c in paris_zip))
        self.assertGreater(haversine_km(48.8566, 2.3522, 45.7640, 4.8357), 350.0)


class SireneRgpdTest(unittest.TestCase):
    def test_excludes_ei_non_diffusible_and_inactive_entities_and_includes_pitch(self) -> None:
        fake_payload = {
            "results": [
                {
                    "siren": "111111111",
                    "nom_complet": "Jean Dupont EI",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "est_entrepreneur_individuel": True,
                    "nature_juridique": "1000",
                    "siege": {
                        "siret": "11111111100011",
                        "libelle_commune": "Paris",
                        "departement": "75",
                    },
                },
                {
                    "siren": "222222222",
                    "nom_complet": "Secret Corp",
                    "etat_administratif": "A",
                    "statut_diffusion": "N",
                    "est_entrepreneur_individuel": False,
                    "nature_juridique": "5710",
                    "siege": {
                        "siret": "22222222200011",
                        "libelle_commune": "Lyon",
                        "departement": "69",
                    },
                },
                {
                    "siren": "333333333",
                    "nom_complet": "Fermee SAS",
                    "etat_administratif": "C",
                    "statut_diffusion": "O",
                    "est_entrepreneur_individuel": False,
                    "nature_juridique": "5710",
                    "siege": {
                        "siret": "33333333300011",
                        "libelle_commune": "Lyon",
                        "departement": "69",
                    },
                },
                {
                    "siren": "444444444",
                    "nom_complet": "Cyber Exemple SAS",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "est_entrepreneur_individuel": False,
                    "nature_juridique": "5710",
                    "tranche_effectif_salarie": "12",
                    "activite_principale": "62.01Z",
                    "siege": {
                        "siret": "44444444400019",
                        "libelle_commune": "Massy",
                        "departement": "91",
                        "code_postal": "91300",
                        "latitude": 48.73,
                        "longitude": 2.27,
                    },
                },
            ]
        }
        companies = sirene.search_companies(
            query="Cyber",
            department="91",
            fetcher=lambda _u: (200, json.dumps(fake_payload).encode("utf-8")),
        )
        self.assertEqual(len(companies), 1)
        self.assertEqual(companies[0]["name"], "Cyber Exemple SAS")
        self.assertIn("5 000 €", companies[0]["alternance_pitch"])
        self.assertIn("750 €", companies[0]["alternance_pitch"])


class DiscoveryApiV1Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.token = "T" * 40
        self.headers = {"Authorization": f"Bearer {self.token}"}
        save_profile_payload(
            build_example_profile_v2(cities=("paris", "lyon")),
            path=self.data_dir / "candidate-profile.json",
        )
        self.app = create_app(data_dir=self.data_dir, token=self.token)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmp.cleanup()

    def test_sources_excludes_workday_and_blocks_lba_in_commercial_mode(self) -> None:
        res_oss = self.client.get("/api/v1/sources", headers=self.headers)
        self.assertEqual(res_oss.status_code, 200)
        ids_oss = {item["id"]: item for item in res_oss.json()["items"]}
        self.assertNotIn("workday", ids_oss)
        self.assertIn("sirene", ids_oss)
        self.assertIn("lba", ids_oss)
        self.assertFalse(ids_oss["lba"]["blocked_by_commercial_mode"])

        with mock.patch.dict(os.environ, {"COMMERCIAL_SAFE": "1"}, clear=False):
            res_comm = self.client.get("/api/v1/sources", headers=self.headers)
        ids_comm = {item["id"]: item for item in res_comm.json()["items"]}
        self.assertTrue(res_comm.json()["commercial_safe"])
        self.assertTrue(ids_comm["lba"]["blocked_by_commercial_mode"])
        self.assertFalse(ids_comm["lba"]["enabled"])

    def test_import_offer_cv_geo_spontaneous_and_letter_update(self) -> None:
        # 1) Offline geo autocomplete
        geo_res = self.client.get("/api/v1/geo/cities?q=Lyon", headers=self.headers)
        self.assertEqual(geo_res.status_code, 200)
        self.assertEqual(geo_res.json()["items"][0]["name"], "Lyon")

        # 2) Import offer + PUT letter
        imp_res = self.client.post(
            "/api/v1/offers/import",
            json={
                "url": "https://example.org/offres/soc-paris",
                "title": "Stage Analyste SOC H/F",
                "company": "Exemple Cyber",
                "city": "Paris",
                "contract": "stage",
                "text": "Stage de 16 semaines Linux, Python, SIEM et réseau.",
            },
            headers=self.headers,
        )
        self.assertEqual(imp_res.status_code, 201)
        offer_id = imp_res.json()["offer"]["id"]

        put_res = self.client.put(
            f"/api/v1/offers/{offer_id}/letter",
            json={
                "subject": "Candidature Stage SOC — Alex Martin",
                "letter": "Madame, Monsieur,\n\nJe candidate au stage SOC basé à Paris avec rigueur et autonomie.",
            },
            headers=self.headers,
        )
        self.assertEqual(put_res.status_code, 200)
        self.assertIn("stage SOC", put_res.json()["letter"])

        # 3) Parse CV raw text locally (CV vault handles PDF upload)
        from career_copilot.sources.cv_parser import parse_cv_to_profile_draft

        cv_res = parse_cv_to_profile_draft(
            raw_text=(
                "Alex Martin\nalex.martin@example.org\n06 00 00 00 00\n"
                "BUT 3 Informatique Paris — Linux Python Docker SIEM Réseau\n"
                "Administration Linux et supervision SOC durant un projet académique."
            ),
        )
        self.assertEqual(cv_res["draft"]["candidate"]["name"], "Alex Martin")
        self.assertIn("linux", cv_res["draft"]["owned_skills"])

        # 4) Spontaneous search (mocked SIRENE HTTP call)
        fake_sirene = {
            "results": [
                {
                    "siren": "555555555",
                    "nom_complet": "SecOps France SAS",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "est_entrepreneur_individuel": False,
                    "nature_juridique": "5710",
                    "tranche_effectif_salarie": "11",
                    "siege": {
                        "siret": "55555555500010",
                        "libelle_commune": "Lyon",
                        "departement": "69",
                    },
                }
            ]
        }
        with mock.patch(
            "career_copilot.sources.providers.sirene.public_network.fetch",
            return_value=(200, json.dumps(fake_sirene).encode("utf-8")),
        ):
            sp_res = self.client.post(
                "/api/v1/spontaneous/search",
                json={"query": "SecOps", "city": "Lyon", "include_lba": False},
                headers=self.headers,
            )
        self.assertEqual(sp_res.status_code, 200)
        self.assertEqual(sp_res.json()["total"], 1)
        self.assertEqual(sp_res.json()["items"][0]["name"], "SecOps France SAS")


class PluginsAndWalMigrationTest(unittest.TestCase):
    def test_entry_points_source_plugin_loading(self) -> None:
        custom_plugin = SourcePlugin(
            id="custom_local",
            label="Plugin externe",
            commercial_safe=False,
            contracts=("stage",),
            requires_credentials=False,
            legal_notice="Usage local uniquement.",
            is_enabled=lambda _env: True,
            fetch_offers=lambda _env, _c: [],
        )
        fake_ep = SimpleNamespace(name="custom_local", load=lambda: lambda: custom_plugin)
        with mock.patch(
            "career_copilot.sources.plugins.metadata.entry_points", return_value=[fake_ep]
        ):
            plugins = load_external_source_plugins()
        self.assertEqual(len(plugins), 1)
        self.assertEqual(plugins[0].id, "custom_local")

    def test_migrate_data_directory_checkpoints_wal_and_preserves_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_dir = Path(tmp) / "legacy"
            new_dir = Path(tmp) / "xdg"
            (old_dir / "hellowork" / "kits" / "o1").mkdir(parents=True)
            (old_dir / "lettres").mkdir(parents=True)
            (old_dir / "candidate-profile.json").write_text(
                '{"schema_version": 2}', encoding="utf-8"
            )
            (old_dir / "hellowork" / "kits" / "o1" / "dossier.json").write_text(
                "{}", encoding="utf-8"
            )
            (old_dir / "lettres" / "l1.json").write_text("{}", encoding="utf-8")

            legacy_db = old_dir / "hellowork.db"
            with closing(sqlite3.connect(legacy_db)) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY, name TEXT)")
                conn.execute("INSERT INTO demo (name) VALUES ('wal-row')")
                conn.commit()

            report = migrate_data_directory(old_dir, new_dir)
            self.assertTrue(report["ok"])
            migrated_db = new_dir / "career-copilot.db"
            self.assertTrue(migrated_db.is_file())
            with closing(sqlite3.connect(migrated_db)) as conn:
                row = conn.execute("SELECT name FROM demo WHERE id = 1").fetchone()
            self.assertEqual(row[0], "wal-row")
            self.assertTrue((new_dir / "kits" / "o1" / "dossier.json").is_file())
            if os.name != "nt":
                self.assertEqual(migrated_db.stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
