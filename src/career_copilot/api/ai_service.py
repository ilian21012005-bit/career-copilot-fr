"""API orchestration for AI presets, live test, 1-click offer copy prompt, and letter-only AI."""

from __future__ import annotations

from career_copilot.ai.composer import (
    build_bridge_prompt,
    build_offer_copy_prompt,
    compose_offer_with_ai,
    parse_and_verify_bridge_reply,
    test_ai_connection,
)
from career_copilot.ai.presets import list_ai_presets
from career_copilot.api.discovery_service import update_offer_letter
from career_copilot.api.kit_generator import _row_to_offer_obj
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.schemas_ai import (
    AiBridgeApplyResponse,
    AiBridgePromptResponse,
    AiEnhanceResponse,
    AiPresetListResponse,
    AiPresetSpec,
    AiQuickLink,
    AiTestResponse,
    OfferCopyPromptResponse,
)
from career_copilot.api.schemas_discovery import OfferLetterUpdateRequest
from career_copilot.api.service import CareerApiService
from career_copilot.cv_vault import (
    MIN_READABLE_CV_CHARS,
    read_cv_text_for_offer,
    resolve_cv_for_offer,
)
from career_copilot.runtime_settings import load_runtime_settings, save_runtime_settings
from career_copilot.sources.catalog import is_commercial_edition
from career_copilot.store import kits as kits_store
from career_copilot.store import offers as offers_store


def _require_offer_and_draft(service: CareerApiService, offer_id: str) -> tuple[object, str, str]:
    row = offers_store.get(service.handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    offer = _row_to_offer_obj(row)
    try:
        letter_res = service.get_offer_letter(offer_id)
        current_letter = letter_res.letter
    except ApiServiceError:
        service.generate_offer_kit(offer_id, allow_ai=False)
        letter_res = service.get_offer_letter(offer_id)
        current_letter = letter_res.letter
    kit = kits_store.kit_for(service.handle, offer_id) or {}
    subject = str(kit.get("subject") or f"Candidature – {offer.title}")
    return offer, subject, current_letter


def get_ai_presets_list(service: CareerApiService) -> AiPresetListResponse:
    """Return free/paid AI provider presets filtered by commercial safety policy."""
    cfg_rt = load_runtime_settings(service.data_dir)
    commercial_safe = is_commercial_edition() or bool(cfg_rt.get("commercial_safe", False))
    raw_items = list_ai_presets(commercial_safe=commercial_safe)
    return AiPresetListResponse(
        commercial_safe=commercial_safe,
        presets=[AiPresetSpec(**item) for item in raw_items],
    )


def run_ai_connection_test(service: CareerApiService) -> AiTestResponse:
    """Run a live ping + model discovery and persist auto-selected fallback model if healthy."""
    res = test_ai_connection(data_dir=service.data_dir)
    resolved = str(res.get("model") or "").strip()
    if res.get("ok") and resolved:
        current = str(load_runtime_settings(service.data_dir).get("ai_model") or "").strip()
        if resolved != current:
            save_runtime_settings(service.data_dir, {"ai_model": resolved})
    return AiTestResponse(**res)


def get_offer_copy_prompt(service: CareerApiService, offer_id: str) -> OfferCopyPromptResponse:
    """Build a clean, zero-PII 1-click prompt with the offer text for ChatGPT/Claude/Gemini."""
    row = offers_store.get(service.handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    offer = _row_to_offer_obj(row)
    resolved_cv = resolve_cv_for_offer(service.data_dir, offer)
    data = build_offer_copy_prompt(offer, has_uploaded_cv=resolved_cv is not None)
    return OfferCopyPromptResponse(
        offer_id=offer_id,
        prompt=str(data["prompt"]),
        category=str(data["category"]),
        category_label=str(data["category_label"]),
        has_uploaded_cv=bool(data["has_uploaded_cv"]),
        resolved_cv_category=resolved_cv[0] if resolved_cv else "",
        resolved_cv_filename=resolved_cv[2] if resolved_cv else "",
        quick_links=[AiQuickLink(**link) for link in data["quick_links"]],
    )


def build_offer_bridge_prompt(service: CareerApiService, offer_id: str) -> AiBridgePromptResponse:
    """Build a zero-PII cover-letter prompt ready to paste into ChatGPT, Le Chat, Gemini, or Claude."""
    offer, _subject, current_letter = _require_offer_and_draft(service, offer_id)
    cfg = service._profile()
    cv_text = read_cv_text_for_offer(service.data_dir, offer)
    data = build_bridge_prompt(offer, cfg, current_letter, cv_text=cv_text)
    return AiBridgePromptResponse(
        offer_id=offer_id,
        prompt=str(data["prompt"]),
        masked_fields=[str(x) for x in data["masked_fields"]],
        quick_links=[AiQuickLink(**link) for link in data["quick_links"]],
    )


def apply_offer_bridge_reply(
    service: CareerApiService,
    offer_id: str,
    raw_reply: str,
    *,
    compile_pdf: bool = True,
) -> AiBridgeApplyResponse:
    """Clean, rehydrate, verify, save, and optionally compile the cover-letter PDF."""
    row = offers_store.get(service.handle, offer_id)
    if row is None:
        raise ApiServiceError(404, "Offre introuvable", code="offer_not_found")
    offer = _row_to_offer_obj(row)
    kit = kits_store.kit_for(service.handle, offer_id) or {}
    subject = str(kit.get("subject") or f"Candidature – {offer.title}")
    cfg = service._profile()
    cv_text = read_cv_text_for_offer(service.data_dir, offer)
    try:
        parsed = parse_and_verify_bridge_reply(raw_reply, offer, cfg, cv_text=cv_text)
    except ValueError as exc:
        raise ApiServiceError(400, str(exc), code="invalid_bridge_reply") from exc

    final_letter = str(parsed.get("letter") or "").strip()
    if not final_letter:
        raise ApiServiceError(400, "Lettre vide après nettoyage.", code="invalid_bridge_reply")
    updated = update_offer_letter(
        service,
        offer_id,
        OfferLetterUpdateRequest(subject=subject, letter=final_letter),
        compile_pdf=compile_pdf,
    )
    final_letter = updated.letter
    kit_after = kits_store.kit_for(service.handle, offer_id) or {}
    lp = str(kit_after.get("letter_path") or "")
    pdf_ready = bool(compile_pdf and lp.lower().endswith(".pdf"))
    return AiBridgeApplyResponse(
        offer_id=offer_id,
        subject=subject,
        letter=final_letter,
        warnings=[str(w) for w in (parsed.get("warnings") or [])],
        pdf_ready=pdf_ready,
    )


def enhance_offer_with_ai_service(
    service: CareerApiService,
    offer_id: str,
) -> AiEnhanceResponse:
    """Compose a cover letter via the active AI provider (grounded in uploaded CV text) & compile PDF."""
    offer, subject, current_letter = _require_offer_and_draft(service, offer_id)
    cfg = service._profile()
    resolved_cv = resolve_cv_for_offer(service.data_dir, offer)
    raw_cv_text = read_cv_text_for_offer(service.data_dir, offer)
    cv_readable = len(raw_cv_text.strip()) >= MIN_READABLE_CV_CHARS
    cv_text = raw_cv_text if cv_readable else ""
    extra_warnings: list[str] = []
    if resolved_cv is not None and not cv_readable:
        extra_warnings.append(
            "Le CV PDF associé est scanné (sans texte sélectionnable) : la rédaction IA s'appuie uniquement sur ton profil."
        )
    composed = compose_offer_with_ai(
        offer, cfg, current_letter, data_dir=service.data_dir, cv_text=cv_text
    )
    if not composed["ok"]:
        return AiEnhanceResponse(
            ok=False,
            offer_id=offer_id,
            subject=subject,
            letter=current_letter,
            model_used=str(composed.get("model_used") or ""),
            warnings=extra_warnings + [str(w) for w in (composed.get("warnings") or [])],
            error_code=str(composed.get("error_code") or "ai_failed"),
            detail=str(composed.get("detail") or "Génération IA impossible."),
        )

    final_letter = str(composed["letter"] or current_letter)
    if final_letter != current_letter:
        update_offer_letter(
            service,
            offer_id,
            OfferLetterUpdateRequest(subject=subject, letter=final_letter),
        )
    service.generate_offer_kit(offer_id, allow_ai=False)
    return AiEnhanceResponse(
        ok=True,
        offer_id=offer_id,
        subject=subject,
        letter=final_letter,
        model_used=str(composed.get("model_used") or ""),
        warnings=extra_warnings + [str(w) for w in (composed.get("warnings") or [])],
        error_code="",
        detail=str(composed.get("detail") or "Lettre améliorée et compilée en PDF."),
    )
