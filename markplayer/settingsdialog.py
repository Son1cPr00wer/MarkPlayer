"""Диалог настроек: цвета, поведение окна и горячие клавиши."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import colorchooser
from typing import Callable, Dict

from . import __version__
from .config import (
    COLOR_LABELS,
    DEFAULT_COLORS,
    HOTKEY_LABELS,
    hotkey_label,
    luminance,
    normalize_keysym,
)
from .widgets import FlatLabel, IconButton, ToolTip, round_rect, shift_color
from . import win32

DIALOG_WIDTH = 420
TITLE_HEIGHT = 30
SWATCH_W = 54
SWATCH_H = 20
HOTKEY_WIDTH = 14
DONATE_URL = "https://donate.stream/son1cpr00wer"
_MODIFIER_KEYS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Caps_Lock", "Num_Lock", "Super_L", "Super_R",
}


def _is_bright(hex_color: str) -> bool:
    return luminance(hex_color) > 0.55


class HotkeyField(tk.Label):
    """Поле горячей клавиши: клик — и нажмите нужную клавишу."""

    def __init__(self, master, colors: Dict[str, str], sequence: str,
                 on_change: Callable[[str], None]) -> None:
        super().__init__(master, width=HOTKEY_WIDTH, anchor="center", bd=0, relief="flat",
                         font=("Segoe UI", 9, "bold"), padx=6, pady=2, takefocus=1,
                         cursor="hand2", highlightthickness=1,
                         highlightbackground=shift_color(colors["window"], 45),
                         highlightcolor=colors["button_active"],
                         background=colors["button"], foreground=colors["text"])
        self._colors = dict(colors)
        self._on_change = on_change
        self._capturing = False
        self._sequence = normalize_keysym(sequence)
        self._render()
        self.bind("<Button-1>", self._start)
        self.bind("<KeyPress>", self._on_key)
        self.bind("<FocusOut>", lambda _e: self._cancel())

    # ------------------------------------------------------------ состояние
    def _render(self) -> None:
        if self._capturing:
            self.configure(text="нажмите клавишу", background=self._colors["button_active"],
                           foreground="#ffffff")
        else:
            self.configure(text=hotkey_label(self._sequence),
                           background=self._colors["button"],
                           foreground=self._colors["text"])

    def _start(self, _event=None) -> str:
        self._capturing = True
        self._render()
        self.focus_set()
        return "break"

    def _cancel(self) -> None:
        if not self._capturing:
            return
        self._capturing = False
        self._render()

    def _on_key(self, event) -> str:
        if not self._capturing:
            return ""
        if event.keysym in _MODIFIER_KEYS:
            return "break"
        if event.keysym == "Escape":
            self._cancel()
            return "break"
        self._capturing = False
        self.set_sequence(normalize_keysym(event.keysym), notify=True)
        return "break"

    def set_sequence(self, sequence: str, notify: bool = False) -> None:
        self._sequence = normalize_keysym(sequence)
        self._render()
        if notify:
            self._on_change(self._sequence)


class SettingsDialog(tk.Toplevel):
    """Окно настроек с собственной шапкой в стиле основного окна."""

    def __init__(self, master, colors: Dict[str, str], config,
                 on_apply: Callable[[Dict[str, str], bool, Dict[str, str]], None],
                 on_close: Callable[[], None]) -> None:
        super().__init__(master)
        # строим окно скрытым, чтобы оно не мигало в левом верхнем углу
        self.withdraw()
        self._colors = dict(colors)
        self._config = config
        self._hotkeys = dict(config.hotkeys)
        self.on_apply = on_apply
        self.on_close_callback = on_close
        self._drag = (0, 0)
        self.transient(master)
        self.overrideredirect(True)
        self.resizable(False, False)
        self.configure(background=colors["window"])

        body = tk.Frame(self, background=colors["window"])
        body.pack(fill="both", expand=True)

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

        # ---------- цвета ----------
        FlatLabel(body, text="Цвета", fg=colors["text"],
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(8, 2))

        self._color_buttons: Dict[str, tk.Canvas] = {}
        for key in DEFAULT_COLORS:
            row = tk.Frame(body, background=colors["window"])
            row.pack(fill="x", padx=12, pady=1)
            FlatLabel(row, text=COLOR_LABELS.get(key, key), fg=colors["text"],
                      font=("Segoe UI", 9)).pack(side="left")
            swatch = tk.Canvas(row, width=SWATCH_W, height=SWATCH_H, bd=0,
                               highlightthickness=0, background=colors["window"])
            swatch.pack(side="right")
            swatch.bind("<Button-1>", lambda _e, k=key: self._pick(k))
            row.bind("<Button-1>", lambda _e, k=key: self._pick(k))
            self._color_buttons[key] = swatch

        tk.Frame(body, height=1, background=shift_color(colors["window"], 30)).pack(
            fill="x", padx=12, pady=8)

        self._blur_var = tk.BooleanVar(value=bool(config.minimize_on_blur))
        checkbox = tk.Checkbutton(
            body, text="Сворачивать при потере фокуса", variable=self._blur_var,
            background=colors["window"], foreground=colors["text"], selectcolor=colors["button"],
            activebackground=colors["window"], activeforeground=colors["text"],
            highlightthickness=0, bd=0, anchor="w", font=("Segoe UI", 9),
            command=self._apply_now)
        checkbox.pack(fill="x", padx=12)

        # ---------- горячие клавиши ----------
        tk.Frame(body, height=1, background=shift_color(colors["window"], 30)).pack(
            fill="x", padx=12, pady=8)

        FlatLabel(body, text="Горячие клавиши (клик по полю — нажмите клавишу)",
                  fg=colors["text"], font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12,
                                                                         pady=(0, 2))
        self._hotkey_fields: Dict[str, HotkeyField] = {}
        for action in self._hotkeys:
            row = tk.Frame(body, background=colors["window"])
            row.pack(fill="x", padx=12, pady=1)
            FlatLabel(row, text=HOTKEY_LABELS.get(action, action), fg=colors["text"],
                      font=("Segoe UI", 9)).pack(side="left")
            field = HotkeyField(row, colors, self._hotkeys[action],
                                on_change=lambda sequence, a=action: self._set_hotkey(a, sequence))
            field.pack(side="right")
            self._hotkey_fields[action] = field

        # ---------- кнопки и версия ----------
        bottom = tk.Frame(body, background=colors["window"])
        bottom.pack(side="bottom", fill="x", padx=12, pady=(10, 8))
        buttons = tk.Frame(bottom, background=colors["window"])
        buttons.pack(fill="x")
        IconButton(buttons, text="Сбросить цвета", width=120, height=28, flat=False,
                   bg=colors["button"], fg=colors["text"], active_bg=colors["button_active"],
                   radius=6, command=self._reset,
                   tooltip="Вернуть цвета по умолчанию").pack(side="left")
        IconButton(buttons, icon="check", text="OK", width=76, height=28,
                   bg=colors["button"], fg=colors["text"], active_bg=colors["button_active"],
                   radius=6, command=self._close,
                   tooltip="Применить и закрыть").pack(side="right")

        footer = tk.Frame(bottom, background=colors["window"])
        footer.pack(pady=(8, 0))
        FlatLabel(footer, text=f"MarkPlayer v.{__version__}",
                  fg=shift_color(colors["text"], -75), font=("Segoe UI", 8)).pack(side="left")
        donate = tk.Label(footer, text="Поддержать", cursor="hand2",
                          background=colors["window"], foreground=colors["button_active"],
                          font=("Segoe UI", 8, "underline"))
        donate.pack(side="left", padx=(10, 0))
        donate.bind("<Button-1>", lambda _e: self._open_donate())
        ToolTip(donate, DONATE_URL, {"window": colors["window"], "text": colors["text"]})

        self.bind("<Escape>", lambda _e: self._close())

        self._draw_swatches()
        self._place_center(master, body)
        self.attributes("-topmost", True)
        self.deiconify()
        self.lift()
        self.focus_force()

    # -------------------------------------------------------------- геометрия
    def _place_center(self, master, body) -> None:
        """Ставит диалог по центру главного окна; иначе — по центру экрана."""
        self.update_idletasks()
        height = max(1, body.winfo_reqheight())
        try:
            master.update_idletasks()
        except (tk.TclError, AttributeError):
            pass
        rect = win32.window_rect(master) if master is not None else None
        if rect is None:
            try:
                rect = (master.winfo_rootx(), master.winfo_rooty(),
                        master.winfo_width(), master.winfo_height())
            except (tk.TclError, AttributeError):
                rect = None
        if rect is None or rect[2] <= 1 or rect[3] <= 1:
            mx = my = 0
            mw = self.winfo_screenwidth()
            mh = self.winfo_screenheight()
        else:
            mx, my, mw, mh = rect
        x = mx + max(0, (mw - DIALOG_WIDTH) // 2)
        y = my + max(0, (mh - height) // 2)
        x = max(0, min(int(x), max(0, self.winfo_screenwidth() - DIALOG_WIDTH)))
        y = max(0, min(int(y), max(0, self.winfo_screenheight() - height)))
        self.geometry(f"{DIALOG_WIDTH}x{height}+{x}+{y}")

    # --------------------------------------------------------------------- цвет
    def _draw_swatches(self) -> None:
        for key, canvas in self._color_buttons.items():
            canvas.delete("all")
            color = self._colors[key]
            round_rect(canvas, 1, 1, SWATCH_W - 2, SWATCH_H - 2, 5, fill=color,
                       outline=shift_color(color, 40))
            canvas.create_text((SWATCH_W - 2) // 2, (SWATCH_H - 2) // 2, text=color.upper(),
                               fill=shift_color(color, -60 if _is_bright(color) else 60),
                               font=("Consolas", 8))

    def _pick(self, key: str) -> None:
        hex_value = colorchooser.askcolor(color=self._colors[key], parent=self,
                                         title=COLOR_LABELS.get(key, key))[1]
        if hex_value:
            self._colors[key] = hex_value.lower()
            self._draw_swatches()
            self._apply_now()

    def _reset(self) -> None:
        self._colors = dict(DEFAULT_COLORS)
        self._draw_swatches()
        self._apply_now()

    # ----------------------------------------------------------- горячие клавиши
    def _set_hotkey(self, action: str, sequence: str) -> None:
        sequence = normalize_keysym(sequence)
        if sequence:
            # одна клавиша не может управлять двумя действиями
            for other, value in self._hotkeys.items():
                if other != action and normalize_keysym(value) == sequence:
                    self._hotkeys[other] = ""
                    field = self._hotkey_fields.get(other)
                    if field is not None:
                        field.set_sequence("")
        self._hotkeys[action] = sequence
        self._apply_now()

    def _apply_now(self) -> None:
        self.on_apply(dict(self._colors), bool(self._blur_var.get()), dict(self._hotkeys))

    def _open_donate(self) -> None:
        """Открывает страницу поддержки в браузере по умолчанию."""
        try:
            webbrowser.open(DONATE_URL)
        except Exception:
            pass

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
