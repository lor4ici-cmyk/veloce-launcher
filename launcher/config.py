"""Portable configuration for Veloce Launcher with auto-discovery and legacy config compatibility."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from launcher.discovery import discover_larp_install, discover_vodka_install

XDG_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
XDG_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
CONFIG_DIR = XDG_CONFIG_HOME / "veloce-launcher"
CONFIG_PATH = CONFIG_DIR / "config.json"
LEGACY_CONFIG_PATH = XDG_CONFIG_HOME / "larp-vodka-launcher" / "config.json"


def build_default_config(auto_discover: bool = True) -> dict[str, Any]:
    home = Path.home()
    cfg: dict[str, Any] = {
        "language": "ru",
        "theme": "cachyos",
        "show_prereleases": False,
        "selected_build": "vodka",
        "sidebar_collapsed": False,
        "builds": {
            "larp": {
                "id": "larp",
                "display_name": "LarpCity",
                "repo": "larpcity/larp",
                "root_dir": str(home / "Games/larp"),
                "install_dir": str(home / "Games/larp/Larp"),
                "launch_script": str(home / "Games/larp/Larp/linux/run.sh"),
                "launch_args": [],
                "env_file": "",
                "data_dir": str(home / ".local/share/larp/data/7952987A"),
                "cache_dir": str(home / "Games/larp/cache"),
                "logs_dir": str(home / ".local/state/larp/runs"),
                "backups_dir": str(home / ".local/state/larp/launcher-backups"),
                "pfx_dir": str(home / ".local/share/larp/pfx"),
                "exe_name": "larp.exe",
            },
            "vodka": {
                "id": "vodka",
                "display_name": "VODKA",
                "repo": "skuza-oss/vodka",
                "root_dir": str(home / "Games/vodka"),
                "install_dir": str(home / "Games/vodka/app"),
                "launch_script": str(home / "Games/vodka/run-vodka.sh"),
                "launch_args": [],
                "env_file": "",
                "data_dir": str(home / "Games/vodka/data/7952987A"),
                "cache_dir": str(home / "Games/vodka/cache"),
                "logs_dir": str(home / "Games/vodka/logs"),
                "backups_dir": str(home / "Games/vodka/backups"),
                "pfx_dir": str(home / "Games/vodka/pfx"),
                "exe_name": "vodka.exe",
            },
        },
    }

    if auto_discover:
        larp_found = discover_larp_install()
        if larp_found:
            cfg["builds"]["larp"].update(larp_found)
        vodka_found = discover_vodka_install()
        if vodka_found:
            cfg["builds"]["vodka"].update(vodka_found)

    return cfg


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    base = build_default_config(auto_discover=True)
    src = path if path.exists() else (LEGACY_CONFIG_PATH if LEGACY_CONFIG_PATH.exists() else None)
    if src is None:
        return base
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return _deep_merge(base, data)
    except Exception:
        pass
    return base


def save_config(cfg: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
