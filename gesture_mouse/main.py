"""Gesture Mouse application entry point."""

from __future__ import annotations

import cv2

from gesture_mouse.gesture_recognizer import GestureRecognizer
from gesture_mouse.gui import GestureMouseGUI
from gesture_mouse.hand_tracker import HandTracker
from gesture_mouse.mouse_controller import MouseController
from gesture_mouse.settings import Settings
from gesture_mouse.utils import draw_hud


class GestureMouseApp:
    """Coordinates tracking, gesture recognition, mouse control, and GUI."""

    FRAME_DELAY_MS = 30
    PREVIEW_WIDTH = 640
    PREVIEW_HEIGHT = 480

    def __init__(self) -> None:
        self.settings = Settings.load()
        self.tracker: HandTracker | None = None
        self.recognizer: GestureRecognizer | None = None
        self.mouse: MouseController | None = None
        self._last_gesture_label = "Idle"

        self.gui = GestureMouseGUI(
            settings=self.settings,
            on_settings_changed=self._on_settings_changed,
            on_start=self._start_tracking,
            on_stop=self._stop_tracking,
            on_pause=self._pause_tracking,
            on_resume=self._resume_tracking,
        )
        self.gui.bind_escape(self._emergency_stop)

    def _on_settings_changed(self, settings: Settings) -> None:
        self.settings = settings
        if self.recognizer is not None:
            self.recognizer.settings = settings
        if self.tracker is not None:
            self.tracker.settings = settings
        if self.mouse is not None:
            self.mouse.update_settings(settings)
        if self.tracker is not None and self.settings.running:
            current_index = self.tracker.settings.camera_index
            if current_index != settings.camera_index:
                self.tracker.start()

    def _start_tracking(self) -> None:
        self.settings.running = True
        self.settings.paused = False
        try:
            self.tracker = HandTracker(self.settings)
            self.recognizer = GestureRecognizer(self.settings)
            self.mouse = MouseController(self.settings)
        except Exception as exc:
            self.settings.running = False
            self.tracker = None
            self.recognizer = None
            self.mouse = None
            raise RuntimeError(str(exc)) from exc

        if not self.tracker.start():
            self._stop_tracking()
            raise RuntimeError("Could not open the camera. Try another camera index.")

        self._process_frame()

    def _stop_tracking(self) -> None:
        self.settings.running = False
        self.settings.paused = False
        if self.mouse is not None:
            self.mouse.reset()
        if self.tracker is not None:
            self.tracker.close()
        self.tracker = None
        self.recognizer = None
        self.mouse = None

    def _pause_tracking(self) -> None:
        self.settings.paused = True
        if self.recognizer is not None:
            self.recognizer.reset()
        if self.mouse is not None:
            self.mouse.reset()

    def _resume_tracking(self) -> None:
        self.settings.paused = False

    def _emergency_stop(self) -> None:
        self.settings.paused = True
        if self.recognizer is not None:
            self.recognizer.reset()
        if self.mouse is not None:
            self.mouse.reset()
        self.gui.set_emergency_stop()

    def _process_frame(self) -> None:
        if not self.settings.running or self.tracker is None:
            return

        try:
            result = self.tracker.process_frame()
        except Exception as exc:
            self.gui.show_start_error(f"Tracking error: {exc}")
            self._stop_tracking()
            return

        if self.recognizer is not None and self.mouse is not None:
            if result.success and result.landmarks is not None:
                gesture_result = self.recognizer.recognize(result.landmarks)
                self.mouse.handle_gesture_result(gesture_result, result.landmarks)
                self._last_gesture_label = gesture_result.label
            else:
                self.recognizer.reset()
                self.mouse.on_tracking_lost()
                self._last_gesture_label = "Tracking Lost"
                result.status = "Tracking Lost"

        mode = "Air Mouse" if self.settings.air_mouse_enabled else "Normal"
        if self.settings.paused:
            result.status = "Paused"
            self._last_gesture_label = "EMERGENCY STOP — Press Resume"

        draw_hud(
            result.frame,
            result.fps,
            self._last_gesture_label,
            result.status,
            mode,
        )

        preview_rgb = cv2.cvtColor(result.frame, cv2.COLOR_BGR2RGB)
        self.gui.update_preview(preview_rgb, self.PREVIEW_WIDTH, self.PREVIEW_HEIGHT)
        self.gui.update_status(result.fps, self._last_gesture_label, result.status)

        self.gui.schedule(self.FRAME_DELAY_MS, self._process_frame)

    def run(self) -> None:
        """Launch the GUI."""
        try:
            self.gui.run()
        finally:
            self._stop_tracking()
            self.settings.save()


def main() -> None:
    app = GestureMouseApp()
    app.run()


if __name__ == "__main__":
    main()
