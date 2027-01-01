"""Local webcam capture, YuNet/SFace facial recognition, presence tracking, and welcome-back alerts."""

from .routes import webcam_router
from .service import WebcamService
from .tools import WebcamTools

__all__ = ["WebcamService", "WebcamTools", "webcam_router"]
