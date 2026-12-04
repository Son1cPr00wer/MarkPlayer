"""Кастомная шапка окна: название, команды файла и кнопки управления окном."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from .widgets import FlatLabel, IconButton, ToolTip, shift_color
from . import win32

TITLEBAR_HEIGHT = 30
ICON_BUTTON = 24
ICON_SIZE = 15


class TitleBar(tk.Frame):
    """Верхняя панель: слева бренд и команды, справа кнопки окна. Тянет окно за пустое место."""

    def __init__(self, master, on_open, on_load_marks, on_save_marks, on_settings,
                 on_minimize, on_expand, on_close, colors) -> None:
        super().__init__(master, height=TITLEBAR_HEIGHT, background=colors["window"],
                         bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._colors = dict(colors)
        self._drag_offset = (0, 0)
        self._expanded = False
        self._on_expand: Callable[[bool], None] = on_expand or (lambda expanded: None)

        self.title_label = FlatLabel(self, text="MarkPlayer", fg=colors["text"],
                                     bg=colors["window"], font=("Segoe UI", 10, "bold"))
        self.title_label.pack(side="left", padx=(9, 12))
        ToolTip(self.title_label, "Перетащите за шапку, чтобы переместить окно",
                {"window": colors["window"], "text": colors["text"]})

        self.left_buttons = []
        for icon, handler, tip in (
            ("open", on_open, "Открыть аудиофайл"),
            ("load", on_load_marks, "Загрузить метки из файла"),
            ("save", on_save_marks, "Сохранить метки"),
            ("settings", on_settings, "Настройки"),
        ):
            button = self._make_button(icon, handler, tip)
            button.pack(side="left", padx=1)
            self.left_buttons.append(button)

        self.close_button = self._make_button("close", on_close, "Закрыть")
        self.close_button.pack(side="right", padx=1)
        self.expand_button = self._make_button("expand", self._toggle_expand, None)
        self.expand_button.pack(side="right", padx=1)
        self.minimize_button = self._make_button("minimize", on_minimize, "Свернуть")
        self.minimize_button.pack(side="right", padx=1)
        self.right_buttons = [self.minimize_button, self.expand_button, self.close_button]
        self._update_expand_tip()

        for widget in (self, self.title_label):
            widget.bind("<ButtonPress-1>", self._drag_start, add="+")
            widget.bind("<B1-Motion>", self._drag_move, add="+")
            widget.bind("<ButtonRelease-1>", self._drag_end, add="+")
            widget.bind("<Double-Button-1>", lambda _e: self._toggle_expand(), add="+")

    # ------------------------------------------------------------- вспомогательное
    def _make_button(self, icon: str, command: Optional[Callable], tip: Optional[str]):
        button = IconButton(self, icon=icon, command=command, width=ICON_BUTTON,
                            height=ICON_BUTTON, icon_size=ICON_SIZE, flat=True,
                            bg=self._colors["window"], fg=self._colors["text"],
                            active_bg=self._colors["button_active"], radius=5,
                            tooltip=tip or "")
        return button

    def _update_expand_tip(self) -> None:
        tip = "Восстановить ширину окна" if self._expanded else "Растянуть окно по ширине экрана"
        self.expand_button.set_tooltip(tip)
        self.expand_button.icon = "minimize" if self._expanded else "expand"
        self.expand_button.redraw()

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded != expanded:
            self._expanded = expanded
            self._update_expand_tip()

    # ---------------------------------------------------------------- перетаскивание
    def _drag_start(self, event) -> None:
        toplevel = self.winfo_toplevel()
        rect = win32.window_rect(toplevel)
        if rect:
            x, y = rect[0], rect[1]
        else:  # запасной путь для не-Windows
            x, y = toplevel.winfo_rootx(), toplevel.winfo_rooty()
        self._drag_offset = (event.x_root - x, event.y_root - y)

    def _drag_move(self, event) -> None:
        toplevel = self.winfo_toplevel()
        dx, dy = self._drag_offset
        x, y = event.x_root - dx, event.y_root - dy
        rect = win32.window_rect(toplevel)
        if rect:
            win32.set_rect(toplevel, x, y, rect[2], rect[3])
        else:
            toplevel.geometry(f"+{x}+{y}")

    def _drag_end(self, _event) -> None:
        pass

    # ------------------------------------------------------------------------ цвета
    def _toggle_expand(self) -> None:
        handler: Callable[[bool], None] = self._on_expand
        handler(not self._expanded)

    def bind_expand(self, handler: Callable[[bool], None]) -> None:
        """App подставляет обработчик смены ширины (TitleBar не знает о геометрии окна)."""
        self._on_expand = handler

    def set_colors(self, colors) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"])
        self.title_label.set_colors(fg=colors["text"], bg=colors["window"])
        if getattr(self.title_label, "tooltip", None) is not None:
            self.title_label.tooltip.colors = {"window": colors["window"],
                                               "text": colors["text"]}
        for button in self.left_buttons + self.right_buttons:
            button.set_colors(bg=colors["window"], fg=colors["text"],
                              active_bg=colors["button_active"], panel_bg=colors["window"])
        hover = shift_color(colors["window"], 18)
        for button in self.right_buttons + self.left_buttons:
            button.configure(highlightbackground=hover)
