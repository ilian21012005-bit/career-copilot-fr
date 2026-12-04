"""Runtime settings, Co-pilot autofill profile, and ATS discovery services."""

from __future__ import annotations

from typing import Any

from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas_discovery import (
    CopilotProfileResponse,
    DiscoveredAtsResponse,
    FranceTravailTestResponse,
    RuntimeSettingsResponse,
    RuntimeSettingsUpdateRequest,
)
from career_copilot.api.service import CareerApiService
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.sources.ats_discovery import discover_ats_employers_in_store
from career_copilot.sources.catalog import load_runtime_env
from career_copilot.sources.providers import francetravail


def get_runtime_settings(service: CareerApiService) -> RuntimeSettingsResponse:
    """Return masked web runtime settings (`runtime-settings.json` + `.env` status flags)."""
    return RuntimeSettingsResponse(**load_runtime_settings(service.data_dir))


def update_runtime_settings(
    service: CareerApiService,
    payload: RuntimeSettingsUpdateRequest,
    *,
    radar: Any | None = None,
) -> RuntimeSettingsResponse:
    """Persist runtime settings (`0600`) and wake the continuous radar if active."""
    try:
        updated = save_runtime_settings(service.data_dir, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_runtime_settings") from exc
    if radar is not None:
        radar.notify_config_changed()
    return RuntimeSettingsResponse(**updated)


def get_copilot_profile(service: CareerApiService) -> CopilotProfileResponse:
    """Return strictly factual candidate fields for human-in-the-loop ATS form prefill."""
    cfg = service._profile()
    cand = dict(cfg.candidate or {})
    full_name = str(cand.get("name") or "").strip()
    parts = full_name.split(None, 1)
    first_name = parts[0] if parts else ""
    last_name = parts[1] if len(parts) > 1 else ""
    start_val = cand.get("start")
    end_val = cand.get("end")
    return CopilotProfileResponse(
        configured=bool(cfg.configured),
        first_name=first_name,
        last_name=last_name,
        full_name=full_name,
        email=str(cand.get("email") or "").strip(),
        phone=str(cand.get("phone") or "").strip(),
        city=str(cand.get("home") or "").strip(),
        linkedin_url=str(cand.get("linkedin_url") or "").strip(),
        github_url=str(cand.get("github_url") or "").strip(),
        portfolio_url=str(cand.get("portfolio_url") or "").strip(),
        school=str(cand.get("school") or "").strip(),
        level=str(cand.get("level") or "").strip(),
        track=str(cand.get("track") or "").strip(),
        start=start_val.isoformat() if hasattr(start_val, "isoformat") else str(start_val or ""),
        end=end_val.isoformat() if hasattr(end_val, "isoformat") else str(end_val or ""),
        weeks=str(cand.get("weeks") or ""),
    )


def test_francetravail_connection(service: CareerApiService) -> FranceTravailTestResponse:
    """Verify configured France Travail OAuth2 credentials cleanly without storing offers."""
    env = load_runtime_env(service.data_dir)
    cfg = service._profile()
    res = francetravail.test_connection(env, cfg)
    return FranceTravailTestResponse(**res)


def get_discovered_ats(service: CareerApiService) -> DiscoveredAtsResponse:
    """Inspect stored offer URLs to show origin hosts and auto-discovered direct ATS employers."""
    res = discover_ats_employers_in_store(service.handle, data_dir=service.data_dir)
    return DiscoveredAtsResponse(**res)
