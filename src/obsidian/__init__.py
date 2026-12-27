"""Obsidian local knowledgebase integration: detection, CLI search, settings, service, and HTTP routes."""

from .client import ObsidianClient, ObsidianHit
from .detect import ObsidianStatus, ObsidianVault, detect_obsidian
from .routes import obsidian_router
from .service import ObsidianService
from .settings import ObsidianSettings

__all__ = [
    "ObsidianClient",
    "ObsidianHit",
    "ObsidianService",
    "ObsidianSettings",
    "ObsidianStatus",
    "ObsidianVault",
    "detect_obsidian",
    "obsidian_router",
]
