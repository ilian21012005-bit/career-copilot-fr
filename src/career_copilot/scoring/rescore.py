"""Batch re-scoring of stored SQLite offers against the active candidate profile."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from career_copilot.geo.distance import resolve_offer_location
from career_copilot.paths import PROFILE_FILENAME
from career_copilot.profile import CandidateProfileConfig, load_profile
from career_copilot.scoring.engine import evaluate
from career_copilot.scoring.models import campaign_of
from career_copilot.sources.common import NormalizedOffer, compute_posted_days
from career_copilot.store import DatabaseHandle


def _row_to_normalized_offer(row: Any) -> NormalizedOffer:
    lat_raw = row["latitude"]
    lon_raw = row["longitude"]
    return NormalizedOffer(
        id=str(row["id"]),
        url=str(row["url"] or ""),
        title=str(row["title"] or ""),
        company=str(row["company"] or ""),
        city=str(row["city"] or ""),
        department=str(row["department"] or ""),
        contract=str(row["contract"] or ""),
        posted_at=str(row["posted_at"] or ""),
        posted_days=compute_posted_days(str(row["posted_at"] or "")),
        salary=str(row["salary"] or ""),
        description=str(row["description"] or ""),
        missions=str(row["missions"] or ""),
        profile=str(row["profile"] or ""),
        benefits=str(row["benefits"] or ""),
        apply_mode=str(row["apply_mode"] or ""),
        latitude=float(lat_raw) if lat_raw is not None else None,
        longitude=float(lon_raw) if lon_raw is not None else None,
        zone=str(row["zone"] or ""),
        distance_km=float(row["distance_km"]) if row["distance_km"] is not None else None,
        location_status=str(row["location_status"] or "unknown"),
    )


def rescore_stored_offers(
    handle: DatabaseHandle,
    *,
    profile_path: Path | None = None,
    cfg: CandidateProfileConfig | None = None,
) -> dict[str, int]:
    """Re-evaluate all offers in SQLite against current contracts, zones, and availability.

    Preserves every offer's lifecycle ``status`` and ``notes``.
    """
    profile = (
        cfg
        if cfg is not None
        else load_profile(profile_path or (handle.data_dir / PROFILE_FILENAME))
    )
    handle.init()
    with handle.db() as conn:
        rows = list(conn.execute("SELECT * FROM offers"))
        updates: list[tuple[Any, ...]] = []
        eligible_count = 0
        rejected_count = 0

        for row in rows:
            offer = _row_to_normalized_offer(row)
            camp = campaign_of(offer, cfg=profile)
            zones = profile.effective_job_zones if camp == "job" else profile.zones
            default_km = float(profile.job_radius_km) if camp == "job" else 30.0
            use_zone_radii = bool(profile.job_zones) if camp == "job" else True
            resolve_offer_location(
                offer,
                zones,
                default_radius_km=default_km,
                use_zone_radii=use_zone_radii,
            )
            score_res = evaluate(offer, cfg=profile)
            if score_res.rejected:
                rejected_count += 1
            elif score_res.shortlisted:
                eligible_count += 1

            updates.append(
                (
                    score_res.value,
                    json.dumps(score_res.parts, ensure_ascii=False),
                    json.dumps(score_res.reasons, ensure_ascii=False),
                    json.dumps(score_res.gaps, ensure_ascii=False),
                    offer.latitude,
                    offer.longitude,
                    score_res.zone or "",
                    score_res.distance_km,
                    score_res.location_status or "unknown",
                    offer.id,
                )
            )

        if updates:
            conn.executemany(
                """
                UPDATE offers
                   SET score = ?, score_parts = ?, reasons = ?, gaps = ?,
                       latitude = ?, longitude = ?, zone = ?, distance_km = ?,
                       location_status = ?
                 WHERE id = ?
                """,
                updates,
            )

    return {
        "total_offers": len(rows),
        "updated_offers": len(updates),
        "eligible_offers": eligible_count,
        "rejected_offers": rejected_count,
    }


__all__ = ["rescore_stored_offers"]
