"""Build inspection, save-slot decoding, safe launching, and play.log discovery."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class BuildStatus:
    installed: bool
    version_text: str
    d3dcompiler_status: str
    d3dcompiler_ok: bool
    dlss_status: str
    dlss_ok: bool
    cache_status: str
    cache_ok: bool
    latest_log: Path | None


@dataclass
class SaveSlotInfo:
    slot_id: str
    version_dir: str
    display_name: str
    size_bytes: int
    modified: str


def inspect_build(build_cfg: dict[str, Any]) -> BuildStatus:
    install_dir = Path(build_cfg["install_dir"])
    launch_script = Path(build_cfg["launch_script"])
    installed = install_dir.is_dir() and launch_script.is_file()

    version_text = "Not installed" if not installed else "Installed"
    build_txt = install_dir / "BUILD.txt"
    changelog = install_dir / "CHANGELOG.md"
    if build_txt.is_file():
        for line in build_txt.read_text(encoding="utf-8", errors="ignore").splitlines()[:15]:
            if "version" in line.lower() or "v1." in line.lower() or "larpcity" in line.lower():
                version_text = line.strip()
                break
    elif changelog.is_file():
        m = re.search(
            r"^##\s+([0-9]+\.[0-9]+\.[0-9]+[^\n]*)",
            changelog.read_text(encoding="utf-8", errors="ignore"),
            re.M,
        )
        if m:
            version_text = f"v{m.group(1).strip()}"

    # Check d3dcompiler_47 in prefix
    pfx_dir = Path(build_cfg.get("pfx_dir", ""))
    d3dc = pfx_dir / "drive_c" / "windows" / "system32" / "d3dcompiler_47.dll"
    if not d3dc.exists():
        d3dc = pfx_dir / "pfx" / "drive_c" / "windows" / "system32" / "d3dcompiler_47.dll"
    d3dc_ok = False
    if d3dc.is_file():
        sz = d3dc.stat().st_size
        if sz > 4_200_000:
            d3dc_status = f"Native Win10 SDK ({sz // 1024} KiB, SM 5.1)"
            d3dc_ok = True
        elif sz > 1_000_000:
            d3dc_status = f"Native ({sz // 1024} KiB)"
            d3dc_ok = build_cfg["id"] != "vodka"
        else:
            d3dc_status = f"Wine builtin ({sz // 1024} KiB)"
            d3dc_ok = build_cfg["id"] == "larp"
    else:
        d3dc_status = "Not initialized"

    # Check DLSS / Streamline
    dlss_parts: list[str] = []
    if build_cfg["id"] == "vodka":
        if (install_dir / "dlss" / "nvngx_dlss.dll").is_file():
            dlss_parts.append("DLSS")
        if (install_dir / "streamline" / "sl.interposer.dll").is_file():
            dlss_parts.append("Streamline")
        if (install_dir / "streamline" / "nvngx_dlssg.dll").is_file():
            dlss_parts.append("DLSS-G 2x")
    else:
        # Locate dlss dir relative to data_dir parent (portable!)
        data_parent = Path(build_cfg["data_dir"]).parent.parent
        dlss_dir = data_parent / "dlss"
        if (dlss_dir / "nvngx_dlss.dll").is_file():
            dlss_parts.append("DLSS")
        if (dlss_dir / "nvngx_dlssg.dll").is_file():
            dlss_parts.append("NGX DLSS-G 2x")
    dlss_ok = bool(dlss_parts)
    dlss_status = " + ".join(dlss_parts) if dlss_parts else "Not configured"

    # Check cache / warm-manifest
    cache_dir = Path(build_cfg["cache_dir"])
    manifest = list(cache_dir.glob("pipelines/blobs-*/warm-manifest-v1.bin")) if cache_dir.is_dir() else []
    cache_ok = bool(manifest)
    if manifest:
        sz_mb = manifest[0].stat().st_size / (1024 * 1024)
        cache_status = f"Warm manifest OK ({sz_mb:.1f} MB)"
    elif cache_dir.is_dir():
        cache_status = "Present (cold cache)"
    else:
        cache_status = "Not created yet"

    latest_log = find_latest_play_log(Path(build_cfg["logs_dir"]))
    return BuildStatus(
        installed=installed,
        version_text=version_text,
        d3dcompiler_status=d3dc_status,
        d3dcompiler_ok=d3dc_ok,
        dlss_status=dlss_status,
        dlss_ok=dlss_ok,
        cache_status=cache_status,
        cache_ok=cache_ok,
        latest_log=latest_log,
    )


def inspect_save_slots(data_dir: Path) -> list[SaveSlotInfo]:
    slots: list[SaveSlotInfo] = []
    saves_root = data_dir / "saves"
    if not saves_root.is_dir():
        return slots
    for payload in sorted(saves_root.rglob("0")):
        if not payload.is_file():
            continue
        ver_dir = payload.parent
        slot_dir = ver_dir.parent
        slot_id = slot_dir.name.split("~", 1)[0]
        display = slot_id
        meta_file = ver_dir / "1"
        if meta_file.is_file():
            try:
                txt = meta_file.read_bytes().decode("utf-16le", errors="ignore")
                parts = [p.strip() for p in txt.split("\x00") if len(p.strip()) >= 3]
                if len(parts) >= 2:
                    cleaned = re.sub(r"[^\w\s().,:-]+", "", parts[1]).strip()
                    if cleaned:
                        display = cleaned
            except Exception:
                pass
        st = payload.stat()
        slots.append(
            SaveSlotInfo(
                slot_id=slot_id,
                version_dir=ver_dir.name,
                display_name=display,
                size_bytes=st.st_size,
                modified=datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            )
        )
    slots.sort(key=lambda s: s.modified, reverse=True)
    return slots


def list_backups(backups_dir: Path) -> list[Path]:
    if not backups_dir.is_dir():
        return []
    dirs = [d for d in backups_dir.iterdir() if d.is_dir()]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return dirs


def list_play_logs(logs_dir: Path, limit: int = 20) -> list[Path]:
    if not logs_dir.is_dir():
        return []
    found: list[Path] = []
    for p in logs_dir.iterdir():
        if p.name == "latest":
            continue
        if p.is_dir():
            pl = p / "play.log"
            if pl.is_file():
                found.append(pl)
    found.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return found[:limit]


def find_latest_play_log(logs_dir: Path) -> Path | None:
    latest_link = logs_dir / "latest" / "play.log"
    if latest_link.is_file():
        return latest_link.resolve()
    logs = list_play_logs(logs_dir, limit=1)
    return logs[0] if logs else None


def run_dry_run(build_cfg: dict[str, Any]) -> tuple[int, str]:
    script = Path(build_cfg["launch_script"])
    if not script.is_file():
        return 1, f"Launch script not found: {script}"
    cmd = [str(script), "--dry-run"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return proc.returncode, out.strip()
    except Exception as exc:
        return 1, str(exc)


def launch_build(build_cfg: dict[str, Any]) -> int:
    script = Path(build_cfg["launch_script"])
    if not script.is_file():
        raise FileNotFoundError(f"Launch script not found: {script}")
    cmd = [str(script), *build_cfg.get("launch_args", [])]
    env = os.environ.copy()
    proc = subprocess.Popen(
        cmd,
        env=env,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc.pid
