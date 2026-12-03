"""Панель кнопок управления воспроизведением."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional

from .widgets import IconButton

CONTROLS_HEIGHT = 34
BUTTON_SIZE = 28
SPEED_STEPS: List[float] = [0.25, 0.5, 1.0]
SPEED_LABELS = {0.25: "x0.25", 0.5: "x0.5", 1.0: "x1"}


def next_speed(current: float) -> float:
    """Следующая скорость по кругу: x0.25 -> x0.5 -> x1 -> x0.25."""
    for index, value in enumerate(SPEED_STEPS):
        if abs(value - current) < 1e-6:
            return SPEED_STEPS[(index + 1) % len(SPEED_STEPS)]
    return 1.0


class ControlsBar(tk.Frame):
    """Play/pause, stop, скорость, loop, «поставить метку здесь», список меток."""

    def __init__(self, master, colors) -> None:
        super().__init__(master, height=CONTROLS_HEIGHT, background=colors["window"],
                         bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._colors = dict(colors)
        self._playing = False
        self._speed_index = len(SPEED_STEPS) - 1  # по умолчанию x1
        self.buttons: List[IconButton] = []

        self.play_button = self._make("play", "Играть / пауза (Пробел)")
        self.play_button.pack(side="left", padx=1)
        self.stop_button = self._make("stop", "Стоп (S)")
        self.stop_button.pack(side="left", padx=1)
        self.speed_button = self._make("speed", "Скорость (V)", width=64,
                                       text=SPEED_LABELS[SPEED_STEPS[self._speed_index]])
        self.speed_button.pack(side="left", padx=1)
        self.loop_button = self._make("loop", "Loop: играть по кругу текущую метку (L)")
        self.loop_button.pack(side="left", padx=1)
        self.mark_button = self._make("flag", "Поставить метку здесь (M)")
        self.mark_button.pack(side="left", padx=1)
        self.list_button = self._make("list", "Показать список меток (Tab)")
        self.list_button.pack(side="left", padx=1)

        self.time_label = tk.Label(self, text="00:00.00 / 00:00.00", bd=0, relief="flat",
                                   font=("Segoe UI", 9), background=colors["window"],
                                   foreground=colors["text"])
        self.time_label.pack(side="right", padx=(0, 6))

    # -------------------------------------------------------------- конструктор
    def _make(self, icon: str, tooltip: str, width: int = BUTTON_SIZE,
              text: Optional[str] = None) -> IconButton:
        button = IconButton(self, icon=icon, text=text, command=None, width=width,
                            height=BUTTON_SIZE, icon_size=15, bg=self._colors["button"],
                            fg=self._colors["text"], active_bg=self._colors["button_active"],
                            radius=6, tooltip=tooltip)
        self.buttons.append(button)
        return button

    # ------------------------------------------------------------------ колбэки
    def bind_commands(self, *, on_play: Callable[[], None], on_stop: Callable[[], None],
                      on_speed: Callable[[], None], on_loop: Callable[[], None],
                      on_place_mark: Callable[[], None], on_toggle_list: Callable[[], None]
                      ) -> None:
        self.play_button.command = on_play
        self.stop_button.command = on_stop
        self.speed_button.command = on_speed
        self.loop_button.command = on_loop
        self.mark_button.command = on_place_mark
        self.list_button.command = on_toggle_list

    # ------------------------------------------------------------------ состояние
    @property
    def speed(self) -> float:
        return SPEED_STEPS[self._speed_index]

    def cycle_speed(self) -> float:
        self._speed_index = (self._speed_index + 1) % len(SPEED_STEPS)
        value = SPEED_STEPS[self._speed_index]
        self.speed_button.set_text(SPEED_LABELS[value])
        return value

    def set_speed_index(self, value: float) -> None:
        for index, step in enumerate(SPEED_STEPS):
            if abs(step - value) < 1e-6:
                self._speed_index = index
                break
        self.speed_button.set_text(SPEED_LABELS[SPEED_STEPS[self._speed_index]])

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        self.play_button.set_icon("pause" if playing else "play")
        self.play_button.set_active(playing)

    def set_loop(self, enabled: bool) -> None:
        self.loop_button.set_active(enabled)

    def set_list_visible(self, visible: bool) -> None:
        self.list_button.set_active(visible)

    def set_time(self, position: float, duration: float) -> None:
        self.time_label.configure(text=f"{_fmt(position)} / {_fmt(duration)}")

    def set_enabled(self, enabled: bool) -> None:
        for button in (self.play_button, self.stop_button, self.speed_button,
                       self.loop_button, self.mark_button):
            button.set_enabled(enabled)

    # --------------------------------------------------------------------- цвета
    def set_colors(self, colors) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"])
        self.time_label.configure(background=colors["window"], foreground=colors["text"])
        for button in self.buttons:
            button.set_colors(bg=colors["button"], fg=colors["text"],
                              active_bg=colors["button_active"], panel_bg=colors["window"])


def _fmt(seconds: float) -> str:
    if seconds != seconds or seconds < 0:  # NaN / отрицательные
        seconds = 0.0
    minutes, rest = divmod(int(seconds * 100), 6000)
    secs, hundredths = divmod(rest, 100)
    return f"{minutes:02d}:{secs:02d}.{hundredths:02d}"
