"""Векторные иконки, нарисованные прямо на tkinter.Canvas.

Векторы вместо шрифтов-эмодзи: иконки не зависят от установленного в системе
шрифта, чётко масштабируются и перекрашиваются в цвет из настроек.
"""

from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, Dict, Sequence, Tuple

Point = Tuple[float, float]


def _line(canvas: tk.Canvas, x0, y0, x1, y1, color, w):
    canvas.create_line(x0, y0, x1, y1, fill=color, width=w, capstyle="round",
                       joinstyle="round")


def _rect(canvas: tk.Canvas, x0, y0, x1, y1, color, w, fill=""):
    canvas.create_rectangle(x0, y0, x1, y1, outline=color, width=w, fill=fill)


def _poly(canvas: tk.Canvas, points: Sequence[Point], color, w, fill=""):
    flat = [c for pt in points for c in pt]
    canvas.create_polygon(*flat, outline=color, width=w, fill=fill, joinstyle="round")


def _open(canvas, s, color, w):  # папка
    h = s * 0.72
    _poly(canvas, [(-s / 2, h / 2 - h), (-s / 2 + s * 0.35, h / 2 - h),
                   (-s / 2 + s * 0.48, h / 2 - h * 0.72), (-s / 2, h / 2 - h * 0.72)],
          color, w)
    _rect(canvas, -s / 2, h / 2 - h * 0.72, s / 2, h / 2, color, w)


def _load(canvas, s, color, w):  # стрелка вниз в поддон — загрузка меток
    _line(canvas, 0, -s * 0.42, 0, s * 0.16, color, w)
    _poly(canvas, [(-s * 0.22, -s * 0.06), (0, s * 0.2), (s * 0.22, -s * 0.06)], color, w)
    _line(canvas, -s * 0.42, s * 0.42, s * 0.42, s * 0.42, color, w)


def _save(canvas, s, color, w):  # дискета — сохранение меток
    _rect(canvas, -s * 0.42, -s * 0.42, s * 0.42, s * 0.42, color, w)
    _rect(canvas, -s * 0.22, -s * 0.42, s * 0.12, -s * 0.14, color, w)
    _rect(canvas, -s * 0.24, s * 0.1, s * 0.24, s * 0.42, color, w)


def _settings(canvas, s, color, w):  # шестерёнка с зубьями и отверстием
    teeth = 8
    r_out, r_in = s * 0.5, s * 0.34
    step = 2 * math.pi / teeth
    top = step * 0.4  # угловая ширина вершины зуба
    gap = (step - top) / 2
    points = []
    for i in range(teeth):
        angle = i * step
        for a, radius in ((angle, r_in), (angle + gap, r_out),
                          (angle + gap + top, r_out), (angle + step, r_in)):
            points.append((math.cos(a) * radius, math.sin(a) * radius))
    flat = [c for point in points for c in point]
    canvas.create_polygon(*flat, outline=color, width=w, fill="", joinstyle="round")
    hole = s * 0.15
    canvas.create_oval(-hole, -hole, hole, hole, outline=color, width=w)


def _minimize(canvas, s, color, w):
    _line(canvas, -s * 0.32, 0, s * 0.32, 0, color, max(1, w))


def _expand(canvas, s, color, w):  # растянуть по горизонтали
    _line(canvas, -s * 0.4, 0, s * 0.4, 0, color, w)
    _line(canvas, -s * 0.4, 0, -s * 0.2, -s * 0.18, color, w)
    _line(canvas, -s * 0.4, 0, -s * 0.2, s * 0.18, color, w)
    _line(canvas, s * 0.4, 0, s * 0.2, -s * 0.18, color, w)
    _line(canvas, s * 0.4, 0, s * 0.2, s * 0.18, color, w)


def _close(canvas, s, color, w):
    _line(canvas, -s * 0.3, -s * 0.3, s * 0.3, s * 0.3, color, w)
    _line(canvas, s * 0.3, -s * 0.3, -s * 0.3, s * 0.3, color, w)


def _play(canvas, s, color, w):
    _poly(canvas, [(-s * 0.28, -s * 0.36), (-s * 0.28, s * 0.36), (s * 0.4, 0)],
          color, w, fill=color)


def _pause(canvas, s, color, w):
    _rect(canvas, -s * 0.32, -s * 0.36, -s * 0.1, s * 0.36, color, w, fill=color)
    _rect(canvas, s * 0.1, -s * 0.36, s * 0.32, s * 0.36, color, w, fill=color)


def _stop(canvas, s, color, w):
    _rect(canvas, -s * 0.32, -s * 0.32, s * 0.32, s * 0.32, color, w, fill=color)


def _loop(canvas, s, color, w):  # замкнутый круг из двух стрелок
    r = s * 0.34
    canvas.create_arc(-r, -r * 0.72, r, r * 0.72, start=20, extent=140, style="arc",
                      outline=color, width=w)
    canvas.create_arc(-r, -r * 0.72, r, r * 0.72, start=200, extent=140, style="arc",
                      outline=color, width=w)
    _poly(canvas, [(r * 0.9, -r * 0.72), (r * 0.95, -r * 0.15), (r * 0.3, -r * 0.45)],
          color, w)
    _poly(canvas, [(-r * 0.9, r * 0.72), (-r * 0.95, r * 0.15), (-r * 0.3, r * 0.45)],
          color, w)


def mark_banner_points(cx: float, top: float, size: float) -> list:
    """Точки знака метки: вымпел с V-вырезом сверху и острым низом.

    Общая геометрия для кнопки «поставить метку» и для флажков на прогресс-баре.
    """
    half = size * 0.34
    notch = size * 0.40
    shoulder = size * 0.70
    return [
        (cx - half, top),
        (cx, top + notch),
        (cx + half, top),
        (cx + half, top + shoulder),
        (cx, top + size),
        (cx - half, top + shoulder),
    ]


def _flag(canvas, s, color, w):  # знак метки: контурный вымпел с вырезом сверху
    stroke = max(1.0, s * 0.12)
    points = mark_banner_points(0.0, -s * 0.48, s * 0.96)
    _poly(canvas, points, color, stroke)


def _list(canvas, s, color, w):  # список меток
    for y in (-s * 0.3, 0, s * 0.3):
        canvas.create_oval(-s * 0.4, y - s * 0.06, -s * 0.28, y + s * 0.06,
                           outline="", fill=color)
        _line(canvas, -s * 0.16, y, s * 0.42, y, color, w)


def _check(canvas, s, color, w):
    _line(canvas, -s * 0.34, 0, -s * 0.06, s * 0.28, color, w)
    _line(canvas, -s * 0.06, s * 0.28, s * 0.38, -s * 0.28, color, w)


def _cross(canvas, s, color, w):
    _close(canvas, s * 0.8, color, w)


def _speed(canvas, s, color, w):  # спидометр
    r = s * 0.4
    canvas.create_arc(-r, -r, r, r, start=200, extent=140, style="arc", outline=color, width=w)
    _line(canvas, 0, 0, r * 0.62, -r * 0.52, color, w)


ICONS: Dict[str, Callable] = {
    "open": _open,
    "load": _load,
    "save": _save,
    "settings": _settings,
    "minimize": _minimize,
    "expand": _expand,
    "close": _close,
    "play": _play,
    "pause": _pause,
    "stop": _stop,
    "loop": _loop,
    "flag": _flag,
    "list": _list,
    "check": _check,
    "cross": _cross,
    "speed": _speed,
}


def draw_icon(canvas: tk.Canvas, name: str, cx: float, cy: float, size: float,
              color: str, stroke: float = 1.6) -> Tuple:
    """Рисует иконку ``name`` в центре (cx, cy) и возвращает id созданных items."""
    painter = ICONS.get(name)
    if painter is None:
        return ()
    before = set(canvas.find_all())
    painter(canvas, size, color, stroke)
    items = tuple(i for i in canvas.find_all() if i not in before)
    for item in items:
        canvas.move(item, cx, cy)
    return items
