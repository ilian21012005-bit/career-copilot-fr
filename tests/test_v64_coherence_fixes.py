"""Regression tests for universal student coherence fixes (Lot 1 & Lot 2)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from career_copilot.ai.skill_guard import find_unowned_skills
from career_copilot.geo.cities import search_cities
from career_copilot.interview.context import build_formation, build_pitch_2min
from career_copilot.interview.rh_questions import build_recruiter_questions, build_rh_questions
from career_copilot.letters.bodies import job_body
from career_copilot.letters.fit import stage_profile
from career_copilot.letters.formatting import education_intro
from career_copilot.letters.text_utils import pretty_skill
from career_copilot.profile import load_profile
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.sources.common import infer_fr_city, matches_ats_campaign
from career_copilot.sources.providers.labonneboite import _normalize_lbb_item


def _make_general_custom_profile(tmp_path: Path, *, gender: str = "feminin") -> object:
    p = tmp_path / "profile.json"
    p.write_text(
        f"""{{
          "schema_version": 2,
          "preset": "general_custom",
          "contracts": ["stage", "job"],
          "candidate": {{
            "name": "Camille Laurent",
            "level": "L2 Droit",
            "school": "UBO Brest",
            "grammatical_gender": "{gender}"
          }},
          "custom_stage_titles": ["Juriste droit social"],
          "owned_skills": ["droit social", "veille juridique"],
          "zones": [{{"name": "Brest", "department": "29", "lat": 48.39, "lon": -4.49, "km": 30}}],
          "job_availability": {{"job_categories": ["childcare_tutoring", "healthcare_social"]}}
        }}""",
        encoding="utf-8",
    )
    p.chmod(0o600)
    return load_profile(p)


def test_pyproject_exposes_career_copilot_fr_script() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    scripts = data["project"]["scripts"]
    assert scripts["career-copilot-fr"] == "career_copilot.cli:main"


def test_general_custom_has_zero_it_or_ui_label_leaks(tmp_path: Path) -> None:
    cfg = _make_general_custom_profile(tmp_path)
    intro = education_intro(cfg)
    assert "Autre domaine" not in intro
    profile_txt = stage_profile(cfg, "Stage juriste droit social et veille juridique")
    assert "Autre domaine" not in profile_txt
    formation = build_formation(cfg)
    assert "Autre domaine" not in formation

    ctx = {"formation": formation, "dates_stage": "du 1 mai au 31 août 2026", "projets_phares": []}
    pitch = build_pitch_2min(
        cfg, ctx, company="Cabinet Brest", title="Stage Juriste", is_job_offer=False
    )
    assert "infrastructures" not in pitch.lower()
    assert "durcissement" not in pitch.lower()

    rh = build_rh_questions(
        cfg, ctx, company="Cabinet Brest", title="Stage Juriste", city="Brest", pitch_2min=pitch
    )
    assert all("Autre domaine" not in q["answer"] for q in rh)

    rec_qs = build_recruiter_questions(
        cfg, ctx, company="Cabinet Brest", title="Stage Juriste", is_job_offer=False
    )
    assert all("durcissement" not in q.lower() for q in rec_qs)


def test_feminine_agreement_and_non_retail_job_body(tmp_path: Path) -> None:
    p = tmp_path / "profile_ifsi.json"
    p.write_text(
        """{
          "schema_version": 2,
          "preset": "general_custom",
          "contracts": ["job"],
          "candidate": {"name": "Claire Dupuis", "level": "IFSI 2e année", "grammatical_gender": "feminin"},
          "owned_skills": ["hygiène hospitalière"],
          "facts": ["Expérience en soutien scolaire auprès de collégiens."],
          "zones": [{"name": "Lyon", "department": "69", "lat": 45.76, "lon": 4.83, "km": 20}],
          "job_availability": {"job_categories": ["childcare_tutoring", "healthcare_social"]}
        }""",
        encoding="utf-8",
    )
    p.chmod(0o600)
    cfg = load_profile(p)
    body = job_body(
        cfg,
        "Acadomia",
        {"title": "Soutien scolaire & garde d'enfants", "company": "Acadomia", "city": "Lyon"},
        "à Lyon",
        "Soutien scolaire & garde d'enfants",
        "Soutien scolaire et aide aux devoirs + garde d'enfants le soir.",
    )
    assert "familière" in body
    assert "Déjà familier " not in body
    assert "en commerce et relation client" not in body


def test_geo_corse_drom_and_midsize_cities() -> None:
    assert any(c["department"] == "2A" for c in search_cities("2A", limit=5))
    assert any(c["department"] == "2B" for c in search_cities("2B", limit=5))
    item_drom = _normalize_lbb_item(
        {"company_name": "Pharmacie Caraibe", "city": "Pointe-à-Pitre", "postcode": "97110"}
    )
    assert item_drom is not None and item_drom["department"] == "971"
    item_corse = _normalize_lbb_item(
        {"company_name": "Cabinet Ajaccio", "city": "Ajaccio", "postcode": "20000"}
    )
    assert item_corse is not None and item_corse["department"] == "2A"
    city, dept = infer_fr_city("Stage Juriste - Ajaccio", "")
    assert city == "Ajaccio" and dept == "2A"


def test_non_it_skill_guard_acronyms_and_ats_employment_type(tmp_path: Path) -> None:
    cfg = _make_general_custom_profile(tmp_path)
    unowned = find_unowned_skills("Je maîtrise HACCP, AFGSU et AutoCAD.", cfg=cfg)
    assert set(unowned) >= {"haccp", "afgsu", "autocad"}
    assert pretty_skill("haccp") == "HACCP"
    assert pretty_skill("afgsu") == "AFGSU"
    assert pretty_skill("rh") == "RH"
    assert matches_ats_campaign(
        "Juriste droit social junior",
        "Mission en droit social et veille juridique.",
        "alternance",
        cfg,
        employment_type="Alternance",
    )


def test_runtime_settings_lba_api_key_and_csp_index_url(tmp_path: Path) -> None:
    saved = save_runtime_settings(
        tmp_path,
        {
            "lba_api_key": "lba-secret-token-1234",
            "csp_index_url": "https://example.org/dgafp-student-index.json.gz",
        },
    )
    assert saved["has_lba_api_key"] is True
    assert "lba-secret-token-1234" not in str(saved)
    assert saved["csp_index_url"] == "https://example.org/dgafp-student-index.json.gz"
    reloaded = load_runtime_settings(tmp_path)
    assert reloaded["has_lba_api_key"] is True
    cleared = save_runtime_settings(tmp_path, {"clear_lba_api_key": True, "csp_index_url": ""})
    assert cleared["has_lba_api_key"] is False
    assert cleared["csp_index_url"] == ""
