"""Аудио-движок MarkPlayer на miniaudio.

Файл целиком декодируется в PCM (44.1 кГц, стерео, int16), дальше кадры отдаются
callback-генератором в поток воспроизведения. Позиция, скорость и зацикливание
управляются из генератора, поэтому смена скорости и loop применяются сразу.
"""

from __future__ import annotations

import threading
from typing import Iterator, Optional

import numpy as np

try:  # miniaudio устанавливается из requirements.txt
    import miniaudio
except Exception as exc:  # pragma: no cover — ImportError или ошибка загрузки DLL
    miniaudio = None
    _MINIAUDIO_ERROR = exc
else:
    _MINIAUDIO_ERROR = None

TARGET_RATE = 44100
TARGET_CHANNELS = 2
MIN_SPEED = 0.1
MAX_SPEED = 4.0


class AudioError(RuntimeError):
    """Ошибка загрузки или воспроизведения аудио."""


class AudioPlayer:
    """Плеер с поддержкой паузы, перемотки, скорости и зацикливания отрезка."""

    def __init__(self) -> None:
        self._device = None
        self._data: Optional[np.ndarray] = None
        self._frames = 0
        self._pos = 0.0  # позиция в кадрах (float — из-за нецелой скорости)
        self._speed = 1.0
        self._volume = 1.0
        self._playing = False
        self._generation = 0
        self._lock = threading.Lock()
        self._loop_enabled = False
        self._loop_start = 0.0
        self._loop_end = 0.0
        self._finished = threading.Event()
        self.file_path: Optional[str] = None

    # ------------------------------------------------------------- загрузка
    @property
    def loaded(self) -> bool:
        return self._data is not None

    @property
    def duration(self) -> float:
        """Длительность трека в секундах."""
        return self._frames / TARGET_RATE if self._frames else 0.0

    @property
    def position(self) -> float:
        """Текущая позиция в секундах."""
        with self._lock:
            return self._pos / TARGET_RATE

    @property
    def playing(self) -> bool:
        return self._playing

    def load(self, path: str) -> float:
        """Декодирует файл и сбрасывает позицию в начало."""
        if miniaudio is None:
            reason = f"{type(_MINIAUDIO_ERROR).__name__}: {_MINIAUDIO_ERROR}"
            raise AudioError(
                "Не удалось загрузить miniaudio.\n"
                f"{reason}\n\n"
                "Установите зависимости: pip install -r requirements.txt"
            ) from _MINIAUDIO_ERROR
        self.stop()
        # Читаем файл сами и декодируем из памяти: miniaudio.decode_file на Windows
        # не открывает пути с не-ASCII символами (кириллица) и возвращает «файл не найден».
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            raise AudioError(f"Не удалось открыть файл: {exc}") from exc
        try:
            decoded = miniaudio.decode(
                raw,
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=TARGET_CHANNELS,
                sample_rate=TARGET_RATE,
            )
        except Exception as exc:
            raise AudioError(
                "Файл повреждён или его формат не поддерживается.\n"
                f"Детали: {exc}"
            ) from exc
        pcm = np.frombuffer(decoded.samples, dtype=np.int16)
        pcm = np.ascontiguousarray(pcm.reshape(-1, TARGET_CHANNELS))
        self._finished.clear()
        with self._lock:
            self._data = pcm
            self._frames = int(pcm.shape[0])
            self._pos = 0.0
            self._loop_start = 0.0
            self._loop_end = float(self._frames)
        self.file_path = path
        return self.duration

    def unload(self) -> None:
        self.stop()
        with self._lock:
            self._data = None
            self._frames = 0
            self._pos = 0.0
        self.file_path = None

    # --------------------------------------------------------- воспроизведение
    def _ensure_device(self):
        if self._device is None:
            self._device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=TARGET_CHANNELS,
                sample_rate=TARGET_RATE,
                buffersize_msec=120,
                app_name="MarkPlayer",
            )
        return self._device

    def play(self) -> None:
        if self._data is None or self._playing:
            return
        self._finished.clear()
        with self._lock:
            if self._pos >= self._frames - 1:
                self._pos = 0.0
            self._generation += 1
            generation = self._generation
        self._playing = True
        try:
            gen = self._stream(generation)
            next(gen)  # priming: advance to first yield, so send() works
            self._ensure_device().start(gen)
        except Exception as exc:
            self._playing = False
            raise AudioError(f"Ошибка воспроизведения: {exc}") from exc

    def pause(self) -> None:
        """Останавливает поток, сохраняя позицию."""
        if not self._playing:
            return
        self._teardown()

    def stop(self) -> None:
        """Останавливает воспроизведение и уходит в начало."""
        self._teardown()
        with self._lock:
            self._pos = 0.0

    def toggle(self) -> bool:
        """Пробел/кнопка play-pause. Возвращает новое состояние «играет»."""
        if self._playing:
            self.pause()
        else:
            self.play()
        return self._playing

    def seek(self, seconds: float) -> None:
        with self._lock:
            if self._frames:
                self._pos = min(max(0.0, seconds), self.duration) * TARGET_RATE
                self._pos = float(min(self._pos, self._frames - 1))

    def set_speed(self, speed: float) -> None:
        """Новая скорость применяется на следующем блоке, без перезапуска."""
        with self._lock:
            self._speed = min(MAX_SPEED, max(MIN_SPEED, float(speed)))

    @property
    def speed(self) -> float:
        with self._lock:
            return self._speed

    def set_volume(self, volume: float) -> None:
        """Громкость 0.0..1.0; применяется к следующему блоку кадров."""
        with self._lock:
            self._volume = min(1.0, max(0.0, float(volume)))

    @property
    def volume(self) -> float:
        with self._lock:
            return self._volume

    def set_loop(self, enabled: bool, start: float = 0.0, end: Optional[float] = None) -> None:
        """Зацикливание отрезка (секунды). end=None — до конца трека."""
        with self._lock:
            self._loop_enabled = bool(enabled)
            self._loop_start = float(max(0.0, start))
            finish = self._frames / TARGET_RATE if end is None else float(end)
            self._loop_end = float(max(self._loop_start, min(finish, self.duration)))

    def invalidate_loop(self) -> None:
        """Сбрасывает границы loop, если метка изменилась или удалена."""
        with self._lock:
            if self._loop_enabled:
                self._loop_start = 0.0
                self._loop_end = float(self._frames)

    def take_finished(self) -> bool:
        """True один раз после естественного окончания трека.

        Флаг ставит поток воспроизведения, снимает — главный поток, поэтому
        Tk-вызовы никогда не происходят из аудио-потока.
        """
        if not self._finished.is_set():
            return False
        self._finished.clear()
        return True

    # --------------------------------------------------------------- внутреннее
    def _teardown(self) -> None:
        with self._lock:
            self._generation += 1
        self._playing = False
        device = self._device
        if device is not None:
            try:
                device.stop()
            except Exception:
                pass

    def _stream(self, generation: int) -> Iterator[bytes]:
        """Генератор PCM для miniaudio.PlaybackDevice.

        miniaudio присылает через send() нужное число выходных кадров; генератор
        обязан вернуть ровно столько же. Скорость меняется без перезапуска потока:
        нужное число кадров берётся с шагом speed по исходной позиции.
        """
        requested = yield b""  # priming: miniaudio пришлёт размер буфера
        finished = False
        while True:
            framecount = int(requested or 0)
            if framecount <= 0:
                requested = yield b""
                continue
            with self._lock:
                if generation != self._generation:
                    return
                data = self._data
                frames = int(self._frames)
                pos = self._pos
                speed = max(MIN_SPEED, self._speed)
                volume = self._volume
                loop = self._loop_enabled and self._loop_end > self._loop_start
                loop_start = self._loop_start * TARGET_RATE
                loop_end = min(self._loop_end * TARGET_RATE, float(frames))

            if data is None or frames < 2:
                return

            # границы отрезка, по которому идём
            if loop:
                seg_start, seg_end = loop_start, max(loop_start + 1.0, loop_end)
            else:
                seg_start, seg_end = 0.0, float(frames - 1)

            if not loop and pos >= seg_end:
                finished = True
                break

            # сколько исходных кадров съедаем и куда придём
            consumed = framecount * speed
            end_pos = pos + consumed
            if loop and end_pos >= seg_end:
                # заворачиваем внутри цикла: индекс = seg_start + ((pos-seg_start) mod len)
                length = seg_end - seg_start
                rel = (pos - seg_start) % length
                idx = seg_start + (rel + np.arange(framecount, dtype=np.float64) * speed) % length
                new_pos = seg_start + (rel + framecount * speed) % length
            elif not loop and end_pos >= seg_end:
                idx = pos + np.arange(framecount, dtype=np.float64) * speed
                np.clip(idx, 0.0, float(frames - 1), out=idx)
                new_pos = float(frames - 1)
                finished = True
            else:
                idx = pos + np.arange(framecount, dtype=np.float64) * speed
                np.clip(idx, 0.0, float(frames - 1), out=idx)
                new_pos = end_pos

            i0 = np.floor(idx).astype(np.int64)
            np.clip(i0, 0, frames - 1, out=i0)
            if speed == 1.0 and volume >= 0.999:
                chunk = data[i0]
            else:
                if speed == 1.0:
                    samples = data[i0].astype(np.float32)
                else:
                    i1 = np.minimum(i0 + 1, frames - 1)
                    frac = (idx - i0).astype(np.float32)[:, None]
                    low = data[i0].astype(np.float32)
                    high = data[i1].astype(np.float32)
                    samples = low + (high - low) * frac
                if volume < 0.999:
                    samples *= volume
                chunk = np.rint(samples).astype(np.int16)

            with self._lock:
                if generation != self._generation:
                    return
                self._pos = float(min(new_pos, frames - 1))

            requested = yield chunk.tobytes()
            if finished:
                break

        self._playing = False
        if finished:
            with self._lock:
                self._pos = float(self._frames - 1) if self._frames else 0.0
            # только флаг: Tk-вызовы делает главный поток по этому событию
            self._finished.set()

    # ------------------------------------------------------------------ cleanup
    def close(self) -> None:
        self._teardown()
        device = self._device
        self._device = None
        if device is not None:
            try:
                device.close()
            except Exception:
                pass
