"""Standalone package unit tests for career-copilot-fr."""

import os

# Starlette TestClient uses Host: testserver; keep production _DEFAULT_ALLOWED_HOSTS strict.
os.environ.setdefault("CAREER_COPILOT_ALLOWED_HOSTS", "testserver")
