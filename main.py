#!/usr/bin/env python3
"""Entry point for Veloce Launcher (PySide6 / Qt6)."""

from __future__ import annotations

import argparse
import os
import sys

from PySide6.QtWidgets import QApplication

from launcher import __version__
from launcher.discovery import check_system_deps, discover_larp_install, discover_vodka_install
from launcher.hardware import detect_hardware, estimate_local_fps
from launcher.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Veloce Launcher — LarpCity & VODKA on Arch / CachyOS")
    parser.add_argument(
        "--headless-test",
        "--dry-run",
        action="store_true",
        dest="headless_test",
        help="Initialize UI offscreen, verify all pages, themes, i18n, and auto-discovery without modifying game files.",
    )
    args = parser.parse_args(argv)

    if args.headless_test and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Veloce Launcher")
    app.setApplicationVersion(__version__)
    win = MainWindow(headless=args.headless_test)

    if args.headless_test:
        hw = detect_hardware()
        deps = check_system_deps()
        larp_found = discover_larp_install()
        vodka_found = discover_vodka_install()
        est_larp = estimate_local_fps(hw, "larp")
        est_vodka = estimate_local_fps(hw, "vodka")

        # Exercise all 9 pages, sidebar collapse, launch accordion, F10 presets, toast, themes, and RU/EN i18n
        for page_idx in range(win.stack.count()):
            win._switch_page(page_idx)
        win._apply_preset("8gb")
        win._apply_preset("smooth")
        win._load_build_settings_into_ui()
        win._toggle_launch_accordion()
        win._toggle_launch_accordion()
        win._toggle_sidebar()
        win._toggle_sidebar()
        for theme_name in ("midnight", "light", "cachyos"):
            win.cfg["theme"] = theme_name
            win._apply_theme()
        win._set_language("en")
        win._set_language("ru")
        win._toast("Headless toast check")
        win.close()

        print(f"=== Veloce Launcher v{__version__} headless dry-run OK ===")
        print(f"Pages rendered: {win.stack.count()}")
        print(f"OS: {hw.os_name} (kernel {hw.kernel})")
        print(f"CPU: {hw.cpu_model} ({hw.cpu_cores}C/{hw.cpu_threads}T)")
        print(f"GPU: {hw.gpu_model} ({hw.vram_mib} MiB, driver {hw.driver_version or 'n/a'})")
        print(f"RAM: {hw.ram_gib} GiB (swap {hw.swap_gib} GiB)")
        print(f"Auto-discovered LarpCity: {larp_found['root_dir'] if larp_found else 'none'}")
        print(f"Auto-discovered VODKA:    {vodka_found['root_dir'] if vodka_found else 'none'}")
        print("System deps: " + ", ".join(f"{d.name}={'OK' if d.found else 'MISSING'}" for d in deps))
        print(f"LarpCity est: {est_larp.base_low}-{est_larp.base_high} FPS (2x FG: {est_larp.fg2x_low}-{est_larp.fg2x_high})")
        print(f"VODKA est:    {est_vodka.base_low}-{est_vodka.base_high} FPS (2x FG: {est_vodka.fg2x_low}-{est_vodka.fg2x_high})")
        return 0

    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
