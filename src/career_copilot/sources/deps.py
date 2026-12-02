"""Declarative plugin contract for offer discovery connectors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SourcePlugin:
    """Declarative contract for an offer discovery connector."""

    id: str
    label: str
    commercial_safe: bool
    contracts: tuple[str, ...]
    requires_credentials: bool
    legal_notice: str
    is_enabled: Callable[[dict[str, str]], bool]
    fetch_offers: Callable[[dict[str, str], str], list[dict[str, Any]]]
