"""Non-destructive settings.ini & launch environment reader/writer with backup."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class SettingSpec:
    key: str
    source: str  # "ini" or "env"
    category: str  # "graphics", "rt", "memory", "controls"
    label_ru: str
    label_en: str
    options: list[str]  # empty list -> free text
    desc_ru: str
    desc_en: str
    default: str = "default"


SETTINGS_SCHEMA: list[SettingSpec] = [
    # --- Graphics & Upscaling ---
    SettingSpec(
        "LARP_RESOLUTION", "env", "graphics",
        "Разрешение вывода", "Output Resolution",
        ["1920x1080", "1600x900", "2560x1440", "1920x1200", "1280x720"],
        "Для RTX 4060 8 ГБ оптимально 1920x1080.",
        "1920x1080 is recommended for RTX 4060 8 GB.",
        default="1920x1080",
    ),
    SettingSpec(
        "display_mode", "ini", "graphics",
        "Режим окна", "Display Mode",
        ["default", "windowed", "borderless"],
        "windowed рекомендуется под Wayland / Niri.",
        "windowed is recommended on Wayland / Niri.",
    ),
    SettingSpec(
        "frame_rate", "ini", "graphics",
        "Лимит FPS (целевой)", "Frame-rate Cap",
        ["default", "30", "40", "60"],
        "Целевой шаг игрового тика и лимит кадров.",
        "Target frame-rate cap.",
    ),
    SettingSpec(
        "upscaler", "ini", "graphics",
        "Апскейлер", "Upscaler",
        ["default", "off", "dlss", "fsr", "xess"],
        "На NVIDIA RTX используйте dlss.",
        "Use dlss on NVIDIA RTX GPUs.",
    ),
    SettingSpec(
        "upscaler_mode", "ini", "graphics",
        "Режим апскейлера", "Upscaler Mode",
        ["default", "native", "ultra quality", "quality", "balanced", "performance", "ultra performance"],
        "quality (1280×720 → 1080p) даёт лучший баланс чёткости и VRAM.",
        "quality (1280×720 → 1080p) balances sharpness and VRAM.",
    ),
    SettingSpec(
        "frame_generator", "ini", "graphics",
        "Генератор кадров", "Frame Generator",
        ["default", "dlss", "fsr", "xess"],
        "dlss использует Streamline (VODKA) или NGX (LarpCity).",
        "dlss uses Streamline (VODKA) or NGX (LarpCity).",
    ),
    SettingSpec(
        "frame_generation", "ini", "graphics",
        "Генерация кадров (FG)", "Frame Generation",
        ["default", "off", "2x", "3x", "4x"],
        "На RTX 4060 под Linux/Proton работает только 2x (3x/4x дают result=38).",
        "On RTX 4060 under Linux/Proton only 2x works (3x/4x fail with result=38).",
    ),
    SettingSpec(
        "reflex", "ini", "graphics",
        "NVIDIA Reflex", "NVIDIA Reflex",
        ["default", "off", "on", "boost"],
        "on снижает задержку ввода без лишнего нагрева.",
        "on reduces input latency without forcing max clocks.",
    ),
    SettingSpec(
        "texture_detail", "ini", "graphics",
        "Детализация текстур", "Texture Detail",
        ["default", "full", "1 level down", "2 levels down"],
        "Для 8 ГБ VRAM рекомендуется 1 level down (экономит ~75% памяти ближних мипов).",
        "1 level down is recommended on 8 GB VRAM.",
    ),
    SettingSpec(
        "upscaler_sharpening", "ini", "graphics",
        "Резкость апскейлера", "Upscaler Sharpening",
        ["default", "off", "0.1", "0.2", "0.3", "0.4", "0.5", "0.7", "1"],
        "Сила фильтра резкости RCAS/CAS.",
        "RCAS/CAS sharpening strength.",
    ),
    # --- Ray Tracing & Lighting ---
    SettingSpec(
        "ray_reconstruction", "ini", "rt",
        "DLSS Ray Reconstruction", "DLSS Ray Reconstruction",
        ["default", "off", "on"],
        "Требует nvngx_dlssd.dll; на 8 ГБ VRAM обычно лучше off/default.",
        "Requires nvngx_dlssd.dll; usually off/default on 8 GB VRAM.",
    ),
    SettingSpec(
        "reflection_quality", "ini", "rt",
        "Качество отражений", "Reflection Quality",
        ["default", "low", "medium", "high", "ultra"],
        "В VODKA 0.7.0 применяется после перезапуска.",
        "Applied on next launch in VODKA 0.7.0.",
    ),
    SettingSpec(
        "global_illumination_quality", "ini", "rt",
        "Глобальное освещение (GI)", "Global Illumination",
        ["default", "low", "medium", "high", "ultra"],
        "Качество GI; default оставляет профиль Series S.",
        "GI quality; default keeps Series S profile.",
    ),
    SettingSpec(
        "rt_directional_shadows", "ini", "rt",
        "RT-тени от солнца", "RT Sun Shadows",
        ["default", "low", "medium", "high", "ultra"],
        "Качество трассированных теней солнца.",
        "Ray-traced directional sun shadow quality.",
    ),
    SettingSpec(
        "rt_local_shadows", "ini", "rt",
        "RT-тени локальных источников", "RT Local Shadows",
        ["default", "low", "medium", "high", "ultra"],
        "Качество трассированных теней локальных ламп.",
        "Ray-traced local light shadow quality.",
    ),
    # --- Memory & Pipelines ---
    SettingSpec(
        "LARP_LAZY_PIPELINES", "env", "memory",
        "Ленивая компиляция (LARP_LAZY_PIPELINES)", "Lazy Pipelines (LARP_LAZY_PIPELINES)",
        ["1", "0"],
        "1 пропускает полный повтор 95k списка на перезаходах (быстрый старт).",
        "1 skips full 95k replay on warm starts (fast launch).",
        default="1",
    ),
    SettingSpec(
        "LARP_PRELOAD_THREADS", "env", "memory",
        "Потоки предзагрузки (LARP_PRELOAD_THREADS)", "Preload Threads",
        ["2", "3", "4", "6"],
        "Безопасный максимум для 16 ГБ RAM — 4 потока.",
        "Safe maximum for 16 GB RAM is 4 threads.",
        default="4",
    ),
    SettingSpec(
        "LARP_IN_WORLD_PIPELINE_WORKERS", "env", "memory",
        "Фоновые воркеры в мире", "In-World Pipeline Workers",
        ["1", "2", "3", "4"],
        "2 не перегружает i5-12400F во время игры.",
        "2 avoids starving gameplay threads on 6C/12T CPUs.",
        default="2",
    ),
    SettingSpec(
        "LARP_DSTORAGE_WORKERS", "env", "memory",
        "Потоки DirectStorage", "DirectStorage Workers",
        ["2", "4", "6"],
        "Оптимально 4 на NVMe и 6C/12T.",
        "4 is optimal on NVMe + 6C/12T.",
        default="4",
    ),
    SettingSpec(
        "LARP_PIPELINE_BANNER", "env", "memory",
        "Баннер компиляции пайплайнов", "Pipeline Progress Banner",
        ["startup", "always", "off"],
        "startup показывает прогресс только при запуске.",
        "startup shows progress only during startup.",
        default="startup",
    ),
    # --- Controls & Input ---
    SettingSpec(
        "first_person", "ini", "controls",
        "Вид от первого лица", "First-Person View",
        ["default", "off", "on"],
        "Переключается также клавишей F7 в игре.",
        "Also toggled in-game via F7.",
    ),
    SettingSpec(
        "LARP_CONTROLS", "env", "controls",
        "Режим управления (LARP_CONTROLS)", "Control Scheme",
        ["mnk", "pad"],
        "mnk — нативная клавиатура и мышь 1:1.",
        "mnk — native 1:1 mouse & keyboard.",
        default="mnk",
    ),
    SettingSpec(
        "LARP_PROMPTS", "env", "controls",
        "Иконки кнопок (LARP_PROMPTS)", "Button Prompts",
        ["playstation", "xbox", "keys"],
        "Стиль подсказок интерфейса.",
        "HUD prompt icon style.",
        default="playstation",
    ),
]


def read_settings_ini(ini_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not ini_path.is_file():
        return values
    for line in ini_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith(";") or s.startswith("#") or s.startswith("["):
            continue
        if "=" in s:
            k, v = s.split("=", 1)
            values[k.strip()] = v.strip()
    return values


def read_launch_env(build_cfg: dict[str, Any]) -> dict[str, str]:
    """Read LARP_* defaults from env_file (LarpCity) or launch_script (VODKA)."""
    values: dict[str, str] = {}
    candidates = []
    if build_cfg.get("env_file"):
        candidates.append(Path(build_cfg["env_file"]))
    if build_cfg.get("launch_script"):
        candidates.append(Path(build_cfg["launch_script"]))

    pat_export = re.compile(r'^(?:export\s+)?(LARP_[A-Z0-9_]+)="?\$\{\1:-([^}"]+)\}"?')
    pat_simple = re.compile(r'^(?:export\s+)?(LARP_[A-Z0-9_]+)=([^\s#]+)')

    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s.startswith("#"):
                continue
            m = pat_export.match(s)
            if m and m.group(1) not in values:
                values[m.group(1)] = m.group(2).strip().strip('"').strip("'")
                continue
            m2 = pat_simple.match(s)
            if m2 and m2.group(1) not in values:
                val = m2.group(2).strip().strip('"').strip("'")
                if not val.startswith("$"):
                    values[m2.group(1)] = val
    return values


def save_settings_with_backup(
    build_cfg: dict[str, Any],
    ini_updates: dict[str, str],
    env_updates: dict[str, str],
) -> Path:
    """Safely back up and update settings.ini (and env file / launch script if changed)."""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = Path(build_cfg["backups_dir"]) / f"settings-{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    ini_path = Path(build_cfg["data_dir"]) / "settings.ini"
    if ini_path.is_file() and ini_updates:
        shutil.copy2(ini_path, backup_dir / "settings.ini")
        lines = ini_path.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            replaced = False
            for k, v in ini_updates.items():
                if stripped.startswith(f"{k} =") or stripped.startswith(f"{k}="):
                    eol = "\r\n" if line.endswith("\r\n") else "\n"
                    new_lines.append(f"{k} = {v}{eol}")
                    replaced = True
                    break
            if not replaced:
                new_lines.append(line)
        ini_path.write_text("".join(new_lines), encoding="utf-8")

    # Update env values in env_file (LarpCity) or launch_script (VODKA)
    target_env = Path(build_cfg["env_file"]) if build_cfg.get("env_file") else Path(build_cfg["launch_script"])
    if target_env.is_file() and env_updates:
        shutil.copy2(target_env, backup_dir / target_env.name)
        text = target_env.read_text(encoding="utf-8")
        for k, v in env_updates.items():
            # Replace `${KEY:-OLD}` style first
            pat_default = re.compile(rf'(^(?:export\s+)?{re.escape(k)}="\$\{{{re.escape(k)}:-)([^}}]+)(\}}")', re.M)
            if pat_default.search(text):
                text = pat_default.sub(rf"\g<1>{v}\g<3>", text, count=1)
                continue
            # Replace simple `KEY=OLD` style
            pat_plain = re.compile(rf'(^(?:export\s+)?{re.escape(k)}=)([^\s#]+)', re.M)
            if pat_plain.search(text):
                text = pat_plain.sub(rf"\g<1>{v}", text, count=1)
        target_env.write_text(text, encoding="utf-8")

    return backup_dir
