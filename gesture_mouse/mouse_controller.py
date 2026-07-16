"""Mouse control via PyAutoGUI with smoothing and Air Mouse support."""

from __future__ import annotations

from typing import Sequence

import pyautogui

from gesture_mouse.settings import Settings
from gesture_mouse.utils import (
    INDEX_TIP,
    ExponentialSmoother,
    hand_bounding_box,
    map_to_screen,
)


class MouseController:
    """Maps hand position to system mouse events."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._smoother = ExponentialSmoother(settings.smoothing_factor)
        self._dragging = False
        self._hand_present = False
        self._scroll_accumulator = 0.0

        self._last_cursor_x = None
        self._last_cursor_y = None
        pyautogui.FAILSAFE = settings.pyautogui_failsafe
        pyautogui.PAUSE = 0

    def update_settings(self, settings: Settings) -> None:
        """Apply runtime setting changes."""
        self.settings = settings
        self._smoother.set_alpha(settings.smoothing_factor)
        pyautogui.FAILSAFE = settings.pyautogui_failsafe

    def reset(self) -> None:
        """Reset controller transient state."""
        self._smoother.reset()
        if self._dragging:
            pyautogui.mouseUp()
            self._dragging = False
        self._hand_present = False
        self._scroll_accumulator = 0.0

    def _air_mouse_multiplier(self, landmarks: Sequence) -> float:
        if not self.settings.air_mouse_enabled:
            return 1.0

        min_x, min_y, max_x, max_y = hand_bounding_box(landmarks)
        area = max((max_x - min_x) * (max_y - min_y), 0.01)
        # Smaller hand area implies farther distance from the camera.
        distance_factor = 0.12 / area
        return min(self.settings.air_mouse_sensitivity_multiplier, max(1.0, distance_factor))

    def _margin(self) -> float:
        if self.settings.air_mouse_enabled:
            return max(0.05, self.settings.tracking_region_margin * 0.5)
        return self.settings.tracking_region_margin

    def move_from_landmarks(self, landmarks: Sequence) -> None:
        """Move the cursor based on index fingertip position."""
        if self.settings.paused:
            return

        self._hand_present = True
        index = landmarks[5]
        norm_x = 1.0 - float(index.x)
        norm_y = float(index.y)

        screen_w, screen_h = pyautogui.size()
        sensitivity = self.settings.cursor_sensitivity * self._air_mouse_multiplier(landmarks)
        target_x, target_y = map_to_screen(
            norm_x,
            norm_y,
            screen_w,
            screen_h,
            sensitivity=sensitivity,
            margin=self._margin(),
        )
        smooth_x, smooth_y = self._smoother.update(float(target_x), float(target_y))
        
        self._last_cursor_x = smooth_x
        self._last_cursor_y = smooth_y
        
        pyautogui.moveTo(smooth_x, smooth_y, _pause=False)

    def on_tracking_lost(self) -> None:
        """Freeze cursor when the hand disappears."""
        self._hand_present = False
        self._smoother.reset()

    def left_click(self) -> None:
        if self.settings.paused:
            return
        if self._last_cursor_x is not None:
            pyautogui.moveTo(
            self._last_cursor_x,
            self._last_cursor_y,
            _pause=False
        )

        pyautogui.click(_pause=False)

    def double_click(self) -> None:
        if self.settings.paused:
            return
        pyautogui.doubleClick(_pause=False)

    def right_click(self) -> None:
        if self.settings.paused:
            return
        pyautogui.click(button="right", _pause=False)

    def start_drag(self) -> None:
        if self.settings.paused or not self._hand_present or self._dragging:
            return
        pyautogui.mouseDown(_pause=False)
        self._dragging = True

    def drag_move(self, landmarks: Sequence) -> None:
        if not self._dragging:
            self.start_drag()
        self.move_from_landmarks(landmarks)

    def end_drag(self) -> None:
        if not self._dragging:
            return
        pyautogui.mouseUp(_pause=False)
        self._dragging = False

    def scroll(self, amount: int) -> None:
        if self.settings.paused or amount == 0:
            return
        self._scroll_accumulator += amount
        tick = int(self._scroll_accumulator)
        if tick != 0:
            pyautogui.scroll(tick, _pause=False)
            self._scroll_accumulator -= tick

    def handle_action(self, action, landmarks: Sequence | None) -> None:
        """Dispatch a recognized gesture action to mouse behavior."""
        from gesture_mouse.gesture_recognizer import Action

        if action == Action.NONE:
            return

        if landmarks is None:
            self.on_tracking_lost()
            return

        if action == Action.MOVE:
            self.move_from_landmarks(landmarks)
        elif action == Action.LEFT_CLICK:
            # self.move_from_landmarks(landmarks)
            self.left_click()
        elif action == Action.DOUBLE_CLICK:
            self.move_from_landmarks(landmarks)
            self.double_click()
        elif action == Action.RIGHT_CLICK:
            self.move_from_landmarks(landmarks)
            self.right_click()
        elif action == Action.DRAG_START:
            self.move_from_landmarks(landmarks)
            self.start_drag()
        elif action == Action.DRAG_MOVE:
            self.drag_move(landmarks)
        elif action == Action.DRAG_END:
            self.end_drag()
        elif action == Action.SCROLL:
            self.scroll(0)

    def handle_gesture_result(self, result, landmarks: Sequence | None) -> None:
        """Execute a full gesture result including metadata."""
        from gesture_mouse.gesture_recognizer import Action

        if landmarks is None:
            self.on_tracking_lost()
            return

        if self.settings.paused:
            return

        self._hand_present = True

        if result.action == Action.SCROLL:
            amount = int(result.metadata.get("amount", 0))
            self.scroll(amount)
            return

        self.handle_action(result.action, landmarks)
