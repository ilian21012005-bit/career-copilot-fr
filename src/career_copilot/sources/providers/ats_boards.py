"""Curated default public ATS board slugs and formatting helpers."""

from __future__ import annotations

from typing import Any

GREENHOUSE_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("datadog", "Datadog"),
    ("algolia", "Algolia"),
    ("mirakl", "Mirakl"),
)
LEVER_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("blablacar", "BlaBlaCar"),
    ("veepee", "Veepee"),
)
ASHBY_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("alan", "Alan"),
    ("qonto", "Qonto"),
    ("dust", "Dust"),
    ("nabla", "Nabla"),
    ("photoroom", "PhotoRoom"),
    ("swan", "Swan"),
    ("poolside", "Poolside"),
)
SMARTRECRUITERS_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("Devoteam", "Devoteam"),
    ("Alten", "Alten"),
    ("Talan", "Talan"),
    ("Ubisoft2", "Ubisoft"),
    ("Eurofins", "Eurofins"),
    ("Accor", "Accor"),
    ("BoschGroup", "Bosch"),
    ("JYSK", "JYSK"),
    ("LVMH", "LVMH"),
    ("Courir", "Courir"),
    ("KIABI", "Kiabi"),
    ("Boulanger", "Boulanger"),
)
TEAMTAILOR_DEFAULTS: tuple[tuple[str, str], ...] = (
    ("almond", "Almond"),
    ("shine", "Shine"),
    ("indy", "Indy"),
)
RECRUITEE_DEFAULTS: tuple[tuple[str, str], ...] = ()

ATS_ENV_KEYS: dict[str, str] = {
    "smartrecruiters": "SMARTRECRUITERS_COMPANIES",
    "greenhouse": "GREENHOUSE_COMPANIES",
    "lever": "LEVER_COMPANIES",
    "ashby": "ASHBY_COMPANIES",
    "teamtailor": "TEAMTAILOR_SLUGS",
    "recruitee": "RECRUITEE_SLUGS",
}


def default_ats_boards() -> dict[str, str]:
    """Return formatted `slug:Nom` defaults per direct public ATS provider."""
    mapping = {
        "smartrecruiters": SMARTRECRUITERS_DEFAULTS,
        "greenhouse": GREENHOUSE_DEFAULTS,
        "lever": LEVER_DEFAULTS,
        "ashby": ASHBY_DEFAULTS,
        "teamtailor": TEAMTAILOR_DEFAULTS,
        "recruitee": RECRUITEE_DEFAULTS,
    }
    return {
        key: ", ".join(f"{slug}:{label}" for slug, label in pairs) for key, pairs in mapping.items()
    }


def extract_smartrecruiters_sections(payload: Any, strip_html_fn: Any) -> str:
    """Extract cleaned job description sections from a SmartRecruiters posting detail JSON."""
    job_ad = payload.get("jobAd") if isinstance(payload, dict) else None
    sections = job_ad.get("sections") if isinstance(job_ad, dict) else None
    if not isinstance(sections, dict):
        return ""
    blocks: list[str] = []
    for sec_key in ("jobDescription", "qualifications", "additionalInformation"):
        sec = sections.get(sec_key)
        if isinstance(sec, dict) and sec.get("text"):
            cleaned = strip_html_fn(str(sec["text"]), limit=2500)
            if cleaned:
                blocks.append(cleaned)
    return "\n\n".join(blocks)[:6000]


def _smartrecruiters_desc(item: dict[str, Any], loc: dict[str, Any], title: str) -> str:
    parts = [title]
    for key in ("department", "typeOfEmployment", "experienceLevel", "function"):
        obj = item.get(key)
        if isinstance(obj, dict) and obj.get("label"):
            parts.append(str(obj["label"]).strip())
    region = str(loc.get("region") or "").strip()
    if region:
        parts.append(region)
    return " · ".join(p for p in parts if p)


def parse_smartrecruiters(slug: str, payload: Any) -> list[dict[str, Any]]:
    """Parse SmartRecruiters postings list payload for France-located roles."""
    if not isinstance(payload, dict):
        return []
    out: list[dict[str, Any]] = []
    for item in payload.get("content") or []:
        if not isinstance(item, dict):
            continue
        loc = item.get("location") if isinstance(item.get("location"), dict) else {}
        country = str(loc.get("country") or "").strip().lower()
        if country and country != "fr":
            continue
        pid = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        out.append(
            {
                "raw_id": pid,
                "title": title,
                "city": str(loc.get("city") or "").strip(),
                "url": f"https://jobs.smartrecruiters.com/{slug}/{pid}",
                "posted_at": str(item.get("releasedDate") or "").strip(),
                "description": _smartrecruiters_desc(item, loc, title),
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
            }
        )
    return out
