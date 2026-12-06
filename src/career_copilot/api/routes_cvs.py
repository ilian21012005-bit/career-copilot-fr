"""HTTP routes for the local `0600` uploaded multi-CV PDF vault (`stage`, `alternance`, `job`)."""

from __future__ import annotations

import base64
from typing import Any

from career_copilot.api.ai_service import get_offer_copy_prompt
from career_copilot.api.routes_offers import raise_http_error
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas_ai import OfferCopyPromptResponse
from career_copilot.api.schemas_cvs import (
    CvVaultCreateRequest,
    CvVaultDeleteResponse,
    CvVaultListResponse,
    CvVaultSlotResponse,
    CvVaultUpdateRequest,
    CvVaultUploadRequest,
    CvVaultUploadResponse,
)
from career_copilot.api.service import CareerApiService
from career_copilot.cv_vault import (
    MAX_TOTAL_CVS,
    create_uploaded_cv,
    delete_uploaded_cv,
    delete_uploaded_cv_by_id,
    get_uploaded_cv_bytes,
    get_uploaded_cv_bytes_by_id,
    list_cv_items,
    render_uploaded_cv_preview_png,
    render_uploaded_cv_preview_png_by_id,
    save_uploaded_cv,
    update_uploaded_cv,
)
from career_copilot.scoring.rescore import rescore_stored_offers


def _pdf_response(pdf_bytes: bytes, filename: str, response_cls: Any | None) -> Any:
    headers = {
        "Content-Disposition": f'inline; filename="{filename}"',
        "Cache-Control": "no-store",
    }
    if response_cls is not None:
        return response_cls(content=pdf_bytes, media_type="application/pdf", headers=headers)
    return pdf_bytes


def _register_item_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
    response_cls: Any | None,
) -> None:
    @app.patch(
        "/api/v1/cvs/item/{cv_id}",
        response_model=CvVaultSlotResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def patch_cv_vault_item(cv_id: str, payload: CvVaultUpdateRequest) -> CvVaultSlotResponse:
        try:
            updated = update_uploaded_cv(
                service.data_dir,
                cv_id,
                name=payload.name,
                category=payload.category,
                is_default=payload.is_default,
            )
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_update"
            ) from exc
        if updated is None:
            raise raise_http_error(
                http_exception_cls, status_code=404, detail="CV introuvable.", code="cv_not_found"
            )
        return CvVaultSlotResponse(**updated)

    @app.delete(
        "/api/v1/cvs/item/{cv_id}",
        response_model=CvVaultDeleteResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def delete_cv_vault_item(cv_id: str) -> CvVaultDeleteResponse:
        try:
            removed, cat = delete_uploaded_cv_by_id(service.data_dir, cv_id)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_id"
            ) from exc
        if not removed:
            raise raise_http_error(
                http_exception_cls, status_code=404, detail="CV introuvable.", code="cv_not_found"
            )
        return CvVaultDeleteResponse(ok=True, id=cv_id, category=cat, removed=True)

    @app.get(
        "/api/v1/cvs/item/{cv_id}.pdf",
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def get_cv_vault_item_pdf(cv_id: str) -> Any:
        try:
            found = get_uploaded_cv_bytes_by_id(service.data_dir, cv_id)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_id"
            ) from exc
        if found is None:
            raise raise_http_error(
                http_exception_cls,
                status_code=404,
                detail="CV PDF introuvable.",
                code="cv_not_found",
            )
        return _pdf_response(found[0], found[1], response_cls)

    @app.get(
        "/api/v1/cvs/item/{cv_id}/preview",
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def get_cv_vault_item_preview(cv_id: str) -> dict[str, Any]:
        try:
            rendered = render_uploaded_cv_preview_png_by_id(service.data_dir, cv_id)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_id"
            ) from exc
        if rendered is None:
            raise raise_http_error(
                http_exception_cls,
                status_code=404,
                detail="Aperçu indisponible pour ce CV PDF.",
                code="cv_preview_unavailable",
            )
        png_bytes, pages = rendered
        return {
            "ok": True,
            "id": cv_id,
            "pages": pages,
            "data_url": f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}",
        }


def _register_legacy_category_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
    response_cls: Any | None,
) -> None:
    @app.put(
        "/api/v1/cvs/{category}",
        response_model=CvVaultUploadResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def put_cv_vault_slot(category: str, payload: CvVaultUploadRequest) -> CvVaultUploadResponse:
        try:
            saved = save_uploaded_cv(
                service.data_dir,
                category,
                name=payload.name,
                pdf_base64=payload.pdf_base64,
                filename=payload.filename,
                auto_fill_profile=payload.auto_fill_profile,
                profile_path=service.profile_file,
            )
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_pdf"
            ) from exc
        if saved.get("profile_updated"):
            rescore_stored_offers(service.handle, profile_path=service.profile_file)
        return CvVaultUploadResponse(ok=True, **saved)

    @app.delete(
        "/api/v1/cvs/{category}",
        response_model=CvVaultDeleteResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def delete_cv_vault_slot(category: str) -> CvVaultDeleteResponse:
        try:
            removed = delete_uploaded_cv(service.data_dir, category)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_category"
            ) from exc
        return CvVaultDeleteResponse(ok=True, category=category, removed=removed)

    @app.get(
        "/api/v1/cvs/{category}.pdf",
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def get_cv_vault_pdf(category: str) -> Any:
        try:
            found = get_uploaded_cv_bytes(service.data_dir, category)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_category"
            ) from exc
        if found is None:
            raise raise_http_error(
                http_exception_cls,
                status_code=404,
                detail="Aucun CV PDF déposé pour cette catégorie.",
                code="cv_not_uploaded",
            )
        return _pdf_response(found[0], found[1], response_cls)

    @app.get(
        "/api/v1/cvs/{category}/preview",
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def get_cv_vault_preview(category: str) -> dict[str, Any]:
        try:
            rendered = render_uploaded_cv_preview_png(service.data_dir, category)
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_category"
            ) from exc
        if rendered is None:
            raise raise_http_error(
                http_exception_cls,
                status_code=404,
                detail="Aperçu indisponible pour ce CV PDF.",
                code="cv_preview_unavailable",
            )
        png_bytes, pages = rendered
        return {
            "ok": True,
            "category": category,
            "pages": pages,
            "data_url": f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}",
        }


def register_cv_vault_routes(
    app: Any,
    service: CareerApiService,
    *,
    auth_dep: list[Any],
    http_exception_cls: type[Exception],
    response_cls: Any | None = None,
) -> None:
    """Register CRUD + PDF download + PNG preview routes for uploaded master PDF CVs."""

    @app.get(
        "/api/v1/cvs",
        response_model=CvVaultListResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def get_cvs_vault() -> CvVaultListResponse:
        rows = list_cv_items(service.data_dir)
        return CvVaultListResponse(
            items=[CvVaultSlotResponse(**r) for r in rows],
            any_uploaded=bool(rows),
            max_items=MAX_TOTAL_CVS,
        )

    @app.post(
        "/api/v1/cvs",
        response_model=CvVaultUploadResponse,
        dependencies=auth_dep,
        tags=["cvs"],
    )
    def post_cv_vault_item(payload: CvVaultCreateRequest) -> CvVaultUploadResponse:
        try:
            saved = create_uploaded_cv(
                service.data_dir,
                category=payload.category,
                name=payload.name,
                is_default=payload.is_default,
                pdf_base64=payload.pdf_base64,
                filename=payload.filename,
                auto_fill_profile=payload.auto_fill_profile,
                profile_path=service.profile_file,
            )
        except ValueError as exc:
            msg = str(exc)
            code = "cv_vault_limit_reached" if "Limite atteinte" in msg else "invalid_cv_pdf"
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=msg, code=code
            ) from exc
        if saved.get("profile_updated"):
            rescore_stored_offers(service.handle, profile_path=service.profile_file)
        return CvVaultUploadResponse(ok=True, **saved)

    # Register specific `/item/{cv_id}` routes BEFORE legacy `/{category}` routes
    _register_item_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        response_cls=response_cls,
    )
    _register_legacy_category_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        response_cls=response_cls,
    )

    @app.get(
        "/api/v1/offers/{offer_id}/copy-prompt",
        response_model=OfferCopyPromptResponse,
        dependencies=auth_dep,
        tags=["ai", "offers"],
    )
    def get_offer_copy_prompt_route(
        offer_id: str,
        cv_id: str | None = None,
        category: str | None = None,
    ) -> OfferCopyPromptResponse:
        try:
            return get_offer_copy_prompt(service, offer_id, cv_id=cv_id, category=category)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc


__all__ = ["register_cv_vault_routes"]
