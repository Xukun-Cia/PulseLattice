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

# Pulse Lattice palette
PAPER = (0.933, 0.918, 0.886)
INK = (0.102, 0.118, 0.133)
INK_SOFT = (0.345, 0.361, 0.376)
INK_FAINT = (0.70, 0.68, 0.65)
COPPER = (0.659, 0.337, 0.173)
TEAL = (0.141, 0.447, 0.431)

WIN_W = 268
WIN_H = 198
HISTORY = 48
REFRESH_MS = 1000


def _rgba(cr: cairo.Context, rgb, a: float = 1.0) -> None:
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], a)


class MonitorWindow(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title=__app_name__)
        self.set_default_size(WIN_W, WIN_H)
        self.set_resizable(False)
        self.set_decorated(False)
        self.set_keep_above(True)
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
        self._always_on_top = True

        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(WIN_W, WIN_H)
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
        GLib.timeout_add(REFRESH_MS, self._tick)

    def _build_menu(self) -> None:
        self.menu = Gtk.Menu()
        self.item_top = Gtk.CheckMenuItem(label="始终置顶")
        self.item_top.set_active(True)
        self.item_top.connect("toggled", self._on_toggle_top)
        self.menu.append(self.item_top)

        item_about = Gtk.MenuItem(label=f"关于 {__app_name__} {__version__}")
        item_about.connect("activate", self._on_about)
        self.menu.append(item_about)

        item_quit = Gtk.MenuItem(label="退出")
        item_quit.connect("activate", lambda *_: Gtk.main_quit())
        self.menu.append(item_quit)
        self.menu.show_all()

    def _on_toggle_top(self, item: Gtk.CheckMenuItem) -> None:
        self._always_on_top = item.get_active()
        self.set_keep_above(self._always_on_top)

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
            "左键拖动移动 · 右键菜单 · 点击 × 关闭"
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
            # close hit target (top-right)
            if event.x >= WIN_W - 28 and event.y <= 24:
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
        snap = self._snap
        w, h = WIN_W, WIN_H

        # paper body
        _rgba(cr, PAPER)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # outer plate
        _rgba(cr, INK)
        cr.set_line_width(1.5)
        cr.rectangle(0.75, 0.75, w - 1.5, h - 1.5)
        cr.stroke()
        _rgba(cr, INK_FAINT)
        cr.set_line_width(1.0)
        cr.rectangle(4, 4, w - 8, h - 8)
        cr.stroke()

        # header
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11)
        _rgba(cr, INK)
        cr.move_to(12, 18)
        cr.show_text("PULSE LATTICE")

        # pin indicator (always-on-top)
        if self._always_on_top:
            _rgba(cr, TEAL)
            cr.arc(w - 40, 14, 3.2, 0, math.tau)
            cr.fill()

        cr.set_font_size(12)
        _rgba(cr, COPPER)
        cr.move_to(w - 22, 18)
        cr.show_text("×")

        # tick rail
        _rgba(cr, INK)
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

        # two columns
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
            COPPER,
            cpu,
            self._cpu_hist,
            mem_label="MEM",
            mem_pct=mem_p,
            mem_detail=self._mem_detail(snap),
        )
        self._draw_channel(
            cr,
            right_x,
            row_y,
            col_w,
            "ACCEL",
            "GPU",
            TEAL,
            gpu if gpu is not None else 0.0,
            self._gpu_hist,
            mem_label="VRAM",
            mem_pct=vram_p if vram_p is not None else 0.0,
            mem_detail=self._vram_detail(snap),
            unavailable=gpu is None,
        )

        # footer
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8)
        _rgba(cr, INK_SOFT)
        cr.move_to(12, h - 10)
        cr.show_text("drag · right-click menu")
        label = "1.0s"
        extents = cr.text_extents(label)
        _rgba(cr, INK_FAINT)
        cr.move_to(w - 12 - extents.width, h - 10)
        cr.show_text(label)
        return False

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
    ) -> None:
        height = 128
        # frame
        _rgba(cr, INK)
        cr.set_line_width(1.2)
        cr.rectangle(x, y, width, height)
        cr.stroke()
        _rgba(cr, accent)
        cr.rectangle(x, y, 4, 18)
        cr.fill()
        _rgba(cr, INK)
        cr.set_line_width(1)
        cr.move_to(x, y + 18)
        cr.line_to(x + width, y + 18)
        cr.stroke()

        cr.set_font_size(8)
        _rgba(cr, INK)
        cr.move_to(x + 8, y + 12)
        cr.show_text(name)
        _rgba(cr, accent)
        cr.set_font_size(10)
        extents = cr.text_extents(code)
        cr.move_to(x + width - 6 - extents.width, y + 13)
        cr.show_text(code)

        if unavailable:
            cr.set_font_size(9)
            _rgba(cr, INK_SOFT)
            cr.move_to(x + 8, y + 48)
            cr.show_text("GPU unavailable")
            cr.move_to(x + 8, y + 64)
            cr.show_text("need nvidia-smi")
            return

        # big util
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(28)
        _rgba(cr, INK)
        text = f"{util:0.0f}"
        cr.move_to(x + 8, y + 48)
        cr.show_text(text)
        tw = cr.text_extents(text).width
        cr.set_font_size(11)
        _rgba(cr, accent)
        cr.move_to(x + 10 + tw, y + 48)
        cr.show_text("%")

        # sparkline
        sx, sy, sw, sh = x + 8, y + 56, width - 16, 28
        _rgba(cr, INK_FAINT)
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

        # memory bar
        bx, by, bw, bh = x + 8, y + 94, width - 16, 8
        cr.set_font_size(8)
        _rgba(cr, INK_SOFT)
        cr.move_to(bx, by - 3)
        cr.show_text(f"{mem_label}  {mem_detail}")
        _rgba(cr, INK)
        cr.set_line_width(1)
        cr.rectangle(bx, by, bw, bh)
        cr.stroke()
        fill_w = max(0.0, min(bw - 2, (mem_pct / 100.0) * (bw - 2)))
        _rgba(cr, accent, 0.85)
        cr.rectangle(bx + 1, by + 1, fill_w, bh - 2)
        cr.fill()

        cr.set_font_size(9)
        _rgba(cr, INK)
        cr.move_to(bx, by + 22)
        cr.show_text(f"{mem_pct:0.0f}%")


def run() -> None:
    win = MonitorWindow()
    win.show_all()
    # nudge to upper-right-ish default
    screen = Gdk.Screen.get_default()
    if screen is not None:
        geo = screen.get_monitor_geometry(screen.get_primary_monitor())
        win.move(geo.x + geo.width - WIN_W - 24, geo.y + 48)
    Gtk.main()
