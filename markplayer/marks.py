"""Модель меток и их хранение в XML рядом с аудиофайлом.

Файл меток называется как аудиофайл с суффиксом ``_marks.xml`` и хранит
тайминги, комментарии, цвета, длительность метки и длительность песни.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable, List, Optional

MARK_SUFFIX = "_marks.xml"
ROOT_TAG = "marks"
FORMAT_VERSION = "1"


@dataclass
class Mark:
    """Одна закладка: начало, длительность, цвет и комментарий."""

    start: float
    duration: float = 0.0
    color: str = "#ff5252"
    comment: str = ""
    id: int = 0

    @property
    def end(self) -> float:
        return self.start + self.duration

    def copy(self) -> "Mark":
        return Mark(self.start, self.duration, self.color, self.comment, self.id)


def marks_path_for(audio_path: str) -> str:
    """Путь к файлу меток рядом с аудиофайлом."""
    base, _ = os.path.splitext(audio_path)
    return base + MARK_SUFFIX


def _as_float(value: Optional[str], default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class MarkStore:
    """Список меток текущего трека + чтение/запись XML."""

    def __init__(self) -> None:
        self.marks: List[Mark] = []
        self.audio_name: str = ""
        self.audio_duration: float = 0.0
        self.path: Optional[str] = None
        self.dirty: bool = False
        self._next_id = 1

    # ------------------------------------------------------------- коллекция
    def clear(self, path: Optional[str] = None) -> None:
        self.marks = []
        self.audio_name = ""
        self.audio_duration = 0.0
        self.path = path
        self.dirty = False
        self._next_id = 1

    def _take_id(self) -> int:
        used = {m.id for m in self.marks}
        while self._next_id in used:
            self._next_id += 1
        new_id = self._next_id
        self._next_id += 1
        return new_id

    def sorted(self) -> List[Mark]:
        return sorted(self.marks, key=lambda m: m.start)

    def add(self, start: float, duration: float, color: str, comment: str = "") -> Mark:
        mark = Mark(
            start=max(0.0, float(start)),
            duration=max(0.0, float(duration)),
            color=color,
            comment=comment,
            id=self._take_id(),
        )
        self.marks.append(mark)
        self.dirty = True
        return mark

    def remove(self, mark: Mark) -> None:
        if mark in self.marks:
            self.marks.remove(mark)
            self.dirty = True

    def default_duration(self, start: float) -> float:
        """Длительность по умолчанию: до следующей метки либо до конца трека."""
        following = [m.start for m in self.marks if m.start > start]
        limit = min(following) if following else self.audio_duration
        return max(0.0, limit - start)

    def previous_before(self, position: float) -> Optional[Mark]:
        """Последняя метка строго левее указанной позиции."""
        candidates = [m for m in self.marks if m.start < position - 1e-6]
        return max(candidates, key=lambda m: m.start) if candidates else None

    def current_at(self, position: float) -> Optional[Mark]:
        """Метка, внутри которой находится позиция (для режима loop)."""
        best: Optional[Mark] = None
        for mark in self.marks:
            if mark.start <= position + 1e-6 and (best is None or mark.start > best.start):
                best = mark
        return best

    def reindex_durations(self, keep: Iterable[Mark] = ()) -> None:
        """Пересчитывает «хвосты» меток, у которых не задана своя длительность."""
        keep_ids = {id(m) for m in keep}
        ordered = self.sorted()
        for index, mark in enumerate(ordered):
            if id(mark) in keep_ids or mark.duration > 0:
                continue
            nxt = ordered[index + 1].start if index + 1 < len(ordered) else self.audio_duration
            mark.duration = max(0.0, nxt - mark.start)

    # ------------------------------------------------------------------- XML
    def to_xml(self) -> str:
        root = ET.Element(
            ROOT_TAG,
            {
                "version": FORMAT_VERSION,
                "audio": self.audio_name,
                "duration": f"{self.audio_duration:.3f}",
            },
        )
        for mark in self.sorted():
            element = ET.SubElement(
                root,
                "mark",
                {
                    "id": str(mark.id),
                    "start": f"{mark.start:.3f}",
                    "duration": f"{mark.duration:.3f}",
                    "color": mark.color,
                },
            )
            element.text = mark.comment
        ET.indent(root, space="  ")
        return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(
            root, encoding="unicode"
        )

    def save(self, path: Optional[str] = None) -> str:
        target = path or self.path
        if not target:
            raise ValueError("Не задан путь для сохранения меток")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(self.to_xml())
        self.path = target
        self.dirty = False
        return target

    def load(self, path: str) -> None:
        tree = ET.parse(path)
        root = tree.getroot()
        if root.tag != ROOT_TAG:
            raise ValueError("Файл не является файлом меток MarkPlayer")
        marks: List[Mark] = []
        max_id = 0
        for element in root.findall("mark"):
            mark = Mark(
                start=_as_float(element.get("start")),
                duration=_as_float(element.get("duration")),
                color=element.get("color") or "#ff5252",
                comment=(element.text or "").strip(),
                id=int(_as_float(element.get("id"), 0)),
            )
            if mark.id <= 0:
                mark.id = max_id + 1
            max_id = max(max_id, mark.id)
            marks.append(mark)
        self.marks = marks
        self.audio_name = root.get("audio") or ""
        self.audio_duration = _as_float(root.get("duration"))
        self.path = path
        self.dirty = False
        self._next_id = max_id + 1
