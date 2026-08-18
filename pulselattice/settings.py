"""Persistent user settings for PulseLattice."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Tuple

CONFIG_DIR = Path.home() / ".config" / "pulselattice"
CONFIG_PATH = CONFIG_DIR / "config.json"

# Logical design size (drawing coordinates before scale)
BASE_W = 268
BASE_H = 176

PANEL_W = 620
PANEL_H = 34

DISPLAY_MODES = ("window", "panel")
DISPLAY_MODE_LABELS = {
    "window": "悬浮窗口",
    "panel": "任务栏",
}

SIZE_PRESETS = {
    "small": (0.85, "小"),
    "medium": (1.0, "中"),
    "large": (1.25, "大"),
    "xlarge": (1.55, "更大"),
}

THEME_PRESETS = {
    "light": "浅色",
    "dark": "深色",
}

# RGB 0-1 tuples: paper, ink, ink_soft, ink_faint, copper, teal
ThemeColors = Tuple[Tuple[float, float, float], ...]

THEMES: Dict[str, ThemeColors] = {
    "light": (
        (0.933, 0.918, 0.886),  # paper
        (0.102, 0.118, 0.133),  # ink
        (0.345, 0.361, 0.376),  # ink_soft
        (0.70, 0.68, 0.65),     # ink_faint
        (0.659, 0.337, 0.173),  # copper
        (0.141, 0.447, 0.431),  # teal
    ),
    "dark": (
        (0.118, 0.122, 0.133),  # paper — cooled slate
        (0.910, 0.894, 0.863),  # ink — warm paper text
        (0.620, 0.635, 0.650),  # ink_soft
        (0.320, 0.335, 0.355),  # ink_faint
        (0.820, 0.470, 0.270),  # copper — lifted for dark ground
        (0.320, 0.720, 0.690),  # teal — lifted for dark ground
    ),
}

DEFAULT_SIZE = "medium"
DEFAULT_SCALE = 1.0
DEFAULT_REFRESH_SEC = 1.0
DEFAULT_THEME = "light"
DEFAULT_DISPLAY_MODE = "window"

SCALE_MIN, SCALE_MAX = 0.75, 2.0
REFRESH_MIN, REFRESH_MAX = 0.2, 10.0


@dataclass
class Settings:
    size_preset: str = DEFAULT_SIZE
    ui_scale: float = DEFAULT_SCALE
    refresh_sec: float = DEFAULT_REFRESH_SEC
    theme: str = DEFAULT_THEME
    always_on_top: bool = True
    display_mode: str = DEFAULT_DISPLAY_MODE

    def clamp(self) -> "Settings":
        if self.size_preset not in SIZE_PRESETS:
            self.size_preset = DEFAULT_SIZE
        if self.theme not in THEME_PRESETS:
            self.theme = DEFAULT_THEME
        if self.display_mode not in DISPLAY_MODES:
            self.display_mode = DEFAULT_DISPLAY_MODE
        self.ui_scale = max(SCALE_MIN, min(SCALE_MAX, float(self.ui_scale)))
        self.refresh_sec = max(REFRESH_MIN, min(REFRESH_MAX, float(self.refresh_sec)))
        return self

    @property
    def size_factor(self) -> float:
        return SIZE_PRESETS[self.size_preset][0]

    @property
    def pixel_scale(self) -> float:
        return self.size_factor * self.ui_scale

    def window_size(self) -> Tuple[int, int]:
        s = self.pixel_scale
        return max(180, int(round(BASE_W * s))), max(128, int(round(BASE_H * s)))

    def panel_size(self) -> Tuple[int, int]:
        s = max(0.90, min(1.35, float(self.ui_scale)))
        return max(480, int(round(PANEL_W * s))), max(28, int(round(PANEL_H * s)))

    @property
    def refresh_ms(self) -> int:
        return max(200, int(round(self.refresh_sec * 1000)))

    def colors(self) -> ThemeColors:
        return THEMES[self.theme]


def load_settings() -> Settings:
    if not CONFIG_PATH.is_file():
        return Settings().clamp()
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return Settings(
            size_preset=str(data.get("size_preset", DEFAULT_SIZE)),
            ui_scale=float(data.get("ui_scale", DEFAULT_SCALE)),
            refresh_sec=float(data.get("refresh_sec", DEFAULT_REFRESH_SEC)),
            theme=str(data.get("theme", DEFAULT_THEME)),
            always_on_top=bool(data.get("always_on_top", True)),
            display_mode=str(data.get("display_mode", DEFAULT_DISPLAY_MODE)),
        ).clamp()
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return Settings().clamp()


def save_settings(settings: Settings) -> None:
    settings.clamp()
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(asdict(settings), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
