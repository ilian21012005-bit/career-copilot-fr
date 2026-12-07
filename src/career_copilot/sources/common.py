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
from career_copilot.geo.cities import (
    is_ambiguous_location as is_ambiguous_location,
)
from career_copilot.geo.cities import (
    is_foreign_location,
    is_valid_fr_postal_code,
    lookup_city,
    normalize_city_label,
)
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
    # Pre-truncate unbounded HTML before regex passes to bound CPU/ReDoS cost
    bounded_raw = raw[: max(limit * 8, 64_000)]
    text = re.sub(r"(?i)<(?:br\s*/?|/p|/li|/div|/h[1-6])>", "\n", bounded_raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln)
    return cleaned[:limit]


def extract_department(text: str) -> str:
    raw = str(text or "")
    if not raw.strip() or is_foreign_location(raw):
        return ""
    for pat in (
        r"\b(97[1-6]\d{2})\b",
        r"\b(98[4678]\d{2})\b",
        r"\b(20\d{3})\b",
        r"\b(\d{5})\b",
        r"\((2[AB]|97[1-6]|98[4678]|\d{2})\)",
        r"^\s*(2[AB]|97[1-6]|98[4678]|\d{2})\s*[-–]\s*",
        r"\s*[-–]\s*(2[AB]|97[1-6]|98[4678]|\d{2})\s*$",
    ):
        match = re.search(pat, raw, re.I)
        if match:
            val = match.group(1).upper()
            if len(val) == 5:
                if not is_valid_fr_postal_code(val):
                    continue
                if val.startswith(("97", "98")):
                    return val[:3]
                if val.startswith("20"):
                    return "2A" if val[:3] in ("200", "201") else "2B"
                return val[:2]
            if val.isdigit() and len(val) == 2 and not (1 <= int(val) <= 95):
                continue
            return val
    folded_raw = fold(raw)
    if re.search(r"\bparis\b", folded_raw) and not re.search(
        r"\b(?:saclay|defense|la\s+defense)\b", folded_raw
    ):
        return "75"
    return ""


_FR_MAJOR_CITIES_RE = re.compile(
    r"\b("
    r"Paris|Lyon|Marseille|Toulouse|Bordeaux|Lille|Nantes|Rennes|Montpellier|"
    r"Strasbourg|Grenoble|Nice|Toulon|Angers|Dijon|Tours|Rouen|Caen|Reims|Metz|"
    r"Nancy|Orléans|Orleans|Amiens|Brest|Limoges|Besançon|Besancon|Perpignan|Pau|Poitiers|"
    r"La Rochelle|Aix-en-Provence|Annecy|Clermont-Ferrand|Saint-Étienne|Saint-Etienne|"
    r"Villeurbanne|Cergy|Mulhouse|Colmar|Chambéry|Chambery|Valence|Avignon|Nîmes|Nimes|"
    r"Le Havre|Le Mans|Angoulême|Angouleme|Bayonne|Biarritz|Niort|Vannes|Lorient|Quimper|"
    r"Troyes|Chartres|Bourges|Auxerre|Dunkerque|Calais|Valenciennes|Arras|La Roche-sur-Yon|"
    r"Saclay|Orsay|Massy|Palaiseau|Villebon-sur-Yvette|Vélizy-Villacoublay|Velizy|"
    r"Courbevoie|Nanterre|Issy-les-Moulineaux|Boulogne-Billancourt|Versailles|Guyancourt|"
    r"Montigny-le-Bretonneux|Levallois-Perret|Neuilly-sur-Seine|Montrouge|Malakoff|Puteaux|"
    r"Suresnes|Saint-Denis|Saint-Ouen-sur-Seine|Créteil|Creteil|Bobigny|Ivry-sur-Seine|"
    r"Aubervilliers|Colombes|Asnières-sur-Seine|Clichy|Antony|Clamart|Meudon|Rueil-Malmaison|"
    r"Évry-Courcouronnes|Evry-Courcouronnes|Évry|Evry|Écully|Ecully|Vénissieux|Venissieux|"
    r"Vaulx-en-Velin|Mérignac|Merignac|Pessac|Talence|Blagnac|Labège|Labege|"
    r"Villeneuve-d'Ascq|Roubaix|Tourcoing|Saint-Herblain|Cesson-Sévigné|Cesson-Sevigne|"
    r"Valbonne|Sophia Antipolis|Meylan|La Défense|La Defense|Saint-Quentin-en-Yvelines|"
    r"Ajaccio|Bastia|Corte|Fort-de-France|Pointe-à-Pitre|Pointe-a-Pitre|Les Abymes|Cayenne|"
    r"Saint-Pierre|Saint-Paul|Mamoudzou|Nouméa|Noumea|Papeete|"
    r"Albi|Tarbes|Béziers|Beziers|Blois|Châteauroux|Chateauroux|Compiègne|Compiegne|"
    r"Épinal|Epinal|Laval|Saint-Brieuc|Saint-Malo|Cholet|Beauvais|Belfort|Montbéliard|Montbeliard|"
    r"Chalon-sur-Saône|Chalon-sur-Saone|Mâcon|Macon|Nevers|Roanne|Saint-Nazaire|"
    r"Brive-la-Gaillarde|Périgueux|Perigueux|Agen|Cahors|Rodez|Carcassonne|Narbonne|"
    r"Alès|Ales|Sète|Sete|Gap|Cannes|Antibes|Fréjus|Frejus"
    r")\b",
    re.I,
)


_AMBIGUOUS_LOWERCASE_CITIES: frozenset[str] = frozenset(
    {"nice", "tours", "valence", "pau", "antony", "nancy"}
)
_NICE_TO_HAVE_RE = re.compile(r"^\s+to\s+have\b", re.I)
_SALARY_OR_COUNT_UNIT_RE = re.compile(
    r"^\s*(?:€|eur\b|euros?\b|brut|net|k\b|salari|collaborat|client|personn|employ)",
    re.I,
)


def infer_fr_city(title: str, body: str = "") -> tuple[str, str]:
    """Infer a French city and department from title/description using offline communes."""
    text = f"{title}\n{body[:1500]}"
    for m in _FR_MAJOR_CITIES_RE.finditer(text):
        candidate = m.group(1)
        cand_low = fold(candidate)
        if cand_low in _AMBIGUOUS_LOWERCASE_CITIES and candidate.islower():
            continue
        if cand_low == "nice" and _NICE_TO_HAVE_RE.match(text[m.end() : m.end() + 16]):
            continue
        snippet = re.split(r"[/;\n|]", text[m.start() : m.end() + 25], maxsplit=1)[0]
        if is_foreign_location(snippet):
            continue
        hit = lookup_city(candidate)
        if hit:
            return str(hit["name"]), str(hit["department"])
    for postal_m in re.finditer(r"\b(\d{5})\b", text):
        code = postal_m.group(1)
        if not is_valid_fr_postal_code(code):
            continue
        after = text[postal_m.end() : postal_m.end() + 18]
        if _SALARY_OR_COUNT_UNIT_RE.match(after):
            continue
        snippet = text[max(0, postal_m.start() - 25) : postal_m.end() + 25]
        if is_foreign_location(snippet):
            continue
        hit = lookup_city(code)
        if hit:
            return str(hit["name"]), str(hit["department"])
    return "", ""


def is_non_france_location(location: str) -> bool:
    """Return True when ``location`` clearly targets an office outside France."""
    folded = fold(location)
    if not folded or is_ambiguous_location(location):
        return False
    return is_foreign_location(location)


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
    if cfg.preset_id == "general_custom":
        must_words = tuple(
            dict.fromkeys(
                (*cfg.custom_stage_titles, *cfg.custom_stage_queries, *sorted(cfg.owned_skills))
            )
        )
        if not must_words:
            return True
    else:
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
    *,
    employment_type: str = "",
) -> bool:
    """Match an ATS job posting against ``stage``, ``alternance``, or ``job`` with bounded tokens."""
    folded_title = fold(f"{title} {employment_type}".strip())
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
        try:
            dt = datetime.fromtimestamp(ts, tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None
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
    skip_rejected: bool = False,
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
        raw_city = str(item.get("city") or item.get("location") or "").strip()
        raw_dept = str(item.get("department") or "").strip() or extract_department(raw_city)
        city, dept = normalize_city_label(raw_city, raw_dept)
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
        if skip_rejected and score_res.rejected:
            continue
        if skip_out_of_zone and score_res.rejected and score_res.location_status == "out_zone":
            continue
        offers_store.save_offer(handle, offer, score_res)
    with handle.db() as conn:
        after_total = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
    return max(0, after_total - before_total)
