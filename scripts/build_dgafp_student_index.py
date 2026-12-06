"""Stream the ~150 MiB DGAFP 'Choisir le Service Public' CSV into a compact student micro-index.

Filters strictly for active (non-expired) internship ('stage') and apprenticeship
('alternance') offers in O(1) memory, producing a < 1 MiB JSON index suitable for
local Career Copilot clients without downloading the 150 MiB raw dataset.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import re
import sys
import urllib.parse
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import requests

# Allow standalone execution before package installation
_REPO_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_REPO_SRC) not in sys.path:
    sys.path.insert(0, str(_REPO_SRC))

from career_copilot.sources.common import (  # noqa: E402
    UA,
    extract_department,
    infer_fr_city,
    stable_id,
)
from career_copilot.sources.providers.csp import _matches_contract  # noqa: E402

DATASET_API_URL = (
    "https://www.data.gouv.fr/api/1/datasets/les-offres-diffusees-sur-choisir-le-service-public/"
)
CSP_OFFER_BASE = "https://choisirleservicepublic.gouv.fr/offre-emploi/"
_FR_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._-]{4,64}$")


def _parse_date(raw: str) -> dt.date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    m_fr = _FR_DATE_RE.match(text)
    if m_fr:
        try:
            return dt.date(int(m_fr.group(3)), int(m_fr.group(2)), int(m_fr.group(1)))
        except ValueError:
            return None
    m_iso = _ISO_DATE_RE.match(text)
    if m_iso:
        try:
            return dt.date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None
    return None


def _build_csp_url(ref: str, title: str) -> str:
    clean_ref = str(ref or "").strip()
    if _SAFE_REF_RE.fullmatch(clean_ref):
        return f"{CSP_OFFER_BASE}offre-emploi-{clean_ref.lower()}/"
    return f"https://choisirleservicepublic.gouv.fr/nos-offres/?q={urllib.parse.quote(title[:80])}"


def _normalize_row(row: dict[str, Any], *, today: dt.date) -> dict[str, Any] | None:
    title = str(row.get("Intitulé du poste") or "").strip()
    if not title:
        return None
    end_date = _parse_date(str(row.get("Date de fin de publication par défaut") or ""))
    if end_date is not None and end_date < today:
        return None

    nature_parts = " ".join(
        str(row.get(k) or "").strip()
        for k in ("Nature de contrat", "Nature de l'emploi", "Durée du contrat")
    ).strip()
    metier = str(row.get("Métier") or "").strip()
    spec = str(row.get("Spécialisation") or "").strip()
    skills = str(row.get("Compétences attendues") or "").strip()
    desc_raw = " ".join(p for p in (metier, spec, skills[:320]) if p).strip()

    contract = ""
    if _matches_contract(title, campaign="alternance", nature=nature_parts, desc=desc_raw):
        contract = "Alternance"
    elif _matches_contract(title, campaign="stage", nature=nature_parts, desc=desc_raw):
        contract = "Stage"
    else:
        return None

    ref = str(row.get("Référence") or "").strip()
    company = (
        str(row.get("Employeur") or "").strip()
        or str(row.get("Organisme de rattachement") or "").strip()
        or "Fonction publique / CSP"
    )[:140]
    loc_raw = " ".join(
        str(row.get(k) or "").strip()
        for k in (
            "Lieu d'affectation",
            "Localisation du poste",
            "Lieu d'affectation (sans géolocalisation)",
        )
    ).strip()
    dept = extract_department(loc_raw)
    city, inferred_dept = infer_fr_city(title, loc_raw)
    dept = dept or inferred_dept
    if not city:
        city = str(row.get("Lieu d'affectation (sans géolocalisation)") or "").strip()[:60]
    posted = _parse_date(
        str(
            row.get("Date de première publication")
            or row.get("Date de début de publication par défaut")
            or ""
        )
    )
    url = _build_csp_url(ref, title)
    return {
        "id": stable_id("csp", ref or url),
        "ref": ref,
        "title": title[:180],
        "company": company,
        "city": city,
        "department": dept,
        "contract": contract,
        "posted_at": posted.isoformat() if posted else "",
        "expires_at": end_date.isoformat() if end_date else "",
        "url": url,
        "description": f"{title}\n{desc_raw}".strip()[:600],
        "source": "csp",
    }


def build_index_from_lines(
    lines: Iterable[str],
    *,
    today: dt.date | None = None,
    max_items: int = 4000,
) -> dict[str, Any]:
    """Stream semicolon-delimited DGAFP CSV lines into a compact student JSON index."""
    ref_day = today or dt.date.today()
    reader = csv.DictReader(lines, delimiter=";")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in reader:
        norm = _normalize_row(row, today=ref_day)
        if not norm:
            continue
        key = norm["ref"] or norm["url"]
        if key in seen:
            continue
        seen.add(key)
        items.append(norm)
        if len(items) >= max_items:
            break
    return {
        "version": 1,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "source": "DGAFP — Choisir le Service Public (data.gouv.fr, Licence Ouverte 2.0)",
        "count": len(items),
        "items": items,
    }


def resolve_latest_csv_url(*, timeout: float = 20.0) -> str:
    resp = requests.get(DATASET_API_URL, headers={"User-Agent": UA}, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    for res in payload.get("resources") or ():
        if str(res.get("format") or "").strip().lower() == "csv" and str(
            res.get("url") or ""
        ).startswith("https://"):
            return str(res["url"])
    raise RuntimeError("Aucune ressource CSV trouvée sur le jeu de données DGAFP data.gouv.fr.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=None, help="Local DGAFP CSV file (optional)")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON or .json.gz path")
    parser.add_argument("--max-items", type=int, default=4000)
    args = parser.parse_args(argv)

    if args.input is not None:
        with args.input.open("r", encoding="utf-8-sig", errors="replace", newline="") as fh:
            index = build_index_from_lines(fh, max_items=args.max_items)
    else:
        csv_url = resolve_latest_csv_url()
        with requests.get(csv_url, headers={"User-Agent": UA}, stream=True, timeout=60.0) as resp:
            resp.raise_for_status()
            resp.raw.decode_content = True
            text_stream = io.TextIOWrapper(
                resp.raw, encoding="utf-8-sig", errors="replace", newline=""
            )
            index = build_index_from_lines(text_stream, max_items=args.max_items)

    raw_bytes = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.suffix.lower() == ".gz":
        with gzip.open(args.output, "wb", compresslevel=9) as fh:
            fh.write(raw_bytes)
    else:
        args.output.write_bytes(raw_bytes)
    print(
        f"[dgafp-index] count={index['count']} bytes={args.output.stat().st_size} -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
