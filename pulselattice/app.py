"""PulseLattice monitor: floating card or a wide taskbar strip."""

from __future__ import annotations

import collections
import math
from typing import Deque, Optional

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import __app_name__, __version__
from .icon import paint_mark
from .metrics import Snapshot, sample, warmup
from .settings import (
    BASE_H,
    BASE_W,
    DISPLAY_MODE_LABELS,
    DISPLAY_MODES,
    PANEL_H,
    PANEL_W,
    REFRESH_MAX,
    REFRESH_MIN,
    SCALE_MAX,
    SCALE_MIN,
    SIZE_PRESETS,
    THEME_PRESETS,
    Settings,
    load_settings,
    save_settings,
)

HISTORY = 48


def _rgba(cr: cairo.Context, rgb, a: float = 1.0) -> None:
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], a)


def _sparkline(
    cr: cairo.Context,
    hist: Deque[float],
    x: float,
    y: float,
    w: float,
    h: float,
    accent,
    faint,
) -> None:
    _rgba(cr, faint)
    cr.set_line_width(1.0)
    cr.rectangle(x, y, w, h)
    cr.stroke()
    if len(hist) < 2:
        return
    _rgba(cr, accent)
    cr.set_line_width(1.3)
    cr.new_path()
    for i, v in enumerate(hist):
        px = x + (i / (len(hist) - 1)) * w
        py = y + h - (max(0.0, min(100.0, v)) / 100.0) * (h - 2) - 1
        if i == 0:
            cr.move_to(px, py)
        else:
            cr.line_to(px, py)
    cr.stroke()


class SettingsDialog(Gtk.Dialog):
    def __init__(self, parent: Gtk.Window, settings: Settings) -> None:
        super().__init__(title="设置", transient_for=parent, modal=True, flags=0)
        self.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OK, Gtk.ResponseType.OK,
        )
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_resizable(False)

        box = self.get_content_area()
        box.set_border_width(14)
        box.set_spacing(10)

        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        box.add(grid)

        grid.attach(Gtk.Label(label="窗口大小", xalign=0), 0, 0, 1, 1)
        self.size_combo = Gtk.ComboBoxText()
        for key in ("small", "medium", "large", "xlarge"):
            self.size_combo.append(key, SIZE_PRESETS[key][1])
        self.size_combo.set_active_id(settings.size_preset)
        grid.attach(self.size_combo, 1, 0, 1, 1)

        grid.attach(Gtk.Label(label="界面缩放", xalign=0), 0, 1, 1, 1)
        scale_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.scale_adj = Gtk.Adjustment(
            value=settings.ui_scale,
            lower=SCALE_MIN,
            upper=SCALE_MAX,
            step_increment=0.05,
            page_increment=0.25,
        )
        self.scale_spin = Gtk.SpinButton(adjustment=self.scale_adj, digits=2)
        self.scale_spin.set_width_chars(5)
        self.scale_label = Gtk.Label(xalign=0)
        self.scale_adj.connect("value-changed", self._on_scale_changed)
        scale_box.pack_start(self.scale_spin, False, False, 0)
        scale_box.pack_start(self.scale_label, False, False, 0)
        grid.attach(scale_box, 1, 1, 1, 1)
        self._on_scale_changed(self.scale_adj)

        grid.attach(Gtk.Label(label="刷新间隔", xalign=0), 0, 2, 1, 1)
        refresh_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.refresh_adj = Gtk.Adjustment(
            value=settings.refresh_sec,
            lower=REFRESH_MIN,
            upper=REFRESH_MAX,
            step_increment=0.1,
            page_increment=0.5,
        )
        self.refresh_spin = Gtk.SpinButton(adjustment=self.refresh_adj, digits=1)
        self.refresh_spin.set_width_chars(5)
        refresh_box.pack_start(self.refresh_spin, False, False, 0)
        refresh_box.pack_start(Gtk.Label(label="秒", xalign=0), False, False, 0)
        grid.attach(refresh_box, 1, 2, 1, 1)

        grid.attach(Gtk.Label(label="主题", xalign=0), 0, 3, 1, 1)
        self.theme_combo = Gtk.ComboBoxText()
        for key in ("light", "dark"):
            self.theme_combo.append(key, THEME_PRESETS[key])
        self.theme_combo.set_active_id(settings.theme)
        grid.attach(self.theme_combo, 1, 3, 1, 1)

        hint = Gtk.Label(
            label="窗口像素 = 预设尺寸 × 界面缩放。右键可在悬浮窗口与任务栏之间切换。",
            xalign=0,
        )
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("dim-label")
        box.add(hint)
        self.show_all()

    def _on_scale_changed(self, adj: Gtk.Adjustment) -> None:
        self.scale_label.set_text(f"{adj.get_value() * 100:.0f}%")

    def result_settings(self, base: Settings) -> Settings:
        preset = self.size_combo.get_active_id() or base.size_preset
        theme = self.theme_combo.get_active_id() or base.theme
        return Settings(
            size_preset=preset,
            ui_scale=self.scale_spin.get_value(),
            refresh_sec=self.refresh_spin.get_value(),
            theme=theme,
            always_on_top=base.always_on_top,
            display_mode=base.display_mode,
        ).clamp()


def _build_menu(app: "PulseApp", *, show_always_on_top: bool) -> Gtk.Menu:
    menu = Gtk.Menu()
    group = None
    for mode in DISPLAY_MODES:
        item = Gtk.RadioMenuItem.new_with_label(group, DISPLAY_MODE_LABELS[mode])
        group = item.get_group()
        item.set_active(app.settings.display_mode == mode)
        item.connect("toggled", app._on_mode_item, mode)
        menu.append(item)
        app._mode_items.append((mode, item))

    if show_always_on_top:
        menu.append(Gtk.SeparatorMenuItem())
        item_top = Gtk.CheckMenuItem(label="始终置顶")
        item_top.set_active(app.settings.always_on_top)
        item_top.connect("toggled", app._on_toggle_top)
        menu.append(item_top)
        app._item_top = item_top

    menu.append(Gtk.SeparatorMenuItem())
    item_settings = Gtk.MenuItem(label="设置…")
    item_settings.connect("activate", lambda *_: app.open_settings())
    menu.append(item_settings)

    item_about = Gtk.MenuItem(label=f"关于 {__app_name__} {__version__}")
    item_about.connect("activate", lambda *_: app.show_about())
    menu.append(item_about)

    item_quit = Gtk.MenuItem(label="退出")
    item_quit.connect("activate", lambda *_: app.quit())
    menu.append(item_quit)
    menu.show_all()
    return menu


class MonitorWindow(Gtk.Window):
    def __init__(self, app: "PulseApp") -> None:
        super().__init__(title=__app_name__)
        self.app = app
        win_w, win_h = app.settings.window_size()

        self.set_default_size(win_w, win_h)
        self.set_resizable(False)
        self.set_decorated(False)
        self.set_keep_above(app.settings.always_on_top)
        self.set_skip_taskbar_hint(False)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_border_width(0)
        self.set_app_paintable(True)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)

        self._drag_ox = 0
        self._drag_oy = 0
        self._dragging = False
        self._origin_x = 0
        self._origin_y = 0

        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(win_w, win_h)
        self.drawing.connect("draw", self._on_draw)
        self.add(self.drawing)

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.connect("button-press-event", self._on_button_press)
        self.connect("button-release-event", self._on_button_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", lambda *_: app.quit() or True)

        self.menu = _build_menu(app, show_always_on_top=True)

    def apply_geometry(self) -> None:
        win_w, win_h = self.app.settings.window_size()
        self.drawing.set_size_request(win_w, win_h)
        self.resize(win_w, win_h)
        self.set_size_request(win_w, win_h)
        self.set_keep_above(self.app.settings.always_on_top)

    def place_default(self) -> None:
        screen = Gdk.Screen.get_default()
        if screen is None:
            return
        geo = screen.get_monitor_geometry(screen.get_primary_monitor())
        ww, _wh = self.app.settings.window_size()
        self.move(geo.x + geo.width - ww - 24, geo.y + 48)

    def redraw(self) -> None:
        self.drawing.queue_draw()

    def _on_button_press(self, _w, event: Gdk.EventButton) -> bool:
        if event.button == 3:
            self.menu.popup_at_pointer(event)
            return True
        if event.button == 1:
            alloc = self.drawing.get_allocation()
            if event.x >= alloc.width - 28 and event.y <= 24:
                self.app.quit()
                return True
            self._dragging = True
            self._drag_ox = int(event.x_root)
            self._drag_oy = int(event.y_root)
            ox, oy = self.get_position()
            self._origin_x = ox
            self._origin_y = oy
            return True
        return False

    def _on_button_release(self, _w, event: Gdk.EventButton) -> bool:
        if event.button == 1:
            self._dragging = False
        return False

    def _on_motion(self, _w, event: Gdk.EventMotion) -> bool:
        if self._dragging and (event.state & Gdk.ModifierType.BUTTON1_MASK):
            dx = int(event.x_root) - self._drag_ox
            dy = int(event.y_root) - self._drag_oy
            self.move(self._origin_x + dx, self._origin_y + dy)
            return True
        return False

    def _on_draw(self, _widget, cr: cairo.Context) -> bool:
        alloc = self.drawing.get_allocation()
        cr.save()
        cr.scale(alloc.width / BASE_W, alloc.height / BASE_H)
        self._paint_logical(cr)
        cr.restore()
        return False

    def _paint_logical(self, cr: cairo.Context) -> None:
        snap = self.app.snap
        w, h = BASE_W, BASE_H
        paper, ink, ink_soft, ink_faint, copper, teal = self.app.settings.colors()

        _rgba(cr, paper)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        _rgba(cr, ink)
        cr.set_line_width(1.5)
        cr.rectangle(0.75, 0.75, w - 1.5, h - 1.5)
        cr.stroke()
        _rgba(cr, ink_faint)
        cr.set_line_width(1.0)
        cr.rectangle(4, 4, w - 8, h - 8)
        cr.stroke()

        paint_mark(cr, 20, 14, 7.2, on_dark=False)

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11)
        _rgba(cr, ink)
        cr.move_to(32, 18)
        cr.show_text("PULSE LATTICE")

        if self.app.settings.always_on_top:
            _rgba(cr, teal)
            cr.arc(w - 40, 14, 3.2, 0, math.tau)
            cr.fill()

        cr.set_font_size(12)
        _rgba(cr, copper)
        cr.move_to(w - 22, 18)
        cr.show_text("×")

        _rgba(cr, ink)
        cr.set_line_width(1)
        cr.move_to(12, 26)
        cr.line_to(w - 12, 26)
        cr.stroke()
        for i in range(17):
            x = 12 + i * ((w - 24) / 16)
            th = 5 if i % 4 == 0 else 3
            cr.move_to(x, 26)
            cr.line_to(x, 26 + th)
            cr.stroke()

        cpu = snap.cpu_percent if snap else 0.0
        mem_p = snap.mem_percent if snap else 0.0
        gpu = snap.gpu_percent if snap and snap.gpu_percent is not None else None
        vram_p = snap.vram_percent if snap and snap.vram_percent is not None else None

        col_w = (w - 28) / 2
        self._draw_channel(
            cr, 12, 36, col_w, "CPU", copper, cpu, self.app.cpu_hist,
            "MEM", mem_p, self._mem_detail(snap),
            ink=ink, ink_soft=ink_soft, ink_faint=ink_faint,
        )
        self._draw_channel(
            cr, 16 + col_w, 36, col_w, "GPU", teal,
            gpu if gpu is not None else 0.0, self.app.gpu_hist,
            "VRAM", vram_p if vram_p is not None else 0.0, self._vram_detail(snap),
            unavailable=gpu is None,
            ink=ink, ink_soft=ink_soft, ink_faint=ink_faint,
        )

    def _mem_detail(self, snap: Optional[Snapshot]) -> str:
        if not snap:
            return "-- / --"
        return f"{snap.mem_used_gib:.1f}/{snap.mem_total_gib:.0f}G"

    def _vram_detail(self, snap: Optional[Snapshot]) -> str:
        if not snap or snap.vram_used_gib is None or snap.vram_total_gib is None:
            return "n/a"
        return f"{snap.vram_used_gib:.1f}/{snap.vram_total_gib:.0f}G"

    def _draw_channel(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        width: float,
        name: str,
        accent,
        util: float,
        hist: Deque[float],
        mem_label: str,
        mem_pct: float,
        mem_detail: str,
        unavailable: bool = False,
        ink=(0.102, 0.118, 0.133),
        ink_soft=(0.345, 0.361, 0.376),
        ink_faint=(0.70, 0.68, 0.65),
    ) -> None:
        height = 128
        _rgba(cr, ink)
        cr.set_line_width(1.2)
        cr.rectangle(x, y, width, height)
        cr.stroke()
        _rgba(cr, accent)
        cr.rectangle(x, y, 4, 18)
        cr.fill()
        _rgba(cr, ink)
        cr.set_line_width(1)
        cr.move_to(x, y + 18)
        cr.line_to(x + width, y + 18)
        cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10)
        _rgba(cr, ink)
        cr.move_to(x + 8, y + 13)
        cr.show_text(name)

        if unavailable:
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9)
            _rgba(cr, ink_soft)
            cr.move_to(x + 8, y + 48)
            cr.show_text("GPU unavailable")
            cr.move_to(x + 8, y + 64)
            cr.show_text("need nvidia-smi")
            return

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(28)
        _rgba(cr, ink)
        text = f"{util:0.0f}"
        cr.move_to(x + 8, y + 48)
        cr.show_text(text)
        tw = cr.text_extents(text).width
        cr.set_font_size(11)
        _rgba(cr, accent)
        cr.move_to(x + 10 + tw, y + 48)
        cr.show_text("%")

        _sparkline(cr, hist, x + 8, y + 56, width - 16, 28, accent, ink_faint)

        bx, by, bw, bh = x + 8, y + 94, width - 16, 8
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8)
        _rgba(cr, ink_soft)
        cr.move_to(bx, by - 3)
        cr.show_text(f"{mem_label}  {mem_detail}")
        _rgba(cr, ink)
        cr.set_line_width(1)
        cr.rectangle(bx, by, bw, bh)
        cr.stroke()
        fill_w = max(0.0, min(bw - 2, (mem_pct / 100.0) * (bw - 2)))
        _rgba(cr, accent, 0.85)
        cr.rectangle(bx + 1, by + 1, fill_w, bh - 2)
        cr.fill()

        cr.set_font_size(9)
        _rgba(cr, ink)
        cr.move_to(bx, by + 22)
        cr.show_text(f"{mem_pct:0.0f}%")


class PanelBar(Gtk.Window):
    """Wide strip docked to the work-area top — taskbar presence."""

    def __init__(self, app: "PulseApp") -> None:
        super().__init__(title=__app_name__)
        self.app = app
        pw, ph = app.settings.panel_size()

        self.set_default_size(pw, ph)
        self.set_resizable(False)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_border_width(0)
        self.set_app_paintable(True)
        self.stick()

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)

        self._drag_ox = 0
        self._drag_oy = 0
        self._dragging = False
        self._origin_x = 0
        self._origin_y = 0

        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(pw, ph)
        self.drawing.connect("draw", self._on_draw)
        self.add(self.drawing)

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.connect("button-press-event", self._on_button_press)
        self.connect("button-release-event", self._on_button_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", lambda *_: app.quit() or True)

        self.menu = _build_menu(app, show_always_on_top=False)

    def apply_geometry(self) -> None:
        pw, ph = self.app.settings.panel_size()
        self.drawing.set_size_request(pw, ph)
        self.resize(pw, ph)
        self.set_size_request(pw, ph)

    def dock_default(self) -> None:
        screen = Gdk.Screen.get_default()
        if screen is None:
            return
        wa = screen.get_monitor_workarea(screen.get_primary_monitor())
        pw, ph = self.app.settings.panel_size()
        self.move(wa.x + wa.width - pw - 12, wa.y + 4)

    def redraw(self) -> None:
        self.drawing.queue_draw()

    def _on_button_press(self, _w, event: Gdk.EventButton) -> bool:
        if event.button == 3:
            self.menu.popup_at_pointer(event)
            return True
        if event.button == 1:
            self._dragging = True
            self._drag_ox = int(event.x_root)
            self._drag_oy = int(event.y_root)
            ox, oy = self.get_position()
            self._origin_x = ox
            self._origin_y = oy
            return True
        return False

    def _on_button_release(self, _w, event: Gdk.EventButton) -> bool:
        if event.button == 1:
            self._dragging = False
        return False

    def _on_motion(self, _w, event: Gdk.EventMotion) -> bool:
        if self._dragging and (event.state & Gdk.ModifierType.BUTTON1_MASK):
            dx = int(event.x_root) - self._drag_ox
            dy = int(event.y_root) - self._drag_oy
            self.move(self._origin_x + dx, self._origin_y + dy)
            return True
        return False

    def _on_draw(self, _widget, cr: cairo.Context) -> bool:
        alloc = self.drawing.get_allocation()
        cr.save()
        cr.scale(alloc.width / PANEL_W, alloc.height / PANEL_H)
        self._paint(cr)
        cr.restore()
        return False

    def _paint(self, cr: cairo.Context) -> None:
        snap = self.app.snap
        paper, ink, ink_soft, ink_faint, copper, teal = self.app.settings.colors()
        w, h = PANEL_W, PANEL_H

        _rgba(cr, paper)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        _rgba(cr, ink)
        cr.set_line_width(1.2)
        cr.rectangle(0.6, 0.6, w - 1.2, h - 1.2)
        cr.stroke()

        paint_mark(cr, 18, h / 2.0, 8.0, on_dark=paper[0] < 0.3)

        cpu = snap.cpu_percent if snap else 0.0
        gpu = snap.gpu_percent if snap and snap.gpu_percent is not None else None
        mem = self._mem(snap)
        vram = self._vram(snap)

        self._lane(cr, 34, 6, 286, h - 12, "CPU", copper, cpu, mem, self.app.cpu_hist, ink, ink_soft, ink_faint)
        _rgba(cr, ink_faint)
        cr.set_line_width(1.0)
        cr.move_to(326, 8)
        cr.line_to(326, h - 8)
        cr.stroke()
        self._lane(
            cr, 334, 6, 278, h - 12, "GPU", teal,
            gpu if gpu is not None else 0.0, vram, self.app.gpu_hist,
            ink, ink_soft, ink_faint, unavailable=gpu is None,
        )

    def _mem(self, snap: Optional[Snapshot]) -> str:
        if not snap:
            return "--G"
        return f"{snap.mem_used_gib:.1f}G"

    def _vram(self, snap: Optional[Snapshot]) -> str:
        if not snap or snap.vram_used_gib is None:
            return "n/a"
        return f"{snap.vram_used_gib:.1f}G"

    def _lane(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        name: str,
        accent,
        util: float,
        mem: str,
        hist: Deque[float],
        ink,
        ink_soft,
        ink_faint,
        unavailable: bool = False,
    ) -> None:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10)
        _rgba(cr, accent)
        cr.move_to(x, y + 16)
        cr.show_text(name)

        if unavailable:
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10)
            _rgba(cr, ink_soft)
            cr.move_to(x + 36, y + 16)
            cr.show_text("n/a")
            return

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13)
        _rgba(cr, ink)
        label = f"{util:0.0f}%"
        cr.move_to(x + 34, y + 17)
        cr.show_text(label)
        tw = cr.text_extents(label).width

        _sparkline(cr, hist, x + 42 + tw, y + 5, 88, h - 10, accent, ink_faint)

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10)
        _rgba(cr, ink_soft)
        cr.move_to(x + 138 + tw, y + 16)
        cr.show_text(mem)


class PulseApp:
    def __init__(self) -> None:
        self.settings = load_settings()
        self.snap: Optional[Snapshot] = None
        self.cpu_hist: Deque[float] = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self.gpu_hist: Deque[float] = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self._tick_id = 0
        self._settings_open = False
        self._applying_mode = False
        self._item_top: Optional[Gtk.CheckMenuItem] = None
        self._mode_items: list = []
        self._placed_window = False
        self._ready = False

        self.window = MonitorWindow(self)
        self.panel = PanelBar(self)

        warmup()
        self._tick()
        self._restart_timer()
        self.apply_mode()
        self._ready = True

    def apply_mode(self) -> None:
        mode = self.settings.display_mode
        self._sync_mode_items(mode)
        if mode == "panel":
            self.window.hide()
            self.panel.apply_geometry()
            self.panel.show_all()
            self.panel.dock_default()
            self.panel.redraw()
        else:
            self.panel.hide()
            self.window.apply_geometry()
            self.window.show_all()
            if not self._placed_window:
                self.window.place_default()
                self._placed_window = True
            self.window.redraw()

    def set_mode(self, mode: str) -> None:
        if mode not in DISPLAY_MODES or mode == self.settings.display_mode:
            return
        self.settings.display_mode = mode
        save_settings(self.settings)
        self.apply_mode()

    def _on_mode_item(self, item: Gtk.RadioMenuItem, mode: str) -> None:
        if not self._ready or self._applying_mode or not item.get_active():
            return
        self.set_mode(mode)

    def _sync_mode_items(self, mode: str) -> None:
        self._applying_mode = True
        try:
            for key, item in self._mode_items:
                item.set_active(key == mode)
        finally:
            self._applying_mode = False

    def _on_toggle_top(self, item: Gtk.CheckMenuItem) -> None:
        self.settings.always_on_top = item.get_active()
        save_settings(self.settings)
        self.window.set_keep_above(self.settings.always_on_top)
        self.window.redraw()

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings.clamp()
        save_settings(self.settings)
        self.window.apply_geometry()
        self.panel.apply_geometry()
        if self._item_top is not None:
            self._item_top.set_active(self.settings.always_on_top)
        self._restart_timer()
        self.apply_mode()

    def open_settings(self) -> None:
        if self._settings_open:
            return
        self._settings_open = True
        parent = self.panel if self.settings.display_mode == "panel" else self.window
        dialog = SettingsDialog(parent, self.settings)
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                self.apply_settings(dialog.result_settings(self.settings))
        finally:
            dialog.destroy()
            self._settings_open = False

    def show_about(self) -> None:
        parent = self.panel if self.settings.display_mode == "panel" else self.window
        dialog = Gtk.MessageDialog(
            transient_for=parent,
            flags=0,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text=f"{__app_name__} {__version__}",
        )
        dialog.format_secondary_text(
            "CPU / GPU telemetry for Ubuntu.\n"
            "左键拖动 · 右键切换悬浮窗口 / 任务栏"
        )
        dialog.run()
        dialog.destroy()

    def _restart_timer(self) -> None:
        if self._tick_id:
            GLib.source_remove(self._tick_id)
            self._tick_id = 0
        self._tick_id = GLib.timeout_add(self.settings.refresh_ms, self._tick)

    def _tick(self) -> bool:
        snap = sample()
        self.snap = snap
        self.cpu_hist.append(snap.cpu_percent)
        self.gpu_hist.append(snap.gpu_percent if snap.gpu_percent is not None else 0.0)
        if self.settings.display_mode == "panel":
            self.panel.redraw()
        else:
            self.window.redraw()
        return True

    def quit(self) -> None:
        Gtk.main_quit()


def run() -> None:
    from pathlib import Path

    GLib.set_prgname("pulselattice")
    icon_png = Path(__file__).resolve().parents[1] / "data" / "icons" / "pulselattice.png"
    if icon_png.is_file():
        Gtk.Window.set_default_icon_from_file(str(icon_png))
    else:
        Gtk.Window.set_default_icon_name("pulselattice")
    PulseApp()
    Gtk.main()
