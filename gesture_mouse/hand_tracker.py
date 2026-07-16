"""MediaPipe hand tracking and webcam capture."""

from __future__ import annotations

import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from mediapipe.tasks.python.core import base_options as base_options_module
from mediapipe.tasks.python.vision import hand_landmarker
from mediapipe.tasks.python.vision.core import image as mp_image_module
from mediapipe.tasks.python.vision.core import vision_task_running_mode as running_mode_module

from gesture_mouse.settings import Settings
from gesture_mouse.utils import FPSCounter, draw_landmarks

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_FILENAME = "hand_landmarker.task"


@dataclass
class TrackingResult:
    """Output from a single tracking frame."""

    success: bool
    landmarks: Sequence | None
    frame: np.ndarray
    fps: float
    status: str


def _model_dirs() -> list[Path]:
    """Return candidate directories for storing the hand landmarker model."""
    package_dir = Path(__file__).resolve().parent / "models"
    config_dir = Settings.settings_path().parent
    dirs = [package_dir, config_dir]

    if getattr(sys, "frozen", False):
        bundle_dir = Path(getattr(sys, "_MEIPASS", ""))
        if bundle_dir.exists():
            dirs.insert(0, bundle_dir / "models")

    return dirs


def get_model_path() -> Path:
    """Locate or download the MediaPipe hand landmarker model."""
    for directory in _model_dirs():
        candidate = directory / MODEL_FILENAME
        if candidate.exists() and candidate.stat().st_size > 0:
            return candidate

    target_dir = Settings.settings_path().parent
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / MODEL_FILENAME

    if not target_path.exists() or target_path.stat().st_size == 0:
        try:
            urllib.request.urlretrieve(MODEL_URL, target_path)
        except OSError as exc:
            raise RuntimeError(
                "Could not download the hand tracking model. "
                "Check your internet connection and try again."
            ) from exc

    if not target_path.exists() or target_path.stat().st_size == 0:
        raise RuntimeError("Hand tracking model file is missing or empty.")

    return target_path


def enumerate_cameras(max_index: int = 6) -> list[tuple[int, str]]:
    """Probe camera indices and return available devices."""
    available: list[tuple[int, str]] = []
    for index in range(max_index):
        capture = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if capture.isOpened():
            available.append((index, f"Camera {index}"))
            capture.release()
    if not available:
        available.append((0, "Camera 0 (default)"))
    return available


class HandTracker:
    """Wraps OpenCV capture and MediaPipe hand landmark detection."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        model_path = str(get_model_path())
        options = hand_landmarker.HandLandmarkerOptions(
            base_options=base_options_module.BaseOptions(model_asset_path=model_path),
            running_mode=running_mode_module.VisionTaskRunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.7,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        self._landmarker = hand_landmarker.HandLandmarker.create_from_options(options)
        self._fps_counter = FPSCounter()
        self._capture: cv2.VideoCapture | None = None
        self._frame_index = 0

    def start(self) -> bool:
        """Open the configured camera."""
        self.stop()
        self._capture = cv2.VideoCapture(self.settings.camera_index, cv2.CAP_DSHOW)
        if not self._capture.isOpened():
            self._capture = cv2.VideoCapture(self.settings.camera_index)
        if not self._capture.isOpened():
            return False

        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.settings.camera_width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.settings.camera_height)
        self._capture.set(cv2.CAP_PROP_FPS, 30)
        self._frame_index = 0
        return True

    def stop(self) -> None:
        """Release camera resources."""
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def process_frame(self) -> TrackingResult:
        """Capture a frame, run hand detection, and return tracking data."""
        if self._capture is None or not self._capture.isOpened():
            blank = np.zeros((self.settings.camera_height, self.settings.camera_width, 3), dtype=np.uint8)
            return TrackingResult(False, None, blank, 0.0, "Camera Not Available")

        ok, frame = self._capture.read()
        if not ok or frame is None:
            blank = np.zeros((self.settings.camera_height, self.settings.camera_width, 3), dtype=np.uint8)
            return TrackingResult(False, None, blank, 0.0, "Camera Read Failed")

        frame = cv2.flip(frame, 1)
        rgb_frame = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        mp_image = mp_image_module.Image(
            image_format=mp_image_module.ImageFormat.SRGB,
            data=rgb_frame,
        )

        self._frame_index += 1
        timestamp_ms = self._frame_index * 33
        results = self._landmarker.detect_for_video(mp_image, timestamp_ms)
        fps = self._fps_counter.tick()

        landmarks = None
        status = "Tracking Lost"
        success = False

        if results.hand_landmarks:
            hand_landmarks = results.hand_landmarks[0]
            landmarks = hand_landmarks
            success = True
            status = "Tracking"
            draw_landmarks(frame, hand_landmarks)

        return TrackingResult(success, landmarks, frame, fps, status)

    def close(self) -> None:
        """Release all resources."""
        self.stop()
        self._landmarker.close()
