"""Persistent user settings for PulseLattice."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Tuple

CONFIG_DIR = Path.home() / ".config" / "pulselattice"
CONFIG_PATH = CONFIG_DIR / "config.json"

# Logical design size (drawing coordinates before scale)
BASE_W = 268
BASE_H = 198

SIZE_PRESETS = {
    "small": (0.85, "小"),
    "medium": (1.0, "中"),
    "large": (1.25, "大"),
    "xlarge": (1.55, "更大"),
}

DEFAULT_SIZE = "medium"
DEFAULT_SCALE = 1.0
DEFAULT_REFRESH_SEC = 1.0

SCALE_MIN, SCALE_MAX = 0.75, 2.0
REFRESH_MIN, REFRESH_MAX = 0.2, 10.0


@dataclass
class Settings:
    size_preset: str = DEFAULT_SIZE
    ui_scale: float = DEFAULT_SCALE
    refresh_sec: float = DEFAULT_REFRESH_SEC
    always_on_top: bool = True

    def clamp(self) -> "Settings":
        if self.size_preset not in SIZE_PRESETS:
            self.size_preset = DEFAULT_SIZE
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
        return max(180, int(round(BASE_W * s))), max(140, int(round(BASE_H * s)))

    @property
    def refresh_ms(self) -> int:
        return max(200, int(round(self.refresh_sec * 1000)))


def load_settings() -> Settings:
    if not CONFIG_PATH.is_file():
        return Settings().clamp()
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return Settings(
            size_preset=str(data.get("size_preset", DEFAULT_SIZE)),
            ui_scale=float(data.get("ui_scale", DEFAULT_SCALE)),
            refresh_sec=float(data.get("refresh_sec", DEFAULT_REFRESH_SEC)),
            always_on_top=bool(data.get("always_on_top", True)),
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
