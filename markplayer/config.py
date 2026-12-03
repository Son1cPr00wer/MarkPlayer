"""Пользовательские настройки MarkPlayer: цвета интерфейса и поведение окна.

Настройки хранятся в JSON-файле в каталоге пользователя (на Windows — %APPDATA%).
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict

DEFAULT_COLORS: Dict[str, str] = {
    # фон окна и шапки (шапка всегда совпадает с фоном окна)
    "window": "#2f3136",
    # фон дорожки прогресс-бара
    "progress_track": "#40444b",
    # заполнение прогресс-бара
    "progress_fill": "#4a9eff",
    # фон кнопок
    "button": "#40444b",
    # фон нажатой/активной кнопки
    "button_active": "#4a9eff",
    # основной цвет текста и иконок
    "text": "#e6e6e6",
    # цвет метки, создаваемой по умолчанию
    "mark": "#ff5252",
}

COLOR_LABELS: Dict[str, str] = {
    "window": "Цвет окна (и шапки)",
    "progress_track": "Цвет прогресс-бара (фон)",
    "progress_fill": "Цвет прогресс-бара (заполнение)",
    "button": "Цвет кнопок",
    "button_active": "Цвет активных кнопок",
    "text": "Цвет текста",
    "mark": "Цвет новых меток",
}

FILE_FILTER = ("Аудио файлы", "*.mp3 *.wav *.ogg *.flac *.m4a")
MARK_FILTER = ("Метки MarkPlayer", "*_marks.xml *.xml")


def config_dir() -> str:
    """Каталог, где лежат настройки приложения."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MarkPlayer")
    return os.path.join(os.path.expanduser("~"), ".config", "markplayer")


def _normalize_hex(value: Any, fallback: str) -> str:
    """Приводит цвет к виду #rrggbb, иначе возвращает значение по умолчанию."""
    if isinstance(value, str):
        v = value.strip()
        if v.startswith("#") and len(v) == 7:
            try:
                int(v[1:], 16)
                return v.lower()
            except ValueError:
                pass
    return fallback


class Config:
    """Загружаемые/сохраняемые настройки приложения."""

    def __init__(self) -> None:
        self.path = os.path.join(config_dir(), "settings.json")
        self.colors: Dict[str, str] = dict(DEFAULT_COLORS)
        self.minimize_on_blur: bool = False
        self.load()

    # ------------------------------------------------------------------ io
    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        colors = raw.get("colors")
        if isinstance(colors, dict):
            for key, fallback in DEFAULT_COLORS.items():
                self.colors[key] = _normalize_hex(colors.get(key), fallback)
        self.minimize_on_blur = bool(raw.get("minimize_on_blur", False))

    def save(self) -> None:
        data = {"colors": self.colors, "minimize_on_blur": self.minimize_on_blur}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except OSError:
            # настройки не критичны: молча пропускаем ошибку записи
            pass

    def reset_colors(self) -> None:
        self.colors = dict(DEFAULT_COLORS)


def luminance(hex_color: str) -> float:
    """Относительная яркость цвета 0.0..1.0 (Rec. 709)."""
    hex_color = _normalize_hex(hex_color, "#000000")
    r, g, b = (int(hex_color[i : i + 2], 16) / 255.0 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_color(background: str, light: str = "#ffffff", dark: str = "#111111") -> str:
    """Текст для произвольного фона: яркий фон -> тёмный шрифт, тёмный -> светлый."""
    return dark if luminance(background) > 0.55 else light
