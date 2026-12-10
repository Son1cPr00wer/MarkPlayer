"""Модель меток и их хранение в XML рядом с аудиофайлом.

Файл меток называется как аудиофайл с суффиксом ``_marks.xml`` и хранит
тайминги, комментарии, цвета, длительность метки и длительность песни.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional

MARK_SUFFIX = "_marks.xml"
ROOT_TAG = "marks"
FORMAT_VERSION = "1"
MIN_MARK_DURATION = 0.01  # длительность метки-точки, пока не задано окончание зоны
ZONE_TOLERANCE = 1e-9


@dataclass
class Mark:
    """Одна закладка: начало, длительность, цвет и комментарий."""

    start: float
    duration: float = MIN_MARK_DURATION
    color: str = "#ff5252"
    comment: str = ""
    id: int = 0
    # задано ли окончание зоны (ПКМ): влияет на отрисовку и поведение ПКМ
    end_set: bool = False

    @property
    def end(self) -> float:
        return self.start + self.duration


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
        self.audio_path: Optional[str] = None  # путь к аудиофайлу (не к меткам!)
        self.path: Optional[str] = None        # путь к XML меток
        self.dirty: bool = False
        self._next_id = 1

    # ------------------------------------------------------------- коллекция
    def clear(self, audio_path: Optional[str] = None) -> None:
        """Сбрасывает метки для нового трека.

        ``audio_path`` — путь к аудиофайлу: файл меток рядом с ним
        (``<имя>_marks.xml``) определяется при сохранении, а не здесь,
        иначе автосохранение затирало бы сам аудиофайл.
        """
        self.marks = []
        self.audio_duration = 0.0
        self.audio_path = audio_path
        self.audio_name = os.path.basename(audio_path) if audio_path else ""
        self.path = None
        self.dirty = False
        self._next_id = 1

    def save_path(self) -> Optional[str]:
        """Куда сохранять метки: выбранный XML или рядом с аудиофайлом."""
        if self.path:
            return self.path
        if self.audio_path:
            return marks_path_for(self.audio_path)
        return None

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
        """Длительность метки без заданного окончания зоны — 0.01 с."""
        return MIN_MARK_DURATION

    def previous_before(self, position: float) -> Optional[Mark]:
        """Последняя метка строго левее указанной позиции."""
        candidates = [m for m in self.marks if m.start < position - 1e-6]
        return max(candidates, key=lambda m: m.start) if candidates else None

    def loop_bounds(self, mark: Mark, audio_duration: float) -> tuple:
        """Отрезок для зацикливания выбранной метки.

        У зоны (метка с окончанием) зацикливаем её саму, у метки-точки —
        от метки до следующей метки (или до конца трека).
        """
        if mark.duration > MIN_MARK_DURATION + ZONE_TOLERANCE:
            return mark.start, max(mark.end, mark.start + MIN_MARK_DURATION)
        end = float(audio_duration)
        for other in self.marks:
            if other.start > mark.start + 1e-6 and other.start < end:
                end = other.start
        return mark.start, max(mark.start + MIN_MARK_DURATION, end)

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
            attrs = {
                "id": str(mark.id),
                "start": f"{mark.start:.3f}",
                "duration": f"{mark.duration:.3f}",
                "color": mark.color,
            }
            if mark.end_set:
                attrs["zone"] = "1"
            element = ET.SubElement(root, "mark", attrs)
            element.text = mark.comment
        ET.indent(root, space="  ")
        return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(
            root, encoding="unicode"
        )

    def save(self, path: Optional[str] = None) -> str:
        target = path or self.save_path()
        if not target:
            raise ValueError("Не задан путь для сохранения меток")
        # страховка: файл меток никогда не должен совпадать с аудиофайлом
        if self.audio_path and os.path.abspath(target) == os.path.abspath(self.audio_path):
            raise ValueError("Путь меток совпадает с аудиофайлом — сохранение отменено")
        # пишем через временный файл: сбой посреди записи не испортит метки
        tmp = target + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.to_xml())
            os.replace(tmp, target)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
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
            duration = max(0.0, _as_float(element.get("duration")))
            zone = element.get("zone")
            mark = Mark(
                start=max(0.0, _as_float(element.get("start"))),
                duration=duration,
                color=element.get("color") or "#ff5252",
                comment=(element.text or "").strip(),
                id=int(_as_float(element.get("id"), 0)),
                # старые файлы без атрибута zone: зона — всё, что длиннее точки
                end_set=(zone == "1") if zone is not None
                else duration > MIN_MARK_DURATION + ZONE_TOLERANCE,
            )
            if mark.id <= 0:
                mark.id = max_id + 1
            max_id = max(max_id, mark.id)
            marks.append(mark)
        self.marks = marks
        self.audio_name = root.get("audio") or self.audio_name
        self.audio_duration = _as_float(root.get("duration"))
        self.path = path
        self.dirty = False
        self._next_id = max_id + 1
