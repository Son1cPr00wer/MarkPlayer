"""Иконки интерфейса.

Используются символы системного шрифта: они сглажены ClearType и выглядят
аккуратно на любом DPI. Векторных запасных вариантов больше нет — для всех
кнопок нужные глифы есть в Segoe UI Symbol.
"""

from __future__ import annotations

import tkinter as tk
from typing import Dict, Tuple

# Символы из системного шрифта: (глиф, множитель размера, сдвиг по Y в px)
GLYPHS: Dict[str, Tuple[str, float, float]] = {
    "open": ("\U0001F5C1", 1.00, 0.0),       # 🗁 папка
    "load": ("\u2B73", 1.00, 0.0),           # ⭳ стрелка вниз
    "save": ("\U0001F5AB", 1.00, 0.0),       # 🖫 дискета
    "settings": ("\u2699", 1.00, 0.0),       # ⚙ шестерёнка
    "minimize": ("\U0001F5D5", 1.10, -1.0),  # 🗕 свернуть
    "topmost": ("\U0001F588", 0.95, 0.0),    # 📌 всегда сверху
    "expand": ("\u2B0C", 1.00, 0.0),         # ⬌ растянуть
    "narrow": ("\u21E5\u21E4", 0.90, 0.0),   # ⇥⇤ сузить
    "close": ("\U0001F5D9", 1.05, 0.0),      # 🗙 закрыть
    "play": ("\u25B6", 0.95, 0.0),           # ▶ играть
    "pause": ("\u23F8", 0.95, 0.0),          # ⏸ пауза
    "stop": ("\u23F9", 0.95, 0.0),           # ⏹ стоп
    "loop": ("\u21BB", 1.00, 0.0),           # ↻ зациклить
    "flag": ("\u25BC", 0.90, 0.0),           # ▼ метка
    "list": ("\u2261", 1.10, 0.0),           # ≡ список меток
    "check": ("\u2713", 1.05, 0.0),          # ✓ сохранить комментарий
    "cross": ("\u2715", 1.00, 0.0),          # ✕ удалить метку
}

FONT_FAMILY = "Segoe UI Symbol"


def draw_icon(canvas: tk.Canvas, name: str, cx: float, cy: float, size: float,
              color: str) -> Tuple:
    """Рисует иконку ``name`` с центром в (cx, cy) и возвращает id элементов."""
    spec = GLYPHS.get(name)
    if spec is None:
        return ()
    glyph, scale, dy = spec
    return (canvas.create_text(
        cx, cy + dy, text=glyph, fill=color, anchor="center",
        font=(FONT_FAMILY, max(7, int(round(size * scale)))),
    ),)
