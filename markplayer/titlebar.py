"""Кастомная шапка окна: название, команды файла и кнопки управления окном."""

from __future__ import annotations

import tkinter as tk
from bisect import bisect_left, bisect_right
from tkinter import font as tkfont
from typing import Callable, Optional

from .widgets import FlatLabel, IconButton, shift_color
from . import win32

TITLEBAR_HEIGHT = 30
ICON_BUTTON = 24
ICON_SIZE = 17
TICKER_HEIGHT = 20
TICKER_WIDTH = 214        # фиксированная длина поля с названием (~220 с рамкой)
TICKER_GAP_PX = 12        # отступ справа до кнопки «Всегда сверху»
TICKER_SPEED_MS = 40      # шаг анимации
TICKER_STEP = 1           # пикселей за шаг
TICKER_PAUSE_MS = 1400    # пауза перед первым запуском
TICKER_TAIL_LETTERS = 7   # сколько букв предыдущей копии ещё видно при старте новой


class TrackTicker(tk.Canvas):
    """Поле с обводкой: «Исполнитель — Название», прокрутка справа налево.

    Canvas не умеет клиппинг, поэтому каждая видимая копия рисуется как
    обрезанная по границам поля подстрока. Копии идут с зазором в
    ``TICKER_TAIL_LETTERS`` букв, поэтому строка бежит непрерывно.
    """

    def __init__(self, master, colors) -> None:
        super().__init__(master, height=TICKER_HEIGHT, width=TICKER_WIDTH,
                         bd=0, takefocus=0, highlightthickness=1,
                         highlightbackground=shift_color(colors["window"], 38),
                         background=colors["window"])
        self._colors = dict(colors)
        self._text = ""
        self._font_spec = ("Segoe UI", 9)
        self._font = tkfont.Font(family="Segoe UI", size=9)
        self._char_x: list = [0]      # x-координата начала каждого символа
        self._text_width = 0.0
        self._offset = 0.0
        self._period = 0.0
        self._job = None
        self._pause_job = None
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

    # --------------------------------------------------------------- анимация
    def _restart(self) -> None:
        self._cancel_jobs()
        self.delete("all")
        self._offset = 0.0
        self._period = 0.0
        if not self._text:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1 or height <= 1:
            return                       # ждём <Configure>
        # позиции символов считаем один раз на текст
        self._char_x = [0.0]
        for index in range(1, len(self._text) + 1):
            self._char_x.append(float(self._font.measure(self._text[:index])))
        self._text_width = self._char_x[-1]
        if self._text_width <= width - 12:
            # текст помещается — показываем одну копию по центру
            self.create_text(width // 2, height // 2, text=self._text,
                             anchor="center", fill=self._colors["text"],
                             font=self._font_spec)
            return
        average = self._text_width / max(1, len(self._text))
        gap = max(24.0, TICKER_TAIL_LETTERS * average)
        self._period = self._text_width + gap
        self._draw()
        self._pause_job = self.after(TICKER_PAUSE_MS, self._tick)

    def _draw(self) -> None:
        """Рисует все видимые копии строки, обрезанные по границам поля."""
        self.delete("all")
        if not self._text or self._period <= 0:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        pad = 6
        base = self._offset % self._period
        x = pad - base
        copies = 0
        while x < width and copies < 8:
            self._draw_copy(x, width, height)
            x += self._period
            copies += 1

    def _draw_copy(self, x0: float, width: int, height: int) -> None:
        """Одна копия текста с левым краем x0; рисуются только целые видимые символы."""
        total = self._text_width
        edge = 2.0
        if x0 + total <= edge or x0 >= width - edge:
            return
        # видимая область в координатах текста (не заходя за обводку)
        lo = max(0.0, edge - x0)
        hi = min(total, (width - edge) - x0)
        if hi <= lo:
            return
        start = bisect_left(self._char_x, lo)
        end = bisect_right(self._char_x, hi) - 1
        if end <= start:
            return
        self.create_text(x0 + self._char_x[start], height // 2,
                         text=self._text[start:end], anchor="w",
                         fill=self._colors["text"], font=self._font_spec)

    def _tick(self) -> None:
        self._pause_job = None
        if not self._text or self._period <= 0:
            return
        try:
            if not self.winfo_exists() or not self.winfo_viewable():
                self._job = self.after(300, self._tick)
                return
        except tk.TclError:
            return
        self._offset += TICKER_STEP
        self._draw()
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
                 on_minimize, on_expand, on_close, colors,
                 on_topmost: Optional[Callable[[], None]] = None) -> None:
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
        # «перед» сворачиванием: пакеты side=right идут справа налево
        self.topmost_button = self._make_button("topmost", on_topmost, "Всегда сверху")
        self.topmost_button.pack(side="right", padx=1)
        self.right_buttons = [self.topmost_button, self.minimize_button,
                              self.expand_button, self.close_button]

        # поле с исполнителем и названием — фиксированной длины справа,
        # с постоянным отступом от кнопки «Свернуть»
        self.ticker = TrackTicker(self, colors)
        self.ticker.pack(side="right", padx=(0, TICKER_GAP_PX), pady=5)

        for widget in (self, self.title_label):
            widget.bind("<ButtonPress-1>", self._drag_start, add="+")
            widget.bind("<B1-Motion>", self._drag_move, add="+")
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

    def set_topmost(self, enabled: bool) -> None:
        """Подсветить кнопку «Всегда сверху» по состоянию окна."""
        self.topmost_button.set_active(bool(enabled))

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
