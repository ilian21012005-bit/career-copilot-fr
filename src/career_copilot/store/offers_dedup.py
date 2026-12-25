"""URL canonicalization and cross-source offer deduplication helpers."""

from __future__ import annotations

import re
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from career_copilot.fs_privacy import protect_private_file
from career_copilot.letters.text_utils import url_key
from career_copilot.scoring.text import fold

_COMPANY_SUFFIX_RE = re.compile(
    r"\b(?:sasu|sas|sarl|eurl|sa|snc|sca|groupe|group|france|holding)\b"
)
_GENDER_TAG_RE = re.compile(
    r"(?:\(\s*[hfm]\s*/\s*[hfm](?:\s*/\s*[xn])?\s*\)|\b[hfm]\s*/\s*[hfm](?:\s*/\s*[xn])?\b)"
)
_TITLE_PREFIX_RE = re.compile(
    r"^(?:stage|stagiaire|alternance|apprenti(?:ssage)?|job etudiant)(?:\s*[-–—:|]\s*|\s+)"
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_TRACKING_PARAMS: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "gh_src",
        "idorigine",
        "lever-source",
        "mc_cid",
        "mc_eid",
        "ref",
        "source",
        "src",
        "tracking",
    }
)
_ATS_APPLY_HOSTS: tuple[str, ...] = (
    "smartrecruiters.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "teamtailor.com",
    "recruitee.com",
    "welcometothejungle.com",
    "taleez.com",
    "flatchr.io",
)


def canonicalize_offer_url(raw_url: str) -> str:
    """Normalize an offer URL by stripping tracking params, fragments, and trailing `/apply`."""
    cleaned = str(raw_url or "").strip()
    if not cleaned:
        return ""
    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if scheme not in {"http", "https"} or not netloc:
        return cleaned
    path = parsed.path or ""
    host = (parsed.hostname or "").lower()
    if any(host == h or host.endswith(f".{h}") for h in _ATS_APPLY_HOSTS):
        path = re.sub(r"/apply/?$", "", path, flags=re.IGNORECASE)
    path = path.rstrip("/")
    kept = sorted(
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    )
    return urlunsplit((scheme, netloc, path, urlencode(kept), ""))


def canonical_company_key(raw: str) -> str:
    folded = _COMPANY_SUFFIX_RE.sub(" ", fold(str(raw or "")))
    return _NON_ALNUM_RE.sub(" ", folded).strip()


def canonical_title_key(raw: str) -> str:
    folded = fold(str(raw or ""))
    folded = _GENDER_TAG_RE.sub(" ", folded)
    folded = _TITLE_PREFIX_RE.sub("", folded)
    return _NON_ALNUM_RE.sub(" ", folded).strip()


def companies_match(a: str, b: str) -> bool:
    a_clean = a.strip()
    b_clean = b.strip()
    if not a_clean or not b_clean:
        return False
    if a_clean == b_clean:
        return True
    short, long_ = (a_clean, b_clean) if len(a_clean) <= len(b_clean) else (b_clean, a_clean)
    return len(short) >= 5 and long_.startswith(f"{short} ")


def preserve_letter_files_on_url_upgrade(data_dir: Path, old_url: str, new_url: str) -> None:
    """Keep any prepared cover letter intact when an offer URL upgrades from aggregator to ATS."""
    if not old_url or not new_url or old_url == new_url:
        return
    lettres = data_dir / "lettres"
    if not lettres.is_dir() or lettres.is_symlink():
        return
    old_key = url_key(old_url)
    new_key = url_key(new_url)
    if old_key == new_key:
        return
    for ext in (".json", ".pdf"):
        src = lettres / f"{old_key}{ext}"
        dst = lettres / f"{new_key}{ext}"
        if src.is_file() and not src.is_symlink() and not dst.exists() and not dst.is_symlink():
            shutil.copy2(src, dst, follow_symlinks=False)
            protect_private_file(dst, trusted_root=data_dir)


def find_by_canonical_url(conn: sqlite3.Connection, raw_url: str) -> sqlite3.Row | None:
    canon = canonicalize_offer_url(raw_url)
    if not canon:
        return None
    parsed = urlsplit(canon)
    prefix = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    escaped_prefix = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = conn.execute(
        "SELECT * FROM offers WHERE url = ? OR url LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT 100",
        (canon, f"{escaped_prefix}%"),
    ).fetchall()
    for row in rows:
        if canonicalize_offer_url(str(row["url"] or "")) == canon:
            return row
    return None


def find_cross_source_duplicate(conn: sqlite3.Connection, offer: Any) -> sqlite3.Row | None:
    """Match an existing offer by canonical URL or normalized company, title, and city/dept."""
    raw_url = str(getattr(offer, "url", "") or "").strip()
    if raw_url:
        by_canon = find_by_canonical_url(conn, raw_url)
        if by_canon is not None:
            return by_canon

    comp_key = canonical_company_key(str(getattr(offer, "company", "") or ""))
    title_key = canonical_title_key(str(getattr(offer, "title", "") or ""))
    if not comp_key or comp_key == "entreprise" or len(title_key) < 8:
        return None
    city_key = fold(str(getattr(offer, "city", "") or ""))
    dept_key = str(getattr(offer, "department", "") or "").strip()
    first_token = comp_key.split(" ", 1)[0]
    candidates: list[sqlite3.Row] = []
    if len(first_token) >= 3:
        try:
            candidates = conn.execute(
                "SELECT o.id, o.url, o.title, o.company, o.city, o.department, "
                "o.description, o.status, o.location_status "
                "FROM offers o JOIN offers_fts ON offers_fts.rowid = o.rowid "
                "WHERE offers_fts MATCH ? LIMIT 40",
                (f"company : {first_token}*",),
            ).fetchall()
        except sqlite3.OperationalError:
            candidates = []
    if not candidates:
        candidates = conn.execute(
            "SELECT id, url, title, company, city, department, description, status, location_status "
            "FROM offers WHERE LOWER(TRIM(company)) = LOWER(TRIM(?)) LIMIT 40",
            (str(offer.company),),
        ).fetchall()
    for row in candidates:
        if not companies_match(canonical_company_key(str(row["company"] or "")), comp_key):
            continue
        if canonical_title_key(str(row["title"] or "")) != title_key:
            continue
        row_city = fold(str(row["city"] or ""))
        row_dept = str(row["department"] or "").strip()
        if (
            city_key
            and row_city
            and city_key != row_city
            and not (dept_key and dept_key == row_dept)
        ):
            continue
        return row
    return None
