"""Pinned OpenCV Zoo ONNX models for local face detection (YuNet) and recognition (SFace).

Stored in `<vault>-models/webcam/`, verified by size and SHA-256 on download just like Kokoro TTS models.
"""

from __future__ import annotations

import httpx

from src.kokoro.model import KokoroModel, ModelFile

OPENCV_ZOO_COMMIT = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
MEDIA_BASE = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{OPENCV_ZOO_COMMIT}/models"

YUNET_NAME = "face_detection_yunet_2023mar.onnx"
SFACE_NAME = "face_recognition_sface_2021dec.onnx"

FACE_FILES: tuple[ModelFile, ModelFile] = (
    ModelFile(
        name=YUNET_NAME,
        size=232_589,
        sha256="8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        url=f"{MEDIA_BASE}/face_detection_yunet/{YUNET_NAME}",
    ),
    ModelFile(
        name=SFACE_NAME,
        size=38_696_353,
        sha256="0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
        url=f"{MEDIA_BASE}/face_recognition_sface/{SFACE_NAME}",
    ),
)

ALLOWED_HOSTS = (
    "github.com",
    "media.githubusercontent.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)


class WebcamModels(KokoroModel):
    """Downloads and verifies the YuNet face detector and SFace recognizer into `<vault>-models/webcam/`."""

    SUBDIR = "webcam"
    SOURCE = "webcam"

    def __init__(self, vault_root, **kwargs) -> None:
        kwargs.setdefault("files", FACE_FILES)
        super().__init__(vault_root, **kwargs)

    def allowed_url(self, url: httpx.URL) -> bool:
        return url.scheme == "https" and url.host in ALLOWED_HOSTS and not url.userinfo and url.port in (None, 443)

    @property
    def yunet_path(self):
        return self.path(YUNET_NAME)

    @property
    def sface_path(self):
        return self.path(SFACE_NAME)

    async def remove(self) -> bool:
        """Cancel any in-flight download before removing the model files."""
        await self.close()
        return await super().remove()
