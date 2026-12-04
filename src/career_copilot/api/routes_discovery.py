"""Discovery, import, geo autocomplete, spontaneous search, letter edit, and sources routes."""

from __future__ import annotations

from typing import Any

from career_copilot.ai.client import ai_status
from career_copilot.api.ai_service import (
    apply_offer_bridge_reply,
    build_offer_bridge_prompt,
    enhance_offer_with_ai_service,
    get_ai_presets_list,
    run_ai_connection_test,
)
from career_copilot.api.discovery_service import (
    import_cv,
    import_offer,
    list_sources,
    predict_rome_metiers,
    rescore_offers,
    rgpd_export,
    rgpd_purge,
    search_cities_offline,
    search_spontaneous,
    update_offer_letter,
)
from career_copilot.api.radar import ContinuousRadar
from career_copilot.api.routes_cvs import register_cv_vault_routes
from career_copilot.api.routes_offers import raise_http_error
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas import OfferLetterResponse
from career_copilot.api.schemas_ai import (
    AiBridgeApplyRequest,
    AiBridgeApplyResponse,
    AiBridgePromptResponse,
    AiEnhanceRequest,
    AiEnhanceResponse,
    AiPresetListResponse,
    AiTestResponse,
)
from career_copilot.api.schemas_discovery import (
    AiStatusResponse,
    BookmarkletResponse,
    CitySearchResponse,
    CopilotProfileResponse,
    CvImportRequest,
    CvImportResponse,
    DiscoveredAtsResponse,
    FranceTravailTestResponse,
    OfferImportRequest,
    OfferImportResponse,
    OfferLetterUpdateRequest,
    RadarStatusResponse,
    RadarTickResponse,
    RescoreOffersResponse,
    RgpdExportResponse,
    RgpdPurgeRequest,
    RgpdPurgeResponse,
    RomeoPredictRequest,
    RomeoPredictResponse,
    RuntimeSettingsResponse,
    RuntimeSettingsUpdateRequest,
    SourceListResponse,
    SpontaneousSearchRequest,
    SpontaneousSearchResponse,
)
from career_copilot.api.service import CareerApiService
from career_copilot.api.settings_service import (
    build_offer_bookmarklet,
    get_copilot_profile,
    get_discovered_ats,
    get_runtime_settings,
    test_francetravail_connection,
    update_runtime_settings,
)


def _register_import_and_spontaneous_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
) -> None:
    @app.post(
        "/api/v1/offers/import",
        response_model=OfferImportResponse,
        status_code=201,
        dependencies=auth_dep,
        tags=["offers", "discovery"],
    )
    def post_import_offer(payload: OfferImportRequest) -> OfferImportResponse:
        try:
            return import_offer(service, payload)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.post(
        "/api/v1/profile/import-cv",
        response_model=CvImportResponse,
        dependencies=auth_dep,
        tags=["setup"],
    )
    def post_import_cv(payload: CvImportRequest) -> CvImportResponse:
        try:
            return import_cv(service, payload)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.get(
        "/api/v1/geo/cities",
        response_model=CitySearchResponse,
        dependencies=auth_dep,
        tags=["geo"],
    )
    def get_geo_cities(q: str = "", limit: int = 10) -> CitySearchResponse:
        return search_cities_offline(q, limit=limit)

    @app.post(
        "/api/v1/spontaneous/search",
        response_model=SpontaneousSearchResponse,
        dependencies=auth_dep,
        tags=["discovery"],
    )
    def post_spontaneous_search(payload: SpontaneousSearchRequest) -> SpontaneousSearchResponse:
        return search_spontaneous(service, payload)

    @app.post(
        "/api/v1/romeo/predict",
        response_model=RomeoPredictResponse,
        dependencies=auth_dep,
        tags=["discovery"],
    )
    def post_romeo_predict(payload: RomeoPredictRequest) -> RomeoPredictResponse:
        return predict_rome_metiers(service, payload)

    @app.put(
        "/api/v1/offers/{offer_id}/letter",
        response_model=OfferLetterResponse,
        dependencies=auth_dep,
        tags=["offers"],
    )
    def put_offer_letter(offer_id: str, payload: OfferLetterUpdateRequest) -> OfferLetterResponse:
        try:
            return update_offer_letter(service, offer_id, payload)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc


def _register_meta_and_rgpd_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
) -> None:
    @app.get(
        "/api/v1/sources",
        response_model=SourceListResponse,
        dependencies=auth_dep,
        tags=["discovery"],
    )
    def get_sources() -> SourceListResponse:
        return list_sources(service)

    @app.get(
        "/api/v1/ai/status",
        response_model=AiStatusResponse,
        dependencies=auth_dep,
        tags=["ai"],
    )
    def get_ai_status() -> AiStatusResponse:
        return AiStatusResponse(**ai_status(data_dir=service.data_dir))


def _register_ai_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
) -> None:
    @app.get(
        "/api/v1/ai/presets",
        response_model=AiPresetListResponse,
        dependencies=auth_dep,
        tags=["ai"],
    )
    def get_ai_presets() -> AiPresetListResponse:
        return get_ai_presets_list(service)

    @app.post(
        "/api/v1/ai/test",
        response_model=AiTestResponse,
        dependencies=auth_dep,
        tags=["ai"],
    )
    def post_ai_test() -> AiTestResponse:
        return run_ai_connection_test(service)

    @app.post(
        "/api/v1/offers/{offer_id}/ai/bridge-prompt",
        response_model=AiBridgePromptResponse,
        dependencies=auth_dep,
        tags=["ai", "offers"],
    )
    def post_offer_bridge_prompt(offer_id: str) -> AiBridgePromptResponse:
        try:
            return build_offer_bridge_prompt(service, offer_id)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.post(
        "/api/v1/offers/{offer_id}/ai/bridge-apply",
        response_model=AiBridgeApplyResponse,
        dependencies=auth_dep,
        tags=["ai", "offers"],
    )
    def post_offer_bridge_apply(
        offer_id: str, payload: AiBridgeApplyRequest
    ) -> AiBridgeApplyResponse:
        try:
            return apply_offer_bridge_reply(
                service,
                offer_id,
                payload.raw_reply,
                compile_pdf=payload.compile_pdf,
            )
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.post(
        "/api/v1/offers/{offer_id}/ai/enhance",
        response_model=AiEnhanceResponse,
        dependencies=auth_dep,
        tags=["ai", "offers"],
    )
    def post_offer_enhance(
        offer_id: str, payload: AiEnhanceRequest | None = None
    ) -> AiEnhanceResponse:
        _ = payload
        try:
            return enhance_offer_with_ai_service(service, offer_id)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.post(
        "/api/v1/offers/rescore",
        response_model=RescoreOffersResponse,
        dependencies=auth_dep,
        tags=["offers", "setup"],
    )
    def post_rescore_offers() -> RescoreOffersResponse:
        return rescore_offers(service)

    @app.get(
        "/api/v1/bookmarklet",
        response_model=BookmarkletResponse,
        dependencies=auth_dep,
        tags=["offers", "discovery"],
    )
    def get_offer_bookmarklet(origin: str = "http://127.0.0.1:8765") -> BookmarkletResponse:
        try:
            return build_offer_bookmarklet(origin)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc


def _register_runtime_and_radar_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
    radar: ContinuousRadar | None = None,
) -> None:
    active_radar = radar if radar is not None else ContinuousRadar(service)

    @app.get(
        "/api/v1/rgpd/export",
        response_model=RgpdExportResponse,
        dependencies=auth_dep,
        tags=["rgpd", "setup"],
    )
    def get_rgpd_export() -> RgpdExportResponse:
        return rgpd_export(service)

    @app.post(
        "/api/v1/rgpd/purge",
        response_model=RgpdPurgeResponse,
        dependencies=auth_dep,
        tags=["rgpd", "setup"],
    )
    def post_rgpd_purge(payload: RgpdPurgeRequest) -> RgpdPurgeResponse:
        try:
            res = rgpd_purge(service, payload)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls,
                status_code=exc.status_code,
                detail=exc.detail,
                code=exc.code,
            ) from exc
        active_radar.reset_telemetry()
        return res

    @app.get(
        "/api/v1/settings",
        response_model=RuntimeSettingsResponse,
        dependencies=auth_dep,
        tags=["setup"],
    )
    def get_settings() -> RuntimeSettingsResponse:
        return get_runtime_settings(service)

    @app.put(
        "/api/v1/settings",
        response_model=RuntimeSettingsResponse,
        dependencies=auth_dep,
        tags=["setup"],
    )
    def put_settings(payload: RuntimeSettingsUpdateRequest) -> RuntimeSettingsResponse:
        try:
            return update_runtime_settings(service, payload, radar=active_radar)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc

    @app.get(
        "/api/v1/radar/status",
        response_model=RadarStatusResponse,
        dependencies=auth_dep,
        tags=["runs", "discovery"],
    )
    def get_radar_status() -> RadarStatusResponse:
        return RadarStatusResponse(**active_radar.status())

    @app.post(
        "/api/v1/radar/tick",
        response_model=RadarTickResponse,
        dependencies=auth_dep,
        tags=["runs", "discovery"],
    )
    def post_radar_tick() -> RadarTickResponse:
        return RadarTickResponse(**active_radar.tick_now())

    @app.get(
        "/api/v1/copilot/profile",
        response_model=CopilotProfileResponse,
        dependencies=auth_dep,
        tags=["copilot", "setup"],
    )
    def get_copilot_autofill_profile() -> CopilotProfileResponse:
        return get_copilot_profile(service)

    @app.post(
        "/api/v1/sources/test-francetravail",
        response_model=FranceTravailTestResponse,
        dependencies=auth_dep,
        tags=["discovery", "setup"],
    )
    def post_test_francetravail() -> FranceTravailTestResponse:
        return test_francetravail_connection(service)

    @app.get(
        "/api/v1/sources/discovered-ats",
        response_model=DiscoveredAtsResponse,
        dependencies=auth_dep,
        tags=["discovery", "setup"],
    )
    def get_sources_discovered_ats() -> DiscoveredAtsResponse:
        return get_discovered_ats(service)


def register_discovery_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
    radar: ContinuousRadar | None = None,
    response_cls: Any | None = None,
) -> None:
    """Bind offer import, CV vault, geo search, spontaneous search, runtime settings, and radar."""
    register_cv_vault_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        response_cls=response_cls,
    )
    _register_import_and_spontaneous_routes(
        app, service, auth_dep=auth_dep, http_exception_cls=http_exception_cls
    )
    _register_meta_and_rgpd_routes(
        app, service, auth_dep=auth_dep, http_exception_cls=http_exception_cls
    )
    _register_ai_routes(app, service, auth_dep=auth_dep, http_exception_cls=http_exception_cls)
    _register_runtime_and_radar_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        radar=radar,
    )
