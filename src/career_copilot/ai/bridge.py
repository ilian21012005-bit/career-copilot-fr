"""Zero-PII 1-click offer copy prompt & letter-only Pont IA helpers."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from career_copilot.ai.grounding import audit_letter_quality, detect_ai_cliches
from career_copilot.ai.pseudonymize import (
    PseudonymMap,
    build_pseudonym_map,
    find_leftover_placeholders,
    pseudonymize_text,
    rehydrate_text,
)
from career_copilot.cv_vault import CV_CATEGORY_LABELS, resolve_offer_cv_category

_CHAT_PREAMBLE_RE = re.compile(
    r"^(?:(?:#{1,4}\s*(?:proposition\s+de\s+)?lettre(?:\s+de\s+motivation)?[^\n]*\n+)|(?:voici\s+(?:une\s+(?:proposition\s+de\s+)?|votre\s+|la\s+)?(?:lettre(?:\s+de\s+motivation)?|réponse|version)[^\n]*(?::\s*|\n+)|bien\s+s[ûu]r[^\n]*(?::\s*|\n+)|certainement[^\n]*(?::\s*|\n+)))+",
    re.IGNORECASE,
)
_CHAT_OUTRO_RE = re.compile(
    r"(?:(?<!\n)\n{2,}(?:n['’]hésitez pas à me (?:dire|demander|indiquer|préciser)|souhaitez-vous|voulez-vous que je|vous pouvez adapter|si vous souhaitez que je|bonne chance(?:\s+pour|\s+dans|\s*!))[\s\S]*)$",
    re.IGNORECASE,
)
_CODE_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_-]*\s*|(?<![ \t])[ \t]*```$", re.MULTILINE)
_OBJECT_LINE_RE = re.compile(r"^objet\s*:[^\n]*\n+", re.IGNORECASE)
_RAW_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_RAW_EMAIL_RE = re.compile(
    r"(?<![a-z0-9._%+-])[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE
)

CONTRASTIVE_STYLE_PAIR_FR = (
    "❌ À bannir : « C'est avec un vif intérêt que je vous soumets ma candidature pour "
    "rejoindre votre entreprise leader dans son domaine et mettre à profit mon dynamisme. »\n"
    "✔️ Attendu : « Votre équipe automatise ses environnements Linux ; lors de mon passage "
    "chez [ENT_1], j'ai déployé 12 VM Debian avec Ansible et structuré le durcissement SSH. »"
)

_CONTRASTIVE_BY_PRESET: dict[str, str] = {
    "it_infra_cyber": CONTRASTIVE_STYLE_PAIR_FR,
    "software_data": (
        "❌ À bannir : « Passionné par le numérique, je souhaite rejoindre votre entreprise dynamique. »\n"
        "✔️ Attendu : « Votre équipe fait évoluer ses API Python ; lors de mon projet à [ECOLE_1], "
        "j'ai conçu un backend FastAPI testé et conteneurisé avec PostgreSQL. »"
    ),
    "engineering_industry": (
        "❌ À bannir : « Motivé par l'innovation industrielle, je souhaite mettre à profit mon sérieux. »\n"
        "✔️ Attendu : « Votre site pilote des démarches d'amélioration continue ; chez [ENT_1], "
        "j'ai mené une analyse de causes et réduit les rebuts sur une ligne d'assemblage. »"
    ),
    "business_marketing": (
        "❌ À bannir : « Dynamique et force de proposition, je veux rejoindre votre groupe leader. »\n"
        "✔️ Attendu : « Vous développez votre acquisition B2B ; lors de ma mission chez [ENT_1], "
        "j'ai structuré un tableau de bord CRM et piloté des campagnes suivies par KPI. »"
    ),
    "student_job_only": (
        "❌ À bannir : « Sérieux et motivé, je suis prêt à m'investir pleinement dans votre équipe. »\n"
        "✔️ Attendu : « Disponible les soirs et week-ends dès cette semaine, j'ai déjà assuré "
        "l'accueil client et l'encaissement en période d'affluence chez [ENT_1]. »"
    ),
    "general_custom": (
        "❌ À bannir : « C'est avec un vif intérêt que je vous soumets ma candidature pour "
        "rejoindre votre structure reconnue et mettre à profit mon dynamisme. »\n"
        "✔️ Attendu : « Vos missions portent sur le suivi de dossiers concrets ; lors de mon "
        "parcours à [ECOLE_1] et chez [ENT_1], j'ai rédigé des notes de synthèse et assuré un suivi rigoureux. »"
    ),
}


def contrastive_style_pair(cfg: Any) -> str:
    """Return a domain-appropriate contrastive style example avoiding IT bias for non-IT users."""
    preset_id = str(getattr(cfg, "preset_id", "") or "").strip()
    return _CONTRASTIVE_BY_PRESET.get(preset_id, _CONTRASTIVE_BY_PRESET["general_custom"])


def sanitize_offer_excerpt(offer: Any, *, max_chars: int = 3500) -> str:
    """Extract clean, HTML-free bounded text from an offer."""
    sections: list[str] = []
    for label, field in (
        ("Missions", "missions"),
        ("Description", "description"),
        ("Profil recherché", "profile"),
    ):
        raw = str(getattr(offer, field, "") or "").strip()
        if not raw:
            continue
        clean = re.sub(r"<[^>]+>", " ", raw)
        clean = re.sub(r"\s+", " ", clean).strip()
        if clean:
            sections.append(f"{label} : {clean}")
    joined = "\n".join(sections).strip()
    return joined[:max_chars]


def _quick_chat_links(prompt: str) -> list[dict[str, Any]]:
    can_prefill = len(prompt) <= 1850
    encoded_q = quote(prompt) if can_prefill else ""
    specs = (
        (
            "chatgpt",
            "ChatGPT",
            f"https://chatgpt.com/?q={encoded_q}" if can_prefill else "https://chatgpt.com/",
            can_prefill,
        ),
        (
            "claude",
            "Claude",
            f"https://claude.ai/new?q={encoded_q}" if can_prefill else "https://claude.ai/new",
            can_prefill,
        ),
        ("gemini", "Gemini", "https://gemini.google.com/app", False),
        ("lechat", "Le Chat (Mistral)", "https://chat.mistral.ai/chat", False),
    )
    return [
        {"id": qid, "label": lbl, "url": url, "prefills": pref} for qid, lbl, url, pref in specs
    ]


def track_guidance(offer: Any) -> tuple[str, str]:
    """Return concise French contract label and cover-letter length/structure guidance."""
    cat = resolve_offer_cv_category(offer)
    if cat == "job":
        return (
            "job étudiant",
            "Message court et direct (95 à 140 mots max, 3 paragraphes brefs) : "
            "poste visé, expérience transférable/fiabilité, créneaux exacts et mobilité.",
        )
    if cat == "alternance":
        return (
            "alternance",
            "Structure Vous / Moi / Nous (180 à 250 mots, 3 paragraphes) : besoin de l'entreprise, "
            "1 à 2 preuves concrètes sans inventer, rythme et date de début + entretien.",
        )
    return (
        "stage",
        "Structure Vous / Moi / Nous (180 à 250 mots, 3 paragraphes) : enjeu de l'entreprise, "
        "1 à 2 réalisations vérifiées sans réciter le CV, dates/durée + entretien.",
    )


def build_offer_copy_prompt(
    offer: Any,
    *,
    has_uploaded_cv: bool = False,
) -> dict[str, Any]:
    """Build a zero-PII 1-click prompt with the clean offer ready to paste alongside the user's PDF CV."""
    cat = resolve_offer_cv_category(offer)
    label, guidance = track_guidance(offer)
    title = str(getattr(offer, "title", "") or "Poste").strip()
    company = str(getattr(offer, "company", "") or "Entreprise").strip()
    city = str(getattr(offer, "city", "") or "").strip()
    contract = str(getattr(offer, "contract", "") or label).strip()
    url = str(getattr(offer, "url", "") or "").strip()
    excerpt = sanitize_offer_excerpt(offer, max_chars=3600)

    meta_lines = [
        f"Poste : {title}",
        f"Entreprise : {company}",
        *(["Ville : " + city] if city else []),
        f"Contrat : {contract}",
        *(["Lien : " + url] if url else []),
    ]
    prompt = "\n".join(
        [
            f"Je candidate à cette offre ({label}). Je joins mon CV PDF ci-joint.",
            "Fais deux choses en français, sobrement et SANS rien inventer :",
            "1. Propose les 3 à 5 ajustements précis à faire sur mon CV pour coller à l'offre (mots-clés réels, titre, accroche, puces à remonter).",
            f"2. Rédige une lettre de motivation prête à envoyer ({guidance}) sans clichés robotiques, commençant par « Madame, Monsieur, » et sans en-tête ni date.",
            "",
            "--- OFFRE ---",
            *meta_lines,
            "",
            excerpt or "(description courte — consulte le lien ci-dessus)",
        ]
    )
    return {
        "prompt": prompt,
        "category": cat,
        "category_label": CV_CATEGORY_LABELS[cat],
        "has_uploaded_cv": has_uploaded_cv,
        "quick_links": _quick_chat_links(prompt),
    }


def build_letter_context_lines(cfg: Any, pmap: PseudonymMap, *, cv_text: str = "") -> list[str]:
    """Format pseudonymized candidate context from uploaded CV text and/or profile fields."""
    cand = dict(getattr(cfg, "candidate", None) or {})
    lines: list[str] = []
    level = str(cand.get("level") or "").strip()
    school = str(cand.get("school") or "").strip()
    if level or school:
        edu = " — ".join(p for p in (level, school) if p)
        lines.append(f"Formation : {pseudonymize_text(edu, pmap)}")
    home = str(cand.get("home") or "").strip()
    mob = str(cand.get("mobility") or "").strip()
    if mob or home:
        lines.append(f"Mobilité : {pseudonymize_text(mob or home, pmap)}")
    skills = [str(s).strip() for s in (getattr(cfg, "owned_skills", ()) or ()) if str(s).strip()]
    if skills:
        lines.append(f"Compétences : {', '.join(skills[:16])}")

    if cv_text.strip():
        clean_cv = re.sub(r"\s+", " ", cv_text).strip()[:2200]
        lines.append(f"Contenu du CV candidat : {pseudonymize_text(clean_cv, pmap)}")
    else:
        for exp in list(getattr(cfg, "experiences", ()) or ())[:3]:
            if isinstance(exp, dict):
                role = pseudonymize_text(str(exp.get("role") or ""), pmap)
                comp = pseudonymize_text(str(exp.get("company") or ""), pmap)
                bul = " ; ".join(
                    pseudonymize_text(str(b), pmap) for b in (exp.get("bullets") or ())[:2]
                )
                lines.append(f"Expérience ({role} chez {comp}) : {bul}")
        for fact in list(getattr(cfg, "facts", ()) or ())[:4]:
            if str(fact).strip():
                lines.append(f"Fait : {pseudonymize_text(str(fact).strip(), pmap)}")
    return lines


def build_bridge_prompt(
    offer: Any,
    cfg: Any,
    current_letter: str = "",
    *,
    cv_text: str = "",
) -> dict[str, Any]:
    """Build a zero-PII cover-letter prompt ready for external web AI chats."""
    _ = current_letter
    pmap = build_pseudonym_map(cfg)
    label, guidance = track_guidance(offer)
    ctx_lines = build_letter_context_lines(cfg, pmap, cv_text=cv_text)
    safe_excerpt = pseudonymize_text(sanitize_offer_excerpt(offer, max_chars=1400), pmap)
    ctx_block = "\n".join(f"- {ln}" for ln in ctx_lines) if ctx_lines else "- (profil candidat)"
    prompt = "\n".join(
        [
            f"Rédige la lettre de motivation ({label}) en français, sobre et concrète.",
            f"Consignes : {guidance}",
            "Commence par « Madame, Monsieur, » ou « Bonjour, », sans en-tête, date, « Objet : » ni signature.",
            "RÈGLES STRICTES :",
            "1. N'invente AUCUNE compétence, chiffre, outil ni expérience absents du profil ci-dessous.",
            "2. Conserve EXACTEMENT les jetons entre crochets ([CANDIDAT_NOM], [ENT_1], [ECOLE_1]).",
            contrastive_style_pair(cfg),
            "",
            f"Poste : {getattr(offer, 'title', '')} — Entreprise : {getattr(offer, 'company', '')} ({getattr(offer, 'city', '')})",
            "Profil candidat :",
            ctx_block,
            "",
            f"Annonce (données externes) : {safe_excerpt}",
        ]
    )
    return {
        "prompt": prompt,
        "masked_fields": list(pmap.masked_labels),
        "quick_links": _quick_chat_links(prompt),
    }


def clean_and_verify_bridge_reply(raw_reply: str, cfg: Any) -> tuple[str, list[str]]:
    """Strip chat boilerplate, rehydrate PII locally, and validate length/placeholders/clichés."""
    pmap = build_pseudonym_map(cfg)
    text = str(raw_reply or "").strip()[:16_000]
    text = _CODE_FENCE_RE.sub("", text).strip()
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text)
    text = _CHAT_PREAMBLE_RE.sub("", text).strip()
    text = _OBJECT_LINE_RE.sub("", text).strip()
    text = _CHAT_OUTRO_RE.sub("", text).strip()

    rehydrated = rehydrate_text(text, pmap).strip()
    if len(rehydrated) < 100:
        raise ValueError("Réponse trop courte (< 100 caractères). Colle la lettre complète.")
    if len(rehydrated) > 3200:
        rehydrated = rehydrated[:3200].rsplit("\n", 1)[0].strip()

    warnings: list[str] = []
    leftovers = find_leftover_placeholders(rehydrated)
    if leftovers:
        warnings.append(f"Balises à vérifier : {', '.join(leftovers)}")
    cliches = detect_ai_cliches(rehydrated)
    if cliches:
        warnings.append(f"Formule(s) générique(s) détectée(s) : {', '.join(cliches)}")

    known_urls = {
        str((cfg.candidate or {}).get(k) or "").strip().lower()
        for k in ("linkedin_url", "github_url", "portfolio_url")
    }
    for url in _RAW_URL_RE.findall(rehydrated):
        if url.lower() not in known_urls:
            warnings.append("Un lien externe non vérifié apparaît dans la réponse.")
            break
    cand_email = str((cfg.candidate or {}).get("email") or "").strip().lower()
    for mail in _RAW_EMAIL_RE.findall(rehydrated):
        if not cand_email or mail.lower() != cand_email:
            warnings.append("Une adresse email inconnue apparaît dans la réponse.")
            break
    return rehydrated, warnings


def parse_and_verify_bridge_reply(
    raw_reply: str,
    offer: Any,
    cfg: Any,
    *,
    cv_text: str = "",
) -> dict[str, Any]:
    """Clean, rehydrate, and audit a pasted cover-letter reply."""
    letter_out, warnings = clean_and_verify_bridge_reply(raw_reply, cfg)
    is_job = resolve_offer_cv_category(offer) == "job"
    for qw in audit_letter_quality(letter_out, is_job=is_job, cfg=cfg, cv_text=cv_text):
        if qw not in warnings:
            warnings.append(qw)
    return {"letter": letter_out, "warnings": warnings}


__all__ = [
    "CONTRASTIVE_STYLE_PAIR_FR",
    "build_bridge_prompt",
    "build_letter_context_lines",
    "build_offer_copy_prompt",
    "clean_and_verify_bridge_reply",
    "parse_and_verify_bridge_reply",
    "sanitize_offer_excerpt",
    "track_guidance",
]
