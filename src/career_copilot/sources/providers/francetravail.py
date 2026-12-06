"""Optional BYO-key France Travail Offres v2 OAuth2 client."""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

from career_copilot.geo.cities import lookup_city
from career_copilot.net import NetworkPolicyError, public_network
from career_copilot.profile import CandidateProfileConfig
from career_copilot.scoring.job_filters import has_bounded_token
from career_copilot.scoring.text import fold
from career_copilot.sources.ats_discovery import extract_ats_from_url, pick_best_offer_url
from career_copilot.sources.common import stage_candidate_ok

LOG = logging.getLogger("career_copilot.sources.francetravail")

TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=/partenaire"  # noqa: S105
SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
SCOPE = "api_offresdemploiv2 o2dsoffre"
DETAIL_URL = "https://candidat.francetravail.fr/offres/recherche/detail/{}"


def _credentials(env: dict[str, str] | None = None) -> tuple[str, str]:
    cfg = env or {}
    client_id = str(cfg.get("FT_CLIENT_ID") or cfg.get("FRANCE_TRAVAIL_CLIENT_ID") or "").strip()
    client_secret = str(
        cfg.get("FT_CLIENT_SECRET") or cfg.get("FRANCE_TRAVAIL_CLIENT_SECRET") or ""
    ).strip()
    return client_id, client_secret


def enabled(env: dict[str, str] | None = None) -> bool:
    client_id, client_secret = _credentials(env)
    return bool(client_id and client_secret)


ROME_CODE_RE = re.compile(r"^[A-N]\d{4}$")


def fetch_oauth_token(
    env: dict[str, str],
    scope: str,
    fetcher: Callable[..., Any] | None = None,
) -> str:
    """Fetch a France Travail OAuth2 client-credentials token for a given scope."""
    client_id, client_secret = _credentials(env)
    if not client_id or not client_secret:
        raise RuntimeError("Identifiants France Travail manquants")
    http_fetch = fetcher or public_network.fetch
    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": scope,
        }
    ).encode("utf-8")
    status, raw = http_fetch(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
        body=body,
        timeout=15.0,
        max_bytes=1 * 1024 * 1024,
    )
    if status >= 400 or not raw:
        raise RuntimeError(f"France Travail token HTTP {status}")
    payload = json.loads(raw.decode("utf-8", errors="replace"))
    token = str(payload.get("access_token") or "").strip()
    if not token:
        raise RuntimeError("Jeton France Travail sans access_token")
    return token


def _fetch_token(
    env: dict[str, str],
    fetcher: Callable[..., Any],
) -> str:
    return fetch_oauth_token(env, SCOPE, fetcher=fetcher)


def _extract_salary(item: dict[str, Any]) -> str:
    sal = item.get("salaire")
    if not isinstance(sal, dict):
        return ""
    parts = [str(sal.get(k) or "").strip() for k in ("libelle", "complement1") if sal.get(k)]
    return " · ".join(p for p in parts if p)[:140]


def _extract_profile_meta(item: dict[str, Any]) -> str:
    skills = [
        str(c.get("libelle") or "").strip()
        for c in (item.get("competences") or [])
        if isinstance(c, dict) and c.get("libelle")
    ]
    formations = [
        str(f.get("domaineLibelle") or f.get("niveauLibelle") or "").strip()
        for f in (item.get("formations") or [])
        if isinstance(f, dict) and (f.get("domaineLibelle") or f.get("niveauLibelle"))
    ]
    chunks: list[str] = []
    if skills:
        chunks.append("Compétences : " + ", ".join(skills[:10]))
    if formations:
        chunks.append("Formation : " + ", ".join(dict.fromkeys(formations[:4])))
    return " · ".join(chunks)[:1000]


def _infer_ft_contract(item: dict[str, Any], title: str, campaign: str) -> str:
    type_contrat = str(item.get("typeContrat") or "").strip().upper()
    nature_contrat = str(item.get("natureContrat") or "").strip()
    nature_upper = nature_contrat.upper()
    combined = fold(f"{title} {nature_contrat} {item.get('typeContratLibelle') or ''}")
    combined_no_ml = re.sub(r"\bapprentissage\s+automatique\b", " ", combined)
    is_alt = nature_upper in {"E2", "FS"} or any(
        has_bounded_token(combined_no_ml, tok)
        for tok in (
            "alternance",
            "alternant",
            "alternante",
            "apprentissage",
            "apprenti",
            "apprentie",
            "professionnalisation",
            "contrat pro",
        )
    )
    is_stage = any(
        has_bounded_token(combined, tok) for tok in ("stage", "stagiaire", "intern", "internship")
    )
    if campaign == "alternance":
        if is_alt or (not type_contrat and not nature_contrat):
            return "Alternance"
        return type_contrat or nature_contrat
    if campaign == "job":
        return "job_etudiant"
    if is_stage or (not type_contrat and not nature_contrat):
        return "Stage"
    if is_alt:
        return "Alternance"
    return type_contrat or nature_contrat


def _normalize_ft_item(item: dict[str, Any], campaign: str) -> dict[str, Any]:
    title = str(item.get("intitule") or "").strip()
    description = str(item.get("description") or "")
    ent_raw = item.get("entreprise")
    ent: dict[str, Any] = ent_raw if isinstance(ent_raw, dict) else {}
    company = str(ent.get("nom") or "Entreprise").strip()
    place_raw = item.get("lieuTravail")
    place: dict[str, Any] = place_raw if isinstance(place_raw, dict) else {}
    city = str(place.get("libelle") or "").strip()
    offer_id = str(item.get("id") or "")
    orig_raw = item.get("origineOffre")
    orig: dict[str, Any] = orig_raw if isinstance(orig_raw, dict) else {}
    contact_raw = item.get("contact")
    contact: dict[str, Any] = contact_raw if isinstance(contact_raw, dict) else {}
    partner_urls: list[str] = []
    for partner in orig.get("partenaires") or []:
        if isinstance(partner, dict) and partner.get("url"):
            partner_urls.append(str(partner["url"]))
    url = pick_best_offer_url(
        [
            str(contact.get("urlPostulation") or ""),
            *partner_urls,
            str(orig.get("urlOrigine") or ""),
            DETAIL_URL.format(offer_id),
        ],
        fallback=DETAIL_URL.format(offer_id),
    )
    ats_match = extract_ats_from_url(url)
    profile_meta = _extract_profile_meta(item)
    contract_keys = (
        "typeContrat",
        "typeContratLibelle",
        "dureeTravailLibelle",
        "dureeTravailLibelleConverti",
    )
    contract_header = " · ".join(
        dict.fromkeys(str(item.get(k) or "").strip() for k in contract_keys if item.get(k))
    )
    contract_note = f"Contrat : {contract_header}" if contract_header else ""
    full_desc = "\n".join(b for b in (description, contract_note, profile_meta) if b)
    return {
        "id": f"ft-{offer_id}" if offer_id else "",
        "company": company,
        "url": url,
        "city": city,
        "title": title,
        "posted_at": str(item.get("dateCreation") or item.get("dateActualisation") or "").strip(),
        "salary": _extract_salary(item),
        "profile": profile_meta,
        "description": full_desc,
        "contract_type": contract_header,
        "contract": _infer_ft_contract(item, title, campaign),
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "apply_mode": ats_match[0] if ats_match else "francetravail",
        "source": "francetravail",
    }


def _resolve_zone_insee(zone: dict[str, Any]) -> tuple[str, str]:
    insee = str(zone.get("insee") or "").strip()
    dept = str(zone.get("department") or "").strip()
    city_name = str(zone.get("name") or "").strip()
    if not insee and city_name:
        hit = lookup_city(city_name, dept)
        if hit:
            insee = str(hit.get("insee") or "").strip()
            dept = dept or str(hit.get("department") or "").strip()
    return insee, dept


def _build_queries(campaign: str, cfg: CandidateProfileConfig) -> tuple[str, ...]:
    if campaign == "job":
        cats = {
            str(c).strip().lower()
            for c in ((cfg.job_availability or {}).get("job_categories") or ())
            if str(c).strip()
        }
        cat_queries: list[str] = []
        if not cats or "retail" in cats:
            cat_queries.extend(["employe polyvalent", "vendeur", "caissier"])
        if "hospitality" in cats:
            cat_queries.extend(["serveur", "equipier restauration"])
        if "logistics" in cats:
            cat_queries.extend(["preparateur de commandes", "manutentionnaire"])
        if "events" in cats:
            cat_queries.append("hote d accueil")
        if "childcare_tutoring" in cats:
            cat_queries.extend(["garde d enfant", "soutien scolaire"])
        if "healthcare_social" in cats:
            cat_queries.extend(["agent des services hospitaliers", "aide soignant"])
        return tuple(dict.fromkeys(cat_queries or ["employe polyvalent", "vendeur"]))[:5]
    ordered = tuple(
        dict.fromkeys(
            (*cfg.custom_stage_queries, *cfg.custom_stage_titles, *cfg.preset.adzuna_stage_queries)
        )
    )
    base = ordered[:3] or ("stage",)
    if campaign != "alternance":
        return base
    alt_queries: list[str] = []
    for q in base:
        stripped = re.sub(r"(?i)^\s*(?:stage|stagiaire)\b[\s:-]*", "", q).strip()
        candidate_q = (
            stripped
            if "alternance" in stripped.lower()
            else (f"alternance {stripped}".strip() if stripped else "alternance")
        )
        if candidate_q not in alt_queries:
            alt_queries.append(candidate_q)
    return tuple(alt_queries)


def _zone_search_params(
    *,
    q: str,
    city_name: str,
    insee: str,
    dept: str,
    zone_km: float,
    campaign: str = "stage",
    cfg: CandidateProfileConfig | None = None,
) -> dict[str, str | int]:
    params: dict[str, str | int] = {
        "motsCles": q if insee or not city_name else f"{q} {city_name}",
        "range": "0-149",
        "publieeDepuis": 31,
    }
    if campaign in ("stage", "alternance"):
        params["experience"] = "0,1"
        if cfg is not None:
            romes = [
                str(c).strip().upper()
                for c in (cfg.preset.rome_codes or ())
                if ROME_CODE_RE.fullmatch(str(c or "").strip().upper())
            ]
            if romes:
                params["codeROME"] = ",".join(romes[:5])
    if campaign == "alternance":
        params["natureContrat"] = "E2,FS"
    elif (
        campaign == "job"
        and cfg is not None
        and bool((cfg.job_availability or {}).get("part_time_only", True))
    ):
        params["tempsPlein"] = "false"
    if insee:
        params["commune"] = insee
        params["distance"] = max(1, int(round(zone_km)))
    elif dept:
        params["departement"] = dept
    return params


def search(
    env: dict[str, str],
    campaign: str,
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """Query France Travail Offres v2 when user-supplied partner credentials are present."""
    if not enabled(env):
        return []
    http_fetch = fetcher or public_network.fetch
    try:
        token = _fetch_token(env, http_fetch)
    except (NetworkPolicyError, OSError, RuntimeError, ValueError) as exc:
        LOG.warning("France Travail auth indisponible (%s)", type(exc).__name__)
        return []

    queries = _build_queries(campaign, cfg)
    zones = cfg.effective_job_zones if campaign == "job" else cfg.zones
    use_job_default_radius = campaign == "job" and not cfg.job_zones
    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for zone in zones[:3]:
        insee, dept = _resolve_zone_insee(zone)
        city_name = str(zone.get("name") or "").strip()
        zone_km = (
            float(cfg.job_radius_km) if use_job_default_radius else float(zone.get("km") or 20)
        )
        for q in queries:
            params = _zone_search_params(
                q=q,
                city_name=city_name,
                insee=insee,
                dept=dept,
                zone_km=zone_km,
                campaign=campaign,
                cfg=cfg,
            )
            req_url = f"{SEARCH_URL}?{urllib.parse.urlencode(params)}"
            for attempt in range(2):
                try:
                    status, raw, _url, resp_headers = http_fetch(
                        req_url,
                        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                        include_headers=True,
                        timeout=15.0,
                        max_bytes=2 * 1024 * 1024,
                    )
                    if status == 429 and attempt == 0:
                        delay = min(3.0, max(0.1, float(resp_headers.get("retry-after") or 1.0)))
                        time.sleep(delay)
                        continue
                    if status not in (200, 206) or not raw:
                        break
                    payload = json.loads(raw.decode("utf-8", errors="replace"))
                    for item in payload.get("resultats") or []:
                        if not isinstance(item, dict):
                            continue
                        norm = _normalize_ft_item(item, campaign)
                        if campaign in ("stage", "alternance"):
                            expected = "Alternance" if campaign == "alternance" else "Stage"
                            if norm["contract"] != expected:
                                continue
                            if not stage_candidate_ok(norm["title"], norm["description"], cfg):
                                continue
                        if norm["id"] and norm["id"] not in seen_ids:
                            seen_ids.add(norm["id"])
                            results.append(norm)
                    break
                except (NetworkPolicyError, OSError, ValueError) as exc:
                    LOG.debug("France Travail search ignoré (%s)", type(exc).__name__)
                    break
    return results


def test_connection(
    env: dict[str, str],
    cfg: CandidateProfileConfig,
    *,
    fetcher: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Perform a lightweight authenticated Offres v2 check without leaking secrets."""
    if not enabled(env):
        return {
            "ok": False,
            "http_status": 0,
            "sample_count": 0,
            "detail": "Identifiants France Travail non configurés.",
        }
    http_fetch = fetcher or public_network.fetch
    try:
        token = _fetch_token(env, http_fetch)
    except (NetworkPolicyError, OSError, RuntimeError, ValueError) as exc:
        return {
            "ok": False,
            "http_status": 401,
            "sample_count": 0,
            "detail": f"Authentification France Travail échouée ({exc}).",
        }
    params: dict[str, str | int] = {"range": "0-4"}
    if cfg.zones:
        insee, dept = _resolve_zone_insee(dict(cfg.zones[0]))
        if insee:
            params["commune"] = insee
            params["distance"] = max(1, int(round(float(cfg.zones[0].get("km") or 30))))
        elif dept:
            params["departement"] = dept
    try:
        status, raw = http_fetch(
            f"{SEARCH_URL}?{urllib.parse.urlencode(params)}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=15.0,
            max_bytes=512 * 1024,
        )
    except (NetworkPolicyError, OSError, ValueError) as exc:
        return {
            "ok": False,
            "http_status": 0,
            "sample_count": 0,
            "detail": f"Erreur réseau France Travail ({type(exc).__name__}).",
        }
    if status in (200, 204, 206):
        count = 0
        if status != 204 and raw:
            try:
                payload = json.loads(raw.decode("utf-8", errors="replace"))
                count = len(payload.get("resultats") or [])
            except ValueError:
                count = 0
        return {
            "ok": True,
            "http_status": status,
            "sample_count": count,
            "detail": f"Connexion France Travail OK (HTTP {status}, {count} offre(s) testée(s)).",
        }
    return {
        "ok": False,
        "http_status": status,
        "sample_count": 0,
        "detail": f"France Travail a répondu HTTP {status}.",
    }
