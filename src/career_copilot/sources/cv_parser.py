"""Zero-hallucination local CV parser (PDF bytes or raw text -> profile v2 draft)."""

from __future__ import annotations

import base64
import binascii
import importlib
import io
import logging
import re
import shutil
import subprocess
from typing import Any

from career_copilot.profile.presets_access import get_presets_module
from career_copilot.scoring.rules import BUT_DEGREE_RE
from career_copilot.scoring.skills_matcher import TRANSVERSE_SKILLS
from career_copilot.scoring.text import fold, has
from career_copilot.sources.common import infer_fr_city
from career_copilot.sources.cv_pdf_layout import (
    extract_pypdf_page_text,
    extract_text_via_pypdfium2,
)

LOG = logging.getLogger("career_copilot.sources.cv_parser")

_LEVEL_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bdoctorat\b|\bphd\b|\bph\.d\b", "Doctorat / Bac+8"),
    (r"\bmaster\s*2\b|\bm2\b|\bbac\s*\+\s*5\b|\bpfe\b|\bcycle\s+ingenieur\b", "Master 2 / Bac+5"),
    (r"\bmaster\s*1\b|\bm1\b|\bbac\s*\+\s*4\b", "Master 1 / Bac+4"),
    (
        r"\bifsi\b|\bdiplome\s+d['’]?etat\b|\bbut\s*3(?:e|eme)?\b|\b3(?:e|eme)?\s+annee\s+de\s+but\b|"
        r"\blicence\s*3\b|\bl3\b|\bbachelor\b|\bbac\s*\+\s*3\b",
        "Bac+3 / Licence / BUT",
    ),
    (
        r"\bbts\b|\bdut\b|\bbut\s*2\b|\blicence\s*2\b|\bl2\b|\bcpge\b|\bclasse\s+preparatoire\b|\bbac\s*\+\s*2\b",
        "Bac+2 / BTS / BUT 2",
    ),
    (r"\bpass\b|\blas\b|\blicence\s*1\b|\bl1\b|\bbut\s*1\b|\bbac\s*\+\s*1\b", "Bac+1 / L1 / PASS"),
    (r"\bcap\b|\bbep\b|\bbac\s+pro(?:fessionnel)?\b|\bterminale\b", "CAP / Bac Pro / Bac"),
)

_NAME_NOISE_WORDS: tuple[str, ...] = (
    "curriculum",
    "vitae",
    "stage",
    "alternance",
    "cv",
    "resume",
)


_MAX_PDF_PAGES = 15
_MAX_EXTRACTED_CHARS = 35_000


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract text locally from PDF bytes via ``pypdf``, ``pdftotext``, or literal fallback."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Le fichier fourni n'est pas un document PDF valide.")
    if len(pdf_bytes) > 5 * 1024 * 1024:
        raise ValueError("Le PDF dépasse la taille maximale autorisée (5 Mo).")

    parser_available = False
    try:
        pypdf = importlib.import_module("pypdf")
        parser_available = True
        pypdf_errors = getattr(pypdf, "errors", None)
        pypdf_err_cls = getattr(pypdf_errors, "PyPdfError", RuntimeError)
        try:
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            chunks: list[str] = []
            total_len = 0
            for page in reader.pages[:_MAX_PDF_PAGES]:
                piece = extract_pypdf_page_text(page)
                if piece:
                    chunks.append(piece)
                    total_len += len(piece)
                    if total_len >= _MAX_EXTRACTED_CHARS:
                        break
            extracted = "\n".join(chunks)[:_MAX_EXTRACTED_CHARS].strip()
            if extracted:
                return extracted
        except (
            pypdf_err_cls,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
        ) as exc:
            LOG.debug("Extraction pypdf impossible: %s", type(exc).__name__)
    except ImportError as exc:
        LOG.debug("Extraction pypdf indisponible: %s", type(exc).__name__)

    pdfium_text = extract_text_via_pypdfium2(
        pdf_bytes, max_pages=_MAX_PDF_PAGES, max_chars=_MAX_EXTRACTED_CHARS
    )
    if pdfium_text:
        return pdfium_text

    pdftotext_bin = shutil.which("pdftotext")
    if pdftotext_bin:
        parser_available = True
        try:
            res = subprocess.run(  # noqa: S603
                [pdftotext_bin, "-l", str(_MAX_PDF_PAGES), "-enc", "UTF-8", "-", "-"],
                input=pdf_bytes,
                capture_output=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                decoded = res.stdout[: 64 * 1024].decode("utf-8", errors="replace").strip()
                if decoded:
                    return decoded[:_MAX_EXTRACTED_CHARS]
        except (subprocess.TimeoutExpired, OSError) as exc:
            LOG.debug("Extraction pdftotext impossible: %s", type(exc).__name__)

    if parser_available:
        return ""

    raw_chunks = re.findall(rb"\(([^()\\]{3,200})\)", pdf_bytes[: 512 * 1024])
    return " ".join(c.decode("latin-1", errors="ignore") for c in raw_chunks[:500])[
        :_MAX_EXTRACTED_CHARS
    ].strip()


_GENERIC_CV_SKILLS: frozenset[str] = TRANSVERSE_SKILLS | frozenset(
    {
        "redaction",
        "synthese",
        "analyse",
        "organisation",
        "autonomie",
        "polyvalent",
        "polyvalence",
        "service",
        "conseil",
        "hygiene",
        "accueil",
        "relation client",
    }
)


def _score_preset_match(
    preset_obj: Any,
    folded_text: str,
    headline: str,
    doc_freq: dict[str, int],
) -> tuple[list[str], float]:
    hits: list[str] = []
    core_set = {fold(c) for c in (preset_obj.core_skills or ())}
    raw_score = 0.0
    core_hits = 0
    specific_hits = 0
    for sk, weight in preset_obj.skills_weights.items():
        sk_f = fold(sk)
        if not sk_f or not has(folded_text, sk_f):
            continue
        hits.append(sk)
        if sk_f in _GENERIC_CV_SKILLS or len(sk_f) <= 1:
            continue
        specific_hits += 1
        freq = doc_freq.get(sk_f, 1)
        specificity = 0.5 if len(sk_f) <= 2 else (2.0 if freq == 1 else (1.0 if freq == 2 else 0.5))
        raw_score += float(weight) * specificity
        if sk_f in core_set:
            core_hits += 1
            raw_score += 3.5

    sorted_hits = sorted(dict.fromkeys(hits))
    if not preset_obj.skills_weights:
        return sorted_hits, 0.0
    headline_hits = sum(
        1
        for kw in (*preset_obj.stage_titles, *preset_obj.target_keywords)
        if len(fold(kw)) >= 3 and fold(kw) not in _GENERIC_CV_SKILLS and has(headline, kw)
    )
    min_core = 2 if getattr(preset_obj, "id", "") == "student_job_only" else 1
    if core_hits < min_core and headline_hits < 2 and specific_hits < 3:
        return sorted_hits, 0.0
    raw_score += min(15.0, float(headline_hits) * 3.0)
    return sorted_hits, raw_score / (max(1, len(preset_obj.skills_weights)) ** 0.35)


def detect_preset_and_skills(
    folded_text: str,
    preset_hint: str,
) -> tuple[str, list[str]]:
    """Detect the closest career preset and owned skills strictly from CV text."""
    presets_mod = get_presets_module()
    has_valid_hint = preset_hint in presets_mod.CAREER_PRESETS
    best_preset_id = preset_hint if has_valid_hint else presets_mod.DEFAULT_PRESET_ID
    doc_freq: dict[str, int] = {}
    for preset_obj in presets_mod.CAREER_PRESETS.values():
        seen_in_preset: set[str] = set()
        for sk in preset_obj.skills_weights:
            sk_f = fold(sk)
            if sk_f and sk_f not in seen_in_preset:
                seen_in_preset.add(sk_f)
                doc_freq[sk_f] = doc_freq.get(sk_f, 0) + 1

    headline = folded_text[:180]
    best_score = 0.0
    matched_skills_by_preset: dict[str, list[str]] = {}
    for pid, preset_obj in presets_mod.CAREER_PRESETS.items():
        hits, normalized_score = _score_preset_match(preset_obj, folded_text, headline, doc_freq)
        matched_skills_by_preset[pid] = hits
        if not has_valid_hint and normalized_score > best_score:
            best_score = normalized_score
            best_preset_id = pid
    if not has_valid_hint and best_score <= 0.0 and "general_custom" in presets_mod.CAREER_PRESETS:
        return "general_custom", []
    return best_preset_id, matched_skills_by_preset.get(best_preset_id, [])


def _extract_candidate_name(lines: list[str]) -> str:
    for ln in lines[:6]:
        if (
            "@" not in ln
            and not re.search(r"\d{2}", ln)
            and 2 <= len(ln.split()) <= 4
            and len(ln) <= 60
            and not any(w in fold(ln) for w in _NAME_NOISE_WORDS)
        ):
            return ln
    return ""


def _extract_level(folded_text: str) -> str:
    for pat, label in _LEVEL_PATTERNS:
        if re.search(pat, folded_text):
            return label
    if BUT_DEGREE_RE.search(folded_text):
        return "Bac+3 / Licence / BUT"
    return ""


def _extract_facts(lines: list[str], email: str, phone: str) -> list[str]:
    facts: list[str] = []
    for ln in lines:
        clean_ln = ln.lstrip("•-*·–— ").strip()
        if 25 <= len(clean_ln) <= 220 and clean_ln not in facts:
            if (email and email in clean_ln) or (phone and phone in clean_ln):
                continue
            facts.append(clean_ln)
        if len(facts) >= 12:
            break
    return facts


def parse_cv_to_profile_draft(
    *,
    raw_text: str = "",
    pdf_base64: str = "",
    preset_hint: str = "",
) -> dict[str, Any]:
    """Locally parse raw CV text or base64 PDF into a zero-hallucination v2 profile draft."""
    text = (raw_text or "").strip()
    if not text and pdf_base64:
        try:
            raw_b64 = pdf_base64.split(",", 1)[-1].strip()
            pdf_bytes = base64.b64decode(raw_b64, validate=False)
        except (binascii.Error, TypeError, ValueError) as exc:
            raise ValueError("Encodage base64 du PDF invalide.") from exc
        text = extract_text_from_pdf_bytes(pdf_bytes)

    if not text or len(text) < 15:
        raise ValueError("Texte de CV vide ou trop court pour l'extraction.")
    text = text[:30_000]

    email_m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    email = email_m.group(0) if email_m else ""
    phone_m = re.search(r"(?:\+33\s?[1-9]|0[1-9])(?:[\s.\-]?\d{2}){4}", text)
    phone = phone_m.group(0).strip() if phone_m else ""
    linkedin_m = re.search(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_\-%/]+", text)
    linkedin = linkedin_m.group(0).replace("http://", "https://").rstrip("/") if linkedin_m else ""
    github_m = re.search(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_\-.]+", text)
    github = github_m.group(0).replace("http://", "https://").rstrip("/") if github_m else ""

    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]
    folded_text = fold(text)
    name = _extract_candidate_name(lines)
    level = _extract_level(folded_text)
    best_preset_id, detected_skills = detect_preset_and_skills(folded_text, preset_hint)
    facts = _extract_facts(lines, email, phone)
    inferred_city, _ = infer_fr_city(text[:400], text[:2000])

    return {
        "ok": True,
        "draft": {
            "preset_id": best_preset_id,
            "candidate": {
                "name": name,
                "email": email,
                "phone": phone,
                "level": level,
                "home": inferred_city,
                "linkedin_url": linkedin,
                "github_url": github,
            },
            "owned_skills": detected_skills,
            "facts": facts,
        },
    }
