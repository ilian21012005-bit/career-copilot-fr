"""Backward-compatible re-export shim for ``career_copilot.letters``.

All cover-letter generation, offer-fit scoring, validation, and PDF rendering
now live in ``src/career_copilot/letters/`` using explicit typed dependency injection.
"""

# ruff: noqa: E402
from __future__ import annotations

import logging
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import candidate_config
import letter_ai
import page_fetch
import pdfs
from config import DATA_DIR, SENDER_NAME
from private_storage import (
    ensure_private_directory,
    protect_private_file,
    write_private_text,
)

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from career_copilot.letters import (
    ALTERNANCE_MARKERS as _ALTERNANCE_MARKERS,
)
from career_copilot.letters import (
    FACT_STOPWORDS as _FACT_STOPWORDS,
)
from career_copilot.letters import (
    MONTHS,
    NOISE,
    UNTRUSTED_JOB_OFFER_SYSTEM_RULE,
    LetterDeps,
    LetterRenderContext,
    compact_untrusted_text,
    format_untrusted_job_offer,
    sanitize_untrusted_text,
)
from career_copilot.letters import (
    PROFILE_UNREAD as _PROFILE_UNREAD,
)
from career_copilot.letters import (
    bad_mission as _bad_mission,
)
from career_copilot.letters import (
    bad_sentence as _bad_sentence,
)
from career_copilot.letters import (
    campaign_of_target as _campaign_of_target,
)
from career_copilot.letters import (
    candidate_name as _candidate_name_impl,
)
from career_copilot.letters import (
    compose as _compose_impl,
)
from career_copilot.letters import (
    compute_fit_gaps as _compute_fit_gaps,
)
from career_copilot.letters import (
    compute_offer_fit as _compute_offer_fit_impl,
)
from career_copilot.letters import (
    dateline as _dateline_impl,
)
from career_copilot.letters import (
    dating_city as _dating_city_impl,
)
from career_copilot.letters import (
    education_intro as _education_intro,
)
from career_copilot.letters import (
    ensure_pdf as _ensure_pdf_impl,
)
from career_copilot.letters import (
    first_sentence as _first_sentence,
)
from career_copilot.letters import (
    fold as _fold,
)
from career_copilot.letters import (
    format_date_fr as _format_date_fr,
)
from career_copilot.letters import (
    french as _french,
)
from career_copilot.letters import (
    has_word as _has,
)
from career_copilot.letters import (
    header_line as _header_line_impl,
)
from career_copilot.letters import (
    heading as _heading,
)
from career_copilot.letters import (
    html_document as _html,
)
from career_copilot.letters import (
    is_alternance_text as _is_alternance_text,
)
from career_copilot.letters import (
    is_candidate_bac3_or_less as _is_candidate_bac3_or_less,
)
from career_copilot.letters import (
    is_stage as _is_stage,
)
from career_copilot.letters import (
    job_availability_paragraph as _job_availability_paragraph,
)
from career_copilot.letters import (
    job_availability_text as _job_availability_text,
)
from career_copilot.letters import (
    job_body as _job_body_impl,
)
from career_copilot.letters import (
    job_tasks as _job_tasks,
)
from career_copilot.letters import (
    join_fr as _join,
)
from career_copilot.letters import (
    lines as _lines,
)
from career_copilot.letters import (
    load as _load_impl,
)
from career_copilot.letters import (
    load_many as _load_many_impl,
)
from career_copilot.letters import (
    lower_first as _lower_first,
)
from career_copilot.letters import (
    marketing as _marketing,
)
from career_copilot.letters import (
    mission_sentence as _mission_sentence,
)
from career_copilot.letters import (
    missions as _missions,
)
from career_copilot.letters import (
    mobility_closing as _mobility_closing,
)
from career_copilot.letters import (
    notes as _notes,
)
from career_copilot.letters import (
    objective as _objective,
)
from career_copilot.letters import (
    pdf_name as _pdf_name_impl,
)
from career_copilot.letters import (
    pdf_path as _pdf_path_impl,
)
from career_copilot.letters import (
    profile_digest as _profile_digest,
)
from career_copilot.letters import (
    relevance_score as _relevance_score,
)
from career_copilot.letters import (
    render_experiences_and_projects as _render_experiences_and_projects,
)
from career_copilot.letters import (
    restate as _restate,
)
from career_copilot.letters import (
    save as _save_impl,
)
from career_copilot.letters import (
    section as _section,
)
from career_copilot.letters import (
    select_relevant_facts as _select_relevant_facts,
)
from career_copilot.letters import (
    short_title as _short_title,
)
from career_copilot.letters import (
    skill_owned as _skill_owned,
)
from career_copilot.letters import (
    stage_body as _stage_body_impl,
)
from career_copilot.letters import (
    stage_profile as _stage_profile_impl,
)
from career_copilot.letters import (
    subject_for as _subject_for,
)
from career_copilot.letters import (
    url_key as _key,
)
from career_copilot.letters import (
    usable_goal as _usable_goal,
)
from career_copilot.letters import (
    validation_is_current as _validation_is_current_impl,
)
from career_copilot.letters import (
    validation_metadata as _validation_metadata_impl,
)

FOLDER = DATA_DIR / "lettres"
LOG = logging.getLogger("offer_letters")
_CANDIDATE_NAME: str = ""

_build_ai_prompt = letter_ai._build_ai_prompt
_has_verified_candidate_facts = letter_ai._has_verified_candidate_facts


def _render_context() -> LetterRenderContext:
    return LetterRenderContext(
        _candidate_name=_candidate_name,
        _dateline=_dateline,
        _header_line=_header_line,
        _subject_for=_subject_for,
        _format_date_fr=_format_date_fr,
        _job_availability_text=_job_availability_text,
    )


def _profile_fingerprint() -> str | None:
    from hellowork.store import profile_fingerprint

    return profile_fingerprint()


def _ai_profile() -> str:
    from hellowork.profile import ai_profile

    return ai_profile()


def _deps() -> LetterDeps:
    return LetterDeps(
        folder=lambda: FOLDER,
        get_profile=candidate_config.get_profile,
        ensure_private_directory=ensure_private_directory,
        protect_private_file=protect_private_file,
        write_private_text=write_private_text,
        read_offer_page=page_fetch.read_offer,
        html_to_pdf=pdfs.html_to_pdf,
        profile_fingerprint=_profile_fingerprint,
        ai_profile=_ai_profile,
        name_override=lambda: _CANDIDATE_NAME,
        sender_name=lambda: str(SENDER_NAME or ""),
        compose_ai_fn=_compose_ai,
        ensure_pdf_fn=ensure_pdf,
        load_fn=load,
        validation_is_current_fn=validation_is_current,
        validation_metadata_fn=validation_metadata,
    )


def _candidate_name(cfg: candidate_config.CandidateProfileConfig | None = None) -> str:
    profile = cfg if cfg is not None else candidate_config.get_profile()
    return _candidate_name_impl(
        profile, name_override=_CANDIDATE_NAME, sender_name=str(SENDER_NAME or "")
    )


def _header_line(cfg: candidate_config.CandidateProfileConfig | None = None) -> str:
    profile = cfg if cfg is not None else candidate_config.get_profile()
    return _header_line_impl(
        profile, name_override=_CANDIDATE_NAME, sender_name=str(SENDER_NAME or "")
    )


def _dating_city(cfg: candidate_config.CandidateProfileConfig | None = None) -> str:
    profile = cfg if cfg is not None else candidate_config.get_profile()
    return _dating_city_impl(profile)


def _dateline(
    cfg: candidate_config.CandidateProfileConfig | None = None,
    *,
    today: date | None = None,
) -> str:
    profile = cfg if cfg is not None else candidate_config.get_profile()
    return _dateline_impl(profile, today=today)


def compute_offer_fit(
    title: str,
    source_text: str,
    *,
    stage: bool = True,
    campaign: str | None = None,
) -> dict[str, object]:
    return _compute_offer_fit_impl(
        candidate_config.get_profile(), title, source_text, stage=stage, campaign=campaign
    )


def validation_metadata(
    letter: str, stage: bool, kind: str, *, profile_source: Any = _PROFILE_UNREAD
) -> dict[str, Any]:
    return _validation_metadata_impl(
        _deps(), letter, stage, kind, profile_source=profile_source
    )


def validation_is_current(
    data: dict[str, Any], *, profile_source: Any = _PROFILE_UNREAD
) -> bool:
    return _validation_is_current_impl(_deps(), data, profile_source=profile_source)


def save(
    target: dict[str, Any],
    page_text: str | None = None,
    missions: list[str] | None = None,
) -> Path:
    return _save_impl(_deps(), target, page_text=page_text, mission_items=missions)


def load(url: str) -> dict[str, Any] | None:
    return _load_impl(_deps(), url)


def load_many(urls: list[str]) -> dict[str, dict[str, Any]]:
    return _load_many_impl(_deps(), urls)


def ensure_pdf(url: str) -> Path | None:
    return _ensure_pdf_impl(_deps(), url)


def pdf_path(url: str) -> Path:
    return _pdf_path_impl(_deps(), url)


def pdf_name(url: str) -> str:
    return _pdf_name_impl(_deps(), url)


def _compose(
    title: str,
    company: str,
    city: str,
    stage: bool,
    source: str,
    missions: list[str] | None = None,
    *,
    campaign: str | None = None,
) -> tuple[str, str, str]:
    return _compose_impl(
        _deps(), title, company, city, stage, source, missions, campaign=campaign
    )


def _ai_stage_evidence(
    cfg: candidate_config.CandidateProfileConfig, extra_ai_profile: str
) -> str:
    return letter_ai._ai_stage_evidence(cfg, extra_ai_profile, _render_context())


def _ai_job_evidence(cfg: candidate_config.CandidateProfileConfig) -> str:
    return letter_ai._ai_job_evidence(cfg, _render_context())


def _compose_ai(
    title: str,
    company: str,
    city: str,
    stage: bool,
    source: str,
    missions: list[str] | None = None,
    *,
    campaign: str | None = None,
) -> tuple[str, str, str] | None:
    return letter_ai.compose_ai(
        title,
        company,
        city,
        stage,
        source,
        missions,
        campaign=campaign,
        context=_render_context(),
    )


def _stage_body(
    company: str,
    place: str,
    short: str,
    lines_list: list[str],
    source: str,
    missions: list[str] | None = None,
    *,
    campaign: str = "stage",
) -> str:
    cfg = candidate_config.get_profile()
    return _stage_body_impl(
        cfg,
        _candidate_name(cfg),
        company,
        place,
        short,
        lines_list,
        source,
        missions,
        campaign=campaign,
    )


def _job_body(company: str, place: str, short: str, source: str) -> str:
    cfg = candidate_config.get_profile()
    return _job_body_impl(cfg, _candidate_name(cfg), company, place, short, source)


def _stage_profile(
    source: str,
    *,
    cfg: candidate_config.CandidateProfileConfig | None = None,
) -> str:
    profile = cfg if cfg is not None else candidate_config.get_profile()
    return _stage_profile_impl(profile, source)


__all__ = [
    "FOLDER",
    "LOG",
    "MONTHS",
    "NOISE",
    "UNTRUSTED_JOB_OFFER_SYSTEM_RULE",
    "_ALTERNANCE_MARKERS",
    "_CANDIDATE_NAME",
    "_FACT_STOPWORDS",
    "_ai_job_evidence",
    "_ai_stage_evidence",
    "_bad_mission",
    "_bad_sentence",
    "_build_ai_prompt",
    "_campaign_of_target",
    "_candidate_name",
    "_compose",
    "_compose_ai",
    "_compute_fit_gaps",
    "_dateline",
    "_dating_city",
    "_education_intro",
    "_first_sentence",
    "_fold",
    "_format_date_fr",
    "_french",
    "_has",
    "_has_verified_candidate_facts",
    "_header_line",
    "_heading",
    "_html",
    "_is_alternance_text",
    "_is_candidate_bac3_or_less",
    "_is_stage",
    "_job_availability_paragraph",
    "_job_availability_text",
    "_job_body",
    "_job_tasks",
    "_join",
    "_key",
    "_lines",
    "_lower_first",
    "_marketing",
    "_mission_sentence",
    "_missions",
    "_mobility_closing",
    "_notes",
    "_objective",
    "_profile_digest",
    "_relevance_score",
    "_render_experiences_and_projects",
    "_restate",
    "_section",
    "_select_relevant_facts",
    "_short_title",
    "_skill_owned",
    "_stage_body",
    "_stage_profile",
    "_subject_for",
    "_usable_goal",
    "compact_untrusted_text",
    "compute_offer_fit",
    "ensure_pdf",
    "format_untrusted_job_offer",
    "load",
    "load_many",
    "pdf_name",
    "pdf_path",
    "re",
    "sanitize_untrusted_text",
    "save",
    "validation_is_current",
    "validation_metadata",
]
