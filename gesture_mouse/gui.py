"""CustomTkinter settings panel and live camera preview."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk
from PIL import Image

from gesture_mouse.hand_tracker import enumerate_cameras
from gesture_mouse.settings import Settings


class GestureMouseGUI:
    """Main application window with settings and preview."""

    def __init__(
        self,
        settings: Settings,
        on_settings_changed: Callable[[Settings], None],
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        on_pause: Callable[[], None],
        on_resume: Callable[[], None],
    ) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.settings = settings
        self.on_settings_changed = on_settings_changed
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_pause = on_pause
        self.on_resume = on_resume

        self._save_job: str | None = None
        self._preview_image: ctk.CTkImage | None = None

        self.root = ctk.CTk()
        self.root.title("Gesture Mouse")
        self.root.geometry("1100x720")
        self.root.minsize(960, 640)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_layout()
        self._load_values_from_settings()

    def _build_layout(self) -> None:
        self.root.grid_columnconfigure(0, weight=3)
        self.root.grid_columnconfigure(1, weight=2)
        self.root.grid_rowconfigure(0, weight=1)

        preview_frame = ctk.CTkFrame(self.root)
        preview_frame.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        preview_frame.grid_rowconfigure(1, weight=1)
        preview_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(preview_frame, text="Camera Preview", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 8)
        )
        self.preview_label = ctk.CTkLabel(preview_frame, text="Press Start to begin tracking")
        self.preview_label.grid(row=1, column=0, padx=12, pady=12, sticky="nsew")

        status_frame = ctk.CTkFrame(preview_frame)
        status_frame.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        for idx in range(3):
            status_frame.grid_columnconfigure(idx, weight=1)

        self.fps_label = ctk.CTkLabel(status_frame, text="FPS: --")
        self.fps_label.grid(row=0, column=0, padx=8, pady=8, sticky="w")
        self.gesture_label = ctk.CTkLabel(status_frame, text="Gesture: Idle")
        self.gesture_label.grid(row=0, column=1, padx=8, pady=8)
        self.tracking_label = ctk.CTkLabel(status_frame, text="Status: Stopped")
        self.tracking_label.grid(row=0, column=2, padx=8, pady=8, sticky="e")

        settings_outer = ctk.CTkFrame(self.root)
        settings_outer.grid(row=0, column=1, padx=(0, 16), pady=16, sticky="nsew")
        settings_outer.grid_rowconfigure(1, weight=1)
        settings_outer.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(settings_outer, text="Settings", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 8)
        )

        self.settings_scroll = ctk.CTkScrollableFrame(settings_outer)
        self.settings_scroll.grid(row=1, column=0, padx=12, pady=8, sticky="nsew")
        self.settings_scroll.grid_columnconfigure(0, weight=1)

        row = 0
        self._controls: dict[str, object] = {}

        row = self._add_slider(row, "cursor_sensitivity", "Cursor Sensitivity", 0.5, 3.0)
        row = self._add_slider(row, "smoothing_factor", "Smoothing Level", 0.1, 0.9)
        row = self._add_slider(row, "pinch_threshold", "Pinch Threshold", 0.02, 0.12)
        row = self._add_slider(row, "right_pinch_threshold", "Right Pinch Threshold", 0.02, 0.12)
        row = self._add_slider(row, "scroll_sensitivity", "Scroll Sensitivity", 0.5, 8.0)
        row = self._add_slider(row, "tracking_region_margin", "Tracking Margin", 0.02, 0.25)
        row = self._add_slider(row, "air_mouse_sensitivity_multiplier", "Air Mouse Boost", 1.0, 3.0)

        ctk.CTkLabel(self.settings_scroll, text="Camera").grid(row=row, column=0, sticky="w", pady=(12, 4))
        row += 1
        self.camera_var = ctk.StringVar(value="0")
        self.camera_menu = ctk.CTkOptionMenu(self.settings_scroll, variable=self.camera_var, values=["0"])
        self.camera_menu.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        row += 1

        refresh_btn = ctk.CTkButton(self.settings_scroll, text="Refresh Cameras", command=self._refresh_cameras)
        refresh_btn.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        row += 1

        ctk.CTkLabel(self.settings_scroll, text="Enabled Gestures").grid(row=row, column=0, sticky="w", pady=(4, 4))
        row += 1
        self.gesture_vars: dict[str, ctk.BooleanVar] = {}
        for gesture, label in [
            ("left_click", "Left Click"),
            ("double_click", "Double Click"),
            ("right_click", "Right Click"),
            ("drag", "Drag and Drop"),
            ("scroll", "Scroll"),
        ]:
            var = ctk.BooleanVar(value=True)
            chk = ctk.CTkCheckBox(
                self.settings_scroll,
                text=label,
                variable=var,
                command=self._on_change,
            )
            chk.grid(row=row, column=0, sticky="w", pady=2)
            self.gesture_vars[gesture] = var
            row += 1

        self.air_mouse_var = ctk.BooleanVar(value=False)
        air_chk = ctk.CTkCheckBox(
            self.settings_scroll,
            text="Air Mouse Mode",
            variable=self.air_mouse_var,
            command=self._on_change,
        )
        air_chk.grid(row=row, column=0, sticky="w", pady=(12, 8))
        row += 1

        controls = ctk.CTkFrame(settings_outer)
        controls.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        controls.grid_columnconfigure((0, 1, 2), weight=1)

        self.start_btn = ctk.CTkButton(controls, text="Start", command=self._handle_start)
        self.start_btn.grid(row=0, column=0, padx=4, pady=8, sticky="ew")
        self.pause_btn = ctk.CTkButton(controls, text="Pause", command=self._handle_pause, state="disabled")
        self.pause_btn.grid(row=0, column=1, padx=4, pady=8, sticky="ew")
        self.stop_btn = ctk.CTkButton(controls, text="Stop", command=self._handle_stop, state="disabled")
        self.stop_btn.grid(row=0, column=2, padx=4, pady=8, sticky="ew")

        self.resume_btn = ctk.CTkButton(settings_outer, text="Resume", command=self._handle_resume, state="disabled")
        self.resume_btn.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")

        ctk.CTkLabel(
            settings_outer,
            text="Press ESC for emergency stop",
            text_color="gray70",
        ).grid(row=4, column=0, padx=12, pady=(0, 12), sticky="w")

        self._refresh_cameras()

    def _add_slider(self, row: int, key: str, label: str, min_val: float, max_val: float) -> int:
        frame = ctk.CTkFrame(self.settings_scroll, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", pady=4)
        frame.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(frame, text=label)
        title.grid(row=0, column=0, sticky="w")
        value_label = ctk.CTkLabel(frame, text="")
        value_label.grid(row=0, column=1, sticky="e")

        slider = ctk.CTkSlider(
            frame,
            from_=min_val,
            to=max_val,
            command=lambda val, k=key, vl=value_label: self._on_slider(k, val, vl),
        )
        slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))

        self._controls[key] = {"slider": slider, "label": value_label, "min": min_val, "max": max_val}
        return row + 1

    def _on_slider(self, key: str, value: float, value_label: ctk.CTkLabel) -> None:
        value_label.configure(text=f"{float(value):.2f}")
        self._on_change()

    def _load_values_from_settings(self) -> None:
        for key, control in self._controls.items():
            slider = control["slider"]
            label = control["label"]
            current = getattr(self.settings, key)
            slider.set(float(current))
            label.configure(text=f"{float(current):.2f}")

        self.camera_var.set(str(self.settings.camera_index))
        for gesture, var in self.gesture_vars.items():
            var.set(self.settings.enabled_gestures.get(gesture, True))
        self.air_mouse_var.set(self.settings.air_mouse_enabled)

    def _collect_settings(self) -> Settings:
        for key, control in self._controls.items():
            setattr(self.settings, key, float(control["slider"].get()))

        self.settings.camera_index = int(self.camera_var.get())
        for gesture, var in self.gesture_vars.items():
            self.settings.enabled_gestures[gesture] = bool(var.get())
        self.settings.air_mouse_enabled = bool(self.air_mouse_var.get())
        return self.settings

    def _on_change(self) -> None:
        self._collect_settings()
        self.on_settings_changed(self.settings)
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(500, self._save_settings)

    def _save_settings(self) -> None:
        self._save_job = None
        self.settings.save()

    def _refresh_cameras(self) -> None:
        cameras = enumerate_cameras()
        values = [str(index) for index, _ in cameras]
        self.camera_menu.configure(values=values)
        if self.camera_var.get() not in values:
            self.camera_var.set(values[0])
        self._on_change()

    def _handle_start(self) -> None:
        self._collect_settings()
        self.settings.running = True
        self.settings.paused = False
        try:
            self.on_start()
        except Exception as exc:
            self._show_start_error(str(exc))
            return
        self.start_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal")
        self.stop_btn.configure(state="normal")
        self.resume_btn.configure(state="disabled")
        self.tracking_label.configure(text="Status: Running")

    def _show_start_error(self, message: str) -> None:
        """Reset UI and show a startup failure message."""
        self.settings.running = False
        self.settings.paused = False
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self.resume_btn.configure(state="disabled")
        self.tracking_label.configure(text="Status: Error")
        self.preview_label.configure(image=None, text=f"Failed to start:\n{message}")

    def show_start_error(self, message: str) -> None:
        """Public hook for the app loop to report startup failures."""
        self._show_start_error(message)

    def _handle_pause(self) -> None:
        self.settings.paused = True
        self.on_pause()
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="normal")
        self.tracking_label.configure(text="Status: Paused")

    def _handle_resume(self) -> None:
        self.settings.paused = False
        self.on_resume()
        self.pause_btn.configure(state="normal")
        self.resume_btn.configure(state="disabled")
        self.tracking_label.configure(text="Status: Running")

    def _handle_stop(self) -> None:
        self.settings.running = False
        self.settings.paused = False
        self.on_stop()
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self.resume_btn.configure(state="disabled")
        self.tracking_label.configure(text="Status: Stopped")
        self.preview_label.configure(image=None, text="Tracking stopped")

    def _on_close(self) -> None:
        self.settings.running = False
        self.on_stop()
        self.settings.save()
        self.root.destroy()

    def update_preview(self, frame_rgb, width: int, height: int) -> None:
        """Update the embedded camera preview."""
        image = Image.fromarray(frame_rgb)
        image = image.resize((width, height))
        self._preview_image = ctk.CTkImage(light_image=image, dark_image=image, size=(width, height))
        self.preview_label.configure(image=self._preview_image, text="")

    def update_status(self, fps: float, gesture: str, tracking_status: str) -> None:
        """Refresh HUD labels."""
        self.fps_label.configure(text=f"FPS: {fps:.1f}")
        self.gesture_label.configure(text=f"Gesture: {gesture}")
        self.tracking_label.configure(text=f"Status: {tracking_status}")

    def set_emergency_stop(self) -> None:
        """Reflect emergency stop state in the UI."""
        self.settings.paused = True
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="normal")
        self.tracking_label.configure(text="Status: EMERGENCY STOP")

    def run(self) -> None:
        """Start the Tk event loop."""
        self.root.mainloop()

    def schedule(self, delay_ms: int, callback: Callable[[], None]) -> None:
        """Schedule work on the Tk thread."""
        self.root.after(delay_ms, callback)

    def bind_escape(self, callback: Callable[[], None]) -> None:
        """Bind ESC key globally within the app window."""
        self.root.bind("<Escape>", lambda _event: callback())
