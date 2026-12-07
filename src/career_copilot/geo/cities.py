"""Offline French communes autocomplete and geocoding lookup (zero outbound calls)."""

from __future__ import annotations

import gzip
import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

_DATA_FILE = Path(__file__).resolve().parent / "data" / "communes_fr.json.gz"
_LOCK = threading.Lock()
_CACHED_RECORDS: tuple[dict[str, Any], ...] | None = None
_FOLDED_INDEX: tuple[tuple[str, str, str, int], ...] | None = None

_CITY_ALIASES: dict[str, str] = {
    "velizy": "Vélizy-Villacoublay",
    "courtaboeuf": "Villebon-sur-Yvette",
    "za courtaboeuf": "Villebon-sur-Yvette",
    "parc de courtaboeuf": "Villebon-sur-Yvette",
    "la defense": "Courbevoie",
    "paris la defense": "Courbevoie",
    "saint quentin en yvelines": "Montigny-le-Bretonneux",
    "st quentin en yvelines": "Montigny-le-Bretonneux",
    "paris saclay": "Saclay",
    "plateau de saclay": "Saclay",
    "sophia antipolis": "Valbonne",
    "agglomeration nicoise": "Nice",
    "metropole nicoise": "Nice",
    "cote d azur": "Nice",
    "grand paris": "Paris",
    "grand lyon": "Lyon",
    "metropole de lyon": "Lyon",
    "metropole lilloise": "Lille",
    "bassin rennais": "Rennes",
    "bordeaux metropole": "Bordeaux",
    "toulouse metropole": "Toulouse",
    "nantes metropole": "Nantes",
    "eurometropole de strasbourg": "Strasbourg",
    "aix marseille": "Marseille",
}

_FOREIGN_HARD_CSV = (
    "united kingdom,uk,royaume uni,england,angleterre,scotland,ecosse,wales,"
    "united states,usa,etats unis,germany,deutschland,allemagne,spain,espana,espagne,"
    "italy,italia,italie,portugal,netherlands,pays bas,belgium,belgique,"
    "switzerland,suisse,luxembourg,ireland,irlande,poland,pologne,sweden,suede,"
    "denmark,danemark,norway,norvege,finland,finlande,austria,autriche,czech,"
    "romania,roumanie,canada,australia,australie,japan,japon,singapore,singapour,"
    "india,brazil,bresil,mexico,mexique,israel,uae,dubai,korea,coree,china,chine,"
    "hong kong,taiwan,etranger,texas,california,californie,new jersey,massachusetts,"
    "florida,floride,illinois,washington,colorado,virginia,ontario,quebec,alberta,"
    "british columbia,london,londres,berlin,munich,munchen,frankfurt,francfort,"
    "hamburg,hambourg,madrid,barcelona,barcelone,valencia,milan,milano,rome,roma,"
    "turin,amsterdam,rotterdam,brussels,bruxelles,zurich,geneva,geneve,dublin,"
    "lisbon,lisboa,lisbonne,warsaw,varsovie,krakow,prague,vienna,vienne,stockholm,"
    "copenhagen,copenhague,oslo,helsinki,new york,san francisco,boston,seattle,"
    "austin,chicago,denver,los angeles,atlanta,toronto,montreal,vancouver,tokyo,"
    "sydney,melbourne,bangalore,bengaluru,tel aviv,seoul"
)
_FOREIGN_HARD_TOKENS: tuple[str, ...] = tuple(_FOREIGN_HARD_CSV.split(","))
_FOREIGN_REGIONAL_TOKENS: tuple[str, ...] = (
    "emea",
    "dach",
    "benelux",
    "latam",
    "apac",
    "americas",
    "north america",
)
# Case-sensitive comma-preceded US state / non-FR ISO-2 codes (avoids "Montrouge (CA)" / French "il"/"ca")
_FOREIGN_ISO_SUFFIX_RE = re.compile(
    r",\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|"
    r"MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC|"
    r"UK|GB|US|ES|IT|PT|NL|BE|CH|LU|IE|PL|SE|DK|NO|FI|AT|CZ|RO)(?:\s+\d{5}(?:-\d{4})?)?(?=\s*(?:$|,))"
)
_FR_MAJOR_CITY_HINT_RE = re.compile(
    r"(?<![a-z0-9])(?:paris|lyon|marseille|toulouse|bordeaux|lille|nantes|rennes|montpellier|"
    r"strasbourg|grenoble|nice|toulon|angers|dijon|tours|rouen|caen|reims|metz|nancy|orleans|"
    r"amiens|brest|limoges|besancon|perpignan|pau|poitiers|annecy|villeurbanne|courbevoie|"
    r"nanterre|boulogne|versailles|saclay|massy|clermont ferrand|saint etienne|aix en provence|"
    r"sophia antipolis|la defense)(?![a-z0-9])"
)


def is_foreign_location(text: str) -> bool:
    """Return True when ``text`` unambiguously denotes a location outside France."""
    raw = str(text or "").strip()
    if not raw:
        return False
    folded = _fold_geo(raw)
    if not folded:
        return False
    if re.search(r"(?<![a-z0-9])france(?![a-z0-9])", folded):
        return False
    if _FOREIGN_ISO_SUFFIX_RE.search(raw):
        return True
    # Uppercase standalone "US" (excluding French Val-d'Oise commune "Us (95)" / "95450 Us")
    if re.search(r"(?<![A-Za-z0-9])US(?![A-Za-z0-9])", raw) and not re.search(
        r"\b(?:95\d{3}|95)\b", raw
    ):
        return True
    if re.search(r"(?<![a-z0-9])porto(?![a-z0-9])", folded) and "porto vecchio" not in folded:
        return True
    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", folded)
        for tok in _FOREIGN_HARD_TOKENS
    ):
        return True
    # Regional markers (e.g. "Remote - EMEA") are foreign unless paired with a French city ("Paris, EMEA")
    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", folded)
        for tok in _FOREIGN_REGIONAL_TOKENS
    ):
        return not bool(_FR_MAJOR_CITY_HINT_RE.search(folded))
    return False


def is_valid_fr_postal_code(code: str) -> bool:
    """Return True when a 5-digit string falls in a valid French postal code prefix."""
    if len(code) != 5 or not code.isdigit():
        return False
    if code.startswith(("971", "972", "973", "974", "975", "976", "984", "986", "987", "988")):
        return True
    prefix = int(code[:2])
    return 1 <= prefix <= 95


def _fold_geo(text: str) -> str:
    lowered = str(text or "").strip().lower().replace("’", "'")
    normalized = unicodedata.normalize("NFD", lowered)
    stripped = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[-'’_/.,;()]+", " ", stripped)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_city_query(city: str) -> tuple[str, str]:
    raw = str(city or "").strip()
    dept = ""
    m_97 = re.search(r"\b((?:97[1-6]|98[4678])\d{2})\b", raw)
    m_20 = re.search(r"\b(20\d{3})\b", raw)
    m_5 = re.search(r"\b(\d{5})\b", raw)
    m_par = re.search(r"\((2[AB]|97[1-6]|98[4678]|\d{2})\)", raw, re.I)
    m_edge = re.search(
        r"^\s*(2[AB]|97[1-6]|98[4678]|\d{2})\s*[-–—]\s*|\s*[-–—]\s*(2[AB]|97[1-6]|98[4678]|\d{2})(?:\s*,|\s*$)",
        raw,
        re.I,
    )
    if m_97:
        dept = m_97.group(1)[:3]
    elif m_20:
        dept = "2A" if m_20.group(1)[:3] in ("200", "201") else "2B"
    elif m_5 and is_valid_fr_postal_code(m_5.group(1)):
        dept = m_5.group(1)[:2]
    elif m_par:
        dept = m_par.group(1).upper()
    elif m_edge:
        dept = (m_edge.group(1) or m_edge.group(2) or "").upper()

    text = raw.split(",")[0].strip()
    postal_tail = re.search(r"\b(\d{5})\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\- ]{1,40})", raw)
    if postal_tail and is_valid_fr_postal_code(postal_tail.group(1)):
        text = postal_tail.group(2).split(",")[0].strip()
    text = re.sub(r"^\d{5}\s*[-–—]?\s*", "", text)
    text = re.sub(r"^(?:2[AB]|97[1-6]|98[4678]|\d{2,3})\s*[-–—]\s*", "", text, flags=re.I)
    text = re.sub(r"\s*[-–—]\s*(?:2[AB]|97[1-6]|98[4678]|\d{2,3}|\d{5})\s*$", "", text, flags=re.I)
    text = re.sub(r"\s*\((?:2[AB]|97[1-6]|98[4678]|\d{2,5})\)\s*$", "", text, flags=re.I)
    text = re.sub(r"\s+\d{5}$", "", text).strip()
    text = re.sub(r"(?i)\bcedex(?:\s+[a-z0-9]{1,3})?\b", "", text).strip(" -")
    folded = _fold_geo(text)
    if folded in _CITY_ALIASES:
        return _CITY_ALIASES[folded], dept
    if re.match(r"^paris(?:\b|\s*\d)", folded):
        return "Paris", dept or "75"
    if re.match(r"^lyon\s+(?:0?[1-9]|1\d)(?:er|e|eme)?$", folded):
        return "Lyon", dept or "69"
    if re.match(r"^marseille\s+(?:0?[1-9]|1[0-6])(?:er|e|eme)?$", folded):
        return "Marseille", dept or "13"
    text = re.sub(r"(?i)\bst\b", "Saint", text)
    text = re.sub(r"(?i)\bste\b", "Sainte", text)
    return text.strip(), dept


def _load_records() -> tuple[tuple[dict[str, Any], ...], tuple[tuple[str, str, str, int], ...]]:
    global _CACHED_RECORDS, _FOLDED_INDEX
    with _LOCK:
        if _CACHED_RECORDS is not None and _FOLDED_INDEX is not None:
            return _CACHED_RECORDS, _FOLDED_INDEX
        raw = json.loads(gzip.decompress(_DATA_FILE.read_bytes()).decode("utf-8"))
        records: list[dict[str, Any]] = []
        index: list[tuple[str, str, str, int]] = []
        for idx, item in enumerate(raw):
            name = str(item["name"])
            dept = str(item.get("department") or "")
            postal = str(item.get("postal_code") or "")
            rec = {
                "name": name,
                "department": dept,
                "postal_code": postal,
                "insee": str(item.get("insee") or ""),
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
                "label": f"{name} ({dept})" if dept else name,
            }
            records.append(rec)
            index.append((_fold_geo(name), postal, dept.lower(), idx))
        _CACHED_RECORDS = tuple(records)
        _FOLDED_INDEX = tuple(index)
        return _CACHED_RECORDS, _FOLDED_INDEX


def search_cities(query: str, *, limit: int = 10) -> list[dict[str, Any]]:
    """Search offline French communes by name prefix, substring, or postal/dept code."""
    bounded = max(1, min(int(limit), 50))
    needle = _fold_geo(query)
    if not needle:
        return []
    records, index = _load_records()

    exact: list[dict[str, Any]] = []
    prefix: list[dict[str, Any]] = []
    substring: list[dict[str, Any]] = []
    for folded_name, postal, dept, idx in index:
        if folded_name == needle or postal == needle:
            exact.append(records[idx])
        elif (
            folded_name.startswith(needle)
            or dept == needle
            or (needle.isdigit() and postal.startswith(needle))
        ):
            prefix.append(records[idx])
        elif len(needle) >= 3 and needle in folded_name:
            substring.append(records[idx])
        if len(exact) + len(prefix) >= bounded * 2 and len(substring) >= bounded:
            break

    merged = exact + prefix + substring
    return [dict(item) for item in merged[:bounded]]


def _lookup_by_postal_code(
    raw: str,
    records: tuple[dict[str, Any], ...],
    index: tuple[tuple[str, str, str, int], ...],
) -> dict[str, Any] | None:
    """Resolve a valid 5-digit French postal code (including PLM arrondissements)."""
    for match in re.finditer(r"\b(\d{5})\b", raw):
        code = match.group(1)
        if not is_valid_fr_postal_code(code):
            continue
        code_int = int(code)
        plm_city = (
            "paris"
            if (75001 <= code_int <= 75020 or code == "75116")
            else (
                "lyon"
                if 69001 <= code_int <= 69009
                else ("marseille" if 13001 <= code_int <= 13016 else "")
            )
        )
        if plm_city:
            for folded_name, _postal, _dept, idx in index:
                if folded_name == plm_city:
                    return dict(records[idx])
        for _folded_name, postal, _dept, idx in index:
            if postal == code:
                return dict(records[idx])
    return None


def lookup_city(name: str, department: str = "") -> dict[str, Any] | None:
    """Resolve a French city name (and optional department) offline to coordinates."""
    if is_foreign_location(name):
        return None
    cleaned, inferred_dept = _clean_city_query(name)
    dept = (department or inferred_dept).strip().upper()
    needle = _fold_geo(cleaned)
    records, index = _load_records()

    if needle:
        fallback_match: dict[str, Any] | None = None
        dept_prefix_match: dict[str, Any] | None = None
        for folded_name, postal, rec_dept, idx in index:
            if folded_name == needle:
                rec = records[idx]
                if dept and (rec_dept.upper() == dept or postal.startswith(dept)):
                    return dict(rec)
                if fallback_match is None:
                    fallback_match = dict(rec)
            elif (
                dept
                and dept_prefix_match is None
                and len(needle) >= 3
                and folded_name.startswith(f"{needle} ")
                and (rec_dept.upper() == dept or postal.startswith(dept))
            ):
                dept_prefix_match = dict(records[idx])
        if dept:
            if dept_prefix_match is not None:
                return dept_prefix_match
        elif fallback_match is not None:
            return fallback_match
    return _lookup_by_postal_code(str(name or ""), records, index)


_REGION_CODE_SUFFIX_RE = re.compile(r",\s*(?:FR-)?[A-Z]\d\s*$", re.IGNORECASE)
_NOISY_CITY_RE = re.compile(r"[,()0-9]|\bcedex\b|\s[-–—]\s", re.IGNORECASE)


def normalize_city_label(
    city: str,
    department: str = "",
    *,
    canonical: bool = False,
) -> tuple[str, str]:
    """Return `(city_name, department)` stripping region-code/prefix noise and backfilling dept."""
    raw = str(city or "").strip()
    dept = str(department or "").strip().upper()
    if not raw:
        return "", dept
    hit = lookup_city(raw, dept)
    if hit is not None:
        resolved_dept = dept or str(hit.get("department") or "").strip().upper()
        use_hit_name = canonical or bool(_NOISY_CITY_RE.search(raw))
        return (str(hit["name"]) if use_hit_name else raw), resolved_dept
    cleaned = _REGION_CODE_SUFFIX_RE.sub("", raw).strip()
    return cleaned or raw, dept


_AMBIGUOUS_LOCATIONS: frozenset[str] = frozenset(
    {
        "france",
        "remote",
        "teletravail",
        "hybrid",
        "hybride",
        "ile-de-france",
        "ile de france",
    }
)


def is_ambiguous_location(loc: str) -> bool:
    """Return True when `loc` is blank or a non-city generic label (France, Remote, Hybride, IDF)."""
    folded = _fold_geo(loc)
    return not folded or folded in _AMBIGUOUS_LOCATIONS
