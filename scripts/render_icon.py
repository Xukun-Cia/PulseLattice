#!/usr/bin/env python3
"""Render PulseLattice hicolor icons and a standalone SVG badge."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pulselattice.icon import paint_app_icon  # noqa: E402

SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)


def render_png(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    paint_app_icon(cr, float(size))
    surface.write_to_png(str(path))


def write_svg(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Rasterize via a 128 SVG that embeds a PNG data URI is ugly.
    # Write a true vector badge that matches the cairo mark.
    path.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" role="img" aria-label="PulseLattice">
  <rect width="128" height="128" rx="28" fill="#1C1D20"/>
  <rect x="6" y="6" width="116" height="116" rx="23" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="1.5"/>
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <polygon points="64,25.6 97.2,44.8 97.2,83.2 64,102.4 30.8,83.2 30.8,44.8" stroke="#9EA3A8" stroke-width="4.2"/>
    <line x1="64" y1="64" x2="64" y2="25.6" stroke="#9EA3A8" stroke-width="3.2"/>
    <line x1="64" y1="64" x2="97.2" y2="83.2" stroke="#9EA3A8" stroke-width="3.2"/>
    <line x1="64" y1="64" x2="30.8" y2="83.2" stroke="#9EA3A8" stroke-width="3.2"/>
  </g>
  <circle cx="30.8" cy="44.8" r="7.6" fill="#D17845"/>
  <circle cx="97.2" cy="44.8" r="7.6" fill="#52B8B0"/>
  <circle cx="64" cy="25.6" r="7.6" fill="#E8E3DC"/>
  <circle cx="64" cy="64" r="5.4" fill="#E8E3DC"/>
</svg>
""",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "icons" / "hicolor")
    parser.add_argument("--pixmap", type=Path, default=ROOT / "data" / "icons" / "pulselattice.png")
    args = parser.parse_args()
    out: Path = args.out
    for size in SIZES:
        render_png(out / f"{size}x{size}" / "apps" / "pulselattice.png", size)
    write_svg(out / "scalable" / "apps" / "pulselattice.svg")
    if args.pixmap:
        render_png(args.pixmap, 256)
    print(f"Wrote icons under {out}")


if __name__ == "__main__":
    main()
