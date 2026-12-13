"""GitHub Releases API client, SHA-256 verification, and safe backup-first updater."""

from __future__ import annotations

import hashlib
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import requests

from launcher import __repo_url__, __version__

PRERELEASE_RE = re.compile(r"(rc\.?\d+|beta|alpha|test|preview|dev|nightly)", re.IGNORECASE)


@dataclass
class ReleaseAsset:
    name: str
    url: str
    size: int
    digest_sha256: str = ""


@dataclass
class ReleaseInfo:
    tag: str
    name: str
    published_at: str
    html_url: str
    body: str
    is_test: bool
    assets: list[ReleaseAsset]
    checksums_url: str = ""

    def pick_primary_asset(self, build_id: str) -> ReleaseAsset | None:
        if build_id == "vodka":
            for a in self.assets:
                if a.name.lower() == "vodka-win64.zip":
                    return a
        else:
            # LarpCity: prefer Linux UPDATE.zip, then FULL.zip, then any linux zip
            for pattern in ("linux-update.zip", "linux-full.zip", "linux", ".zip"):
                for a in self.assets:
                    if pattern in a.name.lower() and a.name.lower().endswith(".zip"):
                        return a
        for a in self.assets:
            if a.name.lower().endswith(".zip"):
                return a
        return None


def is_test_release(raw: dict[str, Any]) -> bool:
    if raw.get("prerelease"):
        return True
    tag = str(raw.get("tag_name", ""))
    name = str(raw.get("name", ""))
    return bool(PRERELEASE_RE.search(tag) or PRERELEASE_RE.search(name))


def fetch_releases(repo: str, per_page: int = 20, timeout: float = 10.0) -> list[ReleaseInfo]:
    url = f"https://api.github.com/repos/{repo}/releases"
    resp = requests.get(
        url,
        params={"per_page": per_page},
        timeout=timeout,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"VeloceLauncher/{__version__} (+{__repo_url__})",
        },
    )
    resp.raise_for_status()
    releases: list[ReleaseInfo] = []
    for raw in resp.json():
        if raw.get("draft"):
            continue
        assets: list[ReleaseAsset] = []
        checksums_url = ""
        for a in raw.get("assets", []):
            digest = str(a.get("digest") or "")
            if digest.startswith("sha256:"):
                digest = digest.split(":", 1)[1].strip().lower()
            asset = ReleaseAsset(
                name=str(a.get("name", "")),
                url=str(a.get("browser_download_url", "")),
                size=int(a.get("size", 0)),
                digest_sha256=digest,
            )
            assets.append(asset)
            if "sha256" in asset.name.lower():
                checksums_url = asset.url
        releases.append(
            ReleaseInfo(
                tag=str(raw.get("tag_name", "")),
                name=str(raw.get("name") or raw.get("tag_name", "")),
                published_at=str(raw.get("published_at", ""))[:10],
                html_url=str(raw.get("html_url", "")),
                body=str(raw.get("body") or ""),
                is_test=is_test_release(raw),
                assets=assets,
                checksums_url=checksums_url,
            )
        )
    return releases


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def lookup_expected_sha256(release: ReleaseInfo, asset: ReleaseAsset, timeout: float = 10.0) -> str:
    if asset.digest_sha256 and len(asset.digest_sha256) == 64:
        return asset.digest_sha256
    if release.checksums_url:
        try:
            r = requests.get(release.checksums_url, timeout=timeout, headers={"User-Agent": "LarpVodkaLauncher/1.0"})
            r.raise_for_status()
            for line in r.text.splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and parts[-1].lstrip("*") == asset.name:
                    candidate = parts[0].lower()
                    if len(candidate) == 64:
                        return candidate
        except Exception:
            pass
    return ""


def _validate_zip_safe(zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"Corrupted ZIP entry: {bad}")
        for member in zf.namelist():
            norm = Path(member)
            if norm.is_absolute() or ".." in norm.parts:
                raise ValueError(f"Unsafe ZIP member path: {member}")


def create_safe_backup(build_cfg: dict[str, Any], label: str) -> Path:
    """Back up app binaries, launch script, settings.ini, and saves. NEVER copies caches!"""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backups_root = Path(build_cfg["backups_dir"])
    backup_dir = backups_root / f"{label}-{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    install_dir = Path(build_cfg["install_dir"])
    if install_dir.exists():
        shutil.copytree(install_dir, backup_dir / "app", symlinks=True)

    launch_script = Path(build_cfg["launch_script"])
    if launch_script.is_file():
        shutil.copy2(launch_script, backup_dir / launch_script.name)

    data_dir = Path(build_cfg["data_dir"])
    if data_dir.exists():
        for sub in ("settings.ini", "saves", "storage"):
            src = data_dir / sub
            if src.is_file():
                shutil.copy2(src, backup_dir / sub)
            elif src.is_dir():
                shutil.copytree(src, backup_dir / sub, symlinks=True)

    return backup_dir


def download_and_install_release(
    build_cfg: dict[str, Any],
    release: ReleaseInfo,
    asset: ReleaseAsset,
    progress_cb: Callable[[int, str], None] | None = None,
) -> tuple[Path, str]:
    """Download, verify SHA-256, back up saves/configs/app (without cache), and install."""
    def emit(pct: int, msg: str) -> None:
        if progress_cb:
            progress_cb(pct, msg)

    root_dir = Path(build_cfg["root_dir"])
    downloads_dir = root_dir / "downloads" / release.tag
    downloads_dir.mkdir(parents=True, exist_ok=True)
    archive_path = downloads_dir / asset.name

    emit(5, f"Downloading {asset.name}...")
    with requests.get(asset.url, stream=True, timeout=30, headers={"User-Agent": "LarpVodkaLauncher/1.0"}) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length", asset.size or 0))
        done = 0
        with archive_path.open("wb") as fh:
            for chunk in r.iter_content(chunk_size=256 * 1024):
                if chunk:
                    fh.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        emit(5 + int(50 * done / total), f"Downloading {asset.name} ({done // (1024*1024)} MB)...")

    emit(60, "Verifying SHA-256 & ZIP integrity...")
    actual_sha = sha256_file(archive_path)
    expected_sha = lookup_expected_sha256(release, asset)
    if expected_sha and actual_sha != expected_sha:
        raise ValueError(f"SHA-256 mismatch!\nExpected: {expected_sha}\nActual:   {actual_sha}")
    _validate_zip_safe(archive_path)

    emit(72, "Creating backup (saves/configs/app, skipping cache)...")
    backup_dir = create_safe_backup(build_cfg, f"pre-{release.tag}")

    emit(82, "Extracting release...")
    install_dir = Path(build_cfg["install_dir"])
    build_id = build_cfg["id"]
    if build_id == "vodka":
        # Clean replace app/ and restore verified runtime DLLs + bindings.ini
        if install_dir.exists():
            shutil.rmtree(install_dir)
        install_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(install_dir)
        for keep in ("dlss", "streamline", "fsr", "xess", "bindings.ini"):
            prev = backup_dir / "app" / keep
            dst = install_dir / keep
            if prev.is_dir() and not dst.exists():
                shutil.copytree(prev, dst, symlinks=True)
            elif prev.is_file() and not dst.exists():
                shutil.copy2(prev, dst)
    else:
        # LarpCity UPDATE/FULL overlay into install_dir
        install_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(install_dir)

    emit(100, f"Installed {release.tag} (SHA-256: {actual_sha[:16]}...)")
    return backup_dir, actual_sha


def restore_saves_from_backup(build_cfg: dict[str, Any], backup_dir: Path) -> Path:
    """Restore saves/storage/settings.ini from backup_dir after creating a safety snapshot first."""
    safety = create_safe_backup(build_cfg, "pre-restore")
    data_dir = Path(build_cfg["data_dir"])
    data_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("saves", "storage", "settings.ini"):
        src = backup_dir / sub
        dst = data_dir / sub
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, symlinks=True)
        elif src.is_file():
            shutil.copy2(src, dst)
    return safety
