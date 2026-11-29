"""Clean access to the embedded presets catalog without `bot/` coupling."""

from __future__ import annotations

from types import ModuleType

from career_copilot.profile import presets_catalog


def get_presets_module() -> ModuleType:
    """Return the embedded ``presets_catalog`` module."""
    return presets_catalog
