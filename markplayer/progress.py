"""Прогресс-бар дорожки песни с наложенной панелью меток.

Canvas: сверху панель меток (треугольники-закладки), под ней — сам прогресс-бар
с заполнением и курсором. ЛКМ по дорожке — перемотка, ЛКМ над нужным таймингом
ставит метку-точку, ПКМ — окончание зоны метки.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional

from .marks import Mark
from .widgets import round_rect, shift_color

MARKS_HEIGHT = 18
BAR_HEIGHT = 10
BAR_GAP = 3
HOVER_LABEL_HEIGHT = 15  # зона под дорожкой для подсказки с таймингом
EDGE_PAD = 4  # отступ от краёв окна — 4 px по ТЗ
MARK_WIDTH = 13.0  # большая метка ▼
END_WIDTH = 8.0    # маленький маркер окончания зоны ▾


class ProgressCanvas(tk.Canvas):
    """Дорожка воспроизведения + панель меток над ней."""

    def __init__(self, master, colors) -> None:
        height = MARKS_HEIGHT + BAR_GAP + BAR_HEIGHT + HOVER_LABEL_HEIGHT
        super().__init__(master, height=height, highlightthickness=0, bd=0,
                         background=master.cget("background"), takefocus=0)
        self._colors = dict(colors)
        self._progress = 0.0
        self._duration = 0.0
        self._marks: List[Mark] = []
        self._hover_time: Optional[float] = None
        self._selected_id: Optional[int] = None

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_click)
        self.bind("<ButtonRelease-3>", self._on_right_click)

        self.on_seek: Optional[Callable[[float], None]] = None
        self.on_add_mark: Optional[Callable[[float], None]] = None
        self.on_mark_click: Optional[Callable[[Mark], None]] = None
        self.on_add_region: Optional[Callable[[float], None]] = None

    def bind_commands(self, *, on_seek, on_add_mark, on_mark_click, on_add_region) -> None:
        self.on_seek = on_seek
        self.on_add_mark = on_add_mark
        self.on_mark_click = on_mark_click
        self.on_add_region = on_add_region

    # ------------------------------------------------------------------ данные
    def set_colors(self, colors) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"])
        self.redraw()

    def set_marks(self, marks: List[Mark], selected_id: Optional[int] = None) -> None:
        self._marks = list(marks)
        self._selected_id = selected_id
        self.redraw()

    def set_duration(self, duration: float) -> None:
        self._duration = max(0.0, float(duration))
        self.redraw()

    def set_progress(self, seconds: float) -> None:
        self._progress = seconds
        self.redraw()

    # ------------------------------------------------------------- координаты
    def _track(self):
        width = max(10, self.winfo_width())
        left = EDGE_PAD
        right = width - EDGE_PAD
        return left, max(left + 1, right)

    def _time_to_x(self, seconds: float) -> float:
        left, right = self._track()
        if self._duration <= 0:
            return left
        ratio = min(1.0, max(0.0, seconds / self._duration))
        return left + ratio * (right - left)

    def _x_to_time(self, x: float) -> Optional[float]:
        if self._duration <= 0:
            return None
        left, right = self._track()
        ratio = min(1.0, max(0.0, (x - left) / max(1.0, right - left)))
        return ratio * self._duration

    def _mark_at(self, seconds: Optional[float], tol_px: float = 6.0) -> Optional[Mark]:
        """Метка под курсором (допуск в пикселях дорожки)."""
        if seconds is None or self._duration <= 0:
            return None
        left, right = self._track()
        tol = (tol_px / max(1.0, right - left)) * self._duration
        for mark in self._marks:
            if abs(mark.start - seconds) <= tol:
                return mark
        return None

    # ------------------------------------------------------------------ события
    def _on_motion(self, event) -> None:
        seconds = self._x_to_time(event.x)
        if seconds != self._hover_time:
            self._hover_time = seconds
            self.redraw()

    def _on_leave(self, _event) -> None:
        self._hover_time = None
        self.redraw()

    def _zone(self, event) -> str:
        return "marks" if event.y <= MARKS_HEIGHT + BAR_GAP / 2 else "bar"

    def _on_click(self, event) -> None:
        seconds = self._x_to_time(event.x)
        if seconds is None:
            return
        if self._zone(event) == "marks":
            # клик по панели меток: курсор над меткой -> выбрать, иначе поставить новую
            mark = self._mark_at(seconds)
            if mark is not None:
                if self.on_mark_click:
                    self.on_mark_click(mark)
            elif self.on_add_mark:
                self.on_add_mark(seconds)
            return
        # клик по самой дорожке — всегда перемотка
        if self.on_seek:
            self.on_seek(seconds)

    def _on_right_click(self, event) -> None:
        seconds = self._x_to_time(event.x)
        if seconds is None:
            return
        if self.on_add_region:
            self.on_add_region(seconds)
        elif self.on_add_mark:
            self.on_add_mark(seconds)

    # ------------------------------------------------------------- отрисовка
    def redraw(self) -> None:
        self.delete("all")
        colors = self._colors
        left, right = self._track()
        bar_top = MARKS_HEIGHT + BAR_GAP
        bar_bottom = bar_top + BAR_HEIGHT

        round_rect(self, left, bar_top, right, bar_bottom, BAR_HEIGHT / 2,
                   fill=colors["progress_track"], outline=shift_color(colors["progress_track"], 20))

        for mark in self._marks:
            self._draw_mark(mark, left, right, colors)

        if self._duration > 0:
            fill_x = self._time_to_x(self._progress)
            if fill_x > left + 1:
                round_rect(self, left, bar_top, fill_x, bar_bottom, BAR_HEIGHT / 2,
                           fill=colors["progress_fill"], outline="")
            cursor_x = self._time_to_x(self._progress)
            self.create_line(cursor_x, bar_top - 2, cursor_x, bar_bottom + 2,
                             fill=shift_color(colors["progress_fill"], 60), width=2)

        if self._hover_time is not None and self._duration > 0:
            hx = self._time_to_x(self._hover_time)
            self.create_line(hx, 0, hx, bar_bottom + 2, fill=shift_color(colors["text"], -80),
                             width=1)
            self._draw_time_label(hx, self._hover_time, left, right)

    def _draw_mark(self, mark: Mark, left: float, right: float, colors) -> None:
        """Метка — треугольник ▼ на своём тайминге; окончание зоны — меньший ▾."""
        x = self._time_to_x(mark.start)
        x = min(max(x, left), right)
        color = mark.color or colors["mark"]
        selected = mark.id == self._selected_id
        outline = "#ffffff" if selected else colors["window"]

        # линия-указатель от метки вниз до дорожки
        self.create_line(x, MARKS_HEIGHT - 2, x, MARKS_HEIGHT + BAR_GAP + BAR_HEIGHT,
                         fill=color, width=1)
        # большая метка ▼
        top = 1.0
        bottom = MARKS_HEIGHT - 1
        half = MARK_WIDTH / 2
        self.create_polygon(x - half, top, x + half, top, x, bottom,
                            fill=color, outline=outline, width=1)

        if mark.duration > 0 and mark.end:
            end_x = min(self._time_to_x(mark.end), right)
            # полоса зоны под метками
            if end_x > x + 2:
                self.create_line(x, MARKS_HEIGHT + BAR_GAP - 1, end_x,
                                 MARKS_HEIGHT + BAR_GAP - 1, fill=color, width=1)
            # маленький маркер окончания зоны ▾
            if mark.end_set and end_x > x:
                ehalf = END_WIDTH / 2
                etop = MARKS_HEIGHT - 9
                ebottom = MARKS_HEIGHT - 2
                self.create_polygon(end_x - ehalf, etop, end_x + ehalf, etop,
                                    end_x, ebottom, fill=color, outline=outline, width=1)

    def _draw_time_label(self, x: float, seconds: float, left: float, right: float) -> None:
        text = f"{seconds:.2f} c"
        pad = 4
        width = len(text) * 6 + pad * 2
        bx = min(max(x - width / 2, left), max(left, right - width))
        top = MARKS_HEIGHT + BAR_GAP + BAR_HEIGHT + 2
        self.create_rectangle(bx, top, bx + width, top + 13,
                              fill=self._colors["window"],
                              outline=shift_color(self._colors["window"], 40))
        self.create_text(bx + width / 2, top + 6, text=text,
                         fill=self._colors["text"], font=("Segoe UI", 7))
