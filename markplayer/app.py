"""Главное приложение MarkPlayer — точка входа и оркестровка компонентов."""

from __future__ import annotations

import os
import sys
import ctypes
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Dict, Optional

from .audio import AudioPlayer, AudioError
from .config import Config, normalize_keysym, random_mark_color
from .marks import MIN_MARK_DURATION, Mark, MarkStore, marks_path_for
from .metadata import read_track_info
from .titlebar import TitleBar
from .progress import ProgressCanvas
from .controls import ControlsBar
from .marklist import MarkListPanel
from .settingsdialog import SettingsDialog
from .widgets import ToolTip
from . import win32

BASE_WIDTH = 600
BASE_HEIGHT = 136   # стартовая высота; дальше окно подстраивается под содержимое
APP_USER_MODEL_ID = "Son1cPr00wer.MarkPlayer"


def resource_path(*parts: str) -> str:
    """Путь к ресурсу и в исходниках, и в одномфайловой сборке PyInstaller."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


class MarkPlayerApp:
    """Оркестратор: собирает все виджеты, привязывает события и управляет состоянием."""

    def __init__(self) -> None:
        self.config = Config()
        self.colors: Dict[str, str] = dict(self.config.colors)
        self.player = AudioPlayer()
        self.store = MarkStore()
        self._selected_mark: Optional[Mark] = None
        self._list_visible = False
        self._window_expanded = False
        self._saved_geometry: Optional[tuple] = None
        self._playing = False
        self._loop_enabled = False
        self._loop_bounds: tuple = (0.0, 0.0)
        self._always_on_top = bool(self.config.always_on_top)
        self._settings_dialog: Optional[SettingsDialog] = None
        self._hotkey_actions = {
            "play_pause": self._play_pause,
            "stop": self._stop,
            "speed": self._cycle_speed,
            "loop": self._toggle_loop,
            "mark": self._place_mark,
            "list": self._toggle_list,
            "delete": self._delete_selected,
        }

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.geometry(f"{BASE_WIDTH}x{BASE_HEIGHT}")
        self.root.configure(background=self.colors["window"])
        self.root.title("MarkPlayer")

        self._build_ui()
        self._setup_bindings()
        self.controls.set_volume(self.config.volume)
        self.player.set_volume(self.config.volume)

        self.root.bind("<FocusOut>", self._on_focus_out)
        self.root.after(50, self._finalize_window)
        self.root.after(80, self._tick)

        # скрыть панель меток по умолчанию
        self.marklist.pack_forget()

    # -------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        # ---------- Title Bar ----------
        self.titlebar = TitleBar(
            self.root,
            on_open=self._open_file,
            on_load_marks=self._load_marks,
            on_save_marks=self._save_marks,
            on_settings=self._open_settings,
            on_minimize=self._minimize,
            on_expand=self._toggle_expand,
            on_close=self._quit,
            colors=self.colors,
            on_topmost=self._toggle_topmost,
        )
        self.titlebar.bind_expand(self._toggle_expand)
        self.titlebar.pack(fill="x")

        # ---------- Progress Bar ----------
        self.progress = ProgressCanvas(self.root, self.colors)
        self.progress.bind_commands(
            on_seek=self._on_seek,
            on_add_mark=self._on_add_mark,
            on_mark_click=self._on_mark_click,
            on_add_region=self._on_add_region,
        )
        self.progress.pack(fill="x", padx=4, pady=(4, 0))

        # ---------- Controls ----------
        self.controls = ControlsBar(self.root, self.colors)
        self.controls.bind_commands(
            on_play=self._play_pause,
            on_stop=self._stop,
            on_speed=self._set_slow_speed,
            on_reset_speed=self._reset_speed,
            on_loop=self._toggle_loop,
            on_place_mark=self._place_mark,
            on_toggle_list=self._toggle_list,
            on_volume=self._set_volume,
            on_volume_commit=self._save_volume,
        )
        self.controls.pack(fill="x", padx=4, pady=(4, 0))

        # ---------- Mark List ----------
        self.marklist = MarkListPanel(self.root, self.colors)
        self.marklist.pack(fill="both", padx=4, pady=2)
        self.marklist.pack_forget()  # скрыта по умолчанию
        self._setup_marklist_bindings()

    def _setup_marklist_bindings(self) -> None:
        self.marklist.on_select = self._on_select
        self.marklist.on_seek = self._on_seek_mark
        self.marklist.on_comment = self._on_update_comment
        self.marklist.on_color = self._on_update_color
        self.marklist.on_delete = self._on_delete_mark

    def _update_list_visibility(self) -> None:
        if self._list_visible:
            self.marklist.pack(fill="both", padx=4, pady=(2, 2))
        else:
            self.marklist.pack_forget()
        self.root.update_idletasks()
        h = self._content_height()
        # сохраняем позицию окна, меняем только высоту
        x, y, width, _height = self._window_rect()
        win32.set_rect(self.root, x, y, width, h)

    def _content_height(self) -> int:
        """Высота окна по содержимому: без пустого места внизу."""
        try:
            self.root.update_idletasks()
        except tk.TclError:
            return BASE_HEIGHT
        return max(80, int(self.root.winfo_reqheight()) + 2)  # +2 — нижний отступ окна

    # ------------------------------- таймер и окончание воспроизведения

    def _tick(self) -> None:
        """Периодическое обновление прогресса, границ loop и состояния плеера."""
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return

        # окончание трека приходит флагом из аудио-потока: Tk трогаем только здесь
        if self.player.take_finished():
            self._on_finished()

        if self.player.playing != self._playing:
            self._playing = self.player.playing
            self.controls.set_playing(self._playing)

        if self._playing:
            self._update_progress_ui()
            if self._loop_enabled:
                self._sync_loop()

        self.root.after(80, self._tick)

    def _loop_bounds_at(self, position: float) -> Optional[tuple]:
        """Отрезок метки, накрывающий позицию; None — позиция вне зон меток.

        Идём от последней метки к первой: на границе двух отрезков позиция
        принадлежит тому, который начинается в этой точке.
        """
        duration = self.player.duration
        for mark in reversed(self.store.sorted()):
            start, end = self.store.loop_bounds(mark, duration)
            if start - 1e-6 <= position <= end + 1e-6:
                return (start, end)
        return None

    def _sync_loop(self, force: bool = False) -> None:
        """Подгоняет границы loop под текущую позицию.

        Если позиция вне зон меток, зацикливается весь трек: при перемотке
        за пределы зоны плеер не должен возвращаться к её началу.
        """
        if not self._loop_enabled:
            return
        bounds = self._loop_bounds_at(self.player.position)
        if bounds is None:
            bounds = (0.0, self.player.duration)
        if (force
                or abs(bounds[0] - self._loop_bounds[0]) > 1e-3
                or abs(bounds[1] - self._loop_bounds[1]) > 1e-3):
            self._loop_bounds = bounds
            self.player.set_loop(True, bounds[0], bounds[1])

    # ------------------------------------------------------- горячие клавиши
    def _setup_bindings(self) -> None:
        # один обработчик на все клавиши: состав горячих клавиш читается из настроек
        self.root.bind("<KeyPress>", self._on_key_press)

    def _on_key_press(self, event):
        """Горячие клавиши. В полях ввода не срабатывают."""
        if isinstance(event.widget, (tk.Entry, tk.Text)):
            return None
        key = normalize_keysym(event.keysym)
        if not key:
            return None
        for action, sequence in self.config.hotkeys.items():
            if sequence and normalize_keysym(sequence) == key:
                handler = self._hotkey_actions.get(action)
                if handler is not None:
                    handler()
                    return "break"
        return None

    def _on_focus_out(self, _event) -> None:
        if self.config.minimize_on_blur:
            # не реагируем на переход фокуса между виджетами приложения
            self.root.after_idle(self._check_blur)

    def _check_blur(self) -> None:
        if not self.config.minimize_on_blur:
            return
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        focus = self.root.focus_get()
        if focus is None or not self._belongs(focus):
            self._minimize()

    def _belongs(self, widget) -> bool:
        """Принадлежит ли виджет окнам приложения (включая диалоги и попапы)."""
        try:
            toplevel = widget.winfo_toplevel()
        except tk.TclError:
            return False
        if toplevel is self.root:
            return True
        try:
            return any(child is toplevel for child in self.root.winfo_children())
        except tk.TclError:
            return False

    # ----------------------------------------------------- команды файла
    def _open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Открыть аудиофайл",
            filetypes=[("Аудио файлы", "*.mp3 *.wav *.ogg *.flac *.m4a"), ("Все файлы", "*.*")],
        )
        if path:
            self._load_file(path)

    def _load_file(self, path: str) -> None:
        try:
            self.player.load(path)
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self.root)
            return

        self.store.clear(path)
        marks_file = marks_path_for(path)
        if os.path.exists(marks_file):
            try:
                self.store.load(marks_file)
            except Exception:
                pass

        self.store.audio_duration = self.player.duration
        self._selected_mark = None
        self._update_progress_ui()
        self._refresh_marks()
        self.controls.set_enabled(True)
        # новый файл всегда начинается с обычной скорости x1
        self.controls.set_normal()
        self.player.set_speed(1.0)
        # зацикливание относилось к прежнему треку
        self._loop_enabled = False
        self._loop_bounds = (0.0, 0.0)
        self.controls.set_loop(False)
        self.player.set_loop(False)
        # исполнитель и название — в поле шапки
        info = read_track_info(path)
        self.titlebar.set_track(info.display)

    def _load_marks(self) -> None:
        path = filedialog.askopenfilename(
            title="Загрузить метки",
            filetypes=[("Метки MarkPlayer", "*_marks.xml *.xml"), ("Все файлы", "*.*")],
        )
        if path:
            try:
                self.store.load(path)
                # длительность берём из трека, если он открыт, иначе из файла меток
                if self.player.loaded:
                    self.store.audio_duration = self.player.duration
                self._selected_mark = None
                self._refresh_marks()
                self._update_progress_ui()
                if self._loop_enabled:
                    self._sync_loop(force=True)
            except Exception as exc:
                messagebox.showerror("Ошибка загрузки меток", str(exc), parent=self.root)

    def _save_marks(self) -> None:
        path = self.store.path
        if not path:
            path = filedialog.asksaveasfilename(
                title="Сохранить метки",
                initialfile=os.path.basename(self.store.save_path() or "marks.xml"),
                filetypes=[("Метки MarkPlayer", "*_marks.xml *.xml"), ("Все файлы", "*.*")],
            )
        if path:
            try:
                self.store.save(path)
            except Exception as exc:
                messagebox.showerror("Ошибка сохранения", str(exc), parent=self.root)

    def _auto_save(self) -> None:
        """Автосохранение рядом с треком. Никогда не трогает сам аудиофайл."""
        if not (self.store.dirty and self.player.file_path):
            return
        try:
            self.store.save()
        except Exception:
            # автосохранение не должно мешать работе плеера
            pass

    # ------------------------------------------------------- воспроизведение
    def _play_pause(self) -> None:
        if not self.player.loaded:
            return
        try:
            self._playing = self.player.toggle()
        except AudioError as exc:
            self._playing = False
            messagebox.showerror("Ошибка воспроизведения", str(exc), parent=self.root)
        self.controls.set_playing(self._playing)

    def _stop(self) -> None:
        self.player.stop()
        self._playing = False
        self.controls.set_playing(False)
        self._update_progress_ui()

    def _cycle_speed(self) -> None:
        """Клавиша V: следующее замедление по кругу."""
        speed = self.controls.cycle_speed()
        self.controls.mark_slow_active(True)
        self.player.set_speed(speed)

    def _set_slow_speed(self, speed: float) -> None:
        """Выбор замедления из выпадающего слайдера."""
        self.controls.mark_slow_active(True)
        self.player.set_speed(speed)

    def _reset_speed(self) -> None:
        """Кнопка «Сброс скорости» — обычное воспроизведение x1."""
        self.controls.set_normal()
        self.player.set_speed(1.0)

    def _set_volume(self, value: float) -> None:
        """Громкость меняется на лету, без перезапуска воспроизведения."""
        self.player.set_volume(value)

    def _save_volume(self, value: float) -> None:
        """Запоминаем громкость, когда пользователь отпустил ползунок."""
        self.config.volume = min(1.0, max(0.0, float(value)))
        self.config.save()

    def _toggle_loop(self) -> None:
        self._loop_enabled = not self._loop_enabled
        self.controls.set_loop(self._loop_enabled)
        if self._loop_enabled:
            self._sync_loop(force=True)
        else:
            self._loop_bounds = (0.0, 0.0)
            self.player.set_loop(False)

    def _place_mark(self) -> None:
        if not self.player.loaded:
            return
        start = self.player.position
        self._create_mark(start, self.store.default_duration(start))

    def _on_seek(self, seconds: float) -> None:
        self.player.seek(seconds)
        # границы loop пересчитываем сразу, иначе аудио-поток вернёт позицию
        # в прежнюю зону ещё до следующего тика
        self._sync_loop(force=True)
        self._update_progress_ui()

    def _on_add_mark(self, start: float) -> None:
        """ЛКМ по панели меток над свободным таймингом — поставить точку-метку."""
        self._create_mark(start, self.store.default_duration(start))

    def _on_add_region(self, cursor: float) -> None:
        """ПКМ: окончание зоны метки.

        Если левее курсора уже есть метка — ставим ей окончание (маленький ▾).
        Если метки не было — создаём зону от начала трека: большая ▼ в начале,
        маленькая ▾ на месте клика.
        """
        if not self.player.loaded:
            return
        previous = self.store.previous_before(cursor)
        if previous is None:
            self._create_mark(0.0, max(MIN_MARK_DURATION, cursor), end_set=True)
            return
        previous.duration = max(MIN_MARK_DURATION, cursor - previous.start)
        previous.end_set = True
        self.store.dirty = True
        self._selected_mark = previous
        self._refresh_marks()
        self.marklist.select(previous.id)
        self._auto_save()

    def _create_mark(self, start: float, duration: float,
                     end_set: bool = False) -> Optional[Mark]:
        if not self.player.loaded:
            return None
        # у каждой новой метки свой случайный цвет, не как у предыдущей:
        # так метки не путаются, когда их много
        previous_color = self.store.marks[-1].color if self.store.marks else None
        color = random_mark_color(previous_color)
        mark = self.store.add(start, max(0.0, duration), color)
        mark.end_set = end_set
        self._refresh_marks()
        self.marklist.select(mark.id)
        self._auto_save()
        return mark

    def _on_mark_click(self, mark: Mark) -> None:
        self._selected_mark = mark
        self._refresh_marks()
        self.marklist.select(mark.id)
        self.player.seek(mark.start)
        self._update_progress_ui()

    def _on_finished(self) -> None:
        self._playing = False
        self.controls.set_playing(False)
        self._update_progress_ui()

    # ------------------------------------------------------- список меток
    def _toggle_list(self) -> None:
        self._list_visible = not self._list_visible
        self.controls.set_list_visible(self._list_visible)
        self._update_list_visibility()

    def _refresh_marks(self) -> None:
        """Перерисовать панель и список меток с учётом выделения."""
        selected_id = self._selected_mark.id if self._selected_mark else None
        self.progress.set_marks(self.store.sorted(), selected_id)
        self.marklist.rebuild(self.store.sorted())
        self.marklist.select(selected_id)

    def _update_progress_ui(self) -> None:
        if self.player.loaded:
            self.progress.update(self.player.position, self.player.duration)
            self.controls.set_time(self.player.position, self.player.duration)

    def _on_select(self, mark: Mark) -> None:
        self._selected_mark = mark
        self.progress.set_marks(self.store.sorted(), mark.id)
        self.marklist.select(mark.id)

    def _on_seek_mark(self, mark: Mark) -> None:
        self._selected_mark = mark
        self.player.seek(mark.start)
        self._sync_loop(force=True)
        self.progress.set_marks(self.store.sorted(), mark.id)
        self._update_progress_ui()

    def _on_update_comment(self, mark: Mark, text: str) -> None:
        mark.comment = text
        self._auto_save()

    def _on_update_color(self, mark: Mark, hex_value: str) -> None:
        mark.color = hex_value
        selected_id = self._selected_mark.id if self._selected_mark else None
        self.progress.set_marks(self.store.sorted(), selected_id)
        self._auto_save()

    def _on_delete_mark(self, mark: Mark) -> None:
        self.store.remove(mark)
        if self._selected_mark is mark:
            self._selected_mark = None
        self._refresh_marks()
        if self._loop_enabled:
            self.player.invalidate_loop()
            self._sync_loop(force=True)
        self._auto_save()

    def _delete_selected(self) -> None:
        if self._selected_mark and self._selected_mark in self.store.marks:
            self._on_delete_mark(self._selected_mark)

    # ------------------------------------------------------- окно / minimize
    def _finalize_window(self) -> None:
        """Показывает окно: снимает системную рамку, ставит иконку и центрирует."""
        try:
            self.root.update_idletasks()
        except tk.TclError:
            return
        # иконка нужна и окну, и записи в панели задач
        try:
            icon = resource_path("resources", "app.ico")
            if os.path.exists(icon):
                self.root.iconbitmap(default=icon)
        except (tk.TclError, OSError):
            pass

        if not win32.is_supported():
            self.root.overrideredirect(True)

        self.root.deiconify()
        try:
            self.root.update_idletasks()
        except tk.TclError:
            return

        if win32.is_supported():
            # обычный top-level без рамки: остаётся в таскбаре и Alt+Tab
            win32.make_frameless(self.root)
            win32.ensure_taskbar(self.root)

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        height = self._content_height()
        x = max(0, (screen_w - BASE_WIDTH) // 2)
        y = max(0, (screen_h - height) // 3)
        # после снятия рамки Tk путается в координатах — задаём прямоугольник через Win32
        win32.set_rect(self.root, x, y, BASE_WIDTH, height)
        self.root.lift()
        self._apply_topmost(self._always_on_top)
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def _window_rect(self) -> tuple:
        """Реальный прямоугольник окна (x, y, width, height)."""
        rect = win32.window_rect(self.root)
        if rect:
            return rect
        return (self.root.winfo_x(), self.root.winfo_y(),
                self.root.winfo_width(), self.root.winfo_height())

    def _toggle_expand(self, expanded: bool) -> None:
        """Растянуть по ширине экрана, прилипнув к левой границе (и вернуть обратно)."""
        screen_w = self.root.winfo_screenwidth()
        x, y, width, height = self._window_rect()
        if expanded:
            if not self._window_expanded:
                self._saved_geometry = (x, width)
            win32.set_rect(self.root, 0, y, screen_w, height)
        else:
            saved_x, saved_width = self._saved_geometry or (
                max(0, (screen_w - BASE_WIDTH) // 2), BASE_WIDTH)
            saved_x = max(0, min(int(saved_x), max(0, screen_w - int(saved_width))))
            win32.set_rect(self.root, int(saved_x), y, int(saved_width), height)
        self._window_expanded = expanded
        self.titlebar.set_expanded(expanded)

    def _minimize(self) -> None:
        if not win32.minimize(self.root):
            try:
                self.root.iconify()
            except tk.TclError:
                pass

    # --------------------------------------------------------- поверх окон
    def _toggle_topmost(self) -> None:
        self._always_on_top = not self._always_on_top
        self._apply_topmost(self._always_on_top)
        self.config.always_on_top = self._always_on_top
        self.config.save()

    def _apply_topmost(self, enabled: bool) -> None:
        try:
            self.root.attributes("-topmost", bool(enabled))
        except tk.TclError:
            return
        self.titlebar.set_topmost(enabled)

    def _quit(self) -> None:
        self._auto_save()
        self.player.close()
        ToolTip.hide_all()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # ----------------------------------------------------------- настройки
    def _open_settings(self) -> None:
        dialog = self._settings_dialog
        if dialog is not None:
            try:
                if dialog.winfo_exists():
                    dialog.lift()
                    dialog.focus_force()
                    return
            except tk.TclError:
                pass
        self._settings_dialog = SettingsDialog(
            self.root,
            self.colors,
            self.config,
            on_apply=self._apply_settings,
            on_close=self._settings_closed,
        )

    def _settings_closed(self) -> None:
        self._settings_dialog = None

    def _apply_settings(self, new_colors: Dict[str, str], minimize_on_blur: bool,
                        hotkeys: Dict[str, str]) -> None:
        self.config.colors = dict(new_colors)
        self.config.minimize_on_blur = minimize_on_blur
        self.config.hotkeys = dict(hotkeys)
        self.config.save()
        self.colors = dict(new_colors)
        self._update_all_colors()

    def _update_all_colors(self) -> None:
        self.root.configure(background=self.colors["window"])
        self.titlebar.set_colors(self.colors)
        self.progress.set_colors(self.colors)
        self.controls.set_colors(self.colors)
        self.marklist.set_colors(self.colors)


def run() -> None:
    """Запуск MarkPlayer."""
    if sys.platform == "win32":
        # своя иконка и группировка в панели задач
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass
    app = MarkPlayerApp()
    app._update_progress_ui()
    app.root.mainloop()


if __name__ == "__main__":
    run()
