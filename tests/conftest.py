"""Safe zero-AI, zero-autosend defaults for all pytest runs."""

from __future__ import annotations

import os

os.environ.setdefault("DISABLE_AI", "1")
os.environ.setdefault("AI_ENABLED", "0")
os.environ.setdefault("AUTOPILOT_SEND", "0")
os.environ.setdefault("STANDALONE_CAREER_MODE", "1")
