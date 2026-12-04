"""Мелкие виджеты Tkinter: кнопки с векторной иконкой, подсказки, скруглённые прямоугольники."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from .icons import draw_icon

HOVER_DELTA = 18  # на сколько «светлее» становится фон под курсором


def shift_color(hex_color: str, delta: int) -> str:
    """Осветляет/затемняет цвет на delta (0..255)."""
    try:
        value = hex_color.lstrip("#")
        r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return hex_color
    if delta >= 0:
        r, g, b = (min(255, c + delta) for c in (r, g, b))
    else:
        r, g, b = (max(0, c + delta) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def round_rect(canvas: tk.Canvas, x0, y0, x1, y1, radius, **kwargs):
    """Скруглённый прямоугольник; возвращает id созданного polygon."""
    radius = max(0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    points = [
        x0 + radius, y0, x1 - radius, y0, x1, y0, x1, y0 + radius,
        x1, y1 - radius, x1, y1, x1 - radius, y1, x0 + radius, y1,
        x0, y1, x0, y1 - radius, x0, y0 + radius, x0, y0,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class ToolTip:
    """Всплывающая подсказка в стиле окна.

    Появляется через ``DELAY_MS`` после наведения строго над своим виджетом и
    уходит вместе с курсором — подсказка не «залипает» при прокрутке списка
    или переносе окна.
    """

    DELAY_MS = 2000
    _window: Optional[tk.Toplevel] = None
    _job: Optional[str] = None

    def __init__(self, widget: tk.Widget, text: str, colors=None) -> None:
        self.widget = widget
        self.text = text
        self.colors = colors or {}
        self._pointer = (0, 0)
        widget.tooltip = self
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Motion>", self._track, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _track(self, event) -> None:
        self._pointer = (event.x_root, event.y_root)

    def _schedule(self, event=None) -> None:
        if event is not None and getattr(event, "x_root", None) is not None:
            self._pointer = (event.x_root, event.y_root)
        self._cancel_job()
        ToolTip._job = self.widget.after(ToolTip.DELAY_MS, self._show)

    @staticmethod
    def _cancel_job() -> None:
        if ToolTip._job:
            try:
                ToolTip._job.after_cancel(ToolTip._job)
            except Exception:
                pass
            ToolTip._job = None

    def _pointer_inside(self) -> bool:
        x, y = self._pointer
        try:
            under = self.widget.winfo_containing(x, y)
        except (tk.TclError, KeyError):
            return False
        return under is self.widget

    def _show(self) -> None:
        ToolTip._job = None
        if not self.text:
            return
        try:
            if not self.widget.winfo_exists() or not self.widget.winfo_viewable():
                return
        except tk.TclError:
            return
        if not self._pointer_inside():
            return
        x, y = self._pointer
        ToolTip._hide()
        win = tk.Toplevel(self.widget)
        win.wm_overrideredirect(True)
        win.attributes("-topmost", True)
        bg = self.colors.get("window", "#2f3136")
        fg = self.colors.get("text", "#e6e6e6")
        label = tk.Label(win, text=self.text, background=bg, foreground=fg,
                         relief="flat", borderwidth=1, highlightthickness=1,
                         highlightbackground=shift_color(bg, 40),
                         font=("Segoe UI", 8), padx=6, pady=2)
        label.pack()
        win.update_idletasks()
        # ставим подсказку под курсором, прижимая к краям экрана
        width = win.winfo_width()
        height = win.winfo_height()
        pos_x = min(x + 12, win.winfo_screenwidth() - width - 4)
        pos_y = y + 20
        if pos_y + height > win.winfo_screenheight() - 4:
            pos_y = y - height - 12
        win.wm_geometry(f"+{max(4, pos_x)}+{max(4, pos_y)}")
        ToolTip._window = win

    @staticmethod
    def hide_all() -> None:
        ToolTip._cancel_job()
        ToolTip._hide()

    @staticmethod
    def _hide(_event=None) -> None:
        ToolTip._cancel_job()
        if ToolTip._window is not None:
            try:
                ToolTip._window.destroy()
            except tk.TclError:
                pass
            ToolTip._window = None


class IconButton(tk.Canvas):
    """Кнопка с векторной иконкой и/или подписью; поддерживает hover и «нажатое» состояние."""

    def __init__(self, master, icon: Optional[str] = None, text: Optional[str] = None,
                 command: Optional[Callable] = None, width: int = 28, height: int = 28,
                 icon_size: int = 16, bg: str = "#40444b", fg: str = "#e6e6e6",
                 active_bg: str = "#4a9eff", flat: bool = False, radius: int = 6,
                 tooltip: str = "", on_secondary: Optional[Callable] = None,
                 font: tuple = ("Segoe UI", 9, "bold")) -> None:
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bd=0, takefocus=0,
                         background=master.cget("background"))
        self.command = command
        self.on_secondary = on_secondary
        self.icon = icon
        self.text = text
        self.icon_size = icon_size
        self.bg = bg
        self.fg = fg
        self.active_bg = active_bg
        self.flat = flat
        self.radius = radius
        self.font = font
        self.active = False
        self.enabled = True
        self._hover = False
        self._pressed = False
        self._req_w = max(1, int(width))
        self._req_h = max(1, int(height))
        self._drawn_size = (0, 0)
        self.tooltip = ToolTip(self, tooltip, {"window": bg if not flat else master.cget("background"),
                                               "text": fg}) if tooltip else None
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Button-3>", self._on_secondary)
        # перерисовка по факту реального размера: до map winfo_width() == 1,
        # из-за чего иконки при старте рисовались в углу крошечными
        self.bind("<Configure>", self._on_configure)
        self.redraw()

    def _on_configure(self, event) -> None:
        if (event.width, event.height) != self._drawn_size:
            self.redraw()

    # ------------------------------------------------------------- состояние
    def _on_enter(self, _e=None) -> None:
        self._hover = True
        self.redraw()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._pressed = False
        self.redraw()

    def _on_press(self, _e=None) -> None:
        if self.enabled:
            self._pressed = True
            self.redraw()

    def _on_release(self, event) -> None:
        if not self.enabled:
            return
        inside = (0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height())
        self._pressed = False
        self.redraw()
        if inside and self.command:
            self.command()

    def _on_secondary(self, event) -> None:
        if self.enabled and self.on_secondary:
            inside = (0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height())
            if inside:
                self.on_secondary()

    def set_active(self, value: bool) -> None:
        if self.active != value:
            self.active = value
            self.redraw()

    def set_icon(self, icon: Optional[str]) -> None:
        self.icon = icon
        self.redraw()

    def set_text(self, text: Optional[str]) -> None:
        self.text = text
        self.redraw()

    def set_enabled(self, value: bool) -> None:
        self.enabled = value
        self.redraw()

    def set_tooltip(self, text: str) -> None:
        if self.tooltip is None:
            bg = self.cget("background") if self.flat else self.bg
            self.tooltip = ToolTip(self, text, {"window": bg, "text": self.fg})
        else:
            self.tooltip.text = text

    def set_colors(self, bg=None, fg=None, active_bg=None, panel_bg=None) -> None:
        if bg is not None:
            self.bg = bg
        if fg is not None:
            self.fg = fg
        if active_bg is not None:
            self.active_bg = active_bg
        if panel_bg is not None:
            self.configure(background=panel_bg)
        if self.tooltip is not None:
            self.tooltip.colors = {
                "window": panel_bg if (self.flat and panel_bg) else self.bg,
                "text": self.fg,
            }
        self.redraw()

    # -------------------------------------------------------------- отрисовка
    def redraw(self) -> None:
        self.delete("all")
        # до того как виджет отображён, winfo_width() возвращает 1 — берём заказанный размер
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = self._req_w
        if height <= 1:
            height = self._req_h
        self._drawn_size = (self.winfo_width(), self.winfo_height())
        canvas_bg = self.cget("background")

        if self.active:
            fill, outline = self.active_bg, shift_color(self.active_bg, 30)
        elif self._pressed:
            base = canvas_bg if self.flat else self.bg
            fill, outline = shift_color(base, -16), ""
        elif self._hover:
            base = canvas_bg if self.flat else self.bg
            fill, outline = shift_color(base, HOVER_DELTA), ""
        elif self.flat:
            fill = outline = ""
        else:
            fill, outline = self.bg, shift_color(self.bg, 26)

        if fill or outline:
            round_rect(self, 1, 1, width - 1, height - 1, self.radius,
                       fill=fill or canvas_bg, outline=outline or (fill or canvas_bg))

        if self.active:
            color = "#ffffff"
        elif self.enabled:
            color = self.fg
        else:
            color = shift_color(self.fg, -70)

        if self.icon and self.text:
            icon_area = max(12, (width - 8) * 0.42)
            draw_icon(self, self.icon, 4 + icon_area / 2, height / 2, self.icon_size,
                      color, 1.6)
            rest = width - 8 - icon_area
            self.create_text(6 + icon_area + rest / 2, height / 2, text=self.text,
                             fill=color, font=self.font)
        elif self.icon:
            draw_icon(self, self.icon, width / 2, height / 2, self.icon_size, color, 1.6)
        elif self.text:
            self.create_text(width / 2, height / 2, text=self.text, fill=color, font=self.font)


class FlatLabel(tk.Label):
    """Label с единой палитрой и возможностью перекраски."""

    def __init__(self, master, text="", fg="#e6e6e6", bg=None, font=("Segoe UI", 9),
                 padx=0, pady=0) -> None:
        super().__init__(master, text=text, font=font, fg=fg, padx=padx, pady=pady,
                         background=bg or master.cget("background"), bd=0, relief="flat")
        self.default_bg = self.cget("background")

    def set_colors(self, fg=None, bg=None) -> None:
        if fg is not None:
            self.configure(fg=fg)
        if bg is not None:
            self.configure(background=bg)
            self.default_bg = bg
