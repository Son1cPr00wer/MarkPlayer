"""Панель кнопок управления воспроизведением."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional

from .widgets import IconButton, shift_color

CONTROLS_HEIGHT = 34
BUTTON_SIZE = 28
# Доступные замедления: слайдер прилипает к этим значениям
SPEED_STEPS: List[float] = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
NORMAL_SPEED = 1.0
SPEED_LABELS = {0.3: "x0.3", 0.4: "x0.4", 0.5: "x0.5", 0.6: "x0.6",
                0.7: "x0.7", 0.8: "x0.8", 0.9: "x0.9", 1.0: "x1"}
POPUP_WIDTH = 250
POPUP_HEIGHT = 54
POPUP_PAD = 16


def snap_speed(value: float) -> float:
    """Ближайшее допустимое замедление (прилипание слайдера)."""
    return min(SPEED_STEPS, key=lambda step: abs(step - value))


def next_slow_speed(current: float) -> float:
    """Следующее замедление по кругу: 0.3 -> 0.4 -> ... -> 0.9 -> 0.3."""
    for index, value in enumerate(SPEED_STEPS):
        if abs(value - current) < 1e-6:
            return SPEED_STEPS[(index + 1) % len(SPEED_STEPS)]
    return SPEED_STEPS[0]


class SpeedPopup(tk.Toplevel):
    """Выпадающий слайдер замедления с прилипанием к шагам из SPEED_STEPS."""

    def __init__(self, master, colors, value: float,
                 on_change: Callable[[float], None],
                 on_close: Optional[Callable[[], None]] = None,
                 anchor_widget=None) -> None:
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self._colors = dict(colors)
        self._value = snap_speed(value)
        self._on_change = on_change
        self._on_close = on_close
        self._dragging = False
        self._closed = False

        self.canvas = tk.Canvas(self, width=POPUP_WIDTH, height=POPUP_HEIGHT,
                                highlightthickness=1, bd=0,
                                background=colors["window"],
                                highlightbackground=shift_color(colors["window"], 45))
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Escape>", lambda _e: self.close())

        self.redraw()
        self._place_under(anchor_widget or master)
        self.deiconify()
        self.lift()

    # ------------------------------------------------------------- геометрия
    def _place_under(self, anchor) -> None:
        """Ставит слайдер точно под кнопкой скорости."""
        try:
            anchor.update_idletasks()
            ax = anchor.winfo_rootx()
            aw = anchor.winfo_width()
            ay = anchor.winfo_rooty() + anchor.winfo_height() + 3
            x = ax + aw // 2 - POPUP_WIDTH // 2
            screen_w = self.winfo_screenwidth()
            x = max(4, min(x, screen_w - POPUP_WIDTH - 4))
            self.geometry(f"{POPUP_WIDTH}x{POPUP_HEIGHT}+{int(x)}+{int(ay)}")
        except tk.TclError:
            pass

    # --------------------------------------------------------------- шкала
    def _x_for(self, speed: float) -> float:
        low, high = SPEED_STEPS[0], SPEED_STEPS[-1]
        ratio = (speed - low) / (high - low)
        return POPUP_PAD + ratio * (POPUP_WIDTH - POPUP_PAD * 2)

    def _speed_for(self, x: float) -> float:
        low, high = SPEED_STEPS[0], SPEED_STEPS[-1]
        span = max(1.0, POPUP_WIDTH - POPUP_PAD * 2)
        ratio = min(1.0, max(0.0, (x - POPUP_PAD) / span))
        return snap_speed(low + ratio * (high - low))

    def redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        colors = self._colors
        y = 20
        track = shift_color(colors["window"], 26)
        c.create_line(POPUP_PAD, y, POPUP_WIDTH - POPUP_PAD, y,
                      fill=track, width=4, capstyle="round")
        active_x = self._x_for(self._value)
        c.create_line(POPUP_PAD, y, active_x, y,
                      fill=colors["button_active"], width=4, capstyle="round")
        for step in SPEED_STEPS:
            sx = self._x_for(step)
            c.create_line(sx, y - 5, sx, y + 5, fill=shift_color(track, 35), width=1)
            picked = abs(step - self._value) < 1e-6
            c.create_text(sx, y + 20, text=SPEED_LABELS[step],
                          fill=colors["text"] if picked else shift_color(colors["text"], -70),
                          font=("Segoe UI", 7, "bold" if picked else "normal"))
        c.create_oval(active_x - 6, y - 6, active_x + 6, y + 6,
                      fill=colors["button_active"], outline=shift_color(colors["button_active"], 50))

    # ------------------------------------------------------------- события
    def _on_press(self, event) -> None:
        self._dragging = True
        self._apply(self._speed_for(event.x))

    def _on_drag(self, event) -> None:
        if self._dragging:
            self._apply(self._speed_for(event.x))

    def _on_release(self, _event) -> None:
        self._dragging = False
        # выбрали скорость — слайдер сразу прячется
        self.close()

    def _apply(self, speed: float) -> None:
        if abs(speed - self._value) < 1e-9:
            return
        self._value = speed
        self.redraw()
        self._on_change(speed)

    def close(self) -> None:
        if not self.winfo_exists():
            return
        if self._on_close:
            self._on_close()
        self.destroy()


class ControlsBar(tk.Frame):
    """Play/pause, stop, замедление, сброс скорости, loop, метка, список меток."""

    def __init__(self, master, colors) -> None:
        super().__init__(master, height=CONTROLS_HEIGHT, background=colors["window"],
                         bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._colors = dict(colors)
        self._playing = False
        self._slow_speed = SPEED_STEPS[0]
        self._popup: Optional[SpeedPopup] = None
        self.buttons: List[IconButton] = []

        self.play_button = self._make("play", "Играть/Пауза")
        self.play_button.pack(side="left", padx=1)
        self.stop_button = self._make("stop", "Стоп")
        self.stop_button.pack(side="left", padx=1)
        self.slow_button = self._make_wide("x0.3", "Замедление")
        self.slow_button.pack(side="left", padx=1)
        self.reset_button = self._make_wide("x1", "Сброс скорости", width=34)
        self.reset_button.pack(side="left", padx=1)
        self.reset_button.set_active(True)   # по умолчанию играем на x1
        self.loop_button = self._make("loop", "Зациклить")
        self.loop_button.pack(side="left", padx=1)
        self.mark_button = self._make("flag", "Метка")
        self.mark_button.pack(side="left", padx=1)
        self.list_button = self._make("list", "Список меток")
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

    def _make_wide(self, text: str, tooltip: str, width: int = 56) -> IconButton:
        button = IconButton(self, icon=None, text=text, command=None, width=width,
                            height=BUTTON_SIZE, icon_size=15, bg=self._colors["button"],
                            fg=self._colors["text"], active_bg=self._colors["button_active"],
                            radius=6, tooltip=tooltip, font=("Segoe UI", 8, "bold"))
        self.buttons.append(button)
        return button

    # ------------------------------------------------------------------ колбэки
    def bind_commands(self, *, on_play: Callable[[], None], on_stop: Callable[[], None],
                      on_speed: Callable[[float], None], on_reset_speed: Callable[[], None],
                      on_loop: Callable[[], None], on_place_mark: Callable[[], None],
                      on_toggle_list: Callable[[], None]) -> None:
        self.play_button.command = on_play
        self.stop_button.command = on_stop
        self.slow_button.command = self._open_speed_popup
        self.reset_button.command = on_reset_speed
        self.loop_button.command = on_loop
        self.mark_button.command = on_place_mark
        self.list_button.command = on_toggle_list
        self._on_speed_change = on_speed

    # ------------------------------------------------------------------ скорость
    def _open_speed_popup(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.close()
            return
        self._popup = SpeedPopup(self.winfo_toplevel(), self._colors, self._slow_speed,
                                 on_change=self._on_popup_speed,
                                 on_close=self._popup_closed,
                                 anchor_widget=self.slow_button)
        self._bind_outside_click()

    def _bind_outside_click(self) -> None:
        self._outside_click_id = self.winfo_toplevel().bind(
            "<Button-1>", self._maybe_close_popup, add="+")

    def _maybe_close_popup(self, event) -> None:
        popup = self._popup
        if popup is None or not popup.winfo_exists():
            return
        # клик по самому слайдеру обрабатывает сам слайдер
        if str(event.widget).startswith(str(popup)) or event.widget is popup.canvas:
            return
        if event.widget is self.slow_button:
            return
        popup.close()

    def _popup_closed(self) -> None:
        self._popup = None
        try:
            toplevel = self.winfo_toplevel()
            if getattr(self, "_outside_click_id", None):
                toplevel.unbind("<Button-1>", self._outside_click_id)
                self._outside_click_id = None
        except tk.TclError:
            pass

    def _on_popup_speed(self, speed: float) -> None:
        self._slow_speed = speed
        self.slow_button.set_text(SPEED_LABELS[speed])
        self.mark_slow_active(True)
        self._on_speed_change(speed)

    @property
    def speed(self) -> float:
        return self._slow_speed

    def cycle_speed(self) -> float:
        """Горячая клавиша V: следующее замедление по кругу."""
        speed = next_slow_speed(self._slow_speed)
        self._slow_speed = speed
        self.slow_button.set_text(SPEED_LABELS[speed])
        return speed

    def set_speed(self, value: float) -> None:
        """Запомнить замедление и обновить подпись кнопки замедления."""
        self._slow_speed = snap_speed(value)
        self.slow_button.set_text(SPEED_LABELS[self._slow_speed])

    def mark_slow_active(self, slow: bool) -> None:
        """Подсветить кнопку замедления (slow) либо кнопку сброса скорости."""
        self.slow_button.set_active(slow)
        self.reset_button.set_active(not slow)

    # ------------------------------------------------------------------ состояние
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
        for button in (self.play_button, self.stop_button, self.slow_button,
                       self.reset_button, self.loop_button, self.mark_button):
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
