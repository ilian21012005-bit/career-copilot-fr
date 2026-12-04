"""Pydantic schemas for AI presets, Prompt Bridge, and combined offer composition."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AiPresetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    provider: str
    base_url: str
    default_model: str
    seed_models: list[str] = Field(default_factory=list)
    free_tier: bool
    commercial_allowed: bool
    signup_url: str
    privacy_note: str
    cost_note: str


class AiPresetListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commercial_safe: bool = False
    presets: list[AiPresetSpec] = Field(default_factory=list)


class AiTestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = False
    provider: str = "none"
    model: str = ""
    models: list[str] = Field(default_factory=list)
    detail: str = ""


class AiQuickLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    url: str
    prefills: bool = False


class AiBridgeApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_reply: str = Field(min_length=20, max_length=12000)
    compile_pdf: bool = True
    cv_id: str | None = Field(default=None, max_length=48)


class AiBridgeApplyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: str
    subject: str
    letter: str
    cv_headline: str = ""
    cv_updated: bool = False
    warnings: list[str] = Field(default_factory=list)
    pdf_ready: bool = False


class OfferCopyPromptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: str
    prompt: str
    category: str
    category_label: str
    has_uploaded_cv: bool = False
    resolved_cv_id: str = ""
    resolved_cv_name: str = ""
    resolved_cv_category: str = ""
    resolved_cv_filename: str = ""
    quick_links: list[AiQuickLink] = Field(default_factory=list)


class AiEnhanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cv_id: str | None = Field(default=None, max_length=48)


class AiEnhanceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = False
    offer_id: str
    subject: str = ""
    letter: str = ""
    cv_headline: str = ""
    cv_updated: bool = False
    model_used: str = ""
    warnings: list[str] = Field(default_factory=list)
    error_code: str = ""
    detail: str = ""
