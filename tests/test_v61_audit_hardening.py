"""Regression tests for v6.1 audit hardening (SIRENE, migration, scoring, ingestion, CSP, MCP)."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from career_copilot.api.service import CareerApiService
from career_copilot.api.settings_service import get_copilot_profile, get_runtime_settings
from career_copilot.db.data_migration import migrate_data_directory
from career_copilot.demo import seed_demo_workspace
from career_copilot.mcp_stdio import TOOLS_SPEC
from career_copilot.profile import (
    build_config_from_normalized,
    build_example_profile_v2,
    save_profile_payload,
    validate_and_normalize_profile_payload,
)
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.job_filters import job_candidate_ok
from career_copilot.sources.common import NormalizedOffer, ingest_offers
from career_copilot.sources.providers import csp, sirene
from career_copilot.store import DatabaseHandle


def _make_cfg(preset: str = "it_infra_cyber", cities: tuple[str, ...] = ("lyon",)):
    raw = build_example_profile_v2(preset_id=preset, cities=cities)
    normalized = validate_and_normalize_profile_payload(raw)
    return build_config_from_normalized(
        normalized,
        path=None,
        configured=True,
        source_version=2,
    )


class V61AuditHardeningTest(unittest.TestCase):
    def test_sirene_prefers_local_matching_establishment_over_headquarters(self) -> None:
        payload = {
            "results": [
                {
                    "siren": "123456789",
                    "nom_complet": "EXEMPLE CLOUD FRANCE SAS",
                    "etat_administratif": "A",
                    "statut_diffusion": "O",
                    "est_entrepreneur_individuel": False,
                    "nature_juridique": "5710",
                    "tranche_effectif_salarie": "21",
                    "siege": {
                        "siret": "12345678900011",
                        "libelle_commune": "PARIS 8",
                        "code_postal": "75008",
                        "departement": "75",
                        "adresse": "10 RUE DU SIEGE 75008 PARIS",
                    },
                    "matching_etablissements": [
                        {
                            "siret": "12345678900022",
                            "etat_administratif": "F",
                            "statut_diffusion_etablissement": "O",
                            "libelle_commune": "LYON 2EME",
                            "code_postal": "69002",
                            "commune": "69382",
                        },
                        {
                            "siret": "12345678900033",
                            "etat_administratif": "A",
                            "statut_diffusion_etablissement": "O",
                            "libelle_commune": "LYON 9EME",
                            "code_postal": "69009",
                            "commune": "69389",
                            "departement": None,
                            "adresse": "25 QUAI DU RHONE 69009 LYON",
                            "latitude": "45.774",
                            "longitude": "4.805",
                        },
                    ],
                }
            ]
        }
        raw = json.dumps(payload).encode("utf-8")
        rows = sirene.search_companies(
            query="informatique",
            department="69",
            limit=5,
            fetcher=lambda _url: (200, raw),
        )
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["siret"], "12345678900033")
        self.assertEqual(row["city"], "LYON 9EME")
        self.assertEqual(row["department"], "69")
        self.assertEqual(row["postal_code"], "69009")

    def test_migrate_data_directory_copies_cvs_interviews_runtime_and_skips_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src_data"
            dst = root / "dst_data"
            (src / "cvs").mkdir(parents=True)
            (src / "interviews").mkdir(parents=True)

            handle = DatabaseHandle.for_path(src / "career-copilot.db")
            handle.init()
            (src / "runtime-settings.json").write_text('{"radar_enabled": false}', encoding="utf-8")
            (src / "cvs" / "stage.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
            (src / "interviews" / "demo-1.md").write_text("# Prep", encoding="utf-8")

            secret_outside = root / "outside.txt"
            secret_outside.write_text("do-not-copy", encoding="utf-8")
            symlink_created = True
            try:
                (src / "cvs" / "evil.pdf").symlink_to(secret_outside)
            except OSError as exc:
                if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
                    symlink_created = False
                else:
                    raise

            res = migrate_data_directory(src, dst)
            self.assertTrue(res["ok"])
            self.assertIn("runtime-settings.json", res["copied_files"])
            self.assertEqual(res["cvs_files"], 1)
            self.assertEqual(res["interviews_files"], 1)
            self.assertTrue((dst / "runtime-settings.json").is_file())
            self.assertTrue((dst / "cvs" / "stage.pdf").is_file())
            self.assertTrue((dst / "interviews" / "demo-1.md").is_file())
            if symlink_created:
                self.assertFalse((dst / "cvs" / "evil.pdf").exists())

            if os.name != "nt":
                cvs_mode = stat.S_IMODE((dst / "cvs" / "stage.pdf").stat().st_mode)
                self.assertEqual(cvs_mode, 0o600)

    def test_copilot_profile_exposes_portfolio_url_and_default_radar_prepare_kits_false(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            payload = build_example_profile_v2(cities=("lyon",))
            payload["candidate"]["portfolio_url"] = "https://portfolio.example.org/alex"
            save_profile_payload(payload, path=data_dir / "candidate-profile.json")

            svc = CareerApiService(data_dir=data_dir)
            copilot_profile = get_copilot_profile(svc)
            self.assertEqual(copilot_profile.portfolio_url, "https://portfolio.example.org/alex")

            runtime = get_runtime_settings(svc)
            self.assertFalse(runtime.radar_prepare_kits)

    def test_scoring_rejects_medical_lab_and_corporate_off_target_and_caps_unrelated(self) -> None:
        cfg = _make_cfg(preset="it_infra_cyber", cities=("lyon",))

        self.assertFalse(
            job_candidate_ok(
                "Technicien de laboratoire polyvalent (Médical) H/F",
                "Analyses biologiques en clinique médicale, prélèvements.",
                cfg=cfg,
            )
        )

        for bad_title in (
            "Procurement Intern (H/F)",
            "Growth Operations Apprentice (H/F)",
        ):
            offer = NormalizedOffer(
                id="off-1",
                url="https://example.org/jobs/1",
                title=bad_title,
                company="Corp",
                city="Lyon",
                department="69",
                contract="Stage",
                description="Support commercial et achats fournisseurs.",
                zone="Lyon",
                location_status="in_zone",
            )
            res = evaluate(offer, cfg=cfg)
            self.assertTrue(res.rejected, f"{bad_title} devrait être rejetée")

        unrelated = NormalizedOffer(
            id="off-2",
            url="https://example.org/jobs/2",
            title="Stage Coordination Événementielle Locale H/F",
            company="Assoc",
            city="Lyon",
            department="69",
            contract="Stage",
            description="Stage 8 semaines avec Linux et Docker mentionnés en bas de page.",
            zone="Lyon",
            location_status="in_zone",
        )
        res_unrelated = evaluate(unrelated, cfg=cfg)
        self.assertLessEqual(res_unrelated.value, 62)

    def test_ingest_offers_exact_dedup_count_and_skip_out_of_zone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            handle = DatabaseHandle.for_path(Path(tmp) / "career-copilot.db")
            cfg = _make_cfg(preset="it_infra_cyber", cities=("lyon",))
            batch = [
                {
                    "id": "ats-lyon-1",
                    "url": "https://example.org/offers/lyon-1",
                    "title": "Stage Administrateur Systèmes Linux & Réseau H/F",
                    "company": "Studio Lyon",
                    "city": "Lyon",
                    "department": "69",
                    "contract": "Stage",
                    "description": "Linux, Docker, réseau, supervision, sécurité.",
                    "source": "greenhouse",
                },
                {
                    "id": "ats-marseille-1",
                    "url": "https://example.org/offers/marseille-1",
                    "title": "Stage Administrateur Systèmes Linux H/F",
                    "company": "Studio Sud",
                    "city": "Marseille",
                    "department": "13",
                    "contract": "Stage",
                    "description": "Linux, Docker, réseau.",
                    "source": "greenhouse",
                },
            ]

            first_added = ingest_offers(handle, cfg, batch, campaign="stage", skip_out_of_zone=True)
            self.assertEqual(first_added, 1)

            second_added = ingest_offers(
                handle, cfg, batch, campaign="stage", skip_out_of_zone=True
            )
            self.assertEqual(second_added, 0)

    def test_csp_feeds_omit_it_family_for_non_it_preset_and_infer_clean_city(self) -> None:
        it_cfg = _make_cfg(preset="it_infra_cyber", cities=("lyon",))
        biz_cfg = _make_cfg(preset="business_marketing", cities=("lyon",))

        it_urls = [url for _dept, url in csp.feeds_for_zones(it_cfg)]
        biz_urls = [url for _dept, url in csp.feeds_for_zones(biz_cfg)]
        self.assertTrue(all("Rss_JobFamily=3522" in u for u in it_urls))
        self.assertTrue(all("Rss_JobFamily=3522" not in u for u in biz_urls))

        rss_xml = b"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel>
  <item>
    <title>2026-0001 - Stagiaire Administrateur Systemes H/F</title>
    <link>https://choisirleservicepublic.gouv.fr/offre-emploi/test-1/?tracking=1&amp;idOrigine=12</link>
    <category>Numerique</category>
    <category>Stage</category>
    <category>Immeuble Le Prisme - 11 rue de la Republique - Quartier Meriadeck - 33000 Bordeaux cedex</category>
    <description>Stage administration Linux et reseaux a Bordeaux.</description>
  </item>
</channel></rss>"""
        parsed = csp.parse_rss_items(rss_xml, dept_hint="33", campaign="stage")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["city"], "Bordeaux")
        self.assertEqual(parsed[0]["department"], "33")

    def test_mcp_prepare_offer_kit_has_no_deleted_cv_template_enum(self) -> None:
        by_name = {tool["name"]: tool for tool in TOOLS_SPEC}
        kit_tool = by_name["prepare_offer_kit"]
        props = kit_tool["inputSchema"]["properties"]
        self.assertNotIn("cv_template", props)
        self.assertNotIn("template", props)
        self.assertIn("CV", kit_tool["description"])

    def test_demo_workspace_phone_and_status_freshness_labels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            seed_demo_workspace(data_dir)
            svc = CareerApiService(data_dir=data_dir)
            status = svc.status()
            self.assertTrue(status.profile_configured)
            analytics = svc.analytics()
            for item in analytics.freshness:
                self.assertNotIn("hellowork", item.label.lower())
            profile = get_copilot_profile(svc)
            self.assertEqual(profile.phone, "06 00 00 00 00")


if __name__ == "__main__":
    unittest.main()
