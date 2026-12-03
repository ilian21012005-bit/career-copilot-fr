"""HTTP routes for the local `0600` uploaded PDF CV vault (`stage`, `alternance`, `job`)."""

from __future__ import annotations

import base64
from typing import Any

from career_copilot.api.ai_service import get_offer_copy_prompt
from career_copilot.api.routes_offers import raise_http_error
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas_ai import OfferCopyPromptResponse
from career_copilot.api.schemas_discovery import (
    CvVaultDeleteResponse,
    CvVaultListResponse,
    CvVaultSlotResponse,
    CvVaultUploadRequest,
    CvVaultUploadResponse,
)
from career_copilot.api.service import CareerApiService
from career_copilot.cv_vault import (
    delete_uploaded_cv,
    get_uploaded_cv_bytes,
    list_uploaded_cvs,
    render_uploaded_cv_preview_png,
    save_uploaded_cv,
)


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
        rows = list_uploaded_cvs(service.data_dir)
        return CvVaultListResponse(
            items=[CvVaultSlotResponse(**r) for r in rows],
            any_uploaded=any(bool(r["uploaded"]) for r in rows),
        )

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
                pdf_base64=payload.pdf_base64,
                filename=payload.filename,
                auto_fill_profile=payload.auto_fill_profile,
                profile_path=service.profile_file,
            )
        except ValueError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=400, detail=str(exc), code="invalid_cv_pdf"
            ) from exc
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
        pdf_bytes, filename = found
        headers = {
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
        }
        if response_cls is not None:
            return response_cls(content=pdf_bytes, media_type="application/pdf", headers=headers)
        return pdf_bytes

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

    @app.get(
        "/api/v1/offers/{offer_id}/copy-prompt",
        response_model=OfferCopyPromptResponse,
        dependencies=auth_dep,
        tags=["ai", "offers"],
    )
    def get_offer_copy_prompt_route(offer_id: str) -> OfferCopyPromptResponse:
        try:
            return get_offer_copy_prompt(service, offer_id)
        except ApiServiceError as exc:
            raise raise_http_error(
                http_exception_cls, status_code=exc.status_code, detail=exc.detail, code=exc.code
            ) from exc


__all__ = ["register_cv_vault_routes"]
