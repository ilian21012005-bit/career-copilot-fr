"""DINUM Recherche d'Entreprises (SIRENE Open Data, Etalab 2.0) spontaneous prospecting."""

from __future__ import annotations

import json
import logging
import urllib.parse
from collections.abc import Callable
from typing import Any

from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.sources.common import UA

LOG = logging.getLogger("career_copilot.sources.sirene")

SIRENE_SEARCH_URL = "https://recherche-entreprises.api.gouv.fr/search"

_PME_EMPLOYER_BANDS: frozenset[str] = frozenset({"01", "02", "03", "11", "12", "21", "22", "31"})
_LARGE_COMPANY_BANDS: frozenset[str] = frozenset({"32", "41", "42", "51", "52", "53"})

_BAND_LABELS: dict[str, str] = {
    "00": "0 salarié",
    "01": "1–2 salariés",
    "02": "3–5 salariés",
    "03": "6–9 salariés",
    "11": "10–19 salariés",
    "12": "20–49 salariés",
    "21": "50–99 salariés",
    "22": "100–199 salariés",
    "31": "200–249 salariés",
    "32": "250–499 salariés",
    "41": "500–999 salariés",
    "42": "1 000–1 999 salariés",
    "51": "2 000–4 999 salariés",
    "52": "5 000–9 999 salariés",
    "53": "10 000+ salariés",
}


def alternance_aid_details_2026(
    effectif_band: str,
    *,
    degree_level: str = "bac3_5",
) -> dict[str, Any]:
    """Return exact Décret n° 2026-168 (6 mars 2026) & Décret n° 2025-585 apprenticeship aid figures."""
    band = str(effectif_band or "").strip()
    is_pme = band in _PME_EMPLOYER_BANDS
    level = degree_level if degree_level in {"cap_bac", "bac2", "bac3_5"} else "bac3_5"

    if is_pme:
        by_level = {"cap_bac": 5000, "bac2": 4500, "bac3_5": 2000}
        level_label = {
            "cap_bac": "5 000 € (CAP/Bac)",
            "bac2": "4 500 € (Bac+2)",
            "bac3_5": "2 000 € (Bac+3/+5)",
        }[level]
    elif band in _LARGE_COMPANY_BANDS:
        by_level = {"cap_bac": 2000, "bac2": 1500, "bac3_5": 750}
        level_label = {
            "cap_bac": "2 000 € (CAP/Bac)",
            "bac2": "1 500 € (Bac+2)",
            "bac3_5": "750 € (Bac+3/+5)",
        }[level]
    else:
        by_level = {"cap_bac": 0, "bac2": 0, "bac3_5": 0}
        level_label = "Effectif non précisé"

    aid_eur = by_level[level]
    cfa_copay = 750 if level == "bac3_5" else 0
    net_eur = max(0, aid_eur - cfa_copay)

    if is_pme:
        pitch = (
            f"Aide embauche apprentissage PME < 250 salariés (Décret n° 2026-168) : {level_label} "
            "(barème PME : 2 000 € en Bac+3/+5, 4 500 € en Bac+2, 5 000 € en CAP/Bac ; 6 000 € RQTH). "
            "Participation employeur CFA obligatoire : 750 € en Bac+3/+5 (soit 1 250 € net d'aide, Décret n° 2025-585)."
        )
    elif band in _LARGE_COMPANY_BANDS:
        pitch = (
            f"Aide embauche apprentissage ≥ 250 salariés (Décret n° 2026-168) : {level_label} "
            "(barème ≥ 250 sal. : 750 € en Bac+3/+5, 1 500 € en Bac+2, 2 000 € en CAP/Bac ; 6 000 € RQTH). "
            "Avec la participation employeur CFA obligatoire de 750 € (Décret n° 2025-585), "
            "l'aide nette en Bac+3/+5 est de 0 €."
        )
    else:
        pitch = (
            "Effectif salarié non précisé dans SIRENE (barème Décret n° 2026-168 selon taille : "
            "2 000 € PME < 250 sal. ou 750 € ≥ 250 sal. en Bac+3/+5 ; participation CFA 750 €, Décret n° 2025-585)."
        )
    return {
        "is_pme": is_pme,
        "aid_amount_eur": aid_eur,
        "net_aid_eur": net_eur,
        "pitch": pitch,
    }


def alternance_cost_pitch_2026(effectif_band: str, *, degree_level: str = "bac3_5") -> str:
    """Return factual 2026 French apprenticeship employer cost context (Décrets 2026-168/2025-585)."""
    return str(alternance_aid_details_2026(effectif_band, degree_level=degree_level)["pitch"])


def _build_last_mile_links(
    *,
    siren: str,
    name: str,
    city: str,
    is_pme: bool,
    net_aid_eur: int,
    contract: str = "alternance",
) -> dict[str, str]:
    annuaire_url = (
        f"https://annuaire-entreprises.data.gouv.fr/entreprise/{urllib.parse.quote(siren)}"
        if siren
        else ""
    )
    web_q = urllib.parse.quote_plus(f"{name} {city} recrutement contact".strip())
    li_q = urllib.parse.quote_plus(name.strip())
    norm_contract = (contract or "alternance").strip().lower()
    if norm_contract == "alternance":
        target_phrase = f"d'une alternance chez {name} ({city or 'France'})"
        context_phrase = (
            f"Votre entreprise de moins de 250 salariés bénéficie encore de {net_aid_eur} € net d'aide à l'embauche (Décret n° 2026-168)."
            if is_pme and net_aid_eur > 0
            else "Je reste disponible pour échanger sur mon parcours et mes réalisations concrètes."
        )
    elif norm_contract in {"job", "job_etudiant"}:
        target_phrase = f"d'un job étudiant chez {name} ({city or 'France'})"
        context_phrase = "Je suis disponible à temps partiel (soirs, week-ends ou vacances scolaires) pour renforcer votre équipe."
    else:
        target_phrase = f"d'un stage chez {name} ({city or 'France'})"
        context_phrase = (
            "Je reste disponible pour échanger sur mes compétences et contribuer à vos projets."
        )
    script = (
        f"Bonjour,\n"
        f"Je suis actuellement à la recherche {target_phrase}.\n"
        f"{context_phrase} Pourrais-je vous transmettre mon CV 1 page ?"
    )
    return {
        "annuaire_url": annuaire_url,
        "website_search_url": f"https://duckduckgo.com/?q={web_q}",
        "linkedin_search_url": f"https://www.linkedin.com/search/results/companies/?keywords={li_q}",
        "contact_script": script,
    }


_REGULATED_EI_NAF_PREFIXES: tuple[str, ...] = (
    "47.73",  # Pharmacies
    "69.10",  # Cabinets juridiques / avocats / notaires
    "69.20",  # Cabinets comptables
    "86.2",  # Cabinets médicaux / dentaires
    "86.9",  # Paramédical / infirmiers / kinés
    "55.10",  # Hôtels
    "56.10",  # Restaurants
    "10.71",  # Boulangeries-pâtisseries
)


def _is_legal_entity_diffusible(
    item: dict[str, Any],
    *,
    include_employing_ei: bool = False,
) -> bool:
    """Filter active, diffusible entities; optionally allow employing/regulated EIs."""
    if str(item.get("etat_administratif") or "").upper() != "A":
        return False
    if str(item.get("statut_diffusion") or "O").upper() != "O":
        return False
    nature = str(item.get("nature_juridique") or "").strip()
    is_ei = item.get("est_entrepreneur_individuel") is True or nature.startswith("1")
    if not is_ei:
        return True
    if not include_employing_ei:
        return False
    raw_siege = item.get("siege")
    siege: dict[str, Any] = raw_siege if isinstance(raw_siege, dict) else {}
    band = str(
        item.get("tranche_effectif_salarie") or siege.get("tranche_effectif_salarie") or ""
    ).strip()
    if band and band not in {"00", "NN"}:
        return True
    naf = str(item.get("activite_principale") or siege.get("activite_principale") or "").upper()
    return naf.startswith(_REGULATED_EI_NAF_PREFIXES)


def _dept_from_establishment(est: dict[str, Any]) -> str:
    explicit = str(est.get("departement") or "").strip().upper()
    if explicit:
        return explicit
    for key in ("commune", "code_postal"):
        code = str(est.get(key) or "").strip().upper()
        if len(code) >= 2:
            if code.startswith(("97", "98")) and len(code) >= 3:
                return code[:3]
            return code[:2]
    return ""


def _select_establishment(
    item: dict[str, Any],
    *,
    department: str = "",
    postal_code: str = "",
) -> dict[str, Any]:
    """Pick the active matching local establishment instead of always returning headquarters."""
    raw_siege = item.get("siege")
    siege: dict[str, Any] = raw_siege if isinstance(raw_siege, dict) else {}
    raw_matches = item.get("matching_etablissements")
    if not isinstance(raw_matches, list) or not raw_matches:
        return siege

    active_matches = [
        est
        for est in raw_matches
        if isinstance(est, dict)
        and str(est.get("etat_administratif") or "A").upper() == "A"
        and str(est.get("statut_diffusion_etablissement") or "O").upper() == "O"
    ]
    if not active_matches:
        return siege

    wanted_cp = postal_code.strip()
    if wanted_cp:
        for est in active_matches:
            if str(est.get("code_postal") or "").strip() == wanted_cp:
                return est

    wanted_dept = department.strip().upper()
    if wanted_dept:
        for est in active_matches:
            if _dept_from_establishment(est) == wanted_dept:
                return est

    return active_matches[0]


def _build_sirene_company(
    item: dict[str, Any],
    *,
    department: str,
    postal_code: str,
    pme_only: bool,
    degree_level: str,
    contract: str,
) -> dict[str, Any] | None:
    raw_siege = item.get("siege")
    siege: dict[str, Any] = raw_siege if isinstance(raw_siege, dict) else {}
    est = _select_establishment(item, department=department, postal_code=postal_code)
    siren = str(item.get("siren") or "").strip()
    siret = str(est.get("siret") or siege.get("siret") or "").strip()
    name = str(item.get("nom_complet") or item.get("nom_raison_sociale") or "").strip()
    if not name or not siren:
        return None
    band = str(
        item.get("tranche_effectif_salarie")
        or est.get("tranche_effectif_salarie")
        or siege.get("tranche_effectif_salarie")
        or ""
    )
    aid = alternance_aid_details_2026(band, degree_level=degree_level)
    if pme_only and not aid["is_pme"]:
        return None
    city = str(est.get("libelle_commune") or siege.get("libelle_commune") or "").strip()
    dept = _dept_from_establishment(est) or _dept_from_establishment(siege)
    postal = str(est.get("code_postal") or siege.get("code_postal") or "").strip()
    lat_raw = (
        est.get("latitude") if est.get("latitude") not in (None, "") else siege.get("latitude")
    )
    lon_raw = (
        est.get("longitude") if est.get("longitude") not in (None, "") else siege.get("longitude")
    )
    try:
        lat = float(lat_raw) if lat_raw not in (None, "") else None
        lon = float(lon_raw) if lon_raw not in (None, "") else None
    except (TypeError, ValueError):
        lat, lon = None, None
    links = _build_last_mile_links(
        siren=siren,
        name=name,
        city=city,
        is_pme=bool(aid["is_pme"]),
        net_aid_eur=int(aid["net_aid_eur"]),
        contract=contract,
    )
    return {
        "source": "sirene",
        "siren": siren,
        "siret": siret,
        "name": name,
        "naf": str(
            est.get("activite_principale")
            or item.get("activite_principale")
            or siege.get("activite_principale")
            or ""
        ),
        "city": city,
        "department": dept,
        "postal_code": postal,
        "address": str(est.get("adresse") or siege.get("adresse") or "").strip(),
        "employees_label": _BAND_LABELS.get(band, "Effectif n/c"),
        "lat": lat,
        "lon": lon,
        "is_pme": bool(aid["is_pme"]),
        "aid_amount_eur": int(aid["aid_amount_eur"]),
        "net_aid_eur": int(aid["net_aid_eur"]),
        **links,
        "alternance_pitch": str(aid["pitch"]),
        "attribution": "Source : API Recherche d'entreprises (DINUM / INSEE SIRENE, Etalab 2.0)",
    }


def search_companies(
    *,
    query: str = "",
    department: str = "",
    postal_code: str = "",
    naf_code: str = "",
    min_employees_band: str = "",
    pme_only: bool = False,
    include_employing_ei: bool = False,
    degree_level: str = "bac3_5",
    contract: str = "alternance",
    limit: int = 15,
    fetcher: Callable[[str], tuple[int, bytes]] | None = None,
) -> list[dict[str, Any]]:
    """Query DINUM Recherche d'Entreprises API and return active, RGPD-safe legal entities."""
    bounded = max(1, min(int(limit), 25))
    per_page = 25 if (pme_only or include_employing_ei) else bounded
    params: dict[str, str | int] = {"etat_administratif": "A", "per_page": per_page, "page": 1}
    if not include_employing_ei:
        params["est_entrepreneur_individuel"] = "false"
    for key, raw_val, cap in (
        ("q", query, 120),
        ("departement", department.upper(), 3),
        ("code_postal", postal_code, 5),
        ("activite_principale", naf_code.upper(), 10),
        ("tranche_effectif_salarie", min_employees_band, 4),
    ):
        cleaned = raw_val.strip()
        if cleaned:
            params[key] = cleaned[:cap]

    url = f"{SIRENE_SEARCH_URL}?{urllib.parse.urlencode(params)}"
    http_fetch = fetcher or (
        lambda u: public_network.fetch(
            u,
            headers={"User-Agent": UA, "Accept": "application/json"},
            timeout=10.0,
            max_bytes=2 * 1024 * 1024,
        )
    )
    try:
        status, raw = http_fetch(url)
        if status != 200 or not raw:
            return []
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except (NetworkPolicyError, OSError, ValueError) as exc:
        LOG.warning("SIRENE recherche indisponible (%s)", type(exc).__name__)
        return []

    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []

    companies: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict) or not _is_legal_entity_diffusible(
            item, include_employing_ei=include_employing_ei
        ):
            continue
        built = _build_sirene_company(
            item,
            department=department,
            postal_code=postal_code,
            pme_only=pme_only,
            degree_level=degree_level,
            contract=contract,
        )
        if built is not None:
            companies.append(built)
            if len(companies) >= bounded:
                break
    return companies
