"""Column-aware PDF text extraction for two-column student CVs (Canva, Figma, LaTeX, Typst)."""

from __future__ import annotations

import importlib
import re
from typing import Any

_SPAN_SPACE_RE = re.compile(r"\s+")


def _group_spans_to_lines(spans: list[tuple[float, float, float, str]]) -> list[str]:
    """Group `(x, y, size, text)` spans into visual reading lines (top-to-bottom, left-to-right)."""
    if not spans:
        return []
    ordered = sorted(spans, key=lambda item: (-item[1], item[0]))
    rows: list[list[tuple[float, float, float, str]]] = []
    for span in ordered:
        if rows and abs(rows[-1][0][1] - span[1]) <= 4.5:
            rows[-1].append(span)
        else:
            rows.append([span])
    lines: list[str] = []
    for row in rows:
        row.sort(key=lambda item: item[0])
        parts: list[str] = []
        prev_end: float | None = None
        for x, _y, size, text in row:
            if prev_end is not None and x - prev_end > max(0.8, size * 0.08):
                parts.append(" ")
            parts.append(text)
            prev_end = x + len(text) * max(size, 7.0) * 0.40
        clean = _SPAN_SPACE_RE.sub(" ", "".join(parts)).strip()
        if clean:
            lines.append(clean)
    return lines


def _detect_column_split(
    spans: list[tuple[float, float, float, str]],
    page_w: float,
    page_h: float,
) -> tuple[float, float] | None:
    """Return `(split_x, split_top_y)` if the page has a genuine two-column CV gutter."""
    if len(spans) < 8 or page_w < 200.0 or page_h < 200.0:
        return None
    best: tuple[float, float, float] | None = None
    margin = page_w * 0.012
    for pct in range(26, 57, 2):
        split_x = page_w * (pct / 100.0)
        left_rows: dict[int, float] = {}
        right_rows: dict[int, float] = {}
        crossings = 0
        body_count = 0
        for x, y, size, text in spans:
            if y > page_h * 0.94:
                continue
            body_count += 1
            est_end = x + len(text) * max(size, 7.0) * 0.44
            row_key = round(y / 6.0)
            if x < split_x - margin and est_end <= split_x + margin * 1.5:
                left_rows[row_key] = max(left_rows.get(row_key, y), y)
            elif x >= split_x + margin:
                right_rows[row_key] = max(right_rows.get(row_key, y), y)
            else:
                crossings += 1
        if len(left_rows) < 3 or len(right_rows) < 3 or body_count == 0:
            continue
        crossing_ratio = crossings / body_count
        if crossing_ratio > 0.22:
            continue
        shared_keys = set(left_rows) & set(right_rows)
        if shared_keys:
            top_y = max(max(left_rows[k], right_rows[k]) for k in shared_keys)
        else:
            top_y = min(max(left_rows.values()), max(right_rows.values()))
        score = min(len(left_rows), len(right_rows)) + len(shared_keys) * 0.5 - crossings * 2.0
        if best is None or score > best[0]:
            best = (score, split_x, top_y)
    if best is None:
        return None
    return best[1], best[2]


def extract_pypdf_page_text(page: Any) -> str:
    """Extract text from a ``pypdf`` page, de-interleaving two-column Canva/sidebar CVs."""
    spans: list[tuple[float, float, float, str]] = []

    def _visitor(
        text: str,
        cm: list[float],
        tm: list[float],
        _font_dict: Any,
        font_size: float,
    ) -> None:
        clean = _SPAN_SPACE_RE.sub(" ", text or "").strip()
        if not clean:
            return
        try:
            tx = float(tm[4])
            ty = float(tm[5])
            x = float(cm[0]) * tx + float(cm[2]) * ty + float(cm[4])
            y = float(cm[1]) * tx + float(cm[3]) * ty + float(cm[5])
            size = abs(float(font_size or 10.0))
        except (IndexError, TypeError, ValueError):
            return
        spans.append((x, y, size, clean))

    plain = page.extract_text(visitor_text=_visitor) or ""
    try:
        page_w = float(page.mediabox.width)
        page_h = float(page.mediabox.height)
    except (AttributeError, TypeError, ValueError):
        return plain

    split = _detect_column_split(spans, page_w, page_h)
    if split is None:
        return plain

    split_x, split_top_y = split
    header_spans = [s for s in spans if s[1] > split_top_y + 6.0]
    left_spans = [s for s in spans if s[1] <= split_top_y + 6.0 and s[0] < split_x]
    right_spans = [s for s in spans if s[1] <= split_top_y + 6.0 and s[0] >= split_x]
    ordered_lines = (
        _group_spans_to_lines(header_spans)
        + _group_spans_to_lines(left_spans)
        + _group_spans_to_lines(right_spans)
    )
    return "\n".join(ordered_lines) if ordered_lines else plain


def extract_text_via_pypdfium2(
    pdf_bytes: bytes,
    *,
    max_pages: int = 15,
    max_chars: int = 35_000,
) -> str:
    """Optional fallback via ``pypdfium2`` when ``pypdf`` returns empty text on custom fonts."""
    try:
        pdfium = importlib.import_module("pypdfium2")
    except ImportError:
        return ""
    try:
        doc = pdfium.PdfDocument(pdf_bytes)
    except (OSError, RuntimeError, ValueError, TypeError):
        return ""
    chunks: list[str] = []
    total = 0
    try:
        for idx in range(min(len(doc), max_pages)):
            page = doc[idx]
            textpage = page.get_textpage()
            piece = (textpage.get_text_range() or "").strip()
            textpage.close()
            page.close()
            if piece:
                chunks.append(piece)
                total += len(piece)
                if total >= max_chars:
                    break
    except (OSError, RuntimeError, ValueError, TypeError):
        return ""
    finally:
        doc.close()
    return "\n".join(chunks)[:max_chars].strip()
