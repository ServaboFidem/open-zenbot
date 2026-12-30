"""UniFi local console integration: read-only monitoring, Protect doorbell watcher, and multi-channel alerts."""

from .routes import unifi_router
from .service import UniFiService
from .tools import UniFiTools

__all__ = ["UniFiService", "UniFiTools", "unifi_router"]
