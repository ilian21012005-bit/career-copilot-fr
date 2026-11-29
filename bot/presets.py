"""Backward-compatible re-export shim for ``career_copilot.profile.presets_catalog``."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from career_copilot.profile.presets_catalog import (  # noqa: E402, F401
    _PRESETS_JSON_PATH,
    CAREER_PRESETS,
    DEFAULT_PRESET_ID,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE_PRESET_ID,
    FRENCH_STUDENT_CITIES,
    MAX_RADIUS_KM,
    MIN_RADIUS_KM,
    VALID_CONTRACTS,
    ZONE_PRESETS,
    CareerPreset,
    CVTrackSpec,
    build_zone_from_city,
    get_city,
    get_preset,
    load_presets_catalog_json,
    serialize_presets_catalog,
)
