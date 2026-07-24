"""Compact always-on-top PulseLattice floating monitor."""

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
from .metrics import Snapshot, sample, warmup
from .settings import (
    BASE_H,
    BASE_W,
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

        # Window size preset
        grid.attach(Gtk.Label(label="窗口大小", xalign=0), 0, 0, 1, 1)
        self.size_combo = Gtk.ComboBoxText()
        order = ("small", "medium", "large", "xlarge")
        for key in order:
            self.size_combo.append(key, SIZE_PRESETS[key][1])
        self.size_combo.set_active_id(settings.size_preset)
        grid.attach(self.size_combo, 1, 0, 1, 1)

        # UI scale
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

        # Refresh interval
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

        # Theme
        grid.attach(Gtk.Label(label="主题", xalign=0), 0, 3, 1, 1)
        self.theme_combo = Gtk.ComboBoxText()
        for key in ("light", "dark"):
            self.theme_combo.append(key, THEME_PRESETS[key])
        self.theme_combo.set_active_id(settings.theme)
        grid.attach(self.theme_combo, 1, 3, 1, 1)

        hint = Gtk.Label(
            label="窗口像素 = 预设尺寸 × 界面缩放，修改后立即生效并自动保存。",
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
        ).clamp()


class MonitorWindow(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title=__app_name__)
        self._settings = load_settings()
        win_w, win_h = self._settings.window_size()

        self.set_default_size(win_w, win_h)
        self.set_resizable(False)
        self.set_decorated(False)
        self.set_keep_above(self._settings.always_on_top)
        self.set_skip_taskbar_hint(False)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_border_width(0)
        self.set_app_paintable(True)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)

        self._snap: Optional[Snapshot] = None
        self._cpu_hist: Deque[float] = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self._gpu_hist: Deque[float] = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self._drag_ox = 0
        self._drag_oy = 0
        self._dragging = False
        self._always_on_top = self._settings.always_on_top
        self._tick_id = 0
        self._settings_open = False

        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(win_w, win_h)
        self.drawing.connect("draw", self._on_draw)
        self.add(self.drawing)

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.ENTER_NOTIFY_MASK
        )
        self.connect("button-press-event", self._on_button_press)
        self.connect("button-release-event", self._on_button_release)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", Gtk.main_quit)

        self._build_menu()
        warmup()
        self._tick()
        self._restart_timer()

    def _build_menu(self) -> None:
        self.menu = Gtk.Menu()
        self.item_top = Gtk.CheckMenuItem(label="始终置顶")
        self.item_top.set_active(self._always_on_top)
        self.item_top.connect("toggled", self._on_toggle_top)
        self.menu.append(self.item_top)

        item_settings = Gtk.MenuItem(label="设置…")
        item_settings.connect("activate", self._on_settings)
        self.menu.append(item_settings)

        self.menu.append(Gtk.SeparatorMenuItem())

        item_about = Gtk.MenuItem(label=f"关于 {__app_name__} {__version__}")
        item_about.connect("activate", self._on_about)
        self.menu.append(item_about)

        item_quit = Gtk.MenuItem(label="退出")
        item_quit.connect("activate", lambda *_: Gtk.main_quit())
        self.menu.append(item_quit)
        self.menu.show_all()

    def _restart_timer(self) -> None:
        if self._tick_id:
            GLib.source_remove(self._tick_id)
            self._tick_id = 0
        self._tick_id = GLib.timeout_add(self._settings.refresh_ms, self._tick)

    def _apply_settings(self, settings: Settings, reposition: bool = False) -> None:
        old_w, old_h = self.get_size()
        self._settings = settings.clamp()
        save_settings(self._settings)

        win_w, win_h = self._settings.window_size()
        self.drawing.set_size_request(win_w, win_h)
        self.resize(win_w, win_h)
        self.set_size_request(win_w, win_h)

        self._always_on_top = self._settings.always_on_top
        self.set_keep_above(self._always_on_top)
        self.item_top.set_active(self._always_on_top)

        self._restart_timer()
        self.drawing.queue_draw()

        if reposition:
            return
        # keep top-left stable when growing/shrinking
        x, y = self.get_position()
        if win_w != old_w or win_h != old_h:
            self.move(x, y)

    def _on_toggle_top(self, item: Gtk.CheckMenuItem) -> None:
        self._always_on_top = item.get_active()
        self.set_keep_above(self._always_on_top)
        self._settings.always_on_top = self._always_on_top
        save_settings(self._settings)
        self.drawing.queue_draw()

    def _on_settings(self, *_args) -> None:
        if self._settings_open:
            return
        self._settings_open = True
        # temporarily allow dialog above monitor
        was_top = self._always_on_top
        dialog = SettingsDialog(self, self._settings)
        try:
            response = dialog.run()
            if response == Gtk.ResponseType.OK:
                self._apply_settings(dialog.result_settings(self._settings))
        finally:
            dialog.destroy()
            self._settings_open = False
            self.set_keep_above(was_top and self._always_on_top)

    def _on_about(self, *_args) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text=f"{__app_name__} {__version__}",
        )
        dialog.format_secondary_text(
            "Compact dual-compute telemetry.\n"
            "左键拖动 · 右键菜单（含设置） · 点击 × 关闭"
        )
        dialog.run()
        dialog.destroy()

    def _tick(self) -> bool:
        snap = sample()
        self._snap = snap
        self._cpu_hist.append(snap.cpu_percent)
        self._gpu_hist.append(snap.gpu_percent if snap.gpu_percent is not None else 0.0)
        self.drawing.queue_draw()
        return True

    def _on_button_press(self, _w, event: Gdk.EventButton) -> bool:
        if event.button == 3:
            self.menu.popup_at_pointer(event)
            return True
        if event.button == 1:
            alloc = self.drawing.get_allocation()
            # close hit target in window pixels (top-right)
            if event.x >= alloc.width - 28 and event.y <= 24:
                Gtk.main_quit()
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
        scale_x = alloc.width / BASE_W
        scale_y = alloc.height / BASE_H
        cr.save()
        cr.scale(scale_x, scale_y)
        self._paint_logical(cr)
        cr.restore()
        return False

    def _paint_logical(self, cr: cairo.Context) -> None:
        snap = self._snap
        w, h = BASE_W, BASE_H
        paper, ink, ink_soft, ink_faint, copper, teal = self._settings.colors()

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

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11)
        _rgba(cr, ink)
        cr.move_to(12, 18)
        cr.show_text("PULSE LATTICE")

        if self._always_on_top:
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
        left_x = 12
        right_x = 12 + col_w + 4
        row_y = 38

        self._draw_channel(
            cr,
            left_x,
            row_y,
            col_w,
            "HOST",
            "CPU",
            copper,
            cpu,
            self._cpu_hist,
            mem_label="MEM",
            mem_pct=mem_p,
            mem_detail=self._mem_detail(snap),
            ink=ink,
            ink_soft=ink_soft,
            ink_faint=ink_faint,
        )
        self._draw_channel(
            cr,
            right_x,
            row_y,
            col_w,
            "ACCEL",
            "GPU",
            teal,
            gpu if gpu is not None else 0.0,
            self._gpu_hist,
            mem_label="VRAM",
            mem_pct=vram_p if vram_p is not None else 0.0,
            mem_detail=self._vram_detail(snap),
            unavailable=gpu is None,
            ink=ink,
            ink_soft=ink_soft,
            ink_faint=ink_faint,
        )

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8)
        _rgba(cr, ink_soft)
        cr.move_to(12, h - 10)
        cr.show_text("drag · right-click · settings")
        sec = self._settings.refresh_sec
        label = f"{sec:.1f}s".replace(".0s", "s") if sec >= 1 and abs(sec - round(sec)) < 1e-6 else f"{sec:.1f}s"
        extents = cr.text_extents(label)
        _rgba(cr, ink_faint)
        cr.move_to(w - 12 - extents.width, h - 10)
        cr.show_text(label)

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
        code: str,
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

        cr.set_font_size(8)
        _rgba(cr, ink)
        cr.move_to(x + 8, y + 12)
        cr.show_text(name)
        _rgba(cr, accent)
        cr.set_font_size(10)
        extents = cr.text_extents(code)
        cr.move_to(x + width - 6 - extents.width, y + 13)
        cr.show_text(code)

        if unavailable:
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

        sx, sy, sw, sh = x + 8, y + 56, width - 16, 28
        _rgba(cr, ink_faint)
        cr.set_line_width(1)
        cr.rectangle(sx, sy, sw, sh)
        cr.stroke()
        if len(hist) >= 2:
            _rgba(cr, accent)
            cr.set_line_width(1.4)
            cr.new_path()
            for i, v in enumerate(hist):
                px = sx + (i / (len(hist) - 1)) * sw
                py = sy + sh - (max(0.0, min(100.0, v)) / 100.0) * (sh - 2) - 1
                if i == 0:
                    cr.move_to(px, py)
                else:
                    cr.line_to(px, py)
            cr.stroke()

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


def run() -> None:
    win = MonitorWindow()
    win.show_all()
    screen = Gdk.Screen.get_default()
    if screen is not None:
        geo = screen.get_monitor_geometry(screen.get_primary_monitor())
        ww, _wh = win._settings.window_size()
        win.move(geo.x + geo.width - ww - 24, geo.y + 48)
    Gtk.main()
