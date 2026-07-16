"""Shared math, smoothing, FPS, and drawing helpers."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Iterable, Sequence

import cv2
import numpy as np

# MediaPipe hand landmark connections for skeleton drawing.
HAND_CONNECTIONS: list[tuple[int, int]] = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (0, 9), (9, 10), (10, 11), (11, 12),
    (0, 13), (13, 14), (14, 15), (15, 16),
    (0, 17), (17, 18), (18, 19), (19, 20),
    (5, 9), (9, 13), (13, 17),
]

# Landmark indices used across modules.
WRIST = 0
THUMB_TIP = 4
INDEX_TIP = 8
INDEX_PIP = 6
MIDDLE_TIP = 12
MIDDLE_PIP = 10
RING_TIP = 16
RING_PIP = 14
PINKY_TIP = 20
PINKY_PIP = 18


@dataclass
class Point:
    """Simple 2D point."""

    x: float
    y: float


def euclidean_distance(p1: Point, p2: Point) -> float:
    """Return Euclidean distance between two points."""
    return float(np.hypot(p1.x - p2.x, p1.y - p2.y))


def landmark_to_point(landmarks: Sequence, index: int) -> Point:
    """Convert a normalized landmark to a Point."""
    landmark = landmarks[index]
    return Point(float(landmark.x), float(landmark.y))


def is_finger_extended(landmarks: Sequence, tip_idx: int, pip_idx: int, wrist_idx: int = WRIST) -> bool:
    """
    Determine whether a finger is extended.

    Uses distance from wrist to tip vs wrist to pip for rotation robustness.
    """
    wrist = landmark_to_point(landmarks, wrist_idx)
    tip = landmark_to_point(landmarks, tip_idx)
    pip = landmark_to_point(landmarks, pip_idx)
    return euclidean_distance(wrist, tip) > euclidean_distance(wrist, pip) * 1.1


def is_thumb_extended(landmarks: Sequence) -> bool:
    """Thumb extension check using horizontal spread from index MCP."""
    thumb_tip = landmark_to_point(landmarks, THUMB_TIP)
    thumb_ip = landmark_to_point(landmarks, 3)
    index_mcp = landmark_to_point(landmarks, 5)
    return euclidean_distance(thumb_tip, index_mcp) > euclidean_distance(thumb_ip, index_mcp) * 1.05


def hand_bounding_box(landmarks: Sequence) -> tuple[float, float, float, float]:
    """Return min_x, min_y, max_x, max_y for all landmarks."""
    xs = [float(lm.x) for lm in landmarks]
    ys = [float(lm.y) for lm in landmarks]
    return min(xs), min(ys), max(xs), max(ys)


def hand_scale(landmarks: Sequence) -> float:
    """Diagonal length of the hand bounding box, used to scale pinch thresholds."""
    min_x, min_y, max_x, max_y = hand_bounding_box(landmarks)
    return float(np.hypot(max_x - min_x, max_y - min_y))


def map_to_screen(
    norm_x: float,
    norm_y: float,
    screen_w: int,
    screen_h: int,
    sensitivity: float = 1.0,
    margin: float = 0.10,
) -> tuple[int, int]:
    """Map normalized camera coordinates to screen pixel coordinates."""
    clamped_x = float(np.clip(norm_x, margin, 1.0 - margin))
    clamped_y = float(np.clip(norm_y, margin, 1.0 - margin))

    mapped_x = (clamped_x - margin) / (1.0 - 2.0 * margin)
    mapped_y = (clamped_y - margin) / (1.0 - 2.0 * margin)

    center_x = screen_w / 2.0
    center_y = screen_h / 2.0
    screen_x = int(center_x + (mapped_x - 0.5) * screen_w * sensitivity)
    screen_y = int(center_y + (mapped_y - 0.5) * screen_h * sensitivity)

    screen_x = int(np.clip(screen_x, 0, screen_w - 1))
    screen_y = int(np.clip(screen_y, 0, screen_h - 1))
    return screen_x, screen_y


class ExponentialSmoother:
    """Exponential moving average smoother for cursor coordinates."""

    def __init__(self, alpha: float = 0.35) -> None:
        self.alpha = alpha
        self._x: float | None = None
        self._y: float | None = None

    def set_alpha(self, alpha: float) -> None:
        """Update smoothing factor."""
        self.alpha = float(np.clip(alpha, 0.05, 0.95))

    def reset(self) -> None:
        """Clear stored state."""
        self._x = None
        self._y = None

    def update(self, x: float, y: float) -> tuple[int, int]:
        """Apply EMA smoothing and return integer coordinates."""
        if self._x is None or self._y is None:
            self._x = x
            self._y = y
        else:
            self._x = self.alpha * x + (1.0 - self.alpha) * self._x
            self._y = self.alpha * y + (1.0 - self.alpha) * self._y
        return int(self._x), int(self._y)


class FPSCounter:
    """Rolling FPS calculator."""

    def __init__(self, window_size: int = 30) -> None:
        self._timestamps: deque[float] = deque(maxlen=window_size)

    def tick(self) -> float:
        """Record a frame and return the current FPS."""
        now = time.perf_counter()
        self._timestamps.append(now)
        if len(self._timestamps) < 2:
            return 0.0
        elapsed = self._timestamps[-1] - self._timestamps[0]
        if elapsed <= 0:
            return 0.0
        return (len(self._timestamps) - 1) / elapsed


def draw_landmarks(frame: np.ndarray, landmarks: Sequence, color: tuple[int, int, int] = (0, 255, 0)) -> None:
    """Draw hand landmarks and connections on the frame."""
    height, width = frame.shape[:2]
    points: list[tuple[int, int]] = []

    for landmark in landmarks:
        x = int(landmark.x * width)
        y = int(landmark.y * height)
        points.append((x, y))
        cv2.circle(frame, (x, y), 4, color, -1)

    for start_idx, end_idx in HAND_CONNECTIONS:
        cv2.line(frame, points[start_idx], points[end_idx], color, 2)


def draw_hud(
    frame: np.ndarray,
    fps: float,
    gesture_label: str,
    status: str,
    mode: str,
) -> None:
    """Draw HUD overlays on the camera frame."""
    height, width = frame.shape[:2]

    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (width, 70), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.45, frame, 0.55, 0, frame)

    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.putText(frame, f"Status: {status}", (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(frame, f"Mode: {mode}", (width - 180, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 2)

    label_size, _ = cv2.getTextSize(gesture_label, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
    label_x = max(10, (width - label_size[0]) // 2)
    cv2.putText(
        frame,
        gesture_label,
        (label_x, height - 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (0, 255, 128),
        2,
    )


def normalize_landmarks(landmarks: Iterable) -> list[Point]:
    """Convert an iterable of landmarks into Point objects."""
    return [Point(float(lm.x), float(lm.y)) for lm in landmarks]
