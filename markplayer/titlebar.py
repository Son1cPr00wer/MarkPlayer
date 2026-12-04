"""Кастомная шапка окна: название, команды файла и кнопки управления окном."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Optional

from .widgets import FlatLabel, IconButton, shift_color
from . import win32

TITLEBAR_HEIGHT = 30
ICON_BUTTON = 24
ICON_SIZE = 17
TICKER_HEIGHT = 20
TICKER_SPEED_MS = 40      # шаг анимации
TICKER_STEP = 1           # пикселей за шаг
TICKER_PAUSE_MS = 1400    # пауза перед началом прокрутки


class TrackTicker(tk.Canvas):
    """Поле с обводкой: «Исполнитель — Название», прокрутка справа налево.

    Текст обрезается по границам поля вручную (Canvas не умеет клиппинг):
    рисуется только та часть строки, что попадает внутрь обводки.
    """

    def __init__(self, master, colors) -> None:
        super().__init__(master, height=TICKER_HEIGHT, bd=0, takefocus=0,
                         highlightthickness=1,
                         highlightbackground=shift_color(colors["window"], 38),
                         background=colors["window"])
        self._colors = dict(colors)
        self._text = ""
        self._font_spec = ("Segoe UI", 9)
        self._font = tkfont.Font(family="Segoe UI", size=9)
        self._offset = 0.0
        self._job = None
        self._pause_job = None
        self._item = None
        self.bind("<Configure>", lambda _e: self._restart())

    # ------------------------------------------------------------------ текст
    def set_text(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text or ""
        self._restart()

    def set_colors(self, colors) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"],
                       highlightbackground=shift_color(colors["window"], 38))
        self._restart()

    # --------------------------------------------------------------- отрисовка
    def _visible_slice(self, width: int):
        """Подстрока и её левый отступ, видимые при текущем сдвиге."""
        pad = 6
        view_left = self._offset
        view_width = max(10, width - pad * 2)
        view_right = view_left + view_width
        start = 0
        while start < len(self._text) and self._font.measure(self._text[: start + 1]) <= view_left:
            start += 1
        end = start
        while end < len(self._text) and self._font.measure(self._text[: end + 1]) <= view_right:
            end += 1
        prefix = self._font.measure(self._text[:start]) if start else 0
        x = pad + prefix - view_left
        return self._text[start:end], x, view_right

    def _restart(self) -> None:
        self._cancel_jobs()
        self.delete("all")
        self._offset = 0.0
        self._item = None
        if not self._text:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1 or height <= 1:
            return                      # ждём <Configure>
        text_width = self._font.measure(self._text)
        if text_width <= width - 12:
            # текст помещается — центрируем и не прокручиваем
            self._item = self.create_text(
                width // 2, height // 2, text=self._text, anchor="center",
                fill=self._colors["text"], font=self._font_spec,
            )
            return
        self._draw_scrolled(width, height)
        self._pause_job = self.after(TICKER_PAUSE_MS, self._tick)

    def _draw_scrolled(self, width: int, height: int) -> None:
        if self._item is not None:
            self.delete(self._item)
        visible, x, view_right = self._visible_slice(width)
        self._item = self.create_text(
            x, height // 2, text=visible, anchor="w",
            fill=self._colors["text"], font=self._font_spec,
        )
        # страховка: любой глиф за правой границей скрываем под фоном
        if self.bbox(self._item) and self.bbox(self._item)[2] > view_right:
            self.itemconfigure(self._item, width=max(1, int(view_right - x)))

    def _tick(self) -> None:
        self._pause_job = None
        if not self._text:
            return
        try:
            if not self.winfo_exists() or not self.winfo_viewable():
                self._job = self.after(300, self._tick)
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        text_width = self._font.measure(self._text)
        self._offset += TICKER_STEP
        if self._offset >= text_width:
            self._offset = 0.0
            self._draw_scrolled(width, height)
            self._pause_job = self.after(TICKER_PAUSE_MS, self._tick)
            return
        self._draw_scrolled(width, height)
        self._job = self.after(TICKER_SPEED_MS, self._tick)

    def _cancel_jobs(self) -> None:
        for attr in ("_job", "_pause_job"):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)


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

        self.left_buttons = []
        for icon, handler, tip in (
            ("open", on_open, "Открыть"),
            ("load", on_load_marks, "Загрузить метки"),
            ("save", on_save_marks, "Сохранить метки"),
            ("settings", on_settings, "Настройки"),
        ):
            button = self._make_button(icon, handler, tip)
            button.pack(side="left", padx=1)
            self.left_buttons.append(button)

        self.close_button = self._make_button("close", on_close, "Закрыть")
        self.close_button.pack(side="right", padx=1)
        self.expand_button = self._make_button("expand", self._toggle_expand, "Расширить")
        self.expand_button.pack(side="right", padx=1)
        self.minimize_button = self._make_button("minimize", on_minimize, "Свернуть")
        self.minimize_button.pack(side="right", padx=1)
        self.right_buttons = [self.minimize_button, self.expand_button, self.close_button]

        # поле с исполнителем и названием — по центру между настройками и «свернуть»
        self.ticker = TrackTicker(self, colors)
        self.ticker.pack(side="left", fill="x", expand=True, padx=(6, 6), pady=5)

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

    def set_track(self, text: str) -> None:
        """Текст для центрального поля шапки."""
        self.ticker.set_text(text)

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded != expanded:
            self._expanded = expanded
            self.expand_button.set_icon("narrow" if expanded else "expand")
            self.expand_button.set_tooltip("Сузить окно" if expanded else "Расширить")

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
        self.ticker.set_colors(colors)
        for button in self.left_buttons + self.right_buttons:
            button.set_colors(bg=colors["window"], fg=colors["text"],
                              active_bg=colors["button_active"], panel_bg=colors["window"])
        hover = shift_color(colors["window"], 18)
        for button in self.right_buttons + self.left_buttons:
            button.configure(highlightbackground=hover)
