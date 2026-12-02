"""Typst PDF compilation engine for ATS-safe French CVs and cover letters."""

from __future__ import annotations

import copy
import importlib
import json
import re
import threading
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from career_copilot.cv.ats_check import count_pdf_pages, verify_ats_pdf
from career_copilot.cv.payload import build_cv_payload
from career_copilot.cv.typography import normalize_payload_typography
from career_copilot.fs_privacy import write_private_bytes

DEFAULT_CV_TEMPLATE = "classique_fr"

CV_TEMPLATES: dict[str, dict[str, str]] = {
    "classique_fr": {
        "id": "classique_fr",
        "label": "Éditorial 1 colonne FR (Recommandé ATS)",
        "description": "1 colonne Source Serif 4 & Source Sans 3, hiérarchie éditoriale nette et compatibilité ATS maximale.",
    },
    "bicolonne_fr": {
        "id": "bicolonne_fr",
        "label": "Moderne 2 colonnes clair FR (PME / envoi direct)",
        "description": "Barre latérale gris-bleu clair 54 mm (encre sombre, impression propre). Préférer 1 colonne pour Workday/Taleo.",
    },
    "moderne_ats": {
        "id": "moderne_ats",
        "label": "Moderne 1 colonne sans-serif (ATS)",
        "description": "En-tête aligné à gauche en Source Sans 3, compétences structurées et lecture rapide.",
    },
    "academique_stage": {
        "id": "academique_stage",
        "label": "Académique & Ingénieur (Monochrome ATS)",
        "description": "Monochrome N&B 100 % ATS (Source Serif 4 & Source Sans 3) mettant la formation en tête.",
    },
}

_CV_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
_CV_FONTS_DIR = Path(__file__).resolve().parent / "fonts"
_LETTERS_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "letters" / "templates"
_TYPST_COMPILE_SEM = threading.Semaphore(2)


def list_cv_templates() -> list[dict[str, Any]]:
    """Return available Typst CV templates metadata."""
    return [
        {**spec, "default": tpl_id == DEFAULT_CV_TEMPLATE} for tpl_id, spec in CV_TEMPLATES.items()
    ]


def resolve_cv_template(template: str | None) -> str:
    """Validate and resolve a Typst CV template identifier."""
    clean = str(template or DEFAULT_CV_TEMPLATE).strip() or DEFAULT_CV_TEMPLATE
    if clean not in CV_TEMPLATES:
        raise ValueError(f"Modèle CV Typst inconnu : {clean!r}")
    return clean


def _typst_compile_raw(
    template_path: Path,
    payload: dict[str, Any],
    *,
    root_dir: Path,
    fmt: str | None = None,
    ppi: float | None = None,
) -> Any:
    """Validate jailed Typst template and compile ``sys.inputs['data']`` into PDF or PNG bytes."""
    resolved_root = root_dir.resolve()
    resolved_tpl = template_path.resolve()
    if resolved_tpl.suffix != ".typ" or not resolved_tpl.is_relative_to(resolved_root):
        raise ValueError("Chemin de template Typst hors répertoire autorisé")
    if not resolved_tpl.is_file():
        raise FileNotFoundError(f"Template Typst introuvable : {resolved_tpl}")

    typst_mod: Any = importlib.import_module("typst")
    norm_payload = normalize_payload_typography(payload)
    compile_kwargs: dict[str, Any] = {
        "root": str(resolved_root),
        "sys_inputs": {"data": json.dumps(norm_payload, ensure_ascii=False)},
    }
    if _CV_FONTS_DIR.is_dir() and any(_CV_FONTS_DIR.glob("*.ttf")):
        compile_kwargs["font_paths"] = [str(_CV_FONTS_DIR)]
        compile_kwargs["ignore_system_fonts"] = True
    if fmt is not None:
        compile_kwargs["format"] = fmt
    if ppi is not None:
        compile_kwargs["ppi"] = ppi
    with _TYPST_COMPILE_SEM:
        return typst_mod.compile(str(resolved_tpl), **compile_kwargs)


def compile_typst_pdf(
    template_path: Path,
    payload: dict[str, Any],
    dest_pdf: Path,
    *,
    root_dir: Path,
    trusted_root: Path | None = None,
) -> Path:
    """Compile a jailed Typst template with ``sys.inputs['data']`` into a 0600 PDF."""
    pdf_bytes = _typst_compile_raw(template_path, payload, root_dir=root_dir)
    if not isinstance(pdf_bytes, (bytes, bytearray)) or not bytes(pdf_bytes).startswith(b"%PDF"):
        raise RuntimeError("La compilation Typst n'a pas produit un PDF valide.")
    write_private_bytes(dest_pdf, bytes(pdf_bytes), trusted_root=trusted_root)
    return dest_pdf


def _is_sparse_payload(payload: dict[str, Any]) -> bool:
    exps = payload.get("experiences") or []
    projs = payload.get("projects") or []
    bullets = sum(len(e.get("bullets") or []) for e in exps) + sum(
        len(p.get("bullets") or []) for p in projs
    )
    return payload.get("cv_mode") == "job_non_it" or (
        len(exps) <= 2 and len(projs) <= 2 and bullets <= 8
    )


def _trim_payload_step(payload: dict[str, Any], step: int) -> bool:
    """Progressively trim low-priority items in a `tight` payload until it fits on 1 A4 page."""
    projs = payload.get("projects") or []
    exps = payload.get("experiences") or []
    if step == 1 and len(projs) > 2:
        payload["projects"] = projs[:2]
        return True
    if step == 2 and len(exps) > 3:
        payload["experiences"] = exps[:3]
        return True
    if step == 3 and any(len(e.get("bullets") or []) > 2 for e in exps):
        for exp in exps:
            exp["bullets"] = (exp.get("bullets") or [])[:2]
        return True
    if step == 4 and len(projs) > 1:
        payload["projects"] = projs[:1]
        return True
    if step == 5 and len(exps) > 2:
        payload["experiences"] = exps[:2]
        return True
    if step == 6 and any(len(e.get("bullets") or []) > 1 for e in exps):
        for exp in exps:
            exp["bullets"] = (exp.get("bullets") or [])[:1]
        return True
    if step == 7 and projs:
        payload["projects"] = []
        return True
    return False


def build_typst_cv_pdf(
    offer: Any,
    dest_pdf: Path,
    *,
    cfg: Any,
    get_preset_fn: Any,
    default_start_date: date,
    default_end_date: date,
    default_weeks: int,
    template: str | None = None,
    track: str | None = None,
    cv_overrides: dict[str, Any] | None = None,
    trusted_root: Path | None = None,
) -> dict[str, Any]:
    """Compile a guaranteed 1-page A4 ATS-verified French CV PDF using Typst (3 density tiers)."""
    tpl_id = resolve_cv_template(template)
    tpl_path = _CV_TEMPLATES_DIR / f"{tpl_id}.typ"

    payload, track_key = build_cv_payload(
        offer,
        cfg,
        get_preset_fn,
        default_start_date,
        default_end_date,
        default_weeks,
        track=track,
        density="standard",
        cv_overrides=cv_overrides,
    )
    compile_typst_pdf(
        tpl_path,
        payload,
        dest_pdf,
        root_dir=_CV_TEMPLATES_DIR,
        trusted_root=trusted_root,
    )
    pages = count_pdf_pages(dest_pdf)
    mode = "standard"

    if pages == 1 and _is_sparse_payload(payload):
        std_bytes = dest_pdf.read_bytes()
        payload_exp = copy.deepcopy(payload)
        payload_exp["density"] = "expanded"
        compile_typst_pdf(
            tpl_path,
            payload_exp,
            dest_pdf,
            root_dir=_CV_TEMPLATES_DIR,
            trusted_root=trusted_root,
        )
        if count_pdf_pages(dest_pdf) == 1:
            payload = payload_exp
            mode = "expanded"
        else:
            write_private_bytes(dest_pdf, std_bytes, trusted_root=trusted_root)

    if pages != 1:
        payload_tight, track_key = build_cv_payload(
            offer,
            cfg,
            get_preset_fn,
            default_start_date,
            default_end_date,
            default_weeks,
            track=track_key,
            density="tight",
            cv_overrides=cv_overrides,
        )
        compile_typst_pdf(
            tpl_path,
            payload_tight,
            dest_pdf,
            root_dir=_CV_TEMPLATES_DIR,
            trusted_root=trusted_root,
        )
        payload = payload_tight
        pages = count_pdf_pages(dest_pdf)
        mode = "tight"

        for step in range(1, 8):
            if pages == 1:
                break
            if not _trim_payload_step(payload, step):
                continue
            compile_typst_pdf(
                tpl_path,
                payload,
                dest_pdf,
                root_dir=_CV_TEMPLATES_DIR,
                trusted_root=trusted_root,
            )
            pages = count_pdf_pages(dest_pdf)

    if pages != 1:
        raise RuntimeError(
            f"CV Typst hors format 1 page ({pages} page(s)) pour "
            f"{getattr(offer, 'id', '?')!r} / {getattr(offer, 'company', '?')!r}"
        )

    cand_name = str(payload["candidate"]["name"] or "")
    keywords = [str(kw) for kw in payload["profile"].get("owned_keywords", ())]
    ats = verify_ats_pdf(
        dest_pdf,
        expected_name=cand_name,
        expected_keywords=keywords,
        require_single_page=True,
    )
    return {
        "pdf": str(dest_pdf),
        "track": track_key,
        "mode": "compact" if mode == "tight" else mode,
        "template": tpl_id,
        "pages": ats.pages,
        "ats_check": ats.to_dict(),
    }


_FR_MONTHS_PATTERN = (
    r"janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|"
    r"septembre|octobre|novembre|d[ée]cembre"
)
_FR_DATELINE_RE = re.compile(
    rf"^(?:fait\s+le\s+|[^,]{{1,60}},\s*le\s+)\d{{1,2}}(?:er)?\s+(?:{_FR_MONTHS_PATTERN})\s+\d{{4}}\.?$",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?:\+33|0)[1-9](?:[\s.-]?\d{2}){4}")


def _is_header_block(text: str, cand_norm: str) -> bool:
    low = text.casefold()
    if cand_norm and low == cand_norm:
        return True
    if "|" not in text:
        return False
    return bool(
        (cand_norm and cand_norm in low) or "@" in low or _PHONE_RE.search(text) is not None
    )


def _split_letter_paragraphs(
    letter_text: str,
    *,
    candidate_name: str = "",
    signature: str = "",
) -> list[str]:
    cand_norm = candidate_name.strip().casefold()
    raw_blocks = [blk.strip() for blk in str(letter_text or "").replace("\r\n", "\n").split("\n\n")]
    out: list[str] = []
    for blk in raw_blocks:
        lines = [line.strip() for line in blk.splitlines() if line.strip()]
        if not lines:
            continue
        # If the first block contains single-newline metadata lines before the salutation/body,
        # strip only those metadata lines without dropping the rest of the paragraph.
        if not out:
            while len(lines) > 1:
                first_line = lines[0]
                first_low = first_line.casefold()
                if (
                    first_low.startswith(("objet :", "objet:"))
                    or _FR_DATELINE_RE.fullmatch(first_line)
                    or _is_header_block(first_line, cand_norm)
                ):
                    lines.pop(0)
                    continue
                break
        out.append(" ".join(lines))

    # Strip leading standalone metadata blocks (header | contact, dateline, "Objet : ...")
    # so `letter_fr.typ` never duplicates them while preserving normal body paragraphs.
    while len(out) > 1:
        head = out[0]
        head_low = head.casefold()
        is_objet = head_low.startswith("objet :") or head_low.startswith("objet:")
        is_dateline = bool(_FR_DATELINE_RE.fullmatch(head))
        is_header = _is_header_block(head, cand_norm)
        if is_objet or is_dateline or is_header:
            out.pop(0)
            if is_objet:
                break
            continue
        break

    sig_targets = {s.strip().casefold() for s in (candidate_name, signature) if s.strip()}
    if len(out) > 1 and sig_targets and out[-1].strip().casefold() in sig_targets:
        out.pop()
    return out


def build_letter_payload(
    *,
    candidate_name: str,
    header_lines: Sequence[str],
    recipient: str,
    dateline: str,
    subject: str,
    letter_text: str,
    signature: str = "",
    template: str | None = None,
    density: str = "standard",
) -> dict[str, Any]:
    """Build a JSON-serializable Typst cover letter payload."""
    resolved_tpl = resolve_cv_template(template) if template else DEFAULT_CV_TEMPLATE
    cand_clean = str(candidate_name or "Candidat").strip()
    sig_clean = str(signature or cand_clean).strip()
    return {
        "template": resolved_tpl,
        "density": density,
        "candidate_name": cand_clean,
        "header_lines": [str(item).strip() for item in header_lines if str(item).strip()],
        "recipient": str(recipient or "").strip(),
        "dateline": str(dateline or "").strip(),
        "subject": str(subject or "Candidature").strip(),
        "paragraphs": _split_letter_paragraphs(
            letter_text,
            candidate_name=cand_clean,
            signature=sig_clean,
        ),
        "signature": sig_clean,
    }


def compile_letter_pdf_typst(
    dest_pdf: Path,
    *,
    candidate_name: str,
    header_lines: Sequence[str],
    recipient: str,
    dateline: str,
    subject: str,
    letter_text: str,
    signature: str = "",
    template: str | None = None,
    trusted_root: Path | None = None,
) -> dict[str, Any]:
    """Compile a French cover letter PDF using Typst, themed to ``template`` and fit to 1 page."""
    tpl_path = _LETTERS_TEMPLATES_DIR / "letter_fr.typ"
    payload = build_letter_payload(
        candidate_name=candidate_name,
        header_lines=header_lines,
        recipient=recipient,
        dateline=dateline,
        subject=subject,
        letter_text=letter_text,
        signature=signature,
        template=template,
        density="standard",
    )
    resolved_tpl = str(payload["template"])
    compile_typst_pdf(
        tpl_path,
        payload,
        dest_pdf,
        root_dir=_LETTERS_TEMPLATES_DIR,
        trusted_root=trusted_root,
    )
    pages = count_pdf_pages(dest_pdf)
    used_density = "standard"
    if pages > 1:
        payload_compact = {**payload, "density": "compact"}
        compile_typst_pdf(
            tpl_path,
            payload_compact,
            dest_pdf,
            root_dir=_LETTERS_TEMPLATES_DIR,
            trusted_root=trusted_root,
        )
        pages = count_pdf_pages(dest_pdf)
        used_density = "compact"
    return {
        "pdf": str(dest_pdf),
        "pages": pages,
        "template": resolved_tpl,
        "density": used_density,
    }


__all__ = [
    "CV_TEMPLATES",
    "DEFAULT_CV_TEMPLATE",
    "build_letter_payload",
    "build_typst_cv_pdf",
    "compile_letter_pdf_typst",
    "compile_typst_pdf",
    "list_cv_templates",
    "resolve_cv_template",
]
