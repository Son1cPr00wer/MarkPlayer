"""Пользовательские настройки MarkPlayer: цвета, поведение окна и горячие клавиши.

Настройки хранятся в INI-файле в каталоге пользователя (на Windows — %APPDATA%).
Старый файл settings.json читается один раз для переноса настроек.
"""

from __future__ import annotations

import configparser
import json
import os
import random
import sys
from typing import Any, Dict, Optional

SETTINGS_FILE = "settings.ini"
LEGACY_SETTINGS_FILE = "settings.json"
DEFAULT_MARK_COLOR = "#ff5252"
DEFAULT_VOLUME = 0.5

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
}

COLOR_LABELS: Dict[str, str] = {
    "window": "Цвет окна (и шапки)",
    "progress_track": "Цвет прогресс-бара (фон)",
    "progress_fill": "Цвет прогресс-бара (заполнение)",
    "button": "Цвет кнопок",
    "button_active": "Цвет активных кнопок",
    "text": "Цвет текста",
}

# Палитра новых меток: различимые оттенки, на которых читается и белый,
# и тёмный текст. Цвет каждой новой метки случаен — так метки не путаются.
MARK_PALETTE = (
    "#e57373", "#f06292", "#ba68c8", "#9575cd", "#7986cb", "#64b5f6",
    "#4fc3f7", "#4dd0e1", "#4db6ac", "#81c784", "#aed581", "#ffb74d",
    "#ff8a65", "#a1887f",
)

# Действие -> клавиша. Порядок задаёт порядок строк в настройках.
DEFAULT_HOTKEYS: Dict[str, str] = {
    "play_pause": "space",
    "stop": "s",
    "speed": "v",
    "loop": "l",
    "mark": "m",
    "list": "Tab",
    "delete": "Delete",
}

HOTKEY_LABELS: Dict[str, str] = {
    "play_pause": "Играть / Пауза",
    "stop": "Стоп",
    "speed": "Следующее замедление",
    "loop": "Зацикливание",
    "mark": "Поставить метку",
    "list": "Список меток",
    "delete": "Удалить метку",
}

# Привычные варианты записи клавиши -> имя, которое приходит в event.keysym
_CANONICAL_KEYS = {
    "spacebar": "space",
    "space": "space",
    "tab": "Tab",
    "delete": "Delete",
    "del": "Delete",
    "return": "Return",
    "enter": "Return",
    "escape": "Escape",
    "esc": "Escape",
    "backspace": "BackSpace",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
}

_KEY_LABELS = {
    "space": "Пробел",
    "Return": "Enter",
    "Escape": "Esc",
    "BackSpace": "Backspace",
}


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


def normalize_keysym(value: Optional[str]) -> str:
    """Приводит запись клавиши к виду event.keysym ('' — клавиша не задана)."""
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) == 1:
        return text.lower()
    return _CANONICAL_KEYS.get(text.lower(), text)


def hotkey_label(sequence: Optional[str]) -> str:
    """Подпись клавиши для интерфейса."""
    key = normalize_keysym(sequence)
    if not key:
        return "не задана"
    if key in _KEY_LABELS:
        return _KEY_LABELS[key]
    return key.upper() if len(key) == 1 else key


def random_mark_color(exclude: Optional[str] = None) -> str:
    """Случайный цвет метки; не совпадает с ``exclude`` (цветом предыдущей)."""
    choices = [c for c in MARK_PALETTE if c.lower() != (exclude or "").lower()]
    return random.choice(choices or list(MARK_PALETTE))


class Config:
    """Загружаемые/сохраняемые настройки приложения."""

    def __init__(self) -> None:
        self.path = os.path.join(config_dir(), SETTINGS_FILE)
        self.legacy_path = os.path.join(config_dir(), LEGACY_SETTINGS_FILE)
        self.colors: Dict[str, str] = dict(DEFAULT_COLORS)
        self.minimize_on_blur: bool = False
        self.always_on_top: bool = False
        self.hotkeys: Dict[str, str] = dict(DEFAULT_HOTKEYS)
        self.volume: float = DEFAULT_VOLUME
        if not self.load():
            self._load_legacy()

    # ------------------------------------------------------------------ io
    def load(self) -> bool:
        """Читает settings.ini. Возвращает False, если файла нет или он битый."""
        parser = configparser.ConfigParser(interpolation=None)
        try:
            read = parser.read(self.path, encoding="utf-8")
        except (OSError, configparser.Error):
            return False
        if not read:
            return False

        if parser.has_section("colors"):
            for key, fallback in DEFAULT_COLORS.items():
                self.colors[key] = _normalize_hex(
                    parser.get("colors", key, fallback=fallback), fallback
                )
        if parser.has_section("window"):
            self.minimize_on_blur = parser.getboolean(
                "window", "minimize_on_blur", fallback=False
            )
            self.always_on_top = parser.getboolean(
                "window", "always_on_top", fallback=False
            )
        if parser.has_section("hotkeys"):
            for action, default in DEFAULT_HOTKEYS.items():
                raw = parser.get("hotkeys", action, fallback=None)
                self.hotkeys[action] = default if raw is None else normalize_keysym(raw)
        if parser.has_section("playback"):
            try:
                raw_volume = float(parser.get("playback", "volume", fallback=DEFAULT_VOLUME))
            except (TypeError, ValueError):
                raw_volume = DEFAULT_VOLUME
            self.volume = min(1.0, max(0.0, raw_volume))
        return True

    def _load_legacy(self) -> None:
        """Однократный перенос настроек из прежнего settings.json."""
        try:
            with open(self.legacy_path, "r", encoding="utf-8") as fh:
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
        self.save()

    def save(self) -> None:
        parser = configparser.ConfigParser(interpolation=None)
        parser["colors"] = dict(self.colors)
        parser["window"] = {
            "minimize_on_blur": "true" if self.minimize_on_blur else "false",
            "always_on_top": "true" if self.always_on_top else "false",
        }
        parser["hotkeys"] = {action: self.hotkeys.get(action, "") for action in DEFAULT_HOTKEYS}
        parser["playback"] = {"volume": f"{self.volume:.2f}"}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fh:
                parser.write(fh)
        except OSError:
            # настройки не критичны: молча пропускаем ошибку записи
            pass


def luminance(hex_color: str) -> float:
    """Относительная яркость цвета 0.0..1.0 (Rec. 709)."""
    hex_color = _normalize_hex(hex_color, "#000000")
    r, g, b = (int(hex_color[i : i + 2], 16) / 255.0 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_color(background: str, light: str = "#ffffff", dark: str = "#111111") -> str:
    """Текст для произвольного фона: яркий фон -> тёмный шрифт, тёмный -> светлый."""
    return dark if luminance(background) > 0.55 else light
