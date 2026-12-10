"""Сворачиваемый список меток: тайминг, комментарий, цвет, удаление.

Строка: [тайминг] [комментарий] [✓] [цвет] [✕]. Клик по комментарию открывает
редактор и показывает галочку сохранения; галочка сохраняет и сворачивает поле.
Фон строки = цвет метки, текст подбирается по яркости фона.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Dict, List, Optional
from tkinter import colorchooser

from .config import DEFAULT_MARK_COLOR, contrast_color
from .marks import Mark
from .widgets import IconButton, ToolTip, round_rect, shift_color

LIST_HEIGHT = 132
ROW_HEIGHT = 28
ICON_PAD = 1  # отступ иконок — 1 px по ТЗ


class MarkRow(tk.Frame):
    """Одна строка списка меток."""

    def __init__(self, master, mark: Mark, colors: Dict[str, str], *,
                 on_select, on_seek, on_comment, on_color, on_delete) -> None:
        super().__init__(master, height=ROW_HEIGHT, background=colors["window"],
                         bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self.mark = mark
        self._colors = dict(colors)
        self._on_select = on_select
        self._on_seek = on_seek
        self._on_comment = on_comment
        self._on_color = on_color
        self._on_delete = on_delete
        self._editing = False
        self._selected = False

        self.time_label = tk.Label(self, text="", width=8, anchor="w", bd=0,
                                   font=("Consolas", 10, "bold"))
        self.time_label.pack(side="left", padx=(8, 4))

        self.delete_button = IconButton(self, icon="cross", width=24, height=18,
                                        icon_size=11, radius=4, bg="#d64545", fg="#ffffff",
                                        active_bg="#ff6b6b", tooltip="Удалить метку",
                                        outline_color="#000000")
        self.delete_button.pack(side="right", padx=(ICON_PAD, 8))

        self.color_button = tk.Canvas(self, width=20, height=ROW_HEIGHT - 12, bd=0,
                                      highlightthickness=0, takefocus=0)
        self.color_button.pack(side="right", padx=ICON_PAD)
        ToolTip(self.color_button, "Цвет метки",
                {"window": colors["window"], "text": colors["text"]})

        self.check_button = IconButton(self, icon="check", width=22, height=ROW_HEIGHT - 10,
                                       icon_size=12, radius=5, bg="#3fa66a", fg="#ffffff",
                                       active_bg="#54c985", tooltip="Сохранить комментарий")
        self.check_button.pack_forget()  # появляется только при редактировании

        self.comment_label = tk.Label(self, text="", anchor="w", bd=0, relief="flat",
                                      font=("Segoe UI", 9))
        self.comment_label.pack(side="left", fill="x", expand=True, padx=2)
        ToolTip(self.comment_label, "Нажмите, чтобы изменить комментарий",
                {"window": colors["window"], "text": colors["text"]})
        ToolTip(self.time_label, "Перейти к этому таймингу",
                {"window": colors["window"], "text": colors["text"]})

        self.entry = tk.Entry(self, bd=0, relief="flat", font=("Segoe UI", 9),
                              highlightthickness=1)

        self.delete_button.command = self._delete
        self.color_button.bind("<Button-1>", lambda _e: self._pick_color())
        # размер canvas становится известен только после размещения — перерисовываем
        self.color_button.bind("<Configure>", lambda _e: self._draw_swatch())
        self.check_button.command = self._commit
        self.entry.bind("<Return>", lambda _e: self._commit())
        self.entry.bind("<Escape>", lambda _e: self.cancel_edit())
        for widget in (self, self.time_label, self.comment_label):
            widget.bind("<Button-1>", self._on_click, add="+")
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

        self.refresh()
        self.apply_colors(colors)

    # -------------------------------------------------------------- палитра
    @property
    def row_background(self) -> str:
        return self.mark.color or self._colors["window"]

    def apply_colors(self, colors: Dict[str, str]) -> None:
        self._colors = dict(colors)
        background = self.row_background
        foreground = contrast_color(background)
        if self._selected:
            background = shift_color(background, 22)
        self.configure(background=background)
        for widget in (self.time_label, self.comment_label):
            widget.configure(background=background, foreground=foreground)
        self.color_button.configure(background=background)
        self.entry.configure(background=shift_color(background, 16), foreground=foreground,
                             insertbackground=foreground,
                             highlightbackground=shift_color(background, 45))
        self._draw_swatch()

    def _draw_swatch(self) -> None:
        canvas = self.color_button
        canvas.delete("all")
        w = canvas.winfo_width()
        h = canvas.winfo_height()
        if w <= 1:
            w = 20
        if h <= 1:
            h = ROW_HEIGHT - 12
        color = self.mark.color or DEFAULT_MARK_COLOR
        round_rect(canvas, 1, 1, w - 1, h - 1, 4, fill=color,
                   outline=shift_color(color, 50))

    def refresh(self, mark: Optional[Mark] = None) -> None:
        if mark is not None:
            self.mark = mark
        self.time_label.configure(text=f"{self.mark.start:.2f} с")
        if not self._editing:
            self.comment_label.configure(text=self.mark.comment or "— комментарий —")

    def select(self, selected: bool) -> None:
        self._selected = selected
        self.apply_colors(self._colors)

    # -------------------------------------------------------------- поведение
    def _on_enter(self, _e=None) -> None:
        if not self._selected:
            base = shift_color(self.row_background, 16)
            self.configure(background=base)
            for widget in (self.time_label, self.comment_label, self.color_button):
                widget.configure(background=base)

    def _on_leave(self, _e=None) -> None:
        self.apply_colors(self._colors)

    def _on_click(self, event) -> None:
        if self._on_select:
            self._on_select(self.mark)
        if event.widget is self.comment_label:
            self.begin_edit()
        elif event.widget in (self, self.time_label) and self._on_seek:
            self._on_seek(self.mark)

    # ----------------------------------------------------------- редактирование
    def begin_edit(self) -> None:
        if self._editing:
            return
        self._editing = True
        self.comment_label.pack_forget()
        self.entry.delete(0, "end")
        self.entry.insert(0, self.mark.comment)
        self.entry.pack(side="left", fill="x", expand=True, padx=2)
        self.check_button.pack(side="left", padx=ICON_PAD, before=self.color_button)
        self.entry.focus_set()
        self.entry.icursor("end")

    def cancel_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        self.entry.pack_forget()
        self.check_button.pack_forget()
        self.comment_label.pack(side="left", fill="x", expand=True, padx=2)

    def _commit(self) -> None:
        if not self._editing:
            return
        text = self.entry.get().strip()
        self.mark.comment = text
        self.cancel_edit()
        self.refresh()
        if self._on_comment:
            self._on_comment(self.mark, text)

    # -------------------------------------------------------------- цвет/удаление
    def _pick_color(self) -> None:
        hex_value = colorchooser.askcolor(color=self.row_background,
                                          parent=self.winfo_toplevel(),
                                          title="Цвет метки")[1]
        if hex_value:
            self.mark.color = hex_value.lower()
            self.refresh()
            if self._on_color:
                self._on_color(self.mark, self.mark.color)

    def _delete(self) -> None:
        if self._on_delete:
            self._on_delete(self.mark)


class StyledScrollbar(tk.Canvas):
    """Тонкий вертикальный скроллбар в палитре окна (вместо белого системного)."""

    WIDTH = 11
    ARROW = 9

    def __init__(self, master, colors, command: Callable[..., None]) -> None:
        super().__init__(master, width=self.WIDTH, highlightthickness=0, bd=0,
                         background=colors["window"], takefocus=0)
        self._colors = dict(colors)
        self._command = command
        self._first = 0.0
        self._last = 1.0
        self._drag_offset = 0
        self._dragging = False
        self._hover = False
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Enter>", lambda _e: self.redraw())
        self.bind("<Leave>", lambda _e: self.redraw())

    # ----------------------------------------------------------- интерфейс
    def set(self, first, last) -> None:
        self._first = float(first)
        self._last = float(last)
        self.redraw()

    # ------------------------------------------------------------ отрисовка
    def _track(self):
        width = self.winfo_width()
        height = max(20, self.winfo_height())
        left = max(2, width // 2 - 2)
        right = min(width - 2, width // 2 + 2)
        return left, right, height

    def _thumb_rect(self):
        left, right, height = self._track()
        top = self.ARROW
        bottom = height - self.ARROW
        span = max(1, bottom - top)
        y0 = top + span * self._first
        y1 = top + span * self._last
        if y1 - y0 < 18:
            y1 = min(bottom, y0 + 18)
        return left, y0, right, y1

    def redraw(self) -> None:
        self.delete("all")
        if not self.winfo_exists():
            return
        colors = self._colors
        left, right, height = self._track()
        arrow_color = shift_color(colors["window"], 70)
        center_x = (left + right) / 2
        # стрелки
        self.create_polygon(center_x - 3, self.ARROW + 1, center_x + 3, self.ARROW + 1,
                            center_x, self.ARROW - 4, fill=arrow_color, outline="")
        self.create_polygon(center_x - 3, height - self.ARROW - 1,
                            center_x + 3, height - self.ARROW - 1,
                            center_x, height - self.ARROW + 4, fill=arrow_color, outline="")
        if self._last - self._first >= 0.999:
            return
        x0, y0, x1, y1 = self._thumb_rect()
        base = shift_color(colors["window"], 58)
        self.create_rectangle(x0, y0, x1 + 1, y1,
                              fill=shift_color(base, 18) if self._hover else base,
                              outline="")

    # ------------------------------------------------------------- события
    def _scroll(self, direction: int) -> None:
        try:
            self._command("scroll", direction, "units")
        except tk.TclError:
            pass

    def _on_press(self, event) -> None:
        if event.y < self.ARROW:
            self._scroll(-1)
            return
        if event.y > self.winfo_height() - self.ARROW:
            self._scroll(1)
            return
        x0, y0, x1, y1 = self._thumb_rect()
        if y0 <= event.y <= y1:
            self._dragging = True
            self._drag_offset = event.y - y0
        else:
            self._jump(event.y)
        self.redraw()

    def _jump(self, y: float) -> None:
        top = self.ARROW
        bottom = self.winfo_height() - self.ARROW
        span = max(1, bottom - top)
        ratio = min(1.0, max(0.0, (y - top) / span))
        self._command("moveto", str(max(0.0, min(1.0, ratio - (self._last - self._first) / 2))))

    def _on_drag(self, event) -> None:
        if not self._dragging:
            return
        top = self.ARROW
        bottom = self.winfo_height() - self.ARROW
        span = max(1, bottom - top)
        thumb_height = max(18, span * (self._last - self._first))
        travel = max(1, span - thumb_height)
        pos = (event.y - self._drag_offset - top) / travel
        self._command("moveto", str(max(0.0, min(1.0, pos))))

    def _on_release(self, _event) -> None:
        self._dragging = False

    def set_colors(self, colors: Dict[str, str]) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"])
        self.redraw()


class MarkListPanel(tk.Frame):
    """Сворачиваемое поле со списком меток и вертикальной прокруткой."""

    def __init__(self, master, colors: Dict[str, str]) -> None:
        super().__init__(master, height=LIST_HEIGHT, background=colors["window"],
                         bd=0, highlightthickness=0)
        self.pack_propagate(False)
        self._colors = dict(colors)
        self._selected_id: Optional[int] = None
        self.rows: List[MarkRow] = []

        self.canvas = tk.Canvas(self, bd=0, highlightthickness=0, background=colors["window"])
        self.scrollbar = StyledScrollbar(self, colors, command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, background=colors["window"])
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda _e: self._sync_scroll())
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._window,
                                                                            width=e.width))

        # Колесо ловим на уровне окна и проверяем, что курсор над панелью: биндинг
        # на родителе не срабатывает для дочерних виджетов. bind_all не используем,
        # чтобы не стирать чужие обработчики при уходе курсора.
        self._wheel_id = self.winfo_toplevel().bind("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

        self.on_select: Optional[Callable[[Mark], None]] = None
        self.on_seek: Optional[Callable[[Mark], None]] = None
        self.on_comment: Optional[Callable[[Mark, str], None]] = None
        self.on_color: Optional[Callable[[Mark, str], None]] = None
        self.on_delete: Optional[Callable[[Mark], None]] = None

    # ------------------------------------------------------------- прокрутка
    def _sync_scroll(self) -> None:
        region = self.canvas.bbox("all")
        self.canvas.configure(scrollregion=region or (0, 0, 0, 0))

    def _on_destroy(self, event) -> None:
        if event.widget is not self:
            return
        try:
            self.winfo_toplevel().unbind("<MouseWheel>", self._wheel_id)
        except tk.TclError:
            pass

    def _contains(self, widget) -> bool:
        while widget is not None:
            if widget is self:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _on_wheel(self, event) -> None:
        if not self._contains(getattr(event, "widget", None)):
            return None
        if self.inner.winfo_height() <= self.canvas.winfo_height():
            return None
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    # --------------------------------------------------------------- строки
    def rebuild(self, marks: List[Mark]) -> None:
        """Список меток: прежние строки переиспользуются, если порядок не изменился."""
        if [row.mark.id for row in self.rows] == [mark.id for mark in marks]:
            for row, mark in zip(self.rows, marks):
                row.refresh(mark)
                row.select(mark.id == self._selected_id)
            self._sync_scroll()
            return
        self.clear()
        for mark in marks:
            row = MarkRow(self.inner, mark, self._colors,
                          on_select=self._row_selected, on_seek=self._row_seek,
                          on_comment=self._row_comment, on_color=self._row_color,
                          on_delete=self._row_delete)
            row.pack(fill="x")
            row.select(mark.id == self._selected_id)
            self.rows.append(row)
        self._sync_scroll()

    def clear(self) -> None:
        for row in self.rows:
            row.destroy()
        self.rows = []

    def select(self, mark_id: Optional[int]) -> None:
        self._selected_id = mark_id
        for row in self.rows:
            row.select(row.mark.id == mark_id)

    # --------------------------------------------------------- обработчики
    def _row_selected(self, mark: Mark) -> None:
        self.select(mark.id)
        if self.on_select:
            self.on_select(mark)

    def _row_seek(self, mark: Mark) -> None:
        if self.on_seek:
            self.on_seek(mark)

    def _row_comment(self, mark: Mark, text: str) -> None:
        if self.on_comment:
            self.on_comment(mark, text)

    def _row_color(self, mark: Mark, hex_value: str) -> None:
        if self.on_color:
            self.on_color(mark, hex_value)

    def _row_delete(self, mark: Mark) -> None:
        if self.on_delete:
            self.on_delete(mark)

    # --------------------------------------------------------------- палитра
    def set_colors(self, colors: Dict[str, str]) -> None:
        self._colors = dict(colors)
        self.configure(background=colors["window"])
        self.canvas.configure(background=colors["window"])
        self.inner.configure(background=colors["window"])
        self.scrollbar.set_colors(colors)
        for row in self.rows:
            row.apply_colors(colors)
