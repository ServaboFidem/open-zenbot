"""Local face detection (YuNet) and 128-d face embedding / cosine matching (SFace) via OpenCV DNN."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.webcam.capture import WebcamError


@dataclass(frozen=True)
class DetectedFace:
    box: list[int]  # [x, y, w, h]
    score: float  # detector confidence 0..1
    embedding: list[float]  # L2-normalized 128-d vector


def l2_normalize(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(float(v) * float(v) for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(v) / norm for v in vec]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(y) * float(y) for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def match_embedding(
    embedding: Sequence[float],
    samples: Sequence[dict[str, Any]],
    threshold: float,
) -> tuple[dict[str, Any] | None, float]:
    """Compare `embedding` against stored face samples.

    Each sample dict has `person_id`, `person_name`, and `vector`. Returns `(best_match, best_score)` if
    `best_score >= threshold`, otherwise `(None, best_score)`.
    """
    best_sample: dict[str, Any] | None = None
    best_score = 0.0
    for sample in samples:
        vec = sample.get("vector")
        if not vec:
            continue
        score = cosine_similarity(embedding, vec)
        if score > best_score:
            best_score = score
            best_sample = sample
    if best_sample is not None and best_score >= threshold:
        return best_sample, round(best_score, 4)
    return None, round(best_score, 4)


class FaceEngine:
    """Thread-safe wrapper around OpenCV's YuNet detector and SFace recognizer."""

    def __init__(self, yunet_path: Path, sface_path: Path, *, score_threshold: float = 0.65) -> None:
        self.yunet_path = Path(yunet_path)
        self.sface_path = Path(sface_path)
        self.score_threshold = score_threshold
        self._lock = threading.Lock()
        self._detector: Any = None
        self._recognizer: Any = None

    def _ensure_loaded(self, width: int, height: int) -> None:
        if not self.yunet_path.is_file() or not self.sface_path.is_file():
            raise WebcamError("models_missing", "Face recognition models are not downloaded yet.")
        if self._detector is None:
            self._detector = cv2.FaceDetectorYN.create(
                str(self.yunet_path),
                "",
                (width, height),
                self.score_threshold,
                0.3,
                20,
            )
        else:
            self._detector.setInputSize((width, height))
        if self._recognizer is None:
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.sface_path), "")

    def reset(self) -> None:
        with self._lock:
            self._detector = None
            self._recognizer = None

    def detect_and_embed(self, frame: np.ndarray) -> list[DetectedFace]:
        if frame is None or frame.ndim != 3:
            raise WebcamError("invalid_image", "Expected a BGR color image.")
        h, w = frame.shape[:2]
        with self._lock:
            self._ensure_loaded(w, h)
            _, faces = self._detector.detect(frame)
            if faces is None or len(faces) == 0:
                return []
            results: list[DetectedFace] = []
            for row in faces:
                x, y, bw, bh = [int(round(float(v))) for v in row[:4]]
                score = float(row[-1])
                aligned = self._recognizer.alignCrop(frame, row)
                feat = self._recognizer.feature(aligned)
                vec = l2_normalize(feat.flatten().tolist())
                results.append(DetectedFace(
                    box=[max(0, x), max(0, y), max(1, bw), max(1, bh)],
                    score=round(score, 4),
                    embedding=vec,
                ))
            # Largest face first so single-person enrollment naturally picks the foreground face if needed
            results.sort(key=lambda f: f.box[2] * f.box[3], reverse=True)
            return results
