"""Official external plugin discovery via Python entry_points."""

from __future__ import annotations

import logging
from importlib import metadata
from typing import Any

from career_copilot.sources.deps import SourcePlugin

LOG = logging.getLogger("career_copilot.sources.plugins")
SOURCE_ENTRY_GROUP = "career_copilot.sources"
HOOK_ENTRY_GROUP = "career_copilot.hooks"


def load_external_source_plugins() -> tuple[SourcePlugin, ...]:
    """Load validated external `SourcePlugin` instances registered under `career_copilot.sources`."""
    discovered: list[SourcePlugin] = []
    seen_ids: set[str] = set()
    try:
        entries = metadata.entry_points(group=SOURCE_ENTRY_GROUP)
    except (AttributeError, ImportError, OSError, TypeError) as exc:
        LOG.debug("Lecture entry_points sources ignorée (%s)", type(exc).__name__)
        return ()

    for ep in entries:
        try:
            loaded: Any = ep.load()
            plugin = (
                loaded() if callable(loaded) and not isinstance(loaded, SourcePlugin) else loaded
            )
            if not isinstance(plugin, SourcePlugin):
                LOG.warning("Plugin source ignoré (%s) : instance SourcePlugin requise", ep.name)
                continue
            if plugin.id in seen_ids:
                continue
            seen_ids.add(plugin.id)
            discovered.append(plugin)
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError) as exc:
            LOG.warning("Chargement du plugin source '%s' ignoré (%s)", ep.name, type(exc).__name__)
    return tuple(discovered)


def load_external_hooks() -> tuple[Any, ...]:
    """Load optional hook callbacks registered under `career_copilot.hooks`."""
    hooks: list[Any] = []
    try:
        entries = metadata.entry_points(group=HOOK_ENTRY_GROUP)
    except (AttributeError, ImportError, OSError, TypeError):
        return ()
    for ep in entries:
        try:
            hooks.append(ep.load())
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError) as exc:
            LOG.warning("Chargement du hook '%s' ignoré (%s)", ep.name, type(exc).__name__)
    return tuple(hooks)
