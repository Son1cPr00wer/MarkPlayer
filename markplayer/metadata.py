"""Чтение исполнителя и названия из тегов аудиофайла.

Используется ``mutagen`` (необязательная зависимость): если модуль не
установлен или файл без тегов, показываем имя файла без расширения.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:  # mutagen — необязательная зависимость, приложение работает и без неё
    from mutagen import File as MutagenFile
except Exception:  # pragma: no cover — нет пакета или сломана установка
    MutagenFile = None


@dataclass
class TrackInfo:
    """Подпись трека для шапки окна."""

    artist: str = ""
    title: str = ""
    fallback: str = ""

    @property
    def display(self) -> str:
        """«Исполнитель — Название» либо запасной текст (имя файла)."""
        parts = [part for part in (self.artist, self.title) if part]
        if parts:
            return " — ".join(parts)
        return self.fallback


def _first(tags, key: str) -> str:
    value = tags.get(key)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value).strip() if value else ""


def read_track_info(path: str) -> TrackInfo:
    """Возвращает исполнителя и название; при отсутствии тегов — имя файла."""
    fallback = os.path.splitext(os.path.basename(path))[0]
    info = TrackInfo(fallback=fallback)
    if MutagenFile is None:
        return info
    try:
        audio = MutagenFile(path, easy=True)
    except Exception:
        return info
    if not audio or not getattr(audio, "tags", None):
        return info
    tags = audio.tags
    try:
        info.artist = _first(tags, "artist")
        info.title = _first(tags, "title")
    except Exception:
        pass
    if not info.title:
        # easy-теги есть не у всех форматов; пробуем «сырые» ключи
        try:
            raw = MutagenFile(path)
            if raw and raw.tags:
                info.artist = info.artist or str(raw.tags.get("TPE1", "") or "").strip()
                info.title = info.title or str(raw.tags.get("TIT2", "") or "").strip()
        except Exception:
            pass
    return info
