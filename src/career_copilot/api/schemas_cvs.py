"""Pydantic v2 schemas for the multi-CV PDF vault."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CvVaultSlotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = ""
    category: str
    label: str
    name: str = ""
    is_default: bool = False
    uploaded: bool = False
    filename: str = ""
    size_bytes: int = 0
    pages: int = 0
    text_chars: int = 0
    text_readable: bool = False
    uploaded_at: str = ""


class CvVaultListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CvVaultSlotResponse] = Field(default_factory=list)
    any_uploaded: bool = False
    max_items: int = 20


class CvVaultUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pdf_base64: str = Field(min_length=20, max_length=7_200_000)
    filename: str = Field(default="", max_length=160)
    name: str = Field(default="", max_length=80)
    auto_fill_profile: bool = True


class CvVaultCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=2, max_length=32)
    name: str = Field(default="", max_length=80)
    is_default: bool = False
    pdf_base64: str = Field(min_length=20, max_length=7_200_000)
    filename: str = Field(default="", max_length=160)
    auto_fill_profile: bool = True


class CvVaultUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    category: str | None = Field(default=None, min_length=2, max_length=32)
    is_default: bool | None = None


class CvVaultUploadResponse(CvVaultSlotResponse):
    ok: bool = True
    profile_updated: bool = False
    extracted_draft: dict[str, Any] | None = None


class CvVaultDeleteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    id: str = ""
    category: str = ""
    removed: bool = False
