"""Optional BYOK (Free/Paid), zero-PII pseudonymization, and Prompt Bridge AI package."""

from career_copilot.ai.client import (
    AiCallResult,
    ai_status,
    generate_text,
    generate_text_detailed,
    list_available_models,
    polish_letter_draft,
)
from career_copilot.ai.composer import (
    build_bridge_prompt,
    build_offer_copy_prompt,
    clean_and_verify_bridge_reply,
    compose_offer_with_ai,
    parse_and_verify_bridge_reply,
)
from career_copilot.ai.connection import test_ai_connection
from career_copilot.ai.presets import get_ai_preset, list_ai_presets
from career_copilot.ai.pseudonymize import build_pseudonym_map, pseudonymize_text, rehydrate_text

__all__ = [
    "AiCallResult",
    "ai_status",
    "build_bridge_prompt",
    "build_offer_copy_prompt",
    "build_pseudonym_map",
    "clean_and_verify_bridge_reply",
    "compose_offer_with_ai",
    "generate_text",
    "generate_text_detailed",
    "get_ai_preset",
    "list_ai_presets",
    "list_available_models",
    "parse_and_verify_bridge_reply",
    "polish_letter_draft",
    "pseudonymize_text",
    "rehydrate_text",
    "test_ai_connection",
]
