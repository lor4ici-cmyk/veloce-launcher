"""Portable auto-discovery for LarpCity / VODKA installs and Arch/CachyOS system dependency checks."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class SystemDepStatus:
    name: str
    found: bool
    detail: str
    install_hint: str


def _candidate_roots() -> list[Path]:
    home = Path.home()
    roots: list[Path] = [
        home / "Games",
        home / ".local" / "share",
        home,
    ]
    for mount_base in (Path("/mnt"), Path("/media"), Path("/run/media") / home.name):
        if mount_base.is_dir():
            try:
                for child in sorted(mount_base.iterdir()):
                    if child.is_dir():
                        roots.append(child)
            except PermissionError:
                pass
    return roots


def find_proton_runtimes() -> list[Path]:
    home = Path.home()
    found: list[Path] = []
    search_dirs = [
        home / ".local/share/Steam/compatibilitytools.d",
        home / ".local/share/Steam/steamapps/common",
        home / ".steam/root/compatibilitytools.d",
        home / ".steam/root/steamapps/common",
        home / ".local/share",
    ]
    for base in search_dirs:
        if not base.is_dir():
            continue
        try:
            for item in sorted(base.iterdir(), reverse=True):
                if not item.is_dir():
                    continue
                if (item / "proton").is_file():
                    found.append(item)
                elif (item / "runtime").is_dir():
                    for rt in sorted((item / "runtime").iterdir(), reverse=True):
                        if rt.is_dir() and (rt / "proton").is_file():
                            found.append(rt)
        except PermissionError:
            pass
    # Deduplicate while preserving order
    unique: list[Path] = []
    seen: set[str] = set()
    for p in found:
        rp = str(p.resolve())
        if rp not in seen:
            seen.add(rp)
            unique.append(p)
    return unique


def check_system_deps() -> list[SystemDepStatus]:
    results: list[SystemDepStatus] = []
    tools = [
        ("umu-run", "umu-launcher", "paru -S umu-launcher  # или pacman -S umu-launcher (CachyOS)"),
        ("vulkaninfo", "vulkan-tools", "sudo pacman -S vulkan-tools"),
        ("sha256sum", "coreutils", "sudo pacman -S coreutils"),
        ("unzip", "unzip", "sudo pacman -S unzip"),
        ("cabextract", "cabextract", "sudo pacman -S cabextract"),
        ("xdg-open", "xdg-utils", "sudo pacman -S xdg-utils"),
    ]
    for binary, _pkg, hint in tools:
        path = shutil.which(binary)
        results.append(
            SystemDepStatus(
                name=binary,
                found=bool(path),
                detail=path or "not found",
                install_hint=hint,
            )
        )

    protons = find_proton_runtimes()
    results.append(
        SystemDepStatus(
            name="GE-Proton / Proton",
            found=bool(protons),
            detail=protons[0].name if protons else "not found",
            install_hint="Установите GE-Proton через ProtonUp-Qt / Steam или в ~/.local/share/Steam/compatibilitytools.d/",
        )
    )
    return results


def discover_larp_install() -> dict[str, Any] | None:
    """Scan standard directories for an existing LarpCity Linux installation."""
    home = Path.home()
    candidates: list[Path] = []
    for root in _candidate_roots():
        if not root.is_dir():
            continue
        try:
            for child in sorted(root.iterdir(), reverse=True):
                if child.is_dir() and "larp" in child.name.lower():
                    if (child / "Larp" / "bin" / "larp.exe").is_file() or (child / "Larp" / "BUILD.txt").is_file():
                        candidates.append(child)
        except PermissionError:
            pass

    if not candidates:
        return None

    # Prefer highest version folder name (e.g. larp-1.3.1 over larp-1.3.0 / larp-1.2.6)
    candidates.sort(key=lambda p: p.name, reverse=True)
    chosen = candidates[0]
    install_dir = chosen / "Larp"
    cache_dir = chosen / "cache"

    # Match ~/.local/bin/larp-* launcher script
    launch_script = ""
    local_bin = home / ".local/bin"
    if local_bin.is_dir():
        scripts = sorted(local_bin.glob("larp-*"), reverse=True)
        for s in scripts:
            if s.is_file() and os.access(s, os.X_OK) and s.name not in ("larp-update", "larp-rollback"):
                launch_script = str(s)
                break
    if not launch_script and (install_dir / "linux" / "run.sh").is_file():
        launch_script = str(install_dir / "linux" / "run.sh")

    # Match ~/.config/larp/linux-*.env
    env_file = ""
    cfg_dir = home / ".config/larp"
    if cfg_dir.is_dir():
        envs = sorted(cfg_dir.glob("linux-*.env"), reverse=True)
        if envs:
            env_file = str(envs[0])

    # Match ~/.local/share/larp-* data & pfx
    data_dir = str(home / ".local/share/larp/data/7952987A")
    pfx_dir = str(home / ".local/share/larp/pfx")
    share_base = home / ".local/share"
    if share_base.is_dir():
        share_dirs = sorted(
            [d for d in share_base.glob("larp-*") if d.is_dir() and (d / "data").is_dir()],
            reverse=True,
        )
        if share_dirs:
            data_dir = str(share_dirs[0] / "data" / "7952987A")
            pfx_dir = str(share_dirs[0] / "pfx")

    # Match ~/.local/state/larp-* runs & backups
    logs_dir = str(home / ".local/state/larp/runs")
    backups_dir = str(home / ".local/state/larp/launcher-backups")
    state_base = home / ".local/state"
    if state_base.is_dir():
        state_dirs = sorted([d for d in state_base.glob("larp-*") if d.is_dir()], reverse=True)
        if state_dirs:
            logs_dir = str(state_dirs[0] / "runs")
            backups_dir = str(state_dirs[0] / "launcher-backups")

    return {
        "root_dir": str(chosen),
        "install_dir": str(install_dir),
        "launch_script": launch_script,
        "launch_args": ["--gui"] if launch_script.startswith(str(local_bin)) else [],
        "env_file": env_file,
        "data_dir": data_dir,
        "cache_dir": str(cache_dir),
        "logs_dir": logs_dir,
        "backups_dir": backups_dir,
        "pfx_dir": pfx_dir,
    }


def discover_vodka_install() -> dict[str, Any] | None:
    """Scan standard directories for an existing VODKA installation."""
    candidates: list[Path] = []
    for root in _candidate_roots():
        if not root.is_dir():
            continue
        try:
            for child in sorted(root.iterdir(), reverse=True):
                if not child.is_dir() or "vodka" not in child.name.lower():
                    continue
                if (child / "app" / "vodka.exe").is_file() or (child / "vodka.exe").is_file():
                    candidates.append(child)
        except PermissionError:
            pass

    if not candidates:
        return None

    chosen = candidates[0]
    install_dir = chosen / "app" if (chosen / "app" / "vodka.exe").is_file() else chosen
    launch_script = ""
    for candidate_script in (
        chosen / "run-vodka-test.sh",
        chosen / "run-vodka.sh",
        install_dir / "linux" / "run.sh",
    ):
        if candidate_script.is_file():
            launch_script = str(candidate_script)
            break

    return {
        "root_dir": str(chosen),
        "install_dir": str(install_dir),
        "launch_script": launch_script,
        "launch_args": [],
        "env_file": "",
        "data_dir": str(chosen / "data" / "7952987A"),
        "cache_dir": str(chosen / "cache"),
        "logs_dir": str(chosen / "logs"),
        "backups_dir": str(chosen / "backups"),
        "pfx_dir": str(chosen / "pfx"),
    }
