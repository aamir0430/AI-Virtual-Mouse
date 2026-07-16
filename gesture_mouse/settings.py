"""Application settings with JSON persistence."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_ENABLED_GESTURES = {
    "left_click": True,
    "double_click": True,
    "right_click": True,
    "drag": True,
    "scroll": True,
}


@dataclass
class Settings:
    """Runtime configuration for Gesture Mouse."""

    cursor_sensitivity: float = 1.0
    smoothing_factor: float = 0.35
    pinch_threshold: float = 0.05
    right_pinch_threshold: float = 0.05
    click_cooldown_ms: int = 400
    double_click_window_ms: int = 500
    scroll_sensitivity: float = 3.0
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 480
    enabled_gestures: dict[str, bool] = field(default_factory=lambda: dict(DEFAULT_ENABLED_GESTURES))
    air_mouse_enabled: bool = False
    air_mouse_sensitivity_multiplier: float = 2.0
    tracking_region_margin: float = 0.10
    paused: bool = False
    pyautogui_failsafe: bool = False
    running: bool = False

    @classmethod
    def settings_path(cls) -> Path:
        """Return the path to the persisted settings file."""
        config_dir = Path.home() / ".gesture_mouse"
        config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir / "settings.json"

    @classmethod
    def load(cls) -> Settings:
        """Load settings from disk, falling back to defaults."""
        path = cls.settings_path()
        if not path.exists():
            return cls()

        try:
            with path.open("r", encoding="utf-8") as handle:
                data: dict[str, Any] = json.load(handle)
        except (json.JSONDecodeError, OSError):
            return cls()

        enabled = data.get("enabled_gestures", DEFAULT_ENABLED_GESTURES)
        merged_enabled = {**DEFAULT_ENABLED_GESTURES, **enabled}

        return cls(
            cursor_sensitivity=float(data.get("cursor_sensitivity", 1.0)),
            smoothing_factor=float(data.get("smoothing_factor", 0.35)),
            pinch_threshold=float(data.get("pinch_threshold", 0.05)),
            right_pinch_threshold=float(data.get("right_pinch_threshold", 0.05)),
            click_cooldown_ms=int(data.get("click_cooldown_ms", 400)),
            double_click_window_ms=int(data.get("double_click_window_ms", 500)),
            scroll_sensitivity=float(data.get("scroll_sensitivity", 3.0)),
            camera_index=int(data.get("camera_index", 0)),
            camera_width=int(data.get("camera_width", 640)),
            camera_height=int(data.get("camera_height", 480)),
            enabled_gestures=merged_enabled,
            air_mouse_enabled=bool(data.get("air_mouse_enabled", False)),
            air_mouse_sensitivity_multiplier=float(data.get("air_mouse_sensitivity_multiplier", 2.0)),
            tracking_region_margin=float(data.get("tracking_region_margin", 0.10)),
            paused=bool(data.get("paused", False)),
            pyautogui_failsafe=bool(data.get("pyautogui_failsafe", False)),
            running=False,
        )

    def save(self) -> None:
        """Persist current settings to disk."""
        path = self.settings_path()
        payload = asdict(self)
        payload.pop("running", None)
        payload.pop("paused", None)

        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    def is_gesture_enabled(self, gesture: str) -> bool:
        """Check whether a gesture action is enabled."""
        return self.enabled_gestures.get(gesture, True)
