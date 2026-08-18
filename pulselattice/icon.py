"""PulseLattice mark: a lattice cell, not a waveform."""

from __future__ import annotations

import math

import cairo

# Dark-badge palette (app icon is always a slate tile)
SLATE = (0.110, 0.114, 0.125)
HAIR = (1.0, 1.0, 1.0, 0.08)
INK = (0.91, 0.89, 0.86)
COPPER = (0.82, 0.47, 0.27)
TEAL = (0.32, 0.72, 0.69)
WIRE = (0.62, 0.64, 0.66)


def rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _hex_points(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    # Pointy-top hexagon: a single lattice cell
    pts = []
    for i in range(6):
        ang = math.radians(-90 + 60 * i)
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    return pts


def paint_app_icon(cr: cairo.Context, size: float) -> None:
    """Full application badge, `size` × `size` device pixels."""
    cr.save()
    rounded_rect(cr, 0, 0, size, size, size * 0.22)
    cr.set_source_rgb(*SLATE)
    cr.fill()

    inset = size * 0.045
    rounded_rect(cr, inset, inset, size - 2 * inset, size - 2 * inset, size * 0.18)
    cr.set_source_rgba(*HAIR)
    cr.set_line_width(max(1.0, size * 0.012))
    cr.stroke()

    paint_mark(cr, size / 2.0, size / 2.0, size * 0.30, on_dark=True)
    cr.restore()


def paint_mark(
    cr: cairo.Context,
    cx: float,
    cy: float,
    radius: float,
    on_dark: bool = True,
) -> None:
    """Geometric lattice cell: hexagon, three spokes, copper/teal nodes."""
    pts = _hex_points(cx, cy, radius)
    wire = WIRE if on_dark else (0.40, 0.42, 0.44)
    ink = INK if on_dark else (0.12, 0.13, 0.15)

    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_width(max(1.15, radius * 0.11))
    cr.set_source_rgb(*wire)
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path()
    cr.stroke()

    # Three spokes — the lattice interior, not a pulse trace
    spokes = (pts[0], pts[2], pts[4])
    cr.set_line_width(max(1.0, radius * 0.085))
    for p in spokes:
        cr.move_to(cx, cy)
        cr.line_to(*p)
        cr.stroke()

    node_r = max(1.6, radius * 0.20)
    # pts: 0=top, 1=NE, 2=SE, 3=bottom, 4=SW, 5=NW
    nodes = (
        (pts[5], COPPER),
        (pts[1], TEAL),
        (pts[0], ink),
    )
    for (x, y), color in nodes:
        cr.set_source_rgb(*color)
        cr.arc(x, y, node_r, 0, math.tau)
        cr.fill()

    cr.set_source_rgb(*ink)
    cr.arc(cx, cy, max(1.4, radius * 0.14), 0, math.tau)
    cr.fill()
    cr.restore()
