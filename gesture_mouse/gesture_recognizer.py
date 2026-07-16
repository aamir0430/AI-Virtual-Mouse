"""Gesture detection and state machine."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Sequence

from gesture_mouse.settings import Settings
from gesture_mouse.utils import (
    INDEX_PIP,
    INDEX_TIP,
    MIDDLE_PIP,
    MIDDLE_TIP,
    PINKY_PIP,
    PINKY_TIP,
    RING_PIP,
    RING_TIP,
    THUMB_TIP,
    euclidean_distance,
    hand_scale,
    is_finger_extended,
    is_thumb_extended,
    landmark_to_point,
)


class GestureState(Enum):
    """High-level recognizer states."""

    IDLE = auto()
    MOVING = auto()
    LEFT_CLICK = auto()
    RIGHT_CLICK = auto()
    DRAGGING = auto()
    SCROLLING = auto()


class Action(Enum):
    """Mouse actions produced by gesture recognition."""

    NONE = auto()
    MOVE = auto()
    LEFT_CLICK = auto()
    DOUBLE_CLICK = auto()
    RIGHT_CLICK = auto()
    DRAG_START = auto()
    DRAG_MOVE = auto()
    DRAG_END = auto()
    SCROLL = auto()


@dataclass
class GestureResult:
    """Recognizer output for one frame."""

    action: Action
    label: str
    metadata: dict[str, Any] = field(default_factory=dict)
    state: GestureState = GestureState.IDLE


class GestureRecognizer:
    """Detects gestures from hand landmarks with debouncing and cooldowns."""

    DRAG_HOLD_MS = 150
    PINCH_CLOSE_RATIO = 0.85
    PINCH_OPEN_RATIO = 1.15

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.state = GestureState.IDLE
        self._pinch_active = False
        self._right_pinch_active = False
        self._pinch_start_time = 0.0
        self._last_left_click_time = 0.0
        self._last_click_action_time = 0.0
        self._pending_single_click = False
        self._single_click_deadline = 0.0
        self._scroll_reference_y: float | None = None
        self._drag_started = False

    def reset(self) -> None:
        """Reset transient gesture state."""
        self.state = GestureState.IDLE
        self._pinch_active = False
        self._right_pinch_active = False
        self._pinch_start_time = 0.0
        self._pending_single_click = False
        self._scroll_reference_y = None
        self._drag_started = False

    def _scaled_threshold(self, base_threshold: float, landmarks: Sequence) -> float:
        scale = max(hand_scale(landmarks), 0.15)
        return base_threshold * scale

    def _pinch_distance(self, landmarks: Sequence, finger_tip: int) -> float:
        thumb = landmark_to_point(landmarks, THUMB_TIP)
        finger = landmark_to_point(landmarks, finger_tip)
        return euclidean_distance(thumb, finger)

    def _is_index_pinch(self, landmarks: Sequence, active: bool) -> bool:
        distance = self._pinch_distance(landmarks, INDEX_TIP)
        threshold = self._scaled_threshold(self.settings.pinch_threshold, landmarks)
        ratio = self.PINCH_CLOSE_RATIO if not active else self.PINCH_OPEN_RATIO
        limit = threshold if not active else threshold * ratio
        return distance < limit

    def _is_right_pinch(self, landmarks: Sequence, active: bool) -> bool:
        distance = self._pinch_distance(landmarks, MIDDLE_TIP)
        threshold = self._scaled_threshold(self.settings.right_pinch_threshold, landmarks)
        ratio = self.PINCH_CLOSE_RATIO if not active else self.PINCH_OPEN_RATIO
        limit = threshold if not active else threshold * ratio
        return distance < limit

    def _finger_states(self, landmarks: Sequence) -> dict[str, bool]:
        return {
            "thumb": is_thumb_extended(landmarks),
            "index": is_finger_extended(landmarks, INDEX_TIP, INDEX_PIP),
            "middle": is_finger_extended(landmarks, MIDDLE_TIP, MIDDLE_PIP),
            "ring": is_finger_extended(landmarks, RING_TIP, RING_PIP),
            "pinky": is_finger_extended(landmarks, PINKY_TIP, PINKY_PIP),
        }

    def _scroll_midpoint_y(self, landmarks: Sequence) -> float:
        index = landmark_to_point(landmarks, INDEX_TIP)
        middle = landmark_to_point(landmarks, MIDDLE_TIP)
        return (index.y + middle.y) / 2.0

    def _cooldown_elapsed(self, cooldown_ms: int) -> bool:
        elapsed_ms = (time.perf_counter() - self._last_click_action_time) * 1000.0
        return elapsed_ms >= cooldown_ms

    def recognize(self, landmarks: Sequence | None) -> GestureResult:
        """Recognize the gesture for the current frame."""
        if landmarks is None or self.settings.paused:
            self.reset()
            label = "Paused" if self.settings.paused else "No Hand"
            return GestureResult(Action.NONE, label, state=GestureState.IDLE)

        now = time.perf_counter()

        if self._pending_single_click and now > self._single_click_deadline:
            self._pending_single_click = False
            if self.settings.is_gesture_enabled("left_click") and self._cooldown_elapsed(
                self.settings.click_cooldown_ms
            ):
                self._last_click_action_time = now
                self.state = GestureState.LEFT_CLICK
                return GestureResult(Action.LEFT_CLICK, "Left Click", state=self.state)

        fingers = self._finger_states(landmarks)
        index_pinch = self._is_index_pinch(landmarks, self._pinch_active)
        right_pinch = self._is_right_pinch(landmarks, self._right_pinch_active)

        scroll_pose = (
            fingers["index"]
            and fingers["middle"]
            and not fingers["ring"]
            and not fingers["pinky"]
        )

        # Scroll mode takes priority when two fingers are extended.
        if scroll_pose and self.settings.is_gesture_enabled("scroll"):
            self.state = GestureState.SCROLLING
            self._pinch_active = False
            self._right_pinch_active = False
            self._drag_started = False

            midpoint_y = self._scroll_midpoint_y(landmarks)
            if self._scroll_reference_y is None:
                self._scroll_reference_y = midpoint_y
                return GestureResult(Action.NONE, "Scrolling", state=self.state)

            delta_y = midpoint_y - self._scroll_reference_y
            self._scroll_reference_y = midpoint_y
            if abs(delta_y) < 0.002:
                return GestureResult(Action.NONE, "Scrolling", state=self.state)

            scroll_amount = int(-delta_y * 400 * self.settings.scroll_sensitivity)
            if scroll_amount == 0:
                scroll_amount = -1 if delta_y > 0 else 1
            return GestureResult(
                Action.SCROLL,
                "Scrolling",
                {"amount": scroll_amount},
                state=self.state,
            )

        self._scroll_reference_y = None

        # Right click: thumb + middle pinch.
        if right_pinch and self.settings.is_gesture_enabled("right_click"):
            if not self._right_pinch_active and self._cooldown_elapsed(self.settings.click_cooldown_ms):
                self._right_pinch_active = True
                self._last_click_action_time = now
                self.state = GestureState.RIGHT_CLICK
                return GestureResult(Action.RIGHT_CLICK, "Right Click", state=self.state)
            self.state = GestureState.RIGHT_CLICK
            return GestureResult(Action.NONE, "Right Click", state=self.state)

        self._right_pinch_active = False

        # Drag: hold index pinch.
        if index_pinch and self.settings.is_gesture_enabled("drag"):
            if not self._pinch_active:
                self._pinch_active = True
                self._pinch_start_time = now
                self.state = GestureState.MOVING
                return GestureResult(Action.MOVE, "Moving Cursor", state=self.state)

            held_ms = (now - self._pinch_start_time) * 1000.0
            if held_ms >= self.DRAG_HOLD_MS:
                if not self._drag_started:
                    self._drag_started = True
                    self.state = GestureState.DRAGGING
                    return GestureResult(Action.DRAG_START, "Dragging", state=self.state)
                self.state = GestureState.DRAGGING
                return GestureResult(Action.DRAG_MOVE, "Dragging", state=self.state)

        # Release drag or detect click on pinch end.
        if self._pinch_active and not index_pinch:
            was_dragging = self._drag_started
            self._pinch_active = False
            self._drag_started = False

            if was_dragging:
                self.state = GestureState.MOVING
                return GestureResult(Action.DRAG_END, "Moving Cursor", state=self.state)

            if self.settings.is_gesture_enabled("left_click") and self._cooldown_elapsed(
                self.settings.click_cooldown_ms
            ):
                if (
                    self.settings.is_gesture_enabled("double_click")
                    and self._pending_single_click
                    and now <= self._single_click_deadline
                ):
                    self._pending_single_click = False
                    self._last_click_action_time = now
                    self.state = GestureState.LEFT_CLICK
                    return GestureResult(Action.DOUBLE_CLICK, "Double Click", state=self.state)

                if self.settings.is_gesture_enabled("double_click"):
                    self._pending_single_click = True
                    self._single_click_deadline = now + (self.settings.double_click_window_ms / 1000.0)
                    self._last_left_click_time = now
                    self.state = GestureState.MOVING
                    return GestureResult(Action.MOVE, "Moving Cursor", state=self.state)

                self._last_click_action_time = now
                self.state = GestureState.LEFT_CLICK
                return GestureResult(Action.LEFT_CLICK, "Left Click", state=self.state)

        # Default: move cursor with extended index finger.
        if fingers["index"]:
            self.state = GestureState.MOVING
            return GestureResult(Action.MOVE, "Moving Cursor", state=self.state)

        self.state = GestureState.IDLE
        return GestureResult(Action.NONE, "Idle", state=self.state)
