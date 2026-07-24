"""Collect CPU, RAM, and NVIDIA GPU telemetry."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional

import psutil


@dataclass
class Snapshot:
    cpu_percent: float
    mem_used_gib: float
    mem_total_gib: float
    mem_percent: float
    gpu_percent: Optional[float]
    vram_used_gib: Optional[float]
    vram_total_gib: Optional[float]
    vram_percent: Optional[float]
    gpu_name: Optional[str]
    gpu_temp_c: Optional[float]


_has_nvidia = shutil.which("nvidia-smi") is not None
_gpu_name: Optional[str] = None


def _query_nvidia() -> tuple[Optional[float], Optional[float], Optional[float], Optional[str], Optional[float]]:
    global _gpu_name
    if not _has_nvidia:
        return None, None, None, None, None
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,memory.total,name,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        ).strip()
        if not out:
            return None, None, None, None, None
        line = out.splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            return None, None, None, None, None
        util = float(parts[0])
        used_mib = float(parts[1])
        total_mib = float(parts[2])
        name = parts[3]
        temp = float(parts[4])
        _gpu_name = name
        return util, used_mib / 1024.0, total_mib / 1024.0, name, temp
    except (subprocess.SubprocessError, ValueError, OSError, IndexError):
        return None, None, None, _gpu_name, None


def sample() -> Snapshot:
    # non-blocking sample; first call may be 0.0 which is fine for a 1s refresh UI
    cpu = float(psutil.cpu_percent(interval=None))
    vm = psutil.virtual_memory()
    mem_total = vm.total / (1024**3)
    mem_used = vm.used / (1024**3)
    gpu_util, vram_used, vram_total, gpu_name, gpu_temp = _query_nvidia()
    vram_pct = None
    if vram_used is not None and vram_total and vram_total > 0:
        vram_pct = 100.0 * vram_used / vram_total
    return Snapshot(
        cpu_percent=cpu,
        mem_used_gib=mem_used,
        mem_total_gib=mem_total,
        mem_percent=float(vm.percent),
        gpu_percent=gpu_util,
        vram_used_gib=vram_used,
        vram_total_gib=vram_total,
        vram_percent=vram_pct,
        gpu_name=gpu_name,
        gpu_temp_c=gpu_temp,
    )


def warmup() -> None:
    """Prime psutil cpu_percent so the first visible sample is meaningful."""
    psutil.cpu_percent(interval=None)
