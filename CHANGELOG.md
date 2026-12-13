# Changelog

All notable changes to **Veloce Launcher** will be documented in this file.

## [1.0.0] — 2026-12-13

### Added
- Modern PySide6 (Qt6) responsive runner UI (`Dark / CachyOS`, `Midnight`, `Light` themes) with collapsible sidebar, smooth animations, toast notifications, and offline monochrome SVG icons (`QtSvg`).
- Instant **Russian (default)** and **English** localization.
- Portable out-of-the-box configuration (`XDG_CONFIG_HOME/veloce-launcher/config.json`) with automatic discovery of existing **LarpCity** and **VODKA** installations and a **Start Setup** wizard.
- GitHub Releases API integration for `larpcity/larp` and `skuza-oss/vodka` with Stable vs Test (`RC` / `Beta` / `Pre-release`) filtering, Markdown release notes rendering, and SHA-256 verification.
- Backup-first save/config management that **never duplicates or deletes heavy shader caches**.
- Categorized F10 & launch settings editor with search, one-click presets, and hardware safety hints (8 GB VRAM, 16 GB RAM, RTX 40-series Linux/Proton DLSS-G 2× cap).
- Hardware detection, `portwatch-vi.xyz` integration with offline fallback, local FPS estimation, Arch/CachyOS dependency checker, and smart `play.log` viewer.
