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
}


def _fold_geo(text: str) -> str:
    lowered = str(text or "").strip().lower().replace("’", "'")
    normalized = unicodedata.normalize("NFD", lowered)
    stripped = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[-'’_/.,;()]+", " ", stripped)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_city_query(city: str) -> tuple[str, str]:
    raw = str(city or "").strip()
    dept = ""
    m_97 = re.search(r"\b(97[1-6]\d{2})\b", raw)
    m_20 = re.search(r"\b(20\d{3})\b", raw)
    m_5 = re.search(r"\b(\d{5})\b", raw)
    m_par = re.search(r"\((2[AB]|97[1-6]|\d{2})\)", raw, re.I)
    if m_97:
        dept = m_97.group(1)[:3]
    elif m_20:
        dept = "2A" if m_20.group(1)[:3] in ("200", "201") else "2B"
    elif m_5:
        dept = m_5.group(1)[:2]
    elif m_par:
        dept = m_par.group(1).upper()

    text = re.sub(r"^\d{5}\s*[-–]?\s*", "", raw)
    text = re.sub(r"^\d{2,3}\s*[-–]\s*", "", text)
    text = re.sub(r"\s*[-–]\s*\d{2,3}\s*$", "", text)
    text = re.sub(r"\s*\(\d{2,3}\)\s*$", "", text)
    text = text.split(",")[0].strip()
    text = re.sub(r"\s+\d{5}$", "", text).strip()
    text = re.sub(r"(?i)\bcedex(?:\s+[a-z0-9]{1,3})?\b", "", text).strip(" -")
    folded = _fold_geo(text)
    if re.match(r"^paris(?:\b|\s*\d)", folded):
        return "Paris", dept or "75"
    if folded in _CITY_ALIASES:
        return _CITY_ALIASES[folded], dept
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
        elif folded_name.startswith(needle) or (
            needle.isdigit() and (postal.startswith(needle) or dept == needle)
        ):
            prefix.append(records[idx])
        elif len(needle) >= 3 and needle in folded_name:
            substring.append(records[idx])
        if len(exact) + len(prefix) >= bounded * 2 and len(substring) >= bounded:
            break

    merged = exact + prefix + substring
    return [dict(item) for item in merged[:bounded]]


def lookup_city(name: str, department: str = "") -> dict[str, Any] | None:
    """Resolve a French city name (and optional department) offline to coordinates."""
    cleaned, inferred_dept = _clean_city_query(name)
    dept = (department or inferred_dept).strip().upper()
    needle = _fold_geo(cleaned)
    if not needle:
        return None
    records, index = _load_records()

    fallback_match: dict[str, Any] | None = None
    for folded_name, postal, rec_dept, idx in index:
        if folded_name != needle:
            continue
        rec = records[idx]
        if dept and (rec_dept.upper() == dept or postal.startswith(dept)):
            return dict(rec)
        if fallback_match is None:
            fallback_match = dict(rec)
    if fallback_match is not None and not dept:
        return fallback_match
    return fallback_match
