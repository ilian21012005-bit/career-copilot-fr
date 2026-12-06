"""SQL filter builder, FTS5 BM25 query sanitization, and paginated offer search."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from career_copilot.store.connection import DatabaseHandle

_ALTERNANCE_TOKENS: tuple[str, ...] = (
    "alternance",
    "alternant",
    "apprentissage",
    "apprenti",
    "professionnalisation",
    "contrat pro",
)
_SIMPLE_WORD_RE = re.compile(r"^\w+$")


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def fts_match_expression(raw: str) -> str | None:
    """Convert raw user search text into a safe FTS5 MATCH expression."""
    tokens: list[str] = []
    for part in raw.strip().split():
        cleaned = part.strip('"').strip()
        if not cleaned or not any(ch.isalnum() for ch in cleaned):
            continue
        escaped = cleaned.replace('"', '""')
        if _SIMPLE_WORD_RE.fullmatch(escaped):
            tokens.append(f'"{escaped}"*')
        else:
            tokens.append(f'"{escaped}"')
    return " AND ".join(tokens) if tokens else None


def _add_track_clause(clauses: list[str], params: list[Any], track: str | None) -> None:
    if not track or track.lower() in ("all", ""):
        return
    wanted = track.lower()
    blob = "LOWER(COALESCE(offers.contract, '') || ' ' || COALESCE(offers.title, ''))"
    contract_low = "LOWER(COALESCE(offers.contract, ''))"
    alt_cond = " OR ".join(f"{blob} LIKE ?" for _ in _ALTERNANCE_TOKENS)
    alt_params = [f"%{tok}%" for tok in _ALTERNANCE_TOKENS]
    if wanted == "alternance":
        clauses.append(f"({alt_cond})")
        params.extend(alt_params)
    elif wanted == "stage":
        clauses.append(
            f"NOT ({alt_cond}) AND {contract_low} NOT LIKE '%job%' "
            f"AND ({blob} LIKE '%stage%' OR {blob} LIKE '%stagiaire%' "
            f"OR {blob} LIKE '%internship%' OR (' ' || {blob} || ' ') LIKE '% intern %')"
        )
        params.extend(alt_params)
    elif wanted == "job":
        clauses.append(
            f"NOT ({alt_cond}) AND ({contract_low} LIKE '%job%' "
            f"OR ({blob} NOT LIKE '%stage%' AND {blob} NOT LIKE '%stagiaire%' "
            f"AND {blob} NOT LIKE '%internship%' AND (' ' || {blob} || ' ') NOT LIKE '% intern %'))"
        )
        params.extend(alt_params)


def _build_offer_filters(
    *,
    status: str | None = None,
    min_score: int = 0,
    zone: str | None = None,
    location: str | None = None,
    eligible: bool = False,
    require_kit: bool = False,
    exclude_capabilities: tuple[str, ...] = (),
    after: tuple[int, str, str] | None = None,
    track: str | None = None,
    company: str | None = None,
    exact_company: bool = False,
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = ["offers.score >= ?"]
    params: list[Any] = [min_score]
    if status is not None and status != "":
        statuses = [s.strip() for s in status.split(",") if s.strip()]
        if not statuses:
            clauses.append("1 = 0")
        elif len(statuses) == 1:
            clauses.append("LOWER(offers.status) = LOWER(?)")
            params.append(statuses[0])
        else:
            placeholders = ", ".join("LOWER(?)" for _ in statuses)
            clauses.append(f"LOWER(offers.status) IN ({placeholders})")
            params.extend(statuses)
    if zone == "à vérifier":
        clauses.append("COALESCE(offers.location_status, 'unknown') = 'unknown'")
    elif zone == "hors zone":
        clauses.append("COALESCE(offers.location_status, 'unknown') NOT IN ('in_zone', 'unknown')")
    elif zone:
        clauses.append("offers.zone = ? AND offers.location_status = 'in_zone'")
        params.append(zone)
    if location:
        clauses.append("offers.location_status = ?")
        params.append(location)
    if eligible:
        clauses.append(
            "offers.status IN ('new', 'shortlist', 'prepared') "
            "AND offers.score > 20 "
            "AND NOT EXISTS (SELECT 1 FROM applications a "
            "WHERE a.offer_id = offers.id AND a.status != 'withdrawn') "
            "AND NOT EXISTS (SELECT 1 FROM email_submission_claims c WHERE c.offer_id = offers.id)"
        )
        if not location and not zone:
            clauses.append("COALESCE(offers.location_status, 'unknown') = 'in_zone'")
    if require_kit:
        clauses.append("EXISTS (SELECT 1 FROM kits k WHERE k.offer_id = offers.id)")
    if exclude_capabilities:
        placeholders = ",".join("?" for _ in exclude_capabilities)
        clauses.append(f"COALESCE(offers.apply_capability, '') NOT IN ({placeholders})")
        params.extend(exclude_capabilities)
    _add_track_clause(clauses, params, track)
    if company:
        needle = company.strip().lower()
        if exact_company:
            clauses.append("LOWER(TRIM(COALESCE(offers.company, ''))) = ?")
            params.append(needle)
        else:
            clauses.append("LOWER(COALESCE(offers.company, '')) LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(needle)}%")
    if after is not None:
        clauses.append("(offers.score, offers.first_seen, offers.id) < (?, ?, ?)")
        params.extend(after)
    return clauses, params


_ORDER_CLAUSES: dict[str, str] = {
    "priority": (
        "CASE COALESCE(offers.location_status, 'unknown') "
        "WHEN 'in_zone' THEN 0 WHEN 'unknown' THEN 1 ELSE 2 END ASC, "
        "offers.score DESC, offers.first_seen DESC, offers.id DESC"
    ),
    "recent": "offers.first_seen DESC, offers.score DESC, offers.id DESC",
    "score": "offers.score DESC, offers.first_seen DESC, offers.id DESC",
}


def _order_clause(sort: str | None) -> str:
    key = (sort or "score").strip().lower()
    return _ORDER_CLAUSES.get(key, _ORDER_CLAUSES["score"])


def search_offers(
    handle: DatabaseHandle,
    *,
    status: str | None = None,
    min_score: int = 0,
    limit: int = 200,
    offset: int = 0,
    zone: str | None = None,
    location: str | None = None,
    eligible: bool = False,
    require_kit: bool = False,
    exclude_capabilities: tuple[str, ...] = (),
    after: tuple[int, str, str] | None = None,
    track: str | None = None,
    company: str | None = None,
    exact_company: bool = False,
    q: str | None = None,
    sort: str | None = None,
) -> tuple[list[sqlite3.Row], int]:
    """Filter and paginate offers in SQL, using FTS5 BM25 when `q` is provided."""
    cleaned_q = (q or "").strip()
    fts_expr = fts_match_expression(cleaned_q) if cleaned_q else None
    if fts_expr and after is not None:
        raise ValueError("after cursor is incompatible with full-text search q")
    order_sql = _order_clause(sort)
    clauses, params = _build_offer_filters(
        status=status,
        min_score=min_score,
        zone=zone,
        location=location,
        eligible=eligible,
        require_kit=require_kit,
        exclude_capabilities=exclude_capabilities,
        after=after,
        track=track,
        company=company,
        exact_company=exact_company,
    )
    bounded_limit = max(1, int(limit))
    bounded_offset = max(0, int(offset))

    def _run_like_query(conn: sqlite3.Connection) -> tuple[list[sqlite3.Row], int]:
        like_clauses = list(clauses)
        like_params = list(params)
        if cleaned_q:
            needle = f"%{_escape_like(cleaned_q.lower())}%"
            cols = ("id", "title", "company", "city", "description", "missions", "profile", "url")
            or_expr = " OR ".join(
                f"LOWER(COALESCE(offers.{c}, '')) LIKE ? ESCAPE '\\'" for c in cols
            )
            like_clauses.append(f"({or_expr})")
            like_params.extend([needle] * len(cols))
        where_sql = " AND ".join(like_clauses)
        count_sql = f"SELECT COUNT(*) AS n FROM offers WHERE {where_sql}"  # noqa: S608
        total = int(conn.execute(count_sql, like_params).fetchone()["n"])
        data_sql = (
            f"SELECT offers.* FROM offers WHERE {where_sql} "  # noqa: S608
            f"ORDER BY {order_sql} LIMIT ? OFFSET ?"
        )
        rows = list(conn.execute(data_sql, [*like_params, bounded_limit, bounded_offset]))
        return rows, total

    with handle.db() as conn:
        if fts_expr:
            fts_clauses = ["offers_fts MATCH ?", *clauses]
            fts_params: list[Any] = [fts_expr, *params]
            where_sql = " AND ".join(fts_clauses)
            from_sql = "FROM offers JOIN offers_fts ON offers_fts.rowid = offers.rowid"
            try:
                total = int(
                    conn.execute(
                        f"SELECT COUNT(*) AS n {from_sql} WHERE {where_sql}",  # noqa: S608
                        fts_params,
                    ).fetchone()["n"]
                )
                rows = list(
                    conn.execute(
                        f"SELECT offers.* {from_sql} WHERE {where_sql} "  # noqa: S608
                        "ORDER BY bm25(offers_fts, 3.0, 2.0, 1.5, 1.0, 1.0, 1.0) ASC, "
                        f"{order_sql} LIMIT ? OFFSET ?",
                        [*fts_params, bounded_limit, bounded_offset],
                    )
                )
                return rows, total
            except sqlite3.OperationalError:
                return _run_like_query(conn)
        return _run_like_query(conn)
