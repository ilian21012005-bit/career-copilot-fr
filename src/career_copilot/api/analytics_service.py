"""Read-only quality audit, followups, and funnel analytics helpers for the API."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from career_copilot.api.schemas import InterviewPrepBrief, SetupStatusResponse
from career_copilot.api.schemas_ops import (
    AnalyticsFreshnessItem,
    AnalyticsKpis,
    AnalyticsResponse,
    AnalyticsStatusBucket,
    FollowupCandidate,
    FollowupListResponse,
    QualityIssue,
    QualityMetrics,
    QualitySummaryResponse,
)
from career_copilot.fs_privacy import ensure_private_directory, write_private_text
from career_copilot.interview import InterviewDeps, get_or_create_prep
from career_copilot.paths import last_run_state_path
from career_copilot.profile import CandidateProfileConfig
from career_copilot.store import offers as offers_store
from career_copilot.store.connection import DatabaseHandle, is_manual_channel, now_iso


def read_last_run_state(data_dir: Path) -> dict[str, Any]:
    """Read `last-run.json` safely if present and regular (non-symlink)."""
    path = last_run_state_path(data_dir)
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        try:
            dt = datetime.fromisoformat(text[:10])
        except ValueError:
            return None
    now = datetime.now().astimezone()
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=now.tzinfo)


def _age_hours(raw: str | None) -> float | None:
    parsed = _parse_iso(raw)
    if parsed is None:
        return None
    delta = (datetime.now().astimezone() - parsed).total_seconds() / 3600.0
    return round(max(0.0, delta), 2)


def _query_quality_counts(handle: DatabaseHandle) -> dict[str, int]:
    now = datetime.now().astimezone()
    cutoff_7d = (now - timedelta(days=7)).isoformat(timespec="seconds")
    cutoff_30d = (now - timedelta(days=30)).isoformat(timespec="seconds")
    with handle.db() as conn:
        offers_count = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
        apps_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM applications WHERE status != 'withdrawn'"
            ).fetchone()[0]
        )
        apps_7d = int(
            conn.execute(
                "SELECT COUNT(*) FROM applications WHERE status != 'withdrawn' AND applied_at >= ?",
                (cutoff_7d,),
            ).fetchone()[0]
        )
        sent_missing_rows = conn.execute(
            "SELECT channel FROM applications WHERE status = 'sent' "
            "AND (COALESCE(proof_kind, '') = '' OR COALESCE(proof_reference, '') = '')"
        ).fetchall()
        missing_proof = sum(
            1 for row in sent_missing_rows if not is_manual_channel(str(row[0] or ""))
        )
        dup_rows = int(
            conn.execute(
                "SELECT COUNT(*) FROM ("
                "  SELECT offer_id FROM applications "
                "  WHERE status != 'withdrawn' AND COALESCE(offer_id, '') != '' "
                "  GROUP BY offer_id HAVING COUNT(*) > 1"
                ")"
            ).fetchone()[0]
        )
        stale_offers = int(
            conn.execute(
                "SELECT COUNT(*) FROM offers "
                "WHERE status IN ('new', 'shortlist', 'prepared') AND last_seen < ?",
                (cutoff_30d,),
            ).fetchone()[0]
        )
    return {
        "offers": offers_count,
        "applications": apps_count,
        "applications_7d": apps_7d,
        "missing_proof": missing_proof,
        "dup_rows": dup_rows,
        "stale_offers": stale_offers,
    }


def build_quality_summary(handle: DatabaseHandle, data_dir: Path) -> QualitySummaryResponse:
    """Compute read-only quality metrics and issues for `GET /api/v1/quality/summary`."""
    counts = _query_quality_counts(handle)
    issues: list[QualityIssue] = []

    if counts["missing_proof"] > 0:
        issues.append(
            QualityIssue(
                kind="application_proof",
                severity="warning",
                detail=(
                    f"{counts['missing_proof']} candidature(s) non manuelle(s) "
                    "sans preuve enregistrée"
                ),
                count=counts["missing_proof"],
            )
        )
    if counts["dup_rows"] > 0:
        issues.append(
            QualityIssue(
                kind="duplicate_application",
                severity="critical",
                detail=f"{counts['dup_rows']} offre(s) avec plusieurs candidatures actives",
                count=counts["dup_rows"],
            )
        )
    if counts["stale_offers"] > 0:
        issues.append(
            QualityIssue(
                kind="stale_offers",
                severity="info",
                detail=(
                    f"{counts['stale_offers']} offre(s) active(s) non revue(s) "
                    "depuis plus de 30 jours"
                ),
                count=counts["stale_offers"],
            )
        )
    if counts["offers"] >= 10 and counts["applications_7d"] == 0:
        issues.append(
            QualityIssue(
                kind="funnel_stall_applications",
                severity="warning",
                detail="Aucune candidature enregistrée sur les 7 derniers jours",
                count=0,
            )
        )

    last_state = read_last_run_state(data_dir)
    last_summary = last_state.get("last_summary")
    lm_failed = int(last_summary.get("lm_failed") or 0) if isinstance(last_summary, dict) else 0
    if lm_failed > 0:
        issues.append(
            QualityIssue(
                kind="hellowork_lm_failure",
                severity="warning",
                detail=f"{lm_failed} lettre(s) IA en échec lors du dernier cycle",
                count=lm_failed,
            )
        )
    cycle_age = _age_hours(last_state.get("last_run_at"))
    if cycle_age is not None and cycle_age > 36.0:
        issues.append(
            QualityIssue(
                kind="hellowork_cycle_stale",
                severity="warning",
                detail=f"Dernier cycle quotidien âgé de {cycle_age:.1f} h",
                count=1,
            )
        )

    return QualitySummaryResponse(
        checked_at=now_iso(),
        metrics=QualityMetrics(
            offers=counts["offers"],
            applications=counts["applications"],
            applications_7d=counts["applications_7d"],
        ),
        issues=issues,
    )


def build_followups(
    handle: DatabaseHandle,
    *,
    due_only: bool = False,
    delay_days: int = 7,
    max_age_days: int = 45,
) -> FollowupListResponse:
    """List recent applications eligible for follow-up (`GET /api/v1/followups`)."""
    today_date = datetime.now().astimezone().date()
    threshold = max(1, int(delay_days))
    max_age = max(threshold, int(max_age_days))
    with handle.db() as conn:
        rows = conn.execute(
            """
            SELECT a.offer_id, a.company, a.title, a.applied_at,
                   COALESCE(o.url, '') AS url,
                   COALESCE(o.status, 'applied') AS offer_status,
                   (SELECT MAX(e.at) FROM events e
                     WHERE e.offer_id = a.offer_id AND e.kind = 'followup_sent') AS last_followup_at
              FROM applications a
              LEFT JOIN offers o ON o.id = a.offer_id
             WHERE a.status != 'withdrawn'
             ORDER BY a.applied_at ASC
            """
        ).fetchall()

    candidates: list[FollowupCandidate] = []
    count_due = 0
    for row in rows:
        if str(row["offer_status"]) in ("replied", "interview", "rejected", "ignored"):
            continue
        applied_raw = str(row["applied_at"] or "")
        last_fu = str(row["last_followup_at"] or "")
        if last_fu and last_fu >= applied_raw:
            continue
        applied_dt = _parse_iso(applied_raw)
        days_since = max(0, (today_date - applied_dt.date()).days) if applied_dt is not None else 0
        if days_since > max_age:
            continue
        is_due = days_since >= threshold
        if is_due:
            count_due += 1
        if due_only and not is_due:
            continue
        candidates.append(
            FollowupCandidate(
                offer_id=str(row["offer_id"] or ""),
                company=str(row["company"] or ""),
                title=str(row["title"] or ""),
                applied_date=applied_raw[:10],
                applied_at=applied_raw,
                days_since_application=days_since,
                is_due=is_due,
                url=str(row["url"] or ""),
            )
        )
    candidates.sort(key=lambda item: (not item.is_due, item.days_since_application))
    return FollowupListResponse(count_due=count_due, candidates=candidates)


def build_analytics(handle: DatabaseHandle, data_dir: Path) -> AnalyticsResponse:
    """Compute funnel KPIs and freshness without host/systemd coupling."""
    with handle.db() as conn:
        offers_total = int(conn.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
        apps_total = int(
            conn.execute(
                "SELECT COUNT(*) FROM applications WHERE status != 'withdrawn'"
            ).fetchone()[0]
        )
        reply_total = int(
            conn.execute(
                "SELECT COUNT(*) FROM applications a LEFT JOIN offers o ON o.id = a.offer_id "
                "WHERE a.status != 'withdrawn' "
                "AND (a.status IN ('replied', 'interview') OR o.status IN ('replied', 'interview'))"
            ).fetchone()[0]
        )
        kits_total = int(conn.execute("SELECT COUNT(*) FROM kits").fetchone()[0])
        status_rows = conn.execute(
            "SELECT status, COUNT(*) AS n FROM offers GROUP BY status ORDER BY n DESC"
        ).fetchall()

    last_state = read_last_run_state(data_dir)
    age = _age_hours(last_state.get("last_run_at"))
    fresh_status = "unknown" if age is None else ("fresh" if age <= 24.0 else "stale")
    status_labels = {
        "new": "Nouvelles",
        "shortlist": "Présélectionnées",
        "prepared": "Dossiers prêts",
        "applied": "Envoyées",
        "to_finish": "À finaliser",
        "replied": "Réponses",
        "interview": "Entretiens",
        "rejected": "Refusées",
        "ignored": "Ignorées",
    }
    buckets = [
        AnalyticsStatusBucket(label="Dossiers prêts", value=kits_total),
        *[
            AnalyticsStatusBucket(
                label=status_labels.get(str(r["status"] or ""), str(r["status"] or "")),
                value=int(r["n"]),
            )
            for r in status_rows
            if str(r["status"] or "") != "prepared"
        ],
    ]

    return AnalyticsResponse(
        kpis=AnalyticsKpis(
            offers_total=offers_total, applications_total=apps_total, reply_total=reply_total
        ),
        freshness=[
            AnalyticsFreshnessItem(label="Collecte auto", status=fresh_status, age_hours=age)
        ],
        application_statuses=buckets,
    )


_SETUP_CANDIDATE_FIELDS: tuple[str, ...] = (
    "name",
    "email",
    "phone",
    "level",
    "school",
    "track",
    "home",
    "mobility",
    "start",
    "end",
    "weeks",
    "period",
    "driving_license",
    "alternance_rhythm",
    "languages",
    "grammatical_gender",
    "linkedin_url",
    "github_url",
    "portfolio_url",
)


def build_setup_status(cfg: CandidateProfileConfig, data_dir: Path) -> SetupStatusResponse:
    """Serialize active candidate profile v2 into the authenticated setup status response."""
    cand = {
        field: (val.isoformat() if hasattr(val, "isoformat") else str(val or "")).strip()
        for field in _SETUP_CANDIDATE_FIELDS
        for val in (cfg.candidate.get(field),)
    }
    return SetupStatusResponse(
        configured=cfg.configured,
        schema_version=cfg.schema_version,
        workspace_label=data_dir.name or "local",
        candidate=cand,
        owned_skills=sorted(str(s) for s in cfg.owned_skills),
        facts=[str(f) for f in cfg.facts],
        experiences=[dict(e) for e in cfg.experiences],
        projects=[dict(p) for p in cfg.projects],
        educations=[dict(e) for e in cfg.educations],
        preset=cfg.preset_id,
        contracts=list(cfg.contracts),
        zone_preset=cfg.zone_preset,
        zones=[dict(z) for z in cfg.zones],
        job_zones=[dict(z) for z in cfg.job_zones],
        job_radius_km=cfg.job_radius_km,
        job_availability=dict(cfg.job_availability or {}),
        job_profile=dict(cfg.job_profile or {}),
        document_prefs=dict(cfg.document_prefs or {}),
        custom_exclude_keywords=[str(x) for x in cfg.custom_exclude_keywords],
        facts_count=len(cfg.facts),
        skills_count=len(cfg.owned_skills),
        min_score=cfg.min_score,
        daily_target=cfg.daily_target,
        daily_max=cfg.daily_max,
        load_error=cfg.load_error,
    )


def build_interview_prep_brief(
    handle: DatabaseHandle,
    data_dir: Path,
    cfg: CandidateProfileConfig,
    offer_id: str,
) -> InterviewPrepBrief | None:
    """Build or load cached interview prep using `career_copilot.interview`."""
    row = offers_store.get(handle, offer_id)
    if row is None:
        return None
    company = str(row["company"] or "l'entreprise")
    title = str(row["title"] or "le poste")
    offer_text = " ".join(
        str(row[field] or "") for field in ("title", "description", "missions", "profile")
    ).lower()
    matched_facts = [
        fact
        for fact in cfg.facts
        if any(token for token in fact.lower().split() if len(token) > 4 and token in offer_text)
    ] or list(cfg.facts[:3])
    try:
        gaps = [str(x) for x in json.loads(str(row["gaps"] or "[]"))]
    except (TypeError, ValueError):
        gaps = []

    deps = InterviewDeps(
        get_profile=lambda: cfg,
        folder=lambda: data_dir / "interviews",
        ensure_private_directory=lambda p: ensure_private_directory(p, trusted_root=data_dir),
        write_private_text=lambda p, txt: write_private_text(p, txt, trusted_root=data_dir),
    )
    target = {
        "url": str(row["url"] or f"offer://{offer_id}"),
        "title": title,
        "company": company,
        "name": company,
        "city": str(row["city"] or ""),
        "type": str(row["contract"] or ""),
        "description": str(row["description"] or row["missions"] or ""),
    }
    prep = get_or_create_prep(target, deps)
    tech_qs = list(prep.get("technical_questions") or [])
    rh_qs = list(prep.get("rh_questions") or [])
    recruiter_qs = [str(q) for q in (prep.get("questions_for_recruiter") or []) if str(q).strip()]
    prep_qs = [
        str(item.get("q") or "").strip()
        for item in [*tech_qs[:3], *rh_qs[:2]]
        if isinstance(item, dict) and str(item.get("q") or "").strip()
    ]
    fallback_qs = [
        f"Quelles seront les priorités des 30 premiers jours sur « {title} » ?",
        f"Comment l'équipe de {company} organise-t-elle l'encadrement ?",
    ]
    return InterviewPrepBrief(
        offer_id=str(row["id"]),
        company=company,
        title=title,
        contract=str(row["contract"] or ""),
        score=max(0, min(100, int(row["score"] or 0))),
        matched_facts=matched_facts[:6],
        gaps_to_address=gaps[:6],
        questions_to_prepare=prep_qs or fallback_qs,
        checklist=[
            "Relire uniquement les faits vérifiés du profil candidat (zéro invention).",
            "Préparer deux exemples STAR courts reliés aux missions annoncées.",
            "Vérifier la logistique (date, lieu/visio, interlocuteurs, disponibilité).",
        ],
        pitch_2min=str(prep.get("pitch_2min") or ""),
        technical_questions=tech_qs,
        rh_questions=rh_qs,
        questions_for_recruiter=recruiter_qs or fallback_qs,
    )
