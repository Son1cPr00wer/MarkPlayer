"""Диалог настроек: раздел цветов и поведение окна."""

from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser
from typing import Callable, Dict

from .config import COLOR_LABELS, DEFAULT_COLORS
from .widgets import FlatLabel, IconButton, round_rect, shift_color

DIALOG_WIDTH = 400
DIALOG_HEIGHT = 372
TITLE_HEIGHT = 30


class SettingsDialog(tk.Toplevel):
    """Окно настроек с собственной шапкой в стиле основного окна."""

    def __init__(self, master, colors: Dict[str, str], config,
                 on_apply: Callable[[Dict[str, str], bool], None],
                 on_close: Callable[[], None]) -> None:
        super().__init__(master)
        self._colors = dict(colors)
        self._config = config
        self.on_apply = on_apply
        self.on_close_callback = on_close
        self.attributes("-toolwindow", True)
        self.overrideredirect(True)
        self.resizable(False, False)
        self.configure(background=colors["window"])
        self._drag = (0, 0)

        body = tk.Frame(self, background=colors["window"])
        body.pack(fill="both", expand=True)
        body.place(width=DIALOG_WIDTH, height=DIALOG_HEIGHT)
        body.pack_propagate(False)

        header = tk.Frame(body, height=TITLE_HEIGHT, background=colors["window"])
        header.pack(fill="x")
        header.pack_propagate(False)
        FlatLabel(header, text="Настройки", fg=colors["text"],
                  font=("Segoe UI", 10, "bold")).pack(side="left", padx=(10, 0), pady=6)
        IconButton(header, icon="close", width=24, height=24, icon_size=14, flat=True,
                   bg=colors["window"], fg=colors["text"], radius=5,
                   command=self._close, tooltip="Закрыть").pack(side="right", padx=(0, 5))
        header.bind("<ButtonPress-1>", self._drag_start, add="+")
        header.bind("<B1-Motion>", self._drag_move, add="+")
        for child in header.winfo_children():
            child.bind("<ButtonPress-1>", self._drag_start, add="+")
            child.bind("<B1-Motion>", self._drag_move, add="+")

        FlatLabel(body, text="Цвета", fg=colors["text"],
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(8, 2))

        self._color_buttons: Dict[str, tk.Canvas] = {}
        for key in ("window", "progress_track", "progress_fill", "button", "button_active",
                    "text", "mark"):
            row = tk.Frame(body, background=colors["window"])
            row.pack(fill="x", padx=12, pady=1)
            FlatLabel(row, text=COLOR_LABELS.get(key, key), fg=colors["text"],
                      font=("Segoe UI", 9)).pack(side="left")
            swatch = tk.Canvas(row, width=54, height=20, bd=0, highlightthickness=0,
                               background=colors["window"])
            swatch.pack(side="right")
            swatch.bind("<Button-1>", lambda _e, k=key: self._pick(k))
            row.bind("<Button-1>", lambda _e, k=key: self._pick(k))
            self._color_buttons[key] = swatch

        sep = tk.Frame(body, height=1, background=shift_color(colors["window"], 30))
        sep.pack(fill="x", padx=12, pady=8)

        self._blur_var = tk.BooleanVar(value=bool(config.minimize_on_blur))
        checkbox = tk.Checkbutton(
            body, text="Сворачивать при потере фокуса", variable=self._blur_var,
            background=colors["window"], foreground=colors["text"], selectcolor=colors["button"],
            activebackground=colors["window"], activeforeground=colors["text"],
            highlightthickness=0, bd=0, anchor="w", font=("Segoe UI", 9),
            command=self._apply_now)
        checkbox.pack(fill="x", padx=12)

        bottom = tk.Frame(body, background=colors["window"])
        bottom.pack(side="bottom", fill="x", padx=12, pady=10)
        IconButton(bottom, text="Сбросить цвета", width=120, height=28, flat=False,
                   bg=colors["button"], fg=colors["text"], active_bg=colors["button_active"],
                   radius=6, command=self._reset, tooltip="Вернуть цвета по умолчанию").pack(side="left")
        IconButton(bottom, icon="check", text="OK", width=76, height=28, bg=colors["button"],
                   fg=colors["text"], active_bg=colors["button_active"], radius=6,
                   command=self._close, tooltip="Применить и закрыть").pack(side="right")

        self._draw_swatches()
        self.update_idletasks()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - DIALOG_WIDTH) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - DIALOG_HEIGHT) // 2)
        self.geometry(f"{DIALOG_WIDTH}x{DIALOG_HEIGHT}+{int(x)}+{int(y)}")
        self.attributes("-topmost", True)
        self.lift()
        self.focus_force()

    # --------------------------------------------------------------------- цвет
    def _draw_swatches(self) -> None:
        for key, canvas in self._color_buttons.items():
            canvas.delete("all")
            color = self._colors[key]
            round_rect(canvas, 1, 1, 52, 18, 5, fill=color, outline=shift_color(color, 40))
            canvas.create_text(26, 9, text=color.upper(),
                               fill=shift_color(color, -60 if _is_bright(color) else 60),
                               font=("Consolas", 8))

    def _pick(self, key: str) -> None:
        hex_value = colorchooser.askcolor(color=self._colors[key], parent=self,
                                         title=COLOR_LABELS.get(key, key))[1]
        if hex_value:
            self._colors[key] = hex_value.lower()
            # цвет шапки всегда равен фону окна
            if key == "window":
                pass
            self._draw_swatches()
            self._apply_now()

    def _reset(self) -> None:
        self._colors = dict(DEFAULT_COLORS)
        self._draw_swatches()
        self._apply_now()

    def _apply_now(self) -> None:
        self.on_apply(self._colors, bool(self._blur_var.get()))

    def _close(self) -> None:
        self._apply_now()
        self.on_close_callback()
        self.destroy()

    # ------------------------------------------------------------ перетаскивание
    def _drag_start(self, event) -> None:
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _drag_move(self, event) -> None:
        dx, dy = self._drag
        self.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")


def _is_bright(hex_color: str) -> bool:
    try:
        value = hex_color.lstrip("#")
        r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return False
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.55
