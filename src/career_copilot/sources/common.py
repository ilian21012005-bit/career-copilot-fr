"""Shared offer normalization, HTML cleaning, and store ingestion helpers."""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

from career_copilot import __version__
from career_copilot.geo.cities import lookup_city, search_cities
from career_copilot.geo.distance import resolve_offer_location
from career_copilot.profile import CandidateProfileConfig
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.job_filters import (
    OPERATIONAL_FOCUS_MARKERS,
    PURE_DEVELOPMENT_TITLES,
    excluded,
    has_bounded_token,
    job_candidate_ok,
    too_senior,
)
from career_copilot.scoring.text import fold
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle
from career_copilot.store.offers_dedup import canonicalize_offer_url as canonicalize_offer_url

UA = f"CareerCopilotFR/{__version__} (local-first; https://github.com/ilian21012005-bit/career-copilot-fr)"


@dataclass
class NormalizedOffer:
    """In-memory offer structure compatible with `scoring.engine.evaluate` and `store.offers`."""

    id: str
    url: str
    title: str
    company: str
    city: str = ""
    department: str = ""
    contract: str = "Stage"
    posted_at: str = ""
    posted_days: int | None = None
    salary: str = ""
    description: str = ""
    missions: str = ""
    profile: str = ""
    benefits: str = ""
    apply_mode: str = "direct"
    latitude: float | None = None
    longitude: float | None = None
    zone: str = ""
    distance_km: float | None = None
    location_status: str = "unknown"
    source: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def location(self) -> str:
        if self.city and self.department:
            return f"{self.city} ({self.department})"
        return self.city or self.department or "n/c"

    @property
    def location_label(self) -> str:
        return self.location


def stable_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(p or "").strip() for p in parts).encode("utf-8")
    return f"{prefix}-{hashlib.sha1(raw, usedforsecurity=False).hexdigest()[:14]}"


def strip_html(raw: str, limit: int = 8000) -> str:
    if not raw:
        return ""
    text = re.sub(r"(?i)<(?:br\s*/?|/p|/li|/div|/h[1-6])>", "\n", raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln)
    return cleaned[:limit]


def extract_department(text: str) -> str:
    raw = str(text or "")
    for pat in (
        r"\b(97[1-6]\d{2})\b",
        r"\b(20\d{3})\b",
        r"\b(\d{5})\b",
        r"\((2[AB]|97[1-6]|\d{2})\)",
        r"^\s*(2[AB]|97[1-6]|\d{2})\s*[-–]\s*",
        r"\s*[-–]\s*(2[AB]|97[1-6]|\d{2})\s*$",
    ):
        match = re.search(pat, raw, re.I)
        if match:
            val = match.group(1).upper()
            if len(val) == 5:
                if val.startswith("97"):
                    return val[:3]
                if val.startswith("20"):
                    return "2A" if val[:3] in ("200", "201") else "2B"
                return val[:2]
            return val
    return "75" if re.search(r"\bparis\b", fold(raw)) else ""


def infer_fr_city(title: str, body: str = "") -> tuple[str, str]:
    """Infer a French city and department from title/description using offline communes."""
    text = f"{title}\n{body[:1200]}"
    m = re.search(
        r"\b(Paris|Lyon|Marseille|Toulouse|Bordeaux|Lille|Nantes|Rennes|Montpellier|"
        r"Strasbourg|Grenoble|Nice|Toulon|Angers|Dijon|Tours|Rouen|Caen|Reims|Metz|"
        r"Nancy|Orléans|Amiens|Brest|Limoges|Besançon|Perpignan|Pau|Poitiers|"
        r"La Rochelle|Saclay|Orsay|Massy|Palaiseau|Villebon-sur-Yvette|"
        r"Vélizy-Villacoublay|Courbevoie|Nanterre|Issy-les-Moulineaux|"
        r"Boulogne-Billancourt|Versailles|Guyancourt|Montigny-le-Bretonneux)\b",
        text,
        re.I,
    )
    if m:
        hit = lookup_city(m.group(1))
        if hit:
            return str(hit["name"]), str(hit["department"])
    postal_m = re.search(r"\b(\d{5})\b", text)
    if postal_m:
        hits = search_cities(postal_m.group(1), limit=1)
        if hits:
            return str(hits[0]["name"]), str(hits[0]["department"])
    return "", ""


def is_ambiguous_location(loc: str) -> bool:
    folded = fold(loc)
    return not folded or folded in {
        "france",
        "remote",
        "teletravail",
        "hybrid",
        "hybride",
        "ile-de-france",
        "ile de france",
    }


_FOREIGN_LOC_CSV = (
    "united kingdom,uk,england,scotland,wales,united states,usa,us,germany,deutschland,allemagne,"
    "spain,espana,espagne,italy,italia,portugal,netherlands,belgium,belgique,switzerland,suisse,"
    "luxembourg,ireland,poland,sweden,denmark,norway,finland,austria,czech,romania,canada,"
    "australia,japan,singapore,india,brazil,mexico,israel,uae,dubai,korea,china,hong kong,taiwan,"
    "latam,apac,americas,north america,london,berlin,munich,munchen,frankfurt,hamburg,madrid,"
    "barcelona,valencia,milan,milano,rome,roma,turin,amsterdam,rotterdam,brussels,bruxelles,"
    "zurich,geneva,geneve,dublin,lisbon,lisboa,porto,warsaw,krakow,prague,vienna,stockholm,"
    "copenhagen,oslo,helsinki,new york,san francisco,boston,seattle,austin,chicago,denver,"
    "los angeles,atlanta,toronto,montreal,vancouver,tokyo,sydney,melbourne,bangalore,bengaluru,"
    "tel aviv,seoul"
)
_FOREIGN_LOC_TOKENS: tuple[str, ...] = tuple(_FOREIGN_LOC_CSV.split(","))


def is_non_france_location(location: str) -> bool:
    """Return True when ``location`` clearly targets an office outside France."""
    folded = fold(location)
    if not folded or is_ambiguous_location(location):
        return False
    if has_bounded_token(folded, "france") or extract_department(location):
        return False
    return any(has_bounded_token(folded, tok) for tok in _FOREIGN_LOC_TOKENS)


_ATS_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def parse_company_slugs(
    raw: str,
    defaults: tuple[tuple[str, str], ...],
) -> tuple[tuple[str, str], ...]:
    cleaned = (raw or "").strip()
    if not cleaned:
        return defaults
    out: list[tuple[str, str]] = []
    for part in cleaned.split(","):
        piece = part.strip()
        if not piece:
            continue
        if ":" in piece:
            slug, label = piece.split(":", 1)
            clean_slug = slug.strip()
            clean_label = label.strip() or clean_slug
        else:
            clean_slug = piece
            clean_label = piece.replace("-", " ").title()
        if not _ATS_SLUG_RE.fullmatch(clean_slug) or ".." in clean_slug:
            continue
        out.append((clean_slug, clean_label))
    return tuple(out) if out else defaults


def stage_candidate_ok(
    title: str,
    body: str,
    cfg: CandidateProfileConfig,
) -> bool:
    """Fast pre-filter for internship postings aligned with candidate preset."""
    folded_title = fold(title)
    if not folded_title:
        return False
    if (
        not cfg.allow_pure_software_dev
        and any(fold(m) in folded_title for m in PURE_DEVELOPMENT_TITLES)
        and not any(fold(m) in folded_title for m in OPERATIONAL_FOCUS_MARKERS)
    ):
        return False
    blob = f"{title} {body}".strip()
    if excluded(blob, cfg) or too_senior(title, cfg):
        return False
    must_words = tuple(dict.fromkeys((*cfg.preset.stage_must, *cfg.custom_stage_titles)))
    combined = fold(blob)
    return any(has_bounded_token(combined, fold(w)) for w in must_words if w)


ATS_STAGE_TOKENS: tuple[str, ...] = (
    "stage",
    "stages",
    "stagiaire",
    "stagiaires",
    "intern",
    "interns",
    "internship",
    "internships",
)
ATS_ALT_TOKENS: tuple[str, ...] = (
    "alternance",
    "alternant",
    "alternants",
    "alternante",
    "alternantes",
    "apprentissage",
    "apprenti",
    "apprentis",
    "apprentie",
    "apprenties",
    "apprentice",
    "apprenticeship",
    "contrat pro",
    "contrat de professionnalisation",
)


def matches_ats_campaign(
    title: str,
    body: str,
    campaign: str,
    cfg: CandidateProfileConfig,
) -> bool:
    """Match an ATS job posting against ``stage``, ``alternance``, or ``job`` with bounded tokens."""
    folded_title = fold(title)
    if campaign == "job":
        return job_candidate_ok(title, body, cfg=cfg)
    if campaign == "alternance":
        return any(has_bounded_token(folded_title, tok) for tok in ATS_ALT_TOKENS) and (
            stage_candidate_ok(title, body, cfg)
        )
    if campaign == "stage":
        return any(has_bounded_token(folded_title, tok) for tok in ATS_STAGE_TOKENS) and (
            stage_candidate_ok(title, body, cfg)
        )
    return False


def compute_posted_days(posted_at: str) -> int | None:
    """Compute elapsed days since `posted_at` (ISO-8601, RFC-2822 RSS, or epoch s/ms)."""
    raw = str(posted_at or "").strip()
    if not raw:
        return None
    dt: datetime | None = None
    if re.fullmatch(r"\d{10,13}", raw):
        ts = float(raw) / (1000.0 if len(raw) >= 12 else 1.0)
        dt = datetime.fromtimestamp(ts, tz=UTC)
    else:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            try:
                dt = parsedate_to_datetime(raw)
            except (TypeError, ValueError):
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return max(0, (datetime.now(UTC) - dt.astimezone(UTC)).days)


def ingest_offers(
    handle: DatabaseHandle,
    cfg: CandidateProfileConfig,
    raw_offers: list[dict[str, Any]],
    *,
    campaign: str = "stage",
    skip_out_of_zone: bool = False,
) -> int:
    """Normalize, resolve offline geo, score, and persist a batch of discovered offers."""
    handle.init()
    zones = cfg.effective_job_zones if campaign == "job" else cfg.zones
    default_km = float(cfg.job_radius_km) if campaign == "job" else 30.0
    use_zone_radii = bool(cfg.job_zones) if campaign == "job" else True
    with handle.db() as conn:
        before_total = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])

    for item in raw_offers:
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        scheme = urlsplit(url).scheme.lower()
        if not title or not url or scheme not in {"https", "http"}:
            continue
        city = str(item.get("city") or item.get("location") or "").strip()
        dept = str(item.get("department") or "").strip() or extract_department(city)
        if not dept and city:
            matched_city = lookup_city(city)
            if matched_city:
                dept = str(matched_city["department"])
        contract_raw = str(item.get("contract") or item.get("contract_type") or "").strip()
        if not contract_raw:
            contract_raw = (
                "Alternance"
                if campaign == "alternance"
                else ("job_etudiant" if campaign == "job" else "Stage")
            )
        posted_at_val = str(item.get("posted_at") or "")
        posted_days_raw = item.get("posted_days")
        posted_days_val = (
            int(posted_days_raw)
            if isinstance(posted_days_raw, int)
            else compute_posted_days(posted_at_val)
        )
        offer = NormalizedOffer(
            id=str(item.get("id") or stable_id("src", url, title)),
            url=url,
            title=title[:200],
            company=str(item.get("company") or item.get("name") or "Entreprise")[:140],
            city=city[:120],
            department=dept,
            contract=contract_raw,
            posted_at=posted_at_val,
            posted_days=posted_days_val,
            salary=str(item.get("salary") or ""),
            description=str(item.get("description") or item.get("text") or title)[:8000],
            missions=str(item.get("missions") or "")[:4000],
            profile=str(item.get("profile") or "")[:3000],
            benefits=str(item.get("benefits") or "")[:2000],
            apply_mode=str(item.get("apply_mode") or item.get("source") or "direct"),
            latitude=item.get("latitude"),
            longitude=item.get("longitude"),
            source=str(item.get("source") or ""),
        )
        resolve_offer_location(
            offer,
            zones,
            default_radius_km=default_km,
            use_zone_radii=use_zone_radii,
        )
        score_res = evaluate(offer, cfg=cfg)
        if skip_out_of_zone and score_res.rejected and score_res.location_status == "out_zone":
            continue
        offers_store.save_offer(handle, offer, score_res)
    with handle.db() as conn:
        after_total = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
    return max(0, after_total - before_total)
