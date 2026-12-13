# Veloce Launcher

Modern **PySide6 (Qt6)** runner & management launcher for **LarpCity** and **VODKA** on **Arch Linux / CachyOS** and other Linux distributions.

- **Repository:** https://github.com/lor4ici-cmyk/veloce-launcher
- **Releases:** https://github.com/lor4ici-cmyk/veloce-launcher/releases
- **License:** [MIT](LICENSE)

---

## Features

- **Portable out of the box (zero hardcoded paths)**
  - Uses `Path.home()`, `XDG_CONFIG_HOME` (`~/.config/veloce-launcher`), and `XDG_DATA_HOME`.
  - Automatically scans `~/Games`, `~/.local/share`, `/mnt/*`, `/media/*`, and `/run/media/$USER/*` for existing **LarpCity** and **VODKA** installations.
  - Built-in **Start Setup** wizard for fresh systems.
- **Modern responsive Qt6 UI**
  - Deep dark runner palette (`Dark / CachyOS`), plus `Midnight` and `Light` themes.
  - Collapsible sidebar with `[VL]` branding, expandable build switcher, smooth animations, toast notifications, and offline monochrome SVG icons (`QtSvg`).
  - Responsive layout that adapts cleanly from `820×600` to fullscreen.
  - **Russian (default)** and **English** localization with instant switching.
- **GitHub Releases integration**
  - Fetches releases for `larpcity/larp` and `skuza-oss/vodka` via GitHub API.
  - Separates **Stable** and **Test (`RC` / `Beta` / `Pre-release`)** builds (toggled in Launcher Settings).
  - Verifies **SHA-256** checksums when published and renders formatted release notes.
- **Safety-first backups & shader cache protection**
  - Always creates a timestamped backup of saves/configs before writing `settings.ini`, restoring a backup, or updating a build.
  - **Never copies or deletes multi-gigabyte shader/pipeline caches** (`warm-manifest`, `blobs-*`, `shaders`).
- **Categorized F10 & launch settings**
  - Searchable categories: *Graphics & Upscaling*, *Ray Tracing & Lighting*, *Memory & Pipelines*, *Controls & Input*.
  - One-click presets (*Optimal for 8 GB VRAM*, *Max Smoothness (2× FG)*, *Quality / RT*) and safety tips (8 GB VRAM, 16 GB RAM preload thread limits, RTX 40-series Linux/Proton native DLSS-G 2× cap).
- **Hardware analysis, FPS estimate & diagnostics**
  - Detects CPU, GPU, VRAM, RAM/Swap, kernel, and distro automatically.
  - Queries `portwatch-vi.xyz` with timeout and offline fallback + local FPS estimation.
  - Checks Arch / CachyOS dependencies (`umu-run`, `GE-Proton`/`Proton`, `vulkaninfo`, `sha256sum`, `unzip`, `cabextract`, `xdg-open`) with copyable install commands.
  - Smart `play.log` viewer with noise filtering (`setDynamicMFGParams`), severity/keyword filtering, and diagnostic summary export.

---

## Installation (Arch Linux / CachyOS)

1. Install required system packages:
   ```bash
   sudo pacman -S python pyside6 python-requests vulkan-tools unzip cabextract xdg-utils
   ```
   *(Optional for Proton/VODKA runners: install `umu-launcher` and `proton-ge-custom-bin` from AUR / CachyOS repos.)*

2. Clone the repository:
   ```bash
   git clone https://github.com/lor4ici-cmyk/veloce-launcher.git
   cd veloce-launcher
   ```

3. Run the launcher:
   ```bash
   ./run-launcher.sh
   ```

4. Headless / offscreen self-test (verifies UI rendering, themes, RU/EN localization, and hardware detection without touching any game files):
   ```bash
   QT_QPA_PLATFORM=offscreen ./run-launcher.sh --headless-test
   ```

---

## Safety Notes

- Veloce Launcher **does not modify** your game directories unless you explicitly click **Save**, **Backup / Restore**, or **Download & Install / Update**.
- Heavy shader caches are intentionally excluded from save/config backups to avoid duplicating tens of gigabytes on disk.
- Configuration is stored in `~/.config/veloce-launcher/config.json`.

---

## Credits

Built collaboratively by [lor4ici-cmyk](https://github.com/lor4ici-cmyk) and [Gemini](https://github.com/gemini-code-assist).
