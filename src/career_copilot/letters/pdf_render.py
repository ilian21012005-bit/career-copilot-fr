"""Typst 1-page French cover letter PDF & PNG renderer (using bundled Source Serif/Sans fonts)."""

from __future__ import annotations

import importlib
import io
import json
import re
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from career_copilot.fs_privacy import write_private_bytes

_LETTERS_DIR = Path(__file__).resolve().parent
_LETTERS_TEMPLATES_DIR = _LETTERS_DIR / "templates"
_LETTERS_FONTS_DIR = _LETTERS_DIR / "fonts"
_TYPST_COMPILE_SEM = threading.Semaphore(2)
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_NBSP = "\u00a0"
_NNBSP = "\u202f"
_PROTECTED_SPAN_RE = re.compile(r"(?:https?://\S+|mailto:\S+|\b\d+(?:[.,:]\d+)+\b)", re.IGNORECASE)
_SEMI_HIGH_PUNCT_RE = re.compile(r"[ \t\u00a0]*([;!?»])")
_OPEN_GUILLEMET_RE = re.compile(r"«[ \t\u00a0]*")
_COLON_RE = re.compile(r"[ \t\u00a0\u202f]*:(?!\S)")
_COLON_MIDWORD_RE = re.compile(r"([A-Za-zÀ-ÖØ-öø-ÿ\)])[ \t\u00a0\u202f]*:[ \t\u00a0]+")
_SKIP_TYPO_KEYS = frozenset({"url", "email", "template", "density", "dateline"})

_FR_MONTHS_PATTERN = (
    r"janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|"
    r"septembre|octobre|novembre|d[ée]cembre"
)
_FR_DATELINE_RE = re.compile(
    rf"^(?:fait\s+le\s+|[^,]{{1,60}},\s*le\s+)\d{{1,2}}(?:er)?\s+(?:{_FR_MONTHS_PATTERN})\s+\d{{4}}\.?$",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?:\+33|0)[1-9](?:[\s.-]?\d{2}){4}")


def _normalize_fr_typography(text: str) -> str:
    raw = str(text or "")
    if not raw or not any(ch in raw for ch in (";", "!", "?", ":", "«", "»")):
        return raw
    parts: list[str] = []
    pos = 0
    for match in _PROTECTED_SPAN_RE.finditer(raw):
        if match.start() > pos:
            seg = raw[pos : match.start()]
            seg = _SEMI_HIGH_PUNCT_RE.sub(rf"{_NNBSP}\1", seg)
            seg = _OPEN_GUILLEMET_RE.sub(f"«{_NNBSP}", seg)
            seg = _COLON_MIDWORD_RE.sub(rf"\1{_NBSP}: ", seg)
            seg = _COLON_RE.sub(f"{_NBSP}:", seg)
            parts.append(seg)
        parts.append(match.group(0))
        pos = match.end()
    if pos < len(raw):
        seg = raw[pos:]
        seg = _SEMI_HIGH_PUNCT_RE.sub(rf"{_NNBSP}\1", seg)
        seg = _OPEN_GUILLEMET_RE.sub(f"«{_NNBSP}", seg)
        seg = _COLON_MIDWORD_RE.sub(rf"\1{_NBSP}: ", seg)
        seg = _COLON_RE.sub(f"{_NBSP}:", seg)
        parts.append(seg)
    return "".join(parts)


def _normalize_payload(obj: Any, *, key: str = "") -> Any:
    if key in _SKIP_TYPO_KEYS:
        return obj
    if isinstance(obj, str):
        return _normalize_fr_typography(obj)
    if isinstance(obj, list):
        return [_normalize_payload(item, key=key) for item in obj]
    if isinstance(obj, dict):
        return {k: _normalize_payload(v, key=str(k)) for k, v in obj.items()}
    return obj


def count_pdf_pages(pdf_path: Path) -> int:
    """Count pages in a PDF file using ``pypdf`` without holding an open descriptor."""
    pypdf = importlib.import_module("pypdf")
    reader = pypdf.PdfReader(io.BytesIO(pdf_path.read_bytes()))
    return len(reader.pages)


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract readable text from a PDF file using ``pypdf`` without holding an open descriptor."""
    pypdf = importlib.import_module("pypdf")
    reader = pypdf.PdfReader(io.BytesIO(pdf_path.read_bytes()))
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


def _is_header_block(text: str, cand_norm: str) -> bool:
    low = text.casefold()
    if cand_norm and low == cand_norm:
        return True
    if "|" not in text:
        return False
    return bool(
        (cand_norm and cand_norm in low) or "@" in low or _PHONE_RE.search(text) is not None
    )


_SALUTATION_SPLIT_RE = re.compile(r"^(?:madame,\s*monsieur|bonjour)\s*,?$", re.IGNORECASE)
_CLOSING_FORMULA_RE = re.compile(
    r"(?:cordialement|salutations|consid[ée]ration|respectueuses)\s*,?$",
    re.IGNORECASE,
)
_SIG_PLACEHOLDER_RE = re.compile(
    r"^\[(?:votre\s+nom|pr[ée]nom\s+nom|nom\s+pr[ée]nom|candidat_nom)\]$",
    re.IGNORECASE,
)


def _split_letter_paragraphs(
    letter_text: str,
    *,
    candidate_name: str = "",
    signature: str = "",
) -> list[str]:
    """Split letter body into clean paragraphs while stripping duplicated header/object/signature."""
    cand_norm = candidate_name.strip().casefold()
    sig_targets = {s.strip().casefold() for s in (candidate_name, signature) if s.strip()}
    raw_blocks = [blk.strip() for blk in str(letter_text or "").replace("\r\n", "\n").split("\n\n")]
    out: list[str] = []
    for blk in raw_blocks:
        lines = [line.strip() for line in blk.splitlines() if line.strip()]
        if not lines:
            continue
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
        if len(lines) >= 2 and _SALUTATION_SPLIT_RE.fullmatch(lines[0]):
            out.append(lines.pop(0))
        if len(lines) >= 2:
            tail = lines[-1].strip()
            tail_low = tail.casefold()
            if (
                (sig_targets and tail_low in sig_targets)
                or _SIG_PLACEHOLDER_RE.fullmatch(tail) is not None
            ) and _CLOSING_FORMULA_RE.search(lines[-2]):
                lines.pop()
        if lines:
            out.append(" ".join(lines))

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

    if len(out) > 1:
        tail = out[-1].strip()
        if (sig_targets and tail.casefold() in sig_targets) or _SIG_PLACEHOLDER_RE.fullmatch(tail):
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
    density: str = "standard",
) -> dict[str, Any]:
    """Build a JSON-serializable Typst payload for ``letter_fr.typ``."""
    cand_clean = str(candidate_name or "Candidat").strip()
    sig_clean = str(signature or cand_clean).strip()
    return {
        "template": "classique_fr",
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


def _typst_compile_letter(
    payload: dict[str, Any],
    *,
    fmt: str = "pdf",
    ppi: float | None = None,
) -> Any:
    try:
        typst = importlib.import_module("typst")
    except ImportError as exc:
        raise RuntimeError(
            "Le module Python `typst` est requis pour compiler les lettres PDF."
        ) from exc

    tpl_path = _LETTERS_TEMPLATES_DIR / "letter_fr.typ"
    normalized = _normalize_payload(payload)
    sys_inputs = {"data": json.dumps(normalized, ensure_ascii=False)}
    kwargs: dict[str, Any] = {
        "root": str(_LETTERS_TEMPLATES_DIR),
        "font_paths": [str(_LETTERS_FONTS_DIR)],
        "ignore_system_fonts": True,
        "sys_inputs": sys_inputs,
    }
    if fmt != "pdf":
        kwargs["format"] = fmt
    if ppi is not None:
        kwargs["ppi"] = ppi

    with _TYPST_COMPILE_SEM:
        return typst.compile(str(tpl_path), **kwargs)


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
    trusted_root: Path | None = None,
) -> dict[str, Any]:
    """Compile a French cover letter PDF using Typst, auto-fitting to 1 A4 page."""
    payload = build_letter_payload(
        candidate_name=candidate_name,
        header_lines=header_lines,
        recipient=recipient,
        dateline=dateline,
        subject=subject,
        letter_text=letter_text,
        signature=signature,
        density="standard",
    )
    pdf_bytes = _typst_compile_letter(payload, fmt="pdf")
    if not isinstance(pdf_bytes, (bytes, bytearray)) or not bytes(pdf_bytes).startswith(b"%PDF"):
        raise RuntimeError("La compilation Typst n'a pas produit un PDF valide.")

    pypdf = importlib.import_module("pypdf")
    final_bytes = bytes(pdf_bytes)
    pages = len(pypdf.PdfReader(io.BytesIO(final_bytes)).pages)
    used_density = "standard"
    if pages > 1:
        compact_bytes = _typst_compile_letter({**payload, "density": "compact"}, fmt="pdf")
        if isinstance(compact_bytes, (bytes, bytearray)) and bytes(compact_bytes).startswith(
            b"%PDF"
        ):
            final_bytes = bytes(compact_bytes)
            pages = len(pypdf.PdfReader(io.BytesIO(final_bytes)).pages)
            used_density = "compact"
    write_private_bytes(dest_pdf, final_bytes, trusted_root=trusted_root)
    return {"pdf": str(dest_pdf), "pages": pages, "density": used_density}


def render_letter_preview_png(
    *,
    candidate_name: str,
    header_lines: Sequence[str],
    recipient: str,
    dateline: str,
    subject: str,
    letter_text: str,
    signature: str = "",
    ppi: float = 144.0,
) -> tuple[bytes, int]:
    """Render first-page PNG of a 1-page-fitted French cover letter in memory."""
    payload = build_letter_payload(
        candidate_name=candidate_name,
        header_lines=header_lines,
        recipient=recipient,
        dateline=dateline,
        subject=subject,
        letter_text=letter_text,
        signature=signature,
        density="standard",
    )
    raw = _typst_compile_letter(payload, fmt="png", ppi=ppi)
    pages = [bytes(p) for p in (list(raw) if isinstance(raw, list) else [raw])]
    if len(pages) > 1:
        raw_c = _typst_compile_letter({**payload, "density": "compact"}, fmt="png", ppi=ppi)
        pages = [bytes(p) for p in (list(raw_c) if isinstance(raw_c, list) else [raw_c])]
    if not pages or not pages[0].startswith(_PNG_MAGIC):
        raise RuntimeError("La compilation Typst n'a pas produit un aperçu PNG valide.")
    return pages[0], len(pages)


__all__ = [
    "_split_letter_paragraphs",
    "build_letter_payload",
    "compile_letter_pdf_typst",
    "count_pdf_pages",
    "extract_pdf_text",
    "render_letter_preview_png",
]
