"""Local webcam capture, device enumeration, JPEG encoding, and preview annotations via OpenCV."""

from __future__ import annotations

import base64
import io
import platform
import threading
from typing import Any

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_PIXELS = 25_000_000  # refuse decompression bombs before decoding into BGR arrays


class WebcamError(Exception):
    """A webcam capture or image error. `kind`: unavailable | capture_failed | invalid_image | models_missing."""

    def __init__(self, kind: str, message: str = "") -> None:
        super().__init__(message or kind)
        self.kind = kind


def _open_capture(device_index: int) -> cv2.VideoCapture:
    """Open a local camera. On Windows, prefer DirectShow first to avoid slow MSMF startup stalls."""
    if platform.system() == "Windows":
        cap = cv2.VideoCapture(device_index, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap
        cap.release()
    return cv2.VideoCapture(device_index)


class WebcamCamera:
    """Thread-safe on-demand webcam grabber. Opens and releases per capture so the camera stays free for other apps."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def list_devices(self, max_index: int = 6) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        with self._lock:
            for idx in range(max_index):
                cap = _open_capture(idx)
                try:
                    if not cap.isOpened():
                        continue
                    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                    found.append({
                        "index": idx,
                        "name": f"Camera {idx}" + (f" ({width}x{height})" if width and height else ""),
                        "width": width,
                        "height": height,
                    })
                finally:
                    cap.release()
        return found

    def capture_frame(self, device_index: int = 0, warmup_frames: int = 2) -> np.ndarray:
        with self._lock:
            cap = _open_capture(int(device_index))
            try:
                if not cap.isOpened():
                    raise WebcamError(
                        "unavailable",
                        f"Could not open webcam at index {device_index}. Check that a camera is connected and not in use.",
                    )
                frame = None
                for _ in range(max(1, warmup_frames)):
                    ok, grabbed = cap.read()
                    if ok and grabbed is not None and grabbed.size > 0:
                        frame = grabbed
                if frame is None:
                    raise WebcamError(
                        "capture_failed",
                        f"Webcam at index {device_index} opened but did not return a frame.",
                    )
                return frame
            finally:
                cap.release()


def encode_jpeg(frame: np.ndarray, quality: int = 85) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise WebcamError("capture_failed", "Could not encode webcam frame as JPEG.")
    return buf.tobytes()


def decode_image_bytes(raw: bytes) -> np.ndarray:
    if not raw:
        raise WebcamError("invalid_image", "Empty image payload.")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            if w <= 0 or h <= 0 or (w * h) > MAX_IMAGE_PIXELS:
                raise WebcamError("invalid_image", "Uploaded image dimensions exceed the maximum allowed size.")
    except WebcamError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise WebcamError("invalid_image", "Could not decode image bytes.") from None
    arr = np.frombuffer(raw, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        raise WebcamError("invalid_image", "Could not decode image bytes.")
    return frame


def crop_face_thumbnail_b64(frame: np.ndarray, box: list[int], size: int = 128) -> str:
    """Crop a square-ish thumbnail around a face bounding box `[x, y, w, h]` and return a base64 JPEG string."""
    h_img, w_img = frame.shape[:2]
    x, y, w, h = [int(v) for v in box]
    pad_x = int(w * 0.25)
    pad_y = int(h * 0.25)
    x1 = max(0, x - pad_x)
    y1 = max(0, y - pad_y)
    x2 = min(w_img, x + w + pad_x)
    y2 = min(h_img, y + h + pad_y)
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return ""
    resized = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
    jpg = encode_jpeg(resized, quality=80)
    return base64.b64encode(jpg).decode("ascii")


def draw_annotations(frame: np.ndarray, detections: list[dict[str, Any]]) -> np.ndarray:
    """Draw bounding boxes and identity labels onto a copy of `frame`."""
    canvas = frame.copy()
    for det in detections:
        box = det.get("box")
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        x, y, w, h = [int(v) for v in box]
        matched = bool(det.get("person_id"))
        color = (72, 199, 116) if matched else (64, 179, 255)  # green for known, amber for unknown (BGR)
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
        name = str(det.get("person_name") or "Unknown")
        conf = float(det.get("confidence") or 0.0)
        label = f"{name} ({int(round(conf * 100))}%)" if matched else "Unknown"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        ly = max(th + 8, y - 6)
        cv2.rectangle(canvas, (x, ly - th - 8), (x + tw + 10, ly + 4), color, -1)
        cv2.putText(canvas, label, (x + 5, ly - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (15, 15, 15), 2, cv2.LINE_AA)
    return canvas
