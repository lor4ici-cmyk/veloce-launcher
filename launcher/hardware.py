"""Hardware detection, PortWatch VI live client, and local FPS estimator."""

from __future__ import annotations

import os
import platform
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

PORTWATCH_TRACKER_URL = "https://portwatch-vi.xyz/data/tracker.json"


@dataclass
class HardwareInfo:
    cpu_model: str = "Unknown CPU"
    cpu_cores: int = 0
    cpu_threads: int = 0
    gpu_model: str = "Unknown GPU"
    vram_mib: int = 0
    driver_version: str = ""
    ram_gib: float = 0.0
    swap_gib: float = 0.0
    os_name: str = "Linux"
    kernel: str = ""


@dataclass
class FpsEstimate:
    base_low: int
    base_high: int
    fg2x_low: int
    fg2x_high: int
    preset_summary_ru: str
    preset_summary_en: str
    warnings_ru: list[str] = field(default_factory=list)
    warnings_en: list[str] = field(default_factory=list)


def detect_hardware() -> HardwareInfo:
    info = HardwareInfo(kernel=platform.release())

    # OS name from /etc/os-release
    os_rel = Path("/etc/os-release")
    if os_rel.exists():
        for line in os_rel.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("PRETTY_NAME="):
                info.os_name = line.split("=", 1)[1].strip().strip('"')
                break

    # CPU from /proc/cpuinfo
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        txt = cpuinfo.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"model name\s*:\s*(.+)", txt)
        if m:
            info.cpu_model = m.group(1).strip()
        threads = len(re.findall(r"^processor\s*:", txt, re.M))
        info.cpu_threads = threads or (os.cpu_count() or 0)
        m_cores = re.search(r"cpu cores\s*:\s*(\d+)", txt)
        info.cpu_cores = int(m_cores.group(1)) if m_cores else max(1, info.cpu_threads // 2)

    # RAM & Swap from /proc/meminfo
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        txt = meminfo.read_text(encoding="utf-8", errors="ignore")
        m_mem = re.search(r"MemTotal:\s+(\d+)\s+kB", txt)
        m_swap = re.search(r"SwapTotal:\s+(\d+)\s+kB", txt)
        if m_mem:
            info.ram_gib = round(int(m_mem.group(1)) / (1024 * 1024), 1)
        if m_swap:
            info.swap_gib = round(int(m_swap.group(1)) / (1024 * 1024), 1)

    # GPU via nvidia-smi first, then lspci fallback
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=3,
            text=True,
        ).strip()
        if out:
            first = out.splitlines()[0].split(",")
            if len(first) >= 3:
                info.gpu_model = first[0].strip()
                info.vram_mib = int(float(first[1].strip()))
                info.driver_version = first[2].strip()
    except Exception:
        try:
            out = subprocess.check_output(["lspci"], stderr=subprocess.DEVNULL, timeout=3, text=True)
            for line in out.splitlines():
                if "VGA compatible controller" in line or "3D controller" in line:
                    info.gpu_model = line.split(":", 2)[-1].strip()
                    break
        except Exception:
            pass

    return info


def estimate_local_fps(hw: HardwareInfo, build_id: str) -> FpsEstimate:
    """Heuristic local FPS estimator calibrated with real RTX 4060 8GB / 3070 8GB measurements."""
    gpu = hw.gpu_model.lower()
    vram_gb = hw.vram_mib / 1024.0 if hw.vram_mib else 8.0

    # Baseline 1080p DLSS Quality open-world city FPS (LarpCity 1.3.x baseline)
    if any(k in gpu for k in ("5090", "4090")):
        base_low, base_high = 52, 65
    elif any(k in gpu for k in ("5080", "4080", "5070 ti")):
        base_low, base_high = 42, 56
    elif any(k in gpu for k in ("4070 ti", "4070 super", "5070", "3090", "3080 ti")):
        base_low, base_high = 35, 48
    elif any(k in gpu for k in ("4070", "3080", "3070 ti", "5060 ti")):
        base_low, base_high = 29, 40
    elif any(k in gpu for k in ("4060 ti", "3070", "4060", "5060")):
        base_low, base_high = 24, 31
    elif any(k in gpu for k in ("3060 ti", "3060", "2080", "2070")):
        base_low, base_high = 20, 27
    elif "radeon" in gpu or "amd" in gpu:
        base_low, base_high = 18, 28
    else:
        base_low, base_high = 18, 26

    # VODKA typically gains ~10-15% open-world FPS over baseline LarpCity
    if build_id == "vodka":
        base_low = round(base_low * 1.12)
        base_high = round(base_high * 1.14)

    fg2x_low = round(base_low * 1.85)
    fg2x_high = round(base_high * 1.92)

    warnings_ru: list[str] = []
    warnings_en: list[str] = []

    if vram_gb <= 8.5:
        preset_ru = "Series S · 1920×1080 windowed · DLSS Quality · DLSS-G 2x · Reflex On · texture_detail = 1 level down"
        preset_en = "Series S · 1920×1080 windowed · DLSS Quality · DLSS-G 2x · Reflex On · texture_detail = 1 level down"
        warnings_ru.append("Объём VRAM ≤ 8 ГБ: рекомендуется texture_detail = 1 level down и 1080p, чтобы избежать давления на VRAM.")
        warnings_en.append("VRAM ≤ 8 GB: keep texture_detail = 1 level down and 1080p to avoid VRAM pressure.")
    else:
        preset_ru = "Series S / X · 1440p/1080p · DLSS Quality · DLSS-G 2x · Reflex On · texture_detail = full"
        preset_en = "Series S / X · 1440p/1080p · DLSS Quality · DLSS-G 2x · Reflex On · texture_detail = full"

    if any(k in gpu for k in ("4060", "4070", "4080", "4090")):
        warnings_ru.append("RTX 40-й серии под Linux/Proton: нативный DLSS-G работает только в режиме 2x (3x/4x дают result=38).")
        warnings_en.append("RTX 40-series on Linux/Proton: native DLSS-G is capped at 2x (3x/4x fail with result=38).")

    if hw.ram_gib and hw.ram_gib <= 17.0:
        warnings_ru.append("ОЗУ 16 ГБ: держите LARP_PRELOAD_THREADS=4 и LARP_IN_WORLD_PIPELINE_WORKERS=2.")
        warnings_en.append("16 GB RAM: keep LARP_PRELOAD_THREADS=4 and LARP_IN_WORLD_PIPELINE_WORKERS=2.")

    return FpsEstimate(
        base_low=base_low,
        base_high=base_high,
        fg2x_low=fg2x_low,
        fg2x_high=fg2x_high,
        preset_summary_ru=preset_ru,
        preset_summary_en=preset_en,
        warnings_ru=warnings_ru,
        warnings_en=warnings_en,
    )


def fetch_portwatch_data(repo_slug: str, timeout: float = 6.0) -> dict[str, Any] | None:
    """Fetch live tracker entry for LarpCity or VODKA from portwatch-vi.xyz."""
    try:
        resp = requests.get(
            PORTWATCH_TRACKER_URL,
            timeout=timeout,
            headers={"User-Agent": "LarpVodkaLauncher/1.0"},
        )
        resp.raise_for_status()
        payload = resp.json()
        efforts = payload.get("efforts", [])
        target = repo_slug.lower()
        for item in efforts:
            repo = str(item.get("repo", "")).lower()
            if repo == target or target.split("/")[-1] in str(item.get("id", "")).lower():
                return {
                    "updated": payload.get("updated", ""),
                    "name": item.get("name", repo_slug),
                    "repo": item.get("repo", repo_slug),
                    "summary": item.get("summary", ""),
                    "highlights": item.get("highlights", []),
                    "blockers": item.get("blockers", []),
                    "gta": item.get("gta", {}),
                }
    except Exception:
        return None
    return None
