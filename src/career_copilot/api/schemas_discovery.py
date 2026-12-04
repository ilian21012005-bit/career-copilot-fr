"""Pydantic v2 schemas for offer import, CV parsing, geo autocomplete, spontaneous search, and auth exchange."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class OfferImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(default="", max_length=2048)
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=140)
    city: str = Field(default="", max_length=120)
    contract: Literal["", "stage", "alternance", "job", "job_etudiant"] = ""
    text: str = Field(default="", max_length=20000)
    fetch_remote: bool = False


class OfferImportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    offer: dict[str, Any]


class CvImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_text: str = Field(default="", max_length=40000)
    pdf_base64: str = Field(default="", max_length=7_500_000)
    preset_hint: str = Field(default="", max_length=60)
    apply: bool = False


class CvImportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    applied: bool = False
    draft: dict[str, Any]


class CitySuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    department: str = ""
    postal_code: str = ""
    insee: str = ""
    lat: float
    lon: float
    label: str


class CitySearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    items: list[CitySuggestion] = Field(default_factory=list)


class SpontaneousSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(default="", max_length=120)
    city: str = Field(default="", max_length=120)
    department: str = Field(default="", max_length=4)
    postal_code: str = Field(default="", max_length=10)
    naf_code: str = Field(default="", max_length=10)
    include_lba: bool = True
    include_lbb: bool = True
    pme_only: bool = False
    degree_level: Literal["bac3_5", "bac2", "cap_bac"] = "bac3_5"
    contract: Literal["stage", "alternance", "job_etudiant"] = "alternance"
    limit: int = Field(default=15, ge=1, le=25)


class SpontaneousCompany(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str
    siren: str = ""
    siret: str = ""
    name: str
    naf: str = ""
    city: str = ""
    department: str = ""
    postal_code: str = ""
    address: str = ""
    employees_label: str = ""
    lat: float | None = None
    lon: float | None = None
    is_pme: bool = True
    aid_amount_eur: int = 2000
    net_aid_eur: int = 1250
    hiring_potential: float | None = None
    annuaire_url: str = ""
    website_search_url: str = ""
    linkedin_search_url: str = ""
    contact_script: str = ""
    alternance_pitch: str = ""
    attribution: str = ""


class SpontaneousSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    commercial_safe: bool = False
    items: list[SpontaneousCompany] = Field(default_factory=list)


class OfferLetterUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = Field(default=None, max_length=300)
    letter: str = Field(min_length=20, max_length=20000)


class SourcePluginStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    commercial_safe: bool
    contracts: list[str]
    requires_credentials: bool
    legal_notice: str
    enabled: bool
    blocked_by_commercial_mode: bool


class SourceListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commercial_safe: bool
    items: list[SourcePluginStatus] = Field(default_factory=list)


class AuthExchangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=16, max_length=256)


class AuthExchangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str


class CvVaultSlotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    label: str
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


class CvVaultUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pdf_base64: str = Field(min_length=20, max_length=7_200_000)
    filename: str = Field(default="", max_length=160)
    auto_fill_profile: bool = True


class CvVaultUploadResponse(CvVaultSlotResponse):
    ok: bool = True
    profile_updated: bool = False


class CvVaultDeleteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    category: str
    removed: bool = False


class AiStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    provider: str
    model: str
    configured: bool
    disable_ai: bool


class RescoreOffersResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    total_offers: int = Field(ge=0)
    updated_offers: int = Field(ge=0)
    eligible_offers: int = Field(ge=0)
    rejected_offers: int = Field(ge=0)


class RgpdExportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    exported_at: str
    schema_version: int
    profile: dict[str, Any] | None = None
    offers_count: int = Field(ge=0)
    applications_count: int = Field(ge=0)
    offers: list[dict[str, Any]] = Field(default_factory=list)
    applications: list[dict[str, Any]] = Field(default_factory=list)


class RgpdPurgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal["SUPPRIMER"]


class RgpdPurgeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    removed: list[str] = Field(default_factory=list)


class BookmarkletResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    origin: str
    code: str


class RuntimeSettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radar_enabled: bool = False
    radar_interval_minutes: int = Field(default=30, ge=15, le=240)
    radar_prepare_kits: bool = False
    commercial_safe: bool = False
    ai_enabled: bool = False
    ai_preset: str = "none"
    ai_provider: Literal["none", "ollama", "openai_compat", "anthropic"] = "none"
    ai_model: str = ""
    ai_base_url: str = ""
    ai_on_radar: bool = False
    ollama_url: str = "http://127.0.0.1:11434"
    ats_boards: dict[str, str] = Field(default_factory=dict)
    ats_defaults: dict[str, str] = Field(default_factory=dict)
    has_ft_credentials: bool = False
    ft_client_id_hint: str = ""
    has_ai_api_key: bool = False


class RuntimeSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radar_enabled: bool | None = None
    radar_interval_minutes: int | None = Field(default=None, ge=15, le=240)
    radar_prepare_kits: bool | None = None
    commercial_safe: bool | None = None
    ai_enabled: bool | None = None
    ai_preset: str | None = Field(default=None, max_length=40)
    ai_provider: Literal["none", "ollama", "openai_compat", "anthropic"] | None = None
    ai_model: str | None = Field(default=None, max_length=120)
    ai_base_url: str | None = Field(default=None, max_length=300)
    ai_on_radar: bool | None = None
    ollama_url: str | None = Field(default=None, max_length=240)
    ats_boards: dict[str, str] | None = None
    ft_client_id: str | None = Field(default=None, max_length=200)
    ft_client_secret: str | None = Field(default=None, max_length=256)
    clear_ft_credentials: bool = False
    ai_api_key: str | None = Field(default=None, max_length=300)
    clear_ai_api_key: bool = False


class CopilotProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    configured: bool = False
    first_name: str = ""
    last_name: str = ""
    full_name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    school: str = ""
    level: str = ""
    track: str = ""
    start: str = ""
    end: str = ""
    weeks: str = ""


class FranceTravailTestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = False
    http_status: int = 0
    sample_count: int = Field(default=0, ge=0)
    detail: str = ""


class DiscoveredAtsEmployer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    slug: str
    label: str
    offer_count: int = Field(default=0, ge=0)
    already_configured: bool = False


class DiscoveredAtsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_offers_scanned: int = Field(default=0, ge=0)
    direct_ats_offers: int = Field(default=0, ge=0)
    aggregator_offers: int = Field(default=0, ge=0)
    breakdown_by_host: dict[str, int] = Field(default_factory=dict)
    items: list[DiscoveredAtsEmployer] = Field(default_factory=list)


class RadarStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    interval_minutes: int = 30
    prepare_kits: bool = True
    thread_active: bool = False
    profile_configured: bool = False
    last_tick_at: str | None = None
    next_tick_at: str | None = None
    last_run_id: int | None = None
    last_status: str = "idle"
    last_error: str = ""


class RadarTickResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    triggered: bool
    run_id: int | None = None
    detail: str
    status: RadarStatusResponse


class RomeoPredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=140)
    context: str = Field(default="", max_length=300)
    max_results: int = Field(default=5, ge=1, le=10)


class RomeoPredictionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code_rome: str
    label: str = ""
    score: float = Field(default=0.0, ge=0.0, le=1.0)


class RomeoPredictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    source: str
    items: list[RomeoPredictionItem] = Field(default_factory=list)
