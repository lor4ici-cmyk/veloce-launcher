"""Veloce Launcher main window (PySide6 / Qt6) — Americas-Launcher-inspired animated UI."""

from __future__ import annotations

import copy
import html
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QSize,
    Qt,
    QThread,
    QUrl,
    Signal,
)
from PySide6.QtGui import QDesktopServices, QFont, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from launcher import __repo_url__, __version__
from launcher.config import build_default_config, load_config, save_config
from launcher.discovery import (
    check_system_deps,
    discover_larp_install,
    discover_vodka_install,
)
from launcher.github_api import (
    ReleaseInfo,
    create_safe_backup,
    download_and_install_release,
    fetch_releases,
    restore_saves_from_backup,
)
from launcher.hardware import (
    HardwareInfo,
    detect_hardware,
    estimate_local_fps,
    fetch_portwatch_data,
)
from launcher.i18n import tr
from launcher.icons import svg_icon, svg_pixmap
from launcher.runner import (
    inspect_build,
    inspect_save_slots,
    launch_build,
    list_backups,
    list_play_logs,
    run_dry_run,
)
from launcher.settings_io import (
    SETTINGS_SCHEMA,
    SettingSpec,
    read_launch_env,
    read_settings_ini,
    save_settings_with_backup,
)
from launcher.themes import build_stylesheet, get_palette
from launcher.widgets import FlowLayout, SetupWizardDialog, ToastNotification, fade_in_widget


class ReleasesWorker(QThread):
    finished_ok = Signal(str, list)
    failed = Signal(str, str)

    def __init__(self, repo: str) -> None:
        super().__init__()
        self.repo = repo

    def run(self) -> None:
        try:
            self.finished_ok.emit(self.repo, fetch_releases(self.repo))
        except Exception as exc:
            self.failed.emit(self.repo, str(exc))


class InstallWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(str, str)
    failed = Signal(str)

    def __init__(self, build_cfg: dict[str, Any], release: ReleaseInfo, asset: Any) -> None:
        super().__init__()
        self.build_cfg = build_cfg
        self.release = release
        self.asset = asset

    def run(self) -> None:
        try:
            backup_dir, sha = download_and_install_release(
                self.build_cfg,
                self.release,
                self.asset,
                progress_cb=lambda p, m: self.progress.emit(p, m),
            )
            self.finished_ok.emit(str(backup_dir), sha)
        except Exception as exc:
            self.failed.emit(str(exc))


class PortWatchWorker(QThread):
    finished = Signal(str, object)

    def __init__(self, repo: str) -> None:
        super().__init__()
        self.repo = repo

    def run(self) -> None:
        self.finished.emit(self.repo, fetch_portwatch_data(self.repo))


def _card(cls: str = "Card") -> QFrame:
    f = QFrame()
    f.setProperty("class", cls)
    return f


def _warn_card(text: str = "") -> tuple[QFrame, QLabel]:
    frame = QFrame()
    frame.setProperty("class", "WarnCard")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(12, 8, 12, 8)
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setProperty("class", "WarnLabel")
    lay.addWidget(lbl)
    return frame, lbl


def _short_path(path_str: str, max_len: int = 58) -> str:
    if len(path_str) <= max_len:
        return path_str
    return "..." + path_str[-(max_len - 3):]


class MainWindow(QMainWindow):
    PAGE_HOME = 0
    PAGE_RELEASES = 1
    PAGE_SAVES = 2
    PAGE_SETTINGS = 3
    PAGE_RUNTIMES = 4
    PAGE_FOLDERS = 5
    PAGE_HARDWARE = 6
    PAGE_LOGS = 7
    PAGE_LAUNCHER = 8

    def __init__(self, headless: bool = False) -> None:
        super().__init__()
        self.headless = headless
        self.cfg = load_config()
        self.hw: HardwareInfo = detect_hardware()
        self.sys_deps = check_system_deps()
        self.releases_cache: dict[str, list[ReleaseInfo]] = {}
        self.portwatch_cache: dict[str, dict[str, Any] | None] = {}
        self._workers: list[QThread] = []
        self._disk_settings: dict[str, str] = {}
        self._sidebar_collapsed = bool(self.cfg.get("sidebar_collapsed", False))
        self._launch_expanded = True
        self._sb_anim: QParallelAnimationGroup | None = None
        self._acc_anim: QPropertyAnimation | None = None

        self.setMinimumSize(820, 600)
        self.resize(1240, 790)

        self._build_ui()
        self.toast = ToastNotification(self)
        self._apply_theme()
        self._apply_sidebar_state(animate=False)
        self._retranslate()
        self._refresh_all()
        self._update_responsive_layouts()

        if not self.headless:
            self._fetch_releases_async()
            self._fetch_portwatch_async()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast"):
            self.toast.reposition()
        self._update_responsive_layouts()

    def _update_responsive_layouts(self) -> None:
        w = self.width()
        # Hero bottom row stacks vertically below 980px so Launch button never clips
        if hasattr(self, "hero_bottom_layout"):
            self.hero_bottom_layout.setDirection(
                QBoxLayout.Direction.LeftToRight if w >= 980 else QBoxLayout.Direction.TopToBottom
            )
        # Home 2-column grid switches to 1 column below 1020px
        if hasattr(self, "home_cols_layout"):
            self.home_cols_layout.setDirection(
                QBoxLayout.Direction.LeftToRight if w >= 1020 else QBoxLayout.Direction.TopToBottom
            )
        # Releases & Saves splits stack vertically below 960px
        if hasattr(self, "rel_split_layout"):
            self.rel_split_layout.setDirection(
                QBoxLayout.Direction.LeftToRight if w >= 960 else QBoxLayout.Direction.TopToBottom
            )
            self.rel_list.setMaximumWidth(340 if w >= 960 else 16777215)
            self.rel_list.setMaximumHeight(16777215 if w >= 960 else 190)
        if hasattr(self, "saves_split_layout"):
            self.saves_split_layout.setDirection(
                QBoxLayout.Direction.LeftToRight if w >= 960 else QBoxLayout.Direction.TopToBottom
            )

    @property
    def lang(self) -> str:
        return str(self.cfg.get("language", "ru"))

    @property
    def theme(self) -> str:
        return str(self.cfg.get("theme", "cachyos"))

    @property
    def pal(self) -> dict[str, str]:
        return get_palette(self.theme)

    @property
    def build_id(self) -> str:
        return str(self.cfg.get("selected_build", "vodka"))

    @property
    def build_cfg(self) -> dict[str, Any]:
        return self.cfg["builds"][self.build_id]

    def _t(self, key: str, **kwargs: object) -> str:
        return tr(key, self.lang, **kwargs)

    def _toast(self, text: str, icon_name: str = "check_circle", color: str | None = None) -> None:
        self.toast.show_message(text, icon_name=icon_name, color=color or self.pal["ok"], headless=self.headless)

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(self.theme))
        self._refresh_icons()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QHBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # --- Left Collapsible Sidebar (236px / 64px) ---
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setMinimumWidth(236)
        self.sidebar.setMaximumWidth(236)
        sb_lay = QVBoxLayout(self.sidebar)
        sb_lay.setContentsMargins(10, 14, 10, 10)
        sb_lay.setSpacing(4)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self.lbl_logo_badge = QLabel("VL")
        self.lbl_logo_badge.setObjectName("LogoBadge")
        self.lbl_logo_badge.setFixedSize(30, 28)
        self.lbl_logo_badge.setAlignment(Qt.AlignCenter)

        self.title_col_widget = QWidget()
        self.title_col_widget.setStyleSheet("background: transparent;")
        tcol = QVBoxLayout(self.title_col_widget)
        tcol.setContentsMargins(0, 0, 0, 0)
        tcol.setSpacing(0)
        self.lbl_app_title = QLabel("Veloce Launcher")
        self.lbl_app_title.setStyleSheet("font-size: 13.5px; font-weight: 700; background: transparent;")
        self.lbl_app_ver = QLabel(f"v{__version__}")
        self.lbl_app_ver.setProperty("class", "Muted")
        self.lbl_app_ver.setStyleSheet("font-size: 10.5px; background: transparent;")
        tcol.addWidget(self.lbl_app_title)
        tcol.addWidget(self.lbl_app_ver)

        self.btn_sb_toggle = QPushButton()
        self.btn_sb_toggle.setProperty("class", "IconBtn")
        self.btn_sb_toggle.setFixedSize(28, 28)
        self.btn_sb_toggle.setIconSize(QSize(16, 16))
        self.btn_sb_toggle.clicked.connect(self._toggle_sidebar)

        hdr.addWidget(self.lbl_logo_badge)
        hdr.addWidget(self.title_col_widget, 1)
        hdr.addWidget(self.btn_sb_toggle)
        sb_lay.addLayout(hdr)
        sb_lay.addSpacing(8)

        self.nav_buttons: dict[int, tuple[str, str, QPushButton]] = {}
        self.group_headers: list[tuple[str, QLabel]] = []

        def add_group(key: str) -> None:
            lbl = QLabel()
            lbl.setProperty("class", "SidebarHeader")
            sb_lay.addSpacing(6)
            sb_lay.addWidget(lbl)
            self.group_headers.append((key, lbl))

        def add_nav(page_idx: int, i18n_key: str, icon_name: str) -> None:
            btn = QPushButton()
            btn.setProperty("class", "NavBtn")
            btn.setIconSize(QSize(15, 15))
            btn.clicked.connect(lambda _c=False, idx=page_idx: self._switch_page(idx))
            sb_lay.addWidget(btn)
            self.nav_buttons[page_idx] = (i18n_key, icon_name, btn)

        add_group("grp_general")
        add_nav(self.PAGE_HOME, "nav_home", "home")
        add_nav(self.PAGE_RELEASES, "nav_releases", "notes")

        sb_lay.addSpacing(6)
        self.btn_launch_accordion = QPushButton()
        self.btn_launch_accordion.setProperty("class", "NavBtn")
        self.btn_launch_accordion.setIconSize(QSize(14, 14))
        self.btn_launch_accordion.clicked.connect(self._toggle_launch_accordion)
        sb_lay.addWidget(self.btn_launch_accordion)

        self.launch_accordion_box = QWidget()
        self.launch_accordion_box.setStyleSheet("background: transparent;")
        self.launch_accordion_box.setMaximumHeight(82)
        la_lay = QVBoxLayout(self.launch_accordion_box)
        la_lay.setContentsMargins(10, 2, 0, 2)
        la_lay.setSpacing(3)
        self.btn_build_larp = QPushButton("LarpCity")
        self.btn_build_larp.setProperty("class", "BuildBtn")
        self.btn_build_larp.clicked.connect(lambda: self._select_build("larp", go_home=True))
        self.btn_build_vodka = QPushButton("VODKA")
        self.btn_build_vodka.setProperty("class", "BuildBtn")
        self.btn_build_vodka.clicked.connect(lambda: self._select_build("vodka", go_home=True))
        la_lay.addWidget(self.btn_build_larp)
        la_lay.addWidget(self.btn_build_vodka)
        sb_lay.addWidget(self.launch_accordion_box)

        add_group("grp_library")
        add_nav(self.PAGE_SAVES, "nav_saves", "save")
        add_nav(self.PAGE_SETTINGS, "nav_settings", "sliders")
        add_nav(self.PAGE_RUNTIMES, "nav_runtimes", "layers")
        add_nav(self.PAGE_FOLDERS, "nav_folders", "folder")

        add_group("grp_advanced")
        add_nav(self.PAGE_HARDWARE, "nav_hardware", "gauge")
        add_nav(self.PAGE_LOGS, "nav_logs", "terminal")
        add_nav(self.PAGE_LAUNCHER, "nav_launcher", "settings")

        sb_lay.addStretch(1)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #1d212e;")
        sb_lay.addWidget(sep)

        self.sb_footer_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.sb_footer_layout.setSpacing(4)
        self.btn_sb_github = QPushButton()
        self.btn_sb_github.setProperty("class", "IconBtn")
        self.btn_sb_github.setIconSize(QSize(16, 16))
        self.btn_sb_github.setToolTip(f"Veloce Launcher GitHub ({__repo_url__})")
        self.btn_sb_github.clicked.connect(self._open_launcher_github)

        self.btn_sb_lang = QPushButton("RU")
        self.btn_sb_lang.setProperty("class", "IconBtn")
        self.btn_sb_lang.clicked.connect(self._toggle_language)

        self.btn_sb_quit = QPushButton()
        self.btn_sb_quit.setProperty("class", "IconBtn")
        self.btn_sb_quit.setIconSize(QSize(16, 16))
        self.btn_sb_quit.clicked.connect(self.close)

        self.sb_footer_layout.addWidget(self.btn_sb_github)
        self.sb_footer_layout.addWidget(self.btn_sb_lang, 1)
        self.sb_footer_layout.addWidget(self.btn_sb_quit)
        sb_lay.addLayout(self.sb_footer_layout)

        main_lay.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        main_lay.addWidget(self.stack, 1)

        self._build_home_page()
        self._build_releases_page()
        self._build_saves_page()
        self._build_settings_page()
        self._build_runtimes_page()
        self._build_folders_page()
        self._build_hardware_page()
        self._build_logs_page()
        self._build_launcher_settings_page()

        self._switch_page(self.PAGE_HOME, animate=False)

    # ------------------------------------------------------------------
    # Page 0: Home (Americas-style Wide Hero + Clean 2-Column Grid)
    # ------------------------------------------------------------------
    def _build_home_page(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(20)

        # Wide Hero Banner (Title + 1-2 line subtitle on left, vivid blue CTA on right)
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero.setMinimumHeight(185)
        hero.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        h_outer = QVBoxLayout(hero)
        h_outer.setContentsMargins(26, 22, 26, 22)
        h_outer.setSpacing(14)

        top_bar = QHBoxLayout()
        top_pills_w = QWidget()
        top_pills_w.setStyleSheet("background: transparent;")
        top_pills_fl = FlowLayout(top_pills_w, margin=0, h_spacing=6, v_spacing=6)
        self.lbl_hero_status_pill = QLabel()
        self.lbl_hero_ver_pill = QLabel()
        self.lbl_hero_ver_pill.setProperty("class", "PillInfo")
        self.lbl_hero_cache_pill = QLabel()
        self.lbl_hero_cache_pill.setProperty("class", "Pill")
        top_pills_fl.addWidget(self.lbl_hero_status_pill)
        top_pills_fl.addWidget(self.lbl_hero_ver_pill)
        top_pills_fl.addWidget(self.lbl_hero_cache_pill)
        self.btn_hero_refresh = QPushButton()
        self.btn_hero_refresh.setProperty("class", "IconBtn")
        self.btn_hero_refresh.setFixedSize(30, 30)
        self.btn_hero_refresh.setIconSize(QSize(16, 16))
        self.btn_hero_refresh.clicked.connect(self._refresh_all)
        top_bar.addWidget(top_pills_w, 1)
        top_bar.addWidget(self.btn_hero_refresh, 0, Qt.AlignTop)
        h_outer.addLayout(top_bar)

        h_outer.addStretch(1)

        self.hero_bottom_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.hero_bottom_layout.setSpacing(14)
        left_hero = QVBoxLayout()
        left_hero.setSpacing(4)
        self.lbl_hero_title = QLabel()
        self.lbl_hero_title.setWordWrap(True)
        self.lbl_hero_title.setStyleSheet("font-size: 23px; font-weight: 800; background: transparent;")
        self.lbl_hero_sub = QLabel()
        self.lbl_hero_sub.setWordWrap(True)
        self.lbl_hero_sub.setProperty("class", "Secondary")
        left_hero.addWidget(self.lbl_hero_title)
        left_hero.addWidget(self.lbl_hero_sub)

        right_hero_w = QWidget()
        right_hero_w.setStyleSheet("background: transparent;")
        right_hero = FlowLayout(right_hero_w, margin=0, h_spacing=8, v_spacing=8)
        self.btn_hero_dry = QPushButton()
        self.btn_hero_dry.clicked.connect(self._on_dry_run_clicked)
        self.btn_hero_primary = QPushButton()
        self.btn_hero_primary.setObjectName("PrimaryBtn")
        self.btn_hero_primary.setMinimumWidth(155)
        self.btn_hero_primary.setIconSize(QSize(16, 16))
        self.btn_hero_primary.clicked.connect(self._on_hero_primary_clicked)
        right_hero.addWidget(self.btn_hero_dry)
        right_hero.addWidget(self.btn_hero_primary)

        self.hero_bottom_layout.addLayout(left_hero, 1)
        self.hero_bottom_layout.addWidget(right_hero_w, 0)
        h_outer.addLayout(self.hero_bottom_layout)
        lay.addWidget(hero)

        # Bottom 2-column responsive grid (switches to 1 column on narrow windows!)
        self.home_cols_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.home_cols_layout.setSpacing(16)

        # --- Left Column: Recommended Runners for Hardware ---
        left_col = QVBoxLayout()
        left_col.setSpacing(10)
        self.lbl_rec_title = QLabel()
        self.lbl_rec_title.setProperty("class", "SectionTitle")
        left_col.addWidget(self.lbl_rec_title)

        rec_card = _card()
        rc_lay = QVBoxLayout(rec_card)
        rc_lay.setContentsMargins(16, 14, 16, 14)
        rc_lay.setSpacing(10)

        # NVIDIA group row with wrapping chips
        nv_row = QHBoxLayout()
        nv_row.setSpacing(8)
        nv_dot = QLabel("●  NVIDIA")
        nv_dot.setFixedWidth(78)
        nv_dot.setStyleSheet("color: #22c55e; font-weight: 700; font-size: 12px; background: transparent;")
        nv_chips_w = QWidget()
        nv_chips_w.setStyleSheet("background: transparent;")
        nv_chips = FlowLayout(nv_chips_w, margin=0, h_spacing=6, v_spacing=6)
        self.chip_nv_vodka = QPushButton("VODKA (DLSS + Streamline)")
        self.chip_nv_vodka.setProperty("class", "ChipBtn")
        self.chip_nv_vodka.clicked.connect(lambda: self._select_build("vodka"))
        self.chip_nv_larp = QPushButton("LarpCity (Linux NGX)")
        self.chip_nv_larp.setProperty("class", "ChipBtn")
        self.chip_nv_larp.clicked.connect(lambda: self._select_build("larp"))
        nv_chips.addWidget(self.chip_nv_vodka)
        nv_chips.addWidget(self.chip_nv_larp)
        nv_row.addWidget(nv_dot, 0, Qt.AlignTop)
        nv_row.addWidget(nv_chips_w, 1)
        rc_lay.addLayout(nv_row)

        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setStyleSheet("color: #222736;")
        rc_lay.addWidget(div)

        # AMD group row with wrapping chips
        amd_row = QHBoxLayout()
        amd_row.setSpacing(8)
        amd_dot = QLabel("●  AMD")
        amd_dot.setFixedWidth(78)
        amd_dot.setStyleSheet("color: #ef4444; font-weight: 700; font-size: 12px; background: transparent;")
        amd_chips_w = QWidget()
        amd_chips_w.setStyleSheet("background: transparent;")
        amd_chips = FlowLayout(amd_chips_w, margin=0, h_spacing=6, v_spacing=6)
        self.chip_amd_larp = QPushButton("LarpCity AMD")
        self.chip_amd_larp.setProperty("class", "ChipBtn")
        self.chip_amd_larp.clicked.connect(lambda: self._select_build("larp"))
        self.chip_amd_vodka = QPushButton("VODKA 0.7.0+ (FSR)")
        self.chip_amd_vodka.setProperty("class", "ChipBtn")
        self.chip_amd_vodka.clicked.connect(lambda: self._select_build("vodka"))
        amd_chips.addWidget(self.chip_amd_larp)
        amd_chips.addWidget(self.chip_amd_vodka)
        amd_row.addWidget(amd_dot, 0, Qt.AlignTop)
        amd_row.addWidget(amd_chips_w, 1)
        rc_lay.addLayout(amd_row)

        self.lbl_rec_hw_summary = QLabel()
        self.lbl_rec_hw_summary.setProperty("class", "Mono")
        self.lbl_rec_hw_summary.setWordWrap(True)
        rc_lay.addWidget(self.lbl_rec_hw_summary)

        self.lbl_rec_fps = QLabel()
        self.lbl_rec_fps.setWordWrap(True)
        self.lbl_rec_fps.setProperty("class", "Secondary")
        rc_lay.addWidget(self.lbl_rec_fps)

        left_col.addWidget(rec_card)
        left_col.addStretch(1)

        # --- Right Column: Environment Status & Quick Actions ---
        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        self.lbl_env_title = QLabel()
        self.lbl_env_title.setProperty("class", "SectionTitle")
        right_col.addWidget(self.lbl_env_title)

        env_card = _card()
        ec_lay = QVBoxLayout(env_card)
        ec_lay.setContentsMargins(16, 14, 16, 14)
        ec_lay.setSpacing(8)
        self.env_rows_layout = QVBoxLayout()
        self.env_rows_layout.setSpacing(8)
        ec_lay.addLayout(self.env_rows_layout)

        qa_w = QWidget()
        qa_w.setStyleSheet("background: transparent;")
        qa_row = FlowLayout(qa_w, margin=0, h_spacing=6, v_spacing=6)
        self.btn_qa_log = QPushButton()
        self.btn_qa_log.clicked.connect(lambda: self._switch_page(self.PAGE_LOGS))
        self.btn_qa_folder = QPushButton()
        self.btn_qa_folder.clicked.connect(lambda: self._open_path(self.build_cfg["root_dir"]))
        self.btn_qa_updates = QPushButton()
        self.btn_qa_updates.clicked.connect(lambda: self._switch_page(self.PAGE_RELEASES))
        qa_row.addWidget(self.btn_qa_log)
        qa_row.addWidget(self.btn_qa_folder)
        qa_row.addWidget(self.btn_qa_updates)
        ec_lay.addSpacing(4)
        ec_lay.addWidget(qa_w)

        right_col.addWidget(env_card)
        right_col.addStretch(1)

        self.home_cols_layout.addLayout(left_col, 1)
        self.home_cols_layout.addLayout(right_col, 1)
        lay.addLayout(self.home_cols_layout)
        lay.addStretch(1)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Page 1: Release Notes (Rendered Markdown)
    # ------------------------------------------------------------------
    def _build_releases_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        hdr_w = QWidget()
        hdr_w.setStyleSheet("background: transparent;")
        hdr = FlowLayout(hdr_w, margin=0, h_spacing=10, v_spacing=6)
        self.lbl_rel_title = QLabel()
        self.lbl_rel_title.setProperty("class", "PageTitle")
        self.chk_rel_show_test = QCheckBox()
        self.chk_rel_show_test.stateChanged.connect(self._on_rel_test_toggle)
        self.btn_rel_refresh = QPushButton()
        self.btn_rel_refresh.clicked.connect(lambda: self._fetch_releases_async(force=True))
        hdr.addWidget(self.lbl_rel_title)
        hdr.addWidget(self.chk_rel_show_test)
        hdr.addWidget(self.btn_rel_refresh)
        lay.addWidget(hdr_w)

        self.rel_split_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.rel_split_layout.setSpacing(12)

        self.rel_list = QListWidget()
        self.rel_list.setMinimumWidth(220)
        self.rel_list.setMaximumWidth(340)
        self.rel_list.currentItemChanged.connect(self._on_release_selected)
        self.rel_split_layout.addWidget(self.rel_list)

        detail_card = _card()
        dc_lay = QVBoxLayout(detail_card)
        dc_lay.setContentsMargins(16, 14, 16, 14)
        dc_lay.setSpacing(8)

        self.lbl_rel_sel_title = QLabel()
        self.lbl_rel_sel_title.setStyleSheet("font-size: 16px; font-weight: 700; background: transparent;")
        self.lbl_rel_sha = QLabel()
        self.lbl_rel_sha.setProperty("class", "Mono")

        self.txt_rel_notes = QTextBrowser()
        self.txt_rel_notes.setOpenExternalLinks(True)

        self.lbl_rel_backup_note = QLabel()
        self.lbl_rel_backup_note.setWordWrap(True)
        self.lbl_rel_backup_note.setProperty("class", "Muted")

        self.rel_progress = QProgressBar()
        self.rel_progress.setValue(0)
        self.rel_progress.setVisible(False)
        self.lbl_rel_status = QLabel("")
        self.lbl_rel_status.setProperty("class", "Muted")

        foot = QHBoxLayout()
        foot.addWidget(self.lbl_rel_backup_note, 1)
        self.btn_rel_install = QPushButton()
        self.btn_rel_install.setObjectName("PrimaryBtn")
        self.btn_rel_install.setEnabled(False)
        self.btn_rel_install.clicked.connect(self._on_install_release)
        foot.addWidget(self.btn_rel_install)

        dc_lay.addWidget(self.lbl_rel_sel_title)
        dc_lay.addWidget(self.lbl_rel_sha)
        dc_lay.addWidget(self.txt_rel_notes, 1)
        dc_lay.addWidget(self.rel_progress)
        dc_lay.addWidget(self.lbl_rel_status)
        dc_lay.addLayout(foot)

        self.rel_split_layout.addWidget(detail_card, 1)
        lay.addLayout(self.rel_split_layout, 1)
        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Page 2: Saves & Backups (Structured Cards + Custom Label)
    # ------------------------------------------------------------------
    def _build_saves_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        self.lbl_saves_title = QLabel()
        self.lbl_saves_title.setProperty("class", "PageTitle")
        lay.addWidget(self.lbl_saves_title)

        hdr_w = QWidget()
        hdr_w.setStyleSheet("background: transparent;")
        hdr = FlowLayout(hdr_w, margin=0, h_spacing=8, v_spacing=6)
        self.ed_backup_label = QLineEdit()
        self.ed_backup_label.setMinimumWidth(200)
        self.ed_backup_label.setMaximumWidth(260)
        self.btn_saves_open_bkp = QPushButton()
        self.btn_saves_open_bkp.clicked.connect(lambda: self._open_path(self.build_cfg["backups_dir"]))
        self.btn_saves_backup = QPushButton()
        self.btn_saves_backup.setObjectName("PrimaryBtn")
        self.btn_saves_backup.clicked.connect(self._on_create_save_backup)
        hdr.addWidget(self.ed_backup_label)
        hdr.addWidget(self.btn_saves_open_bkp)
        hdr.addWidget(self.btn_saves_backup)
        lay.addWidget(hdr_w)

        self.saves_split_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.saves_split_layout.setSpacing(12)

        slots_card = _card()
        sl_lay = QVBoxLayout(slots_card)
        sl_lay.setContentsMargins(14, 12, 14, 12)
        sl_lay.setSpacing(8)
        self.lbl_saves_slots = QLabel()
        self.lbl_saves_slots.setProperty("class", "SectionTitle")
        sl_lay.addWidget(self.lbl_saves_slots)

        slots_scroll = QScrollArea()
        slots_scroll.setWidgetResizable(True)
        slots_inner = QWidget()
        slots_inner.setStyleSheet("background: transparent;")
        self.save_slots_layout = QVBoxLayout(slots_inner)
        self.save_slots_layout.setContentsMargins(0, 0, 4, 0)
        self.save_slots_layout.setSpacing(6)
        slots_scroll.setWidget(slots_inner)
        sl_lay.addWidget(slots_scroll, 1)

        bkp_card = _card()
        bk_lay = QVBoxLayout(bkp_card)
        bk_lay.setContentsMargins(14, 12, 14, 12)
        bk_lay.setSpacing(8)
        self.lbl_saves_backups = QLabel()
        self.lbl_saves_backups.setProperty("class", "SectionTitle")
        bk_lay.addWidget(self.lbl_saves_backups)

        bkp_scroll = QScrollArea()
        bkp_scroll.setWidgetResizable(True)
        bkp_inner = QWidget()
        bkp_inner.setStyleSheet("background: transparent;")
        self.backups_list_layout = QVBoxLayout(bkp_inner)
        self.backups_list_layout.setContentsMargins(0, 0, 4, 0)
        self.backups_list_layout.setSpacing(6)
        bkp_scroll.setWidget(bkp_inner)
        bk_lay.addWidget(bkp_scroll, 1)

        self.saves_split_layout.addWidget(slots_card, 1)
        self.saves_split_layout.addWidget(bkp_card, 1)
        lay.addLayout(self.saves_split_layout, 1)
        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Page 3: Game Settings (F10) with 3 Presets & Modified Diff Badges
    # ------------------------------------------------------------------
    def _build_settings_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        self.lbl_set_title = QLabel()
        self.lbl_set_title.setProperty("class", "PageTitle")
        lay.addWidget(self.lbl_set_title)

        presets_w = QWidget()
        presets_w.setStyleSheet("background: transparent;")
        presets_fl = FlowLayout(presets_w, margin=0, h_spacing=8, v_spacing=6)
        self.btn_preset_8gb = QPushButton()
        self.btn_preset_8gb.setProperty("class", "ChipBtn")
        self.btn_preset_8gb.clicked.connect(lambda: self._apply_preset("8gb"))
        self.btn_preset_smooth = QPushButton()
        self.btn_preset_smooth.setProperty("class", "ChipBtn")
        self.btn_preset_smooth.clicked.connect(lambda: self._apply_preset("smooth"))
        self.btn_preset_quality = QPushButton()
        self.btn_preset_quality.setProperty("class", "ChipBtn")
        self.btn_preset_quality.clicked.connect(lambda: self._apply_preset("quality"))
        presets_fl.addWidget(self.btn_preset_8gb)
        presets_fl.addWidget(self.btn_preset_smooth)
        presets_fl.addWidget(self.btn_preset_quality)
        lay.addWidget(presets_w)

        self.ed_set_search = QLineEdit()
        self.ed_set_search.textChanged.connect(self._filter_settings)
        lay.addWidget(self.ed_set_search)

        self.set_warn_card, self.lbl_set_warn = _warn_card()
        lay.addWidget(self.set_warn_card)

        self.set_tabs = QTabWidget()
        self.setting_widgets: dict[str, tuple[SettingSpec, QComboBox, QWidget, QLabel, QLabel, QLabel]] = {}
        for cat in ("graphics", "rt", "memory", "controls"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            inner.setStyleSheet("background: transparent;")
            vlay = QVBoxLayout(inner)
            vlay.setContentsMargins(12, 12, 12, 12)
            vlay.setSpacing(7)

            for spec in SETTINGS_SCHEMA:
                if spec.category != cat:
                    continue
                row_frame = _card("RowCard")
                rlay = QHBoxLayout(row_frame)
                rlay.setContentsMargins(12, 8, 12, 8)
                rlay.setSpacing(10)

                text_col = QVBoxLayout()
                text_col.setSpacing(2)
                title_line = QHBoxLayout()
                title_line.setSpacing(6)
                lbl_name = QLabel()
                lbl_name.setStyleSheet("font-weight: 600; font-size: 12.5px; background: transparent;")
                lbl_mod = QLabel()
                lbl_mod.setProperty("class", "PillWarn")
                lbl_mod.setVisible(False)
                title_line.addWidget(lbl_name)
                title_line.addWidget(lbl_mod)
                title_line.addStretch(1)

                lbl_desc = QLabel()
                lbl_desc.setWordWrap(True)
                lbl_desc.setProperty("class", "Muted")
                text_col.addLayout(title_line)
                text_col.addWidget(lbl_desc)
                rlay.addLayout(text_col, 1)

                combo = QComboBox()
                combo.setEditable(True)
                combo.setMinimumWidth(175)
                combo.addItems(spec.options)
                combo.currentTextChanged.connect(lambda _txt, k=spec.key: self._update_modified_badge(k))
                rlay.addWidget(combo)

                vlay.addWidget(row_frame)
                self.setting_widgets[spec.key] = (spec, combo, row_frame, lbl_name, lbl_desc, lbl_mod)

            vlay.addStretch(1)
            scroll.setWidget(inner)
            self.set_tabs.addTab(scroll, cat)

        lay.addWidget(self.set_tabs, 1)

        foot = QHBoxLayout()
        self.btn_set_reload = QPushButton()
        self.btn_set_reload.clicked.connect(self._load_build_settings_into_ui)
        self.btn_set_save = QPushButton()
        self.btn_set_save.setObjectName("PrimaryBtn")
        self.btn_set_save.clicked.connect(self._on_save_build_settings)
        foot.addWidget(self.btn_set_reload)
        foot.addStretch(1)
        foot.addWidget(self.btn_set_save)
        lay.addLayout(foot)

        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Page 4: Runtimes & System Dependencies
    # ------------------------------------------------------------------
    def _build_runtimes_page(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        self.lbl_rt_title = QLabel()
        self.lbl_rt_title.setProperty("class", "PageTitle")
        self.btn_rt_refresh = QPushButton()
        self.btn_rt_refresh.clicked.connect(self._refresh_runtimes_page)
        hdr.addWidget(self.lbl_rt_title)
        hdr.addStretch(1)
        hdr.addWidget(self.btn_rt_refresh)
        lay.addLayout(hdr)

        build_card = _card()
        bc_lay = QVBoxLayout(build_card)
        bc_lay.setContentsMargins(16, 14, 16, 14)
        bc_lay.setSpacing(8)
        self.lbl_rt_build_card = QLabel()
        self.lbl_rt_build_card.setProperty("class", "SectionTitle")
        self.rt_build_rows = QVBoxLayout()
        self.rt_build_rows.setSpacing(6)
        bc_lay.addWidget(self.lbl_rt_build_card)
        bc_lay.addLayout(self.rt_build_rows)
        lay.addWidget(build_card)

        sys_card = _card()
        sc_lay = QVBoxLayout(sys_card)
        sc_lay.setContentsMargins(16, 14, 16, 14)
        sc_lay.setSpacing(8)
        self.lbl_rt_sys_card = QLabel()
        self.lbl_rt_sys_card.setProperty("class", "SectionTitle")
        self.rt_sys_rows = QVBoxLayout()
        self.rt_sys_rows.setSpacing(6)
        sc_lay.addWidget(self.lbl_rt_sys_card)
        sc_lay.addLayout(self.rt_sys_rows)
        lay.addWidget(sys_card)
        lay.addStretch(1)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Page 5: Folders (Compact Horizontal Rows)
    # ------------------------------------------------------------------
    def _build_folders_page(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        self.lbl_fld_title = QLabel()
        self.lbl_fld_title.setProperty("class", "PageTitle")
        self.lbl_fld_desc = QLabel()
        self.lbl_fld_desc.setProperty("class", "Secondary")
        lay.addWidget(self.lbl_fld_title)
        lay.addWidget(self.lbl_fld_desc)

        card = _card()
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(14, 12, 14, 12)
        c_lay.setSpacing(6)
        self.folders_rows_layout = QVBoxLayout()
        self.folders_rows_layout.setSpacing(6)
        c_lay.addLayout(self.folders_rows_layout)
        lay.addWidget(card)
        lay.addStretch(1)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Page 6: Hardware & FPS
    # ------------------------------------------------------------------
    def _build_hardware_page(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        self.lbl_hw_title = QLabel()
        self.lbl_hw_title.setProperty("class", "PageTitle")
        self.btn_hw_refresh = QPushButton()
        self.btn_hw_refresh.clicked.connect(self._on_refresh_hardware_and_pw)
        hdr.addWidget(self.lbl_hw_title)
        hdr.addStretch(1)
        hdr.addWidget(self.btn_hw_refresh)
        lay.addLayout(hdr)

        grid = QGridLayout()
        grid.setSpacing(10)
        self.hw_cards: dict[str, tuple[QLabel, QLabel]] = {}
        for idx, key in enumerate(("hw_cpu", "hw_gpu", "hw_ram", "hw_os")):
            card = _card()
            clay = QVBoxLayout(card)
            clay.setContentsMargins(14, 10, 14, 10)
            clay.setSpacing(3)
            t = QLabel()
            t.setProperty("class", "Muted")
            v = QLabel()
            v.setWordWrap(True)
            v.setStyleSheet("font-size: 13px; font-weight: 600; background: transparent;")
            clay.addWidget(t)
            clay.addWidget(v)
            self.hw_cards[key] = (t, v)
            grid.addWidget(card, idx // 2, idx % 2)
        lay.addLayout(grid)

        est_card = _card()
        ec_lay = QVBoxLayout(est_card)
        ec_lay.setContentsMargins(16, 12, 16, 12)
        ec_lay.setSpacing(6)
        self.lbl_fps_est_title = QLabel()
        self.lbl_fps_est_title.setProperty("class", "SectionTitle")
        self.lbl_fps_values = QLabel()
        self.lbl_fps_values.setWordWrap(True)
        self.lbl_fps_values.setStyleSheet("font-size: 13px; background: transparent;")
        self.lbl_fps_warnings = QLabel()
        self.lbl_fps_warnings.setWordWrap(True)
        self.lbl_fps_warnings.setProperty("class", "Secondary")
        ec_lay.addWidget(self.lbl_fps_est_title)
        ec_lay.addWidget(self.lbl_fps_values)
        ec_lay.addWidget(self.lbl_fps_warnings)
        lay.addWidget(est_card)

        pw_card = _card()
        pw_lay = QVBoxLayout(pw_card)
        pw_lay.setContentsMargins(16, 12, 16, 12)
        pw_lay.setSpacing(6)
        self.lbl_pw_title = QLabel()
        self.lbl_pw_title.setProperty("class", "SectionTitle")
        self.txt_pw_body = QPlainTextEdit()
        self.txt_pw_body.setReadOnly(True)
        self.txt_pw_body.setMaximumHeight(160)
        pw_lay.addWidget(self.lbl_pw_title)
        pw_lay.addWidget(self.txt_pw_body)
        lay.addWidget(pw_card)
        lay.addStretch(1)

        scroll.setWidget(page)
        self.stack.addWidget(scroll)

    # ------------------------------------------------------------------
    # Page 7: Smart Logs Viewer (Search, Highlighting, Copy Diagnostic)
    # ------------------------------------------------------------------
    def _build_logs_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        self.lbl_logs_title = QLabel()
        self.lbl_logs_title.setProperty("class", "PageTitle")
        lay.addWidget(self.lbl_logs_title)

        hdr_w = QWidget()
        hdr_w.setStyleSheet("background: transparent;")
        hdr_fl = FlowLayout(hdr_w, margin=0, h_spacing=8, v_spacing=6)
        self.btn_logs_diag = QPushButton()
        self.btn_logs_diag.clicked.connect(self._copy_diagnostic_summary)
        self.btn_logs_open_dir = QPushButton()
        self.btn_logs_open_dir.clicked.connect(lambda: self._open_path(self.build_cfg["logs_dir"]))
        self.btn_logs_refresh = QPushButton()
        self.btn_logs_refresh.clicked.connect(self._refresh_logs_list)
        hdr_fl.addWidget(self.btn_logs_diag)
        hdr_fl.addWidget(self.btn_logs_open_dir)
        hdr_fl.addWidget(self.btn_logs_refresh)
        lay.addWidget(hdr_w)

        bar_w = QWidget()
        bar_w.setStyleSheet("background: transparent;")
        bar = FlowLayout(bar_w, margin=0, h_spacing=8, v_spacing=6)
        self.lbl_logs_select = QLabel()
        self.cmb_logs = QComboBox()
        self.cmb_logs.setMinimumWidth(210)
        self.cmb_logs.currentIndexChanged.connect(self._load_selected_log)
        self.ed_logs_search = QLineEdit()
        self.ed_logs_search.setMinimumWidth(180)
        self.ed_logs_search.textChanged.connect(self._load_selected_log)
        self.chk_logs_hide_mfg = QCheckBox()
        self.chk_logs_hide_mfg.setChecked(True)
        self.chk_logs_hide_mfg.stateChanged.connect(self._load_selected_log)
        self.chk_logs_important = QCheckBox()
        self.chk_logs_important.stateChanged.connect(self._load_selected_log)
        bar.addWidget(self.lbl_logs_select)
        bar.addWidget(self.cmb_logs)
        bar.addWidget(self.ed_logs_search)
        bar.addWidget(self.chk_logs_hide_mfg)
        bar.addWidget(self.chk_logs_important)
        lay.addWidget(bar_w)

        self.txt_log = QTextBrowser()
        self.txt_log.setReadOnly(True)
        self.txt_log.setFont(QFont("JetBrains Mono", 9.5))
        lay.addWidget(self.txt_log, 1)
        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Page 8: Launcher Settings (3 Pill Tabs + Setup Wizard)
    # ------------------------------------------------------------------
    def _build_launcher_settings_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        self.lbl_ls_title = QLabel()
        self.lbl_ls_title.setProperty("class", "PageTitle")
        lay.addWidget(self.lbl_ls_title)

        ls_hdr_w = QWidget()
        ls_hdr_w.setStyleSheet("background: transparent;")
        ls_hdr = FlowLayout(ls_hdr_w, margin=0, h_spacing=8, v_spacing=6)
        self.btn_ls_wizard = QPushButton()
        self.btn_ls_wizard.clicked.connect(self._open_setup_wizard)
        self.btn_ls_autodetect = QPushButton()
        self.btn_ls_autodetect.clicked.connect(self._on_autodetect_builds)
        ls_hdr.addWidget(self.btn_ls_wizard)
        ls_hdr.addWidget(self.btn_ls_autodetect)
        lay.addWidget(ls_hdr_w)

        self.ls_tabs = QTabWidget()

        tab_ui = QWidget()
        tab_ui.setStyleSheet("background: transparent;")
        tu_lay = QVBoxLayout(tab_ui)
        tu_lay.setContentsMargins(14, 14, 14, 14)
        tu_lay.setSpacing(8)

        def make_setting_row(label_widget: QLabel, control: QWidget) -> QFrame:
            r = _card("RowCard")
            rl = QHBoxLayout(r)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.addWidget(label_widget, 1)
            rl.addWidget(control)
            return r

        self.lbl_ls_theme = QLabel()
        self.cmb_theme = QComboBox()
        self.cmb_theme.setMinimumWidth(190)
        self.cmb_theme.addItem("Dark / CachyOS", "cachyos")
        self.cmb_theme.addItem("Midnight", "midnight")
        self.cmb_theme.addItem("Light", "light")
        tidx = self.cmb_theme.findData(self.theme)
        if tidx >= 0:
            self.cmb_theme.setCurrentIndex(tidx)
        self.cmb_theme.currentIndexChanged.connect(self._on_theme_changed)
        tu_lay.addWidget(make_setting_row(self.lbl_ls_theme, self.cmb_theme))

        self.lbl_ls_lang = QLabel()
        self.cmb_lang = QComboBox()
        self.cmb_lang.setMinimumWidth(190)
        self.cmb_lang.addItem("Русский", "ru")
        self.cmb_lang.addItem("English", "en")
        lidx = self.cmb_lang.findData(self.lang)
        if lidx >= 0:
            self.cmb_lang.setCurrentIndex(lidx)
        self.cmb_lang.currentIndexChanged.connect(self._on_lang_combo_changed)
        tu_lay.addWidget(make_setting_row(self.lbl_ls_lang, self.cmb_lang))

        pre_row = _card("RowCard")
        pr_lay = QHBoxLayout(pre_row)
        pr_lay.setContentsMargins(14, 10, 14, 10)
        self.chk_ls_pre = QCheckBox()
        self.chk_ls_pre.setChecked(bool(self.cfg.get("show_prereleases", False)))
        self.chk_ls_pre.stateChanged.connect(self._on_ls_pre_toggle)
        pr_lay.addWidget(self.chk_ls_pre)
        pr_lay.addStretch(1)
        tu_lay.addWidget(pre_row)
        tu_lay.addStretch(1)
        self.ls_tabs.addTab(tab_ui, "ui")

        tab_paths_scroll = QScrollArea()
        tab_paths_scroll.setWidgetResizable(True)
        tab_paths = QWidget()
        tab_paths.setStyleSheet("background: transparent;")
        tp_lay = QVBoxLayout(tab_paths)
        tp_lay.setContentsMargins(14, 14, 14, 14)
        tp_lay.setSpacing(6)

        self.lbl_ls_paths = QLabel()
        self.lbl_ls_paths.setProperty("class", "Secondary")
        tp_lay.addWidget(self.lbl_ls_paths)

        self.path_edits: dict[tuple[str, str], QLineEdit] = {}
        for bid, prefix in (("larp", "LarpCity"), ("vodka", "VODKA")):
            for field, suffix in (
                ("root_dir", "Root"),
                ("install_dir", "Install"),
                ("launch_script", "Script"),
                ("data_dir", "Data"),
                ("cache_dir", "Cache"),
            ):
                row = _card("RowCard")
                rl = QHBoxLayout(row)
                rl.setContentsMargins(12, 7, 12, 7)
                rl.setSpacing(8)
                lbl = QLabel(f"{prefix} · {suffix}")
                lbl.setFixedWidth(130)
                lbl.setStyleSheet("font-weight: 600; font-size: 12px; background: transparent;")
                ed = QLineEdit(str(self.cfg["builds"][bid].get(field, "")))
                btn = QPushButton("...")
                btn.setFixedWidth(36)
                is_file = field == "launch_script"
                btn.clicked.connect(lambda _c=False, e=ed, f=is_file: self._browse_path(e, f))
                rl.addWidget(lbl)
                rl.addWidget(ed, 1)
                rl.addWidget(btn)
                tp_lay.addWidget(row)
                self.path_edits[(bid, field)] = ed

        tp_lay.addStretch(1)
        tab_paths_scroll.setWidget(tab_paths)
        self.ls_tabs.addTab(tab_paths_scroll, "paths")

        tab_about = QWidget()
        tab_about.setStyleSheet("background: transparent;")
        ta_lay = QVBoxLayout(tab_about)
        ta_lay.setContentsMargins(18, 16, 18, 16)
        ta_lay.setSpacing(10)
        lbl_ab_hdr = QLabel(f"Veloce Launcher  v{__version__}")
        lbl_ab_hdr.setStyleSheet("font-size: 17px; font-weight: 700; background: transparent;")
        self.lbl_about_body = QLabel()
        self.lbl_about_body.setWordWrap(True)
        self.lbl_about_body.setProperty("class", "Secondary")
        ta_lay.addWidget(lbl_ab_hdr)
        ta_lay.addWidget(self.lbl_about_body)

        ab_btns = QHBoxLayout()
        ab_btns.setSpacing(8)
        self.btn_about_github = QPushButton()
        self.btn_about_github.setIconSize(QSize(15, 15))
        self.btn_about_github.clicked.connect(self._open_launcher_github)
        self.btn_about_releases = QPushButton()
        self.btn_about_releases.setIconSize(QSize(15, 15))
        self.btn_about_releases.clicked.connect(self._open_launcher_releases)
        ab_btns.addWidget(self.btn_about_github)
        ab_btns.addWidget(self.btn_about_releases)
        ab_btns.addStretch(1)
        ta_lay.addLayout(ab_btns)

        ta_lay.addStretch(1)
        self.ls_tabs.addTab(tab_about, "about")

        lay.addWidget(self.ls_tabs, 1)

        foot = QHBoxLayout()
        self.btn_ls_reset = QPushButton()
        self.btn_ls_reset.clicked.connect(self._on_autodetect_builds)
        self.btn_ls_save = QPushButton()
        self.btn_ls_save.setObjectName("PrimaryBtn")
        self.btn_ls_save.clicked.connect(self._on_save_launcher_settings)
        foot.addWidget(self.btn_ls_reset)
        foot.addStretch(1)
        foot.addWidget(self.btn_ls_save)
        lay.addLayout(foot)

        self.stack.addWidget(page)

    # ------------------------------------------------------------------
    # Smooth Animations (Sidebar, Accordion, Page Fade)
    # ------------------------------------------------------------------
    def _refresh_icons(self) -> None:
        p = self.pal
        self.btn_sb_toggle.setIcon(svg_icon("sidebar", p["muted"], 15))
        self.btn_sb_github.setIcon(svg_icon("github", p["secondary"], 15))
        self.btn_about_github.setIcon(svg_icon("github", p["secondary"], 15))
        self.btn_about_releases.setIcon(svg_icon("external_link", p["secondary"], 15))
        self.btn_sb_quit.setIcon(svg_icon("power", p["err"], 15))
        self.btn_hero_refresh.setIcon(svg_icon("refresh", p["secondary"], 15))

        cur_idx = self.stack.currentIndex()
        for idx, (_k, icon_name, btn) in self.nav_buttons.items():
            btn.setIcon(svg_icon(icon_name, p["accent"] if idx == cur_idx else p["secondary"], 15))

        chev = "chevron_down" if self._launch_expanded else "chevron_right"
        self.btn_launch_accordion.setIcon(svg_icon(chev, p["muted"], 13))

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        self.cfg["sidebar_collapsed"] = self._sidebar_collapsed
        save_config(self.cfg)
        self._apply_sidebar_state(animate=not self.headless)

    def _apply_sidebar_state(self, animate: bool = True) -> None:
        c = self._sidebar_collapsed
        target_w = 64 if c else 236
        self.title_col_widget.setVisible(not c)
        for _k, lbl in self.group_headers:
            lbl.setVisible(not c)
        self.launch_accordion_box.setVisible((not c) and self._launch_expanded)
        self.btn_sb_github.setVisible(not c)
        self.sb_footer_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if c else QBoxLayout.Direction.LeftToRight
        )
        self._retranslate()

        if animate:
            grp = QParallelAnimationGroup(self)
            for prop in (b"minimumWidth", b"maximumWidth"):
                a = QPropertyAnimation(self.sidebar, prop, grp)
                a.setDuration(190)
                a.setStartValue(self.sidebar.width())
                a.setEndValue(target_w)
                a.setEasingCurve(QEasingCurve.Type.OutCubic)
                grp.addAnimation(a)
            self._sb_anim = grp
            grp.start()
        else:
            self.sidebar.setMinimumWidth(target_w)
            self.sidebar.setMaximumWidth(target_w)

    def _toggle_launch_accordion(self) -> None:
        if self._sidebar_collapsed:
            self._toggle_sidebar()
            return
        self._launch_expanded = not self._launch_expanded
        target_h = 82 if self._launch_expanded else 0
        if not self.headless:
            self.launch_accordion_box.setVisible(True)
            anim = QPropertyAnimation(self.launch_accordion_box, b"maximumHeight", self)
            anim.setDuration(180)
            anim.setStartValue(self.launch_accordion_box.maximumHeight())
            anim.setEndValue(target_h)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            if not self._launch_expanded:
                anim.finished.connect(lambda: self.launch_accordion_box.setVisible(False))
            self._acc_anim = anim
            anim.start()
        else:
            self.launch_accordion_box.setMaximumHeight(target_h)
            self.launch_accordion_box.setVisible(self._launch_expanded)
        self._refresh_icons()

    def _retranslate(self) -> None:
        c = self._sidebar_collapsed
        self.setWindowTitle(self._t("app_title"))
        self.lbl_app_title.setText(self._t("app_title"))

        for key, lbl in self.group_headers:
            lbl.setText(self._t(key))
        for _idx, (key, _icon, btn) in self.nav_buttons.items():
            btn.setText("" if c else f"  {self._t(key)}")
            btn.setToolTip(self._t(key))

        self.btn_launch_accordion.setText("" if c else f"  {self._t('grp_launch')}")
        self.btn_sb_lang.setText(self.lang.upper())
        self.btn_sb_quit.setToolTip(self._t("btn_quit"))

        self.btn_hero_dry.setText(self._t("btn_dry_run"))
        self.lbl_rec_title.setText(self._t("home_rec_title"))
        self.lbl_env_title.setText(self._t("home_env_title"))
        self.btn_qa_log.setText(self._t("btn_open_log"))
        self.btn_qa_folder.setText(self._t("btn_open_folder"))
        self.btn_qa_updates.setText(self._t("home_check_updates"))

        self.lbl_rel_title.setText(self._t("releases_title"))
        self.btn_rel_refresh.setText(self._t("btn_refresh"))
        self.chk_rel_show_test.setText(self._t("launcher_show_pre"))
        self.lbl_rel_backup_note.setText(self._t("releases_backup_note"))
        self.btn_rel_install.setText(self._t("btn_install_release"))

        self.lbl_saves_title.setText(self._t("saves_title"))
        self.ed_backup_label.setPlaceholderText(self._t("saves_label_placeholder"))
        self.btn_saves_open_bkp.setText(self._t("saves_open_bkp"))
        self.btn_saves_backup.setText(self._t("btn_create_save_backup"))
        self.lbl_saves_slots.setText(self._t("saves_slots"))
        self.lbl_saves_backups.setText(self._t("saves_backups"))

        self.lbl_set_title.setText(self._t("nav_settings"))
        self.btn_preset_8gb.setText(self._t("btn_apply_preset"))
        self.btn_preset_smooth.setText(self._t("preset_smooth"))
        self.btn_preset_quality.setText(self._t("preset_quality"))
        self.ed_set_search.setPlaceholderText(self._t("settings_search"))
        self.lbl_set_warn.setText(
            f"{self._t('vram_warning')}  ·  {self._t('fg_warning')}  ·  {self._t('ram_warning')}"
        )
        for idx, tkey in enumerate(("cat_graphics", "cat_rt", "cat_memory", "cat_controls")):
            self.set_tabs.setTabText(idx, self._t(tkey))
        for spec, _combo, _frame, lbl_name, lbl_desc, lbl_mod in self.setting_widgets.values():
            lbl_name.setText(spec.label_ru if self.lang == "ru" else spec.label_en)
            lbl_desc.setText(spec.desc_ru if self.lang == "ru" else spec.desc_en)
            lbl_mod.setText(self._t("modified_badge"))
        self.btn_set_reload.setText(self._t("btn_reset_unsaved"))
        self.btn_set_save.setText(self._t("btn_save"))

        self.lbl_rt_title.setText(self._t("runtimes_title"))
        self.btn_rt_refresh.setText(self._t("btn_refresh"))
        self.lbl_rt_build_card.setText(self._t("runtimes_build_card"))
        self.lbl_rt_sys_card.setText(self._t("runtimes_sys_card"))

        self.lbl_fld_title.setText(self._t("folders_title"))
        self.lbl_fld_desc.setText(self._t("folders_desc"))

        self.lbl_hw_title.setText(self._t("hw_title"))
        self.btn_hw_refresh.setText(self._t("btn_refresh"))
        for key, (t_lbl, _v_lbl) in self.hw_cards.items():
            t_lbl.setText(self._t(key))
        self.lbl_fps_est_title.setText(self._t("fps_est_title"))
        self.lbl_pw_title.setText(self._t("pw_title"))

        self.lbl_logs_title.setText(self._t("logs_title"))
        self.btn_logs_diag.setText(self._t("logs_copy_diag"))
        self.lbl_logs_select.setText(self._t("logs_select_run"))
        self.ed_logs_search.setPlaceholderText(self._t("logs_search_placeholder"))
        self.chk_logs_hide_mfg.setText(self._t("logs_filter_mfg"))
        self.chk_logs_important.setText(self._t("logs_filter_errors"))
        self.btn_logs_open_dir.setText(self._t("logs_open_dir"))
        self.btn_logs_refresh.setText(self._t("btn_refresh"))

        self.lbl_ls_title.setText(self._t("launcher_title"))
        self.btn_ls_wizard.setText(self._t("btn_setup"))
        self.btn_ls_autodetect.setText(self._t("btn_autodetect"))
        self.lbl_ls_theme.setText(self._t("launcher_theme"))
        self.lbl_ls_lang.setText(self._t("launcher_lang"))
        self.chk_ls_pre.setText(self._t("launcher_show_pre"))
        self.lbl_ls_paths.setText(self._t("launcher_paths"))
        self.btn_ls_reset.setText(self._t("btn_reset_defaults"))
        self.btn_ls_save.setText(self._t("btn_save"))
        self.ls_tabs.setTabText(0, self._t("ls_tab_ui"))
        self.ls_tabs.setTabText(1, self._t("ls_tab_paths"))
        self.ls_tabs.setTabText(2, self._t("ls_tab_about"))
        self.lbl_about_body.setText(self._t("about_body"))
        self.btn_about_github.setText(self._t("about_open_github"))
        self.btn_about_releases.setText(self._t("about_open_releases"))

        self._refresh_home_page()
        self._refresh_hardware_view()

    def _switch_page(self, index: int, animate: bool = True) -> None:
        self.stack.setCurrentIndex(index)
        for idx, (_k, _icon, btn) in self.nav_buttons.items():
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._refresh_icons()
        if index == self.PAGE_LOGS:
            self._refresh_logs_list()
        elif index == self.PAGE_SAVES:
            self._refresh_saves_page()
        elif index == self.PAGE_RUNTIMES:
            self._refresh_runtimes_page()
        elif index == self.PAGE_FOLDERS:
            self._refresh_folders_page()
        if animate:
            fade_in_widget(self.stack.currentWidget(), duration_ms=160, disabled=self.headless)

    def _select_build(self, build_id: str, go_home: bool = False) -> None:
        self.cfg["selected_build"] = build_id
        save_config(self.cfg)
        self._refresh_all()
        if go_home:
            self._switch_page(self.PAGE_HOME)
        if not self.headless:
            self._fetch_releases_async()
            self._fetch_portwatch_async()

    def _toggle_language(self) -> None:
        self._set_language("en" if self.lang == "ru" else "ru")

    def _set_language(self, lang: str) -> None:
        self.cfg["language"] = lang
        save_config(self.cfg)
        idx = self.cmb_lang.findData(lang)
        if idx >= 0:
            self.cmb_lang.blockSignals(True)
            self.cmb_lang.setCurrentIndex(idx)
            self.cmb_lang.blockSignals(False)
        self._retranslate()
        self._render_releases_list()
        self._refresh_saves_page()
        self._refresh_folders_page()

    def _on_lang_combo_changed(self) -> None:
        self._set_language(str(self.cmb_lang.currentData() or "ru"))

    def _on_theme_changed(self) -> None:
        self.cfg["theme"] = str(self.cmb_theme.currentData() or "cachyos")
        save_config(self.cfg)
        self._apply_theme()
        self._refresh_home_page()
        self._refresh_runtimes_page()
        self._refresh_folders_page()

    def _on_ls_pre_toggle(self) -> None:
        val = self.chk_ls_pre.isChecked()
        self.cfg["show_prereleases"] = val
        save_config(self.cfg)
        self.chk_rel_show_test.blockSignals(True)
        self.chk_rel_show_test.setChecked(val)
        self.chk_rel_show_test.blockSignals(False)
        self._render_releases_list()

    def _on_rel_test_toggle(self) -> None:
        val = self.chk_rel_show_test.isChecked()
        self.cfg["show_prereleases"] = val
        save_config(self.cfg)
        self.chk_ls_pre.blockSignals(True)
        self.chk_ls_pre.setChecked(val)
        self.chk_ls_pre.blockSignals(False)
        self._render_releases_list()

    def _refresh_all(self) -> None:
        self.sys_deps = check_system_deps()
        for bid, btn in (("larp", self.btn_build_larp), ("vodka", self.btn_build_vodka)):
            st = inspect_build(self.cfg["builds"][bid])
            dot = "●" if st.installed else "○"
            m = re.search(r"v?[0-9]+\.[0-9]+\.[0-9]+", st.version_text)
            short_ver = m.group(0) if m else ("OK" if st.installed else "—")
            btn.setText(f"{dot}  {self.cfg['builds'][bid]['display_name']}  ({short_ver})")
            btn.setProperty("active", "true" if bid == self.build_id else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.chk_rel_show_test.blockSignals(True)
        self.chk_rel_show_test.setChecked(bool(self.cfg.get("show_prereleases", False)))
        self.chk_rel_show_test.blockSignals(False)

        self._refresh_home_page()
        self._load_build_settings_into_ui()
        self._refresh_saves_page()
        self._refresh_runtimes_page()
        self._refresh_folders_page()
        self._refresh_hardware_view()
        self._render_releases_list()
        self._refresh_logs_list()

    def _clear_layout(self, layout: QVBoxLayout | QGridLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _status_row(self, ok: bool, title: str, detail: str, warn: bool = False, copy_cmd: str = "") -> QFrame:
        p = self.pal
        w = _card("RowCard")
        rl = QHBoxLayout(w)
        rl.setContentsMargins(10, 7, 10, 7)
        rl.setSpacing(10)

        ico_box = QFrame()
        ico_box.setProperty("class", "IconBox")
        ico_box.setFixedSize(28, 28)
        il = QVBoxLayout(ico_box)
        il.setContentsMargins(0, 0, 0, 0)
        il.setAlignment(Qt.AlignCenter)
        icon_lbl = QLabel()
        icon_lbl.setStyleSheet("background: transparent;")
        if ok:
            icon_lbl.setPixmap(svg_pixmap("check_circle", p["ok"], 15))
        elif warn:
            icon_lbl.setPixmap(svg_pixmap("alert_triangle", p["warn"], 15))
        else:
            icon_lbl.setPixmap(svg_pixmap("x_circle", p["err"], 15))
        il.addWidget(icon_lbl)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("font-weight: 600; font-size: 12px; background: transparent;")
        d_lbl = QLabel(detail)
        d_lbl.setProperty("class", "Muted")
        d_lbl.setWordWrap(True)
        rl.addWidget(ico_box)
        rl.addWidget(t_lbl)
        rl.addWidget(d_lbl, 1)
        if copy_cmd and not ok:
            btn = QPushButton(self._t("btn_copy_cmd"))
            btn.setIconSize(QSize(14, 14))
            btn.setIcon(svg_icon("copy", p["secondary"], 14))
            btn.clicked.connect(lambda _c=False, cmd=copy_cmd: self._copy_text(cmd))
            rl.addWidget(btn)
        return w

    def _copy_text(self, text: str) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)
            self._toast(self._t("cmd_copied"), icon_name="copy", color=self.pal["accent"])

    def _refresh_home_page(self) -> None:
        b = self.build_cfg
        st = inspect_build(b)
        p = self.pal

        m = re.search(r"v?[0-9]+\.[0-9]+\.[0-9]+", st.version_text)
        short_ver = m.group(0) if m else st.version_text[:24]
        self.lbl_hero_title.setText(f"{b['display_name']}  {short_ver if st.installed else ''}".strip())
        self.lbl_hero_sub.setText(self._t("hero_sub_ready") if st.installed else self._t("hero_sub_setup"))
        self.lbl_hero_ver_pill.setText(b["repo"])
        self.lbl_hero_cache_pill.setText(st.cache_status)

        if st.installed:
            self.lbl_hero_status_pill.setText(self._t("status_installed"))
            self.lbl_hero_status_pill.setProperty("class", "PillOk")
            self.btn_hero_primary.setText(f"  {self._t('btn_launch')}")
            self.btn_hero_primary.setIcon(svg_icon("play", p["accent_text"], 14))
        else:
            self.lbl_hero_status_pill.setText(self._t("status_missing"))
            self.lbl_hero_status_pill.setProperty("class", "PillErr")
            self.btn_hero_primary.setText(f"  {self._t('btn_setup')}")
            self.btn_hero_primary.setIcon(svg_icon("settings", p["accent_text"], 14))
        self.lbl_hero_status_pill.style().unpolish(self.lbl_hero_status_pill)
        self.lbl_hero_status_pill.style().polish(self.lbl_hero_status_pill)

        # Highlight active recommendation chip
        for chip, is_act in (
            (self.chip_nv_vodka, self.build_id == "vodka"),
            (self.chip_nv_larp, self.build_id == "larp"),
        ):
            chip.setProperty("active", "true" if is_act else "false")
            chip.style().unpolish(chip)
            chip.style().polish(chip)

        vram_gb = self.hw.vram_mib / 1024.0 if self.hw.vram_mib else 0.0
        vram_str = f"{vram_gb:.1f} GB VRAM" if vram_gb else "VRAM N/A"
        self.lbl_rec_hw_summary.setText(f"{self.hw.gpu_model} · {vram_str} · {self.hw.ram_gib} GiB RAM")
        est = estimate_local_fps(self.hw, self.build_id)
        self.lbl_rec_fps.setText(
            f"{self._t('fps_native')}: ~{est.base_low}–{est.base_high} FPS  ·  "
            f"{self._t('fps_fg2x')}: ~{est.fg2x_low}–{est.fg2x_high} FPS\n"
            f"{self._t('home_tip_vram')}  ·  {self._t('home_tip_fg')}"
        )

        # Right card: Environment readiness list
        self._clear_layout(self.env_rows_layout)
        umu_ok = any(d.name == "umu-run" and d.found for d in self.sys_deps)
        proton_dep = next((d for d in self.sys_deps if "Proton" in d.name), None)
        proton_ok = bool(proton_dep and proton_dep.found)
        self.env_rows_layout.addWidget(
            self._status_row(
                umu_ok and proton_ok,
                "Proton / umu-run",
                proton_dep.detail if proton_dep and proton_dep.found else "Missing",
            )
        )
        self.env_rows_layout.addWidget(self._status_row(st.cache_ok, self._t("lbl_cache"), st.cache_status, warn=True))
        self.env_rows_layout.addWidget(self._status_row(st.d3dcompiler_ok, self._t("lbl_rt"), st.d3dcompiler_status, warn=True))
        self.env_rows_layout.addWidget(self._status_row(st.dlss_ok, self._t("lbl_dlss"), st.dlss_status, warn=True))

    def _on_hero_primary_clicked(self) -> None:
        if inspect_build(self.build_cfg).installed:
            self._on_launch_clicked()
        else:
            self._open_setup_wizard()

    def _open_setup_wizard(self) -> None:
        dlg = SetupWizardDialog(self, self.cfg, self.lang, self.pal)
        if dlg.exec():
            save_config(self.cfg)
            self._refresh_all()
            self._toast(self._t("launcher_saved"))
            if dlg.open_releases_requested:
                self._switch_page(self.PAGE_RELEASES)

    def _open_launcher_github(self) -> None:
        QDesktopServices.openUrl(QUrl(__repo_url__))

    def _open_launcher_releases(self) -> None:
        QDesktopServices.openUrl(QUrl(f"{__repo_url__}/releases"))

    def _open_build_github(self) -> None:
        QDesktopServices.openUrl(QUrl(f"https://github.com/{self.build_cfg['repo']}"))

    def _open_path(self, path_str: str) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path_str))

    # --- Launch & Dry-Run ---
    def _on_launch_clicked(self) -> None:
        try:
            pid = launch_build(self.build_cfg)
            self._toast(self._t("launch_started", build=self.build_cfg["display_name"], pid=pid))
        except Exception as exc:
            QMessageBox.critical(
                self,
                self._t("app_title"),
                self._t("launch_failed", build=self.build_cfg["display_name"], err=exc),
            )

    def _on_dry_run_clicked(self) -> None:
        code, output = run_dry_run(self.build_cfg)
        box = QMessageBox(self)
        box.setWindowTitle(self._t("dry_run_title"))
        box.setIcon(QMessageBox.Information if code == 0 else QMessageBox.Warning)
        box.setText(f"Exit code: {code}")
        box.setDetailedText(output)
        box.exec()

    # --- Saves & Backups ---
    def _refresh_saves_page(self) -> None:
        self._clear_layout(self.save_slots_layout)
        data_dir = Path(self.build_cfg["data_dir"])
        slots = inspect_save_slots(data_dir)
        if not slots:
            lbl = QLabel(self._t("saves_empty", path=str(data_dir)))
            lbl.setProperty("class", "Muted")
            lbl.setWordWrap(True)
            self.save_slots_layout.addWidget(lbl)
        else:
            for s in slots:
                row = _card("RowCard")
                rl = QHBoxLayout(row)
                rl.setContentsMargins(10, 8, 10, 8)
                rl.setSpacing(8)
                badge = QLabel(f"{s.slot_id}")
                badge.setProperty("class", "PillInfo")
                col = QVBoxLayout()
                col.setSpacing(1)
                name_lbl = QLabel(s.display_name)
                name_lbl.setStyleSheet("font-weight: 600; font-size: 12.5px; background: transparent;")
                name_lbl.setWordWrap(True)
                meta_lbl = QLabel(f"{s.version_dir} · {s.size_bytes // 1024} KiB · {s.modified}")
                meta_lbl.setProperty("class", "Muted")
                col.addWidget(name_lbl)
                col.addWidget(meta_lbl)
                rl.addWidget(badge, 0, Qt.AlignTop)
                rl.addLayout(col, 1)
                self.save_slots_layout.addWidget(row)
        self.save_slots_layout.addStretch(1)

        self._clear_layout(self.backups_list_layout)
        backups = list_backups(Path(self.build_cfg["backups_dir"]))
        if not backups:
            lbl = QLabel("—")
            lbl.setProperty("class", "Muted")
            self.backups_list_layout.addWidget(lbl)
        else:
            p = self.pal
            for bdir in backups:
                row = _card("RowCard")
                rl = QHBoxLayout(row)
                rl.setContentsMargins(10, 8, 10, 8)
                rl.setSpacing(8)
                name_lbl = QLabel(bdir.name)
                name_lbl.setProperty("class", "Mono")
                has_saves = (bdir / "saves").is_dir() or (bdir / "settings.ini").is_file()
                rl.addWidget(name_lbl, 1)
                if has_saves:
                    btn_res = QPushButton(self._t("saves_restore_btn"))
                    btn_res.setIconSize(QSize(14, 14))
                    btn_res.setIcon(svg_icon("restore", p["secondary"], 14))
                    btn_res.clicked.connect(lambda _c=False, bd=bdir: self._on_restore_backup(bd))
                    rl.addWidget(btn_res)
                self.backups_list_layout.addWidget(row)
        self.backups_list_layout.addStretch(1)

    def _on_create_save_backup(self) -> None:
        raw_label = re.sub(r"[^a-zA-Z0-9_-]+", "-", self.ed_backup_label.text().strip()).strip("-")
        label = raw_label or "manual-saves"
        try:
            bdir = create_safe_backup(self.build_cfg, label)
            self.ed_backup_label.clear()
            self._refresh_saves_page()
            self._toast(f"Backup: {bdir.name}")
        except Exception as exc:
            QMessageBox.critical(self, self._t("app_title"), str(exc))

    def _on_restore_backup(self, backup_dir: Path) -> None:
        ans = QMessageBox.question(
            self,
            self._t("app_title"),
            self._t("saves_restore_confirm", name=backup_dir.name),
        )
        if ans != QMessageBox.Yes:
            return
        try:
            safety = restore_saves_from_backup(self.build_cfg, backup_dir)
            self._refresh_saves_page()
            self._load_build_settings_into_ui()
            self._toast(f"Restored {backup_dir.name} (safety: {safety.name})")
        except Exception as exc:
            QMessageBox.critical(self, self._t("app_title"), str(exc))

    # --- Runtimes & System Deps ---
    def _refresh_runtimes_page(self) -> None:
        self.sys_deps = check_system_deps()
        st = inspect_build(self.build_cfg)

        self._clear_layout(self.rt_build_rows)
        self.rt_build_rows.addWidget(self._status_row(st.installed, self._t("lbl_version"), st.version_text))
        self.rt_build_rows.addWidget(self._status_row(st.d3dcompiler_ok, self._t("lbl_rt"), st.d3dcompiler_status, warn=True))
        self.rt_build_rows.addWidget(self._status_row(st.dlss_ok, self._t("lbl_dlss"), st.dlss_status, warn=True))
        self.rt_build_rows.addWidget(self._status_row(st.cache_ok, self._t("lbl_cache"), st.cache_status, warn=True))

        self._clear_layout(self.rt_sys_rows)
        for dep in self.sys_deps:
            detail = dep.detail if dep.found else f"{dep.detail}  ({dep.install_hint})"
            self.rt_sys_rows.addWidget(self._status_row(dep.found, dep.name, detail, copy_cmd=dep.install_hint))

    # --- Folders ---
    def _refresh_folders_page(self) -> None:
        self._clear_layout(self.folders_rows_layout)
        b = self.build_cfg
        p = self.pal
        entries = [
            ("Root", b["root_dir"]),
            ("Install / App", b["install_dir"]),
            ("Data & Saves", b["data_dir"]),
            ("Shader Cache", b["cache_dir"]),
            ("Logs", b["logs_dir"]),
            ("Backups", b["backups_dir"]),
            ("Proton Prefix", b.get("pfx_dir", "")),
        ]
        for label, path_str in entries:
            row = _card("RowCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 8, 12, 8)
            rl.setSpacing(10)
            ico = QLabel()
            ico.setPixmap(svg_pixmap("folder", p["accent"], 15))
            ico.setStyleSheet("background: transparent;")
            tl = QLabel(label)
            tl.setFixedWidth(115)
            tl.setStyleSheet("font-weight: 600; font-size: 12.5px; background: transparent;")
            pl = QLabel(_short_path(path_str or "—", 62))
            pl.setToolTip(path_str or "")
            pl.setProperty("class", "Mono")
            pl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            btn = QPushButton(self._t("btn_open_folder"))
            btn.setIconSize(QSize(14, 14))
            btn.setIcon(svg_icon("external_link", p["secondary"], 14))
            btn.setEnabled(bool(path_str and Path(path_str).exists()))
            btn.clicked.connect(lambda _c=False, ps=path_str: self._open_path(ps))
            rl.addWidget(ico)
            rl.addWidget(tl)
            rl.addWidget(pl, 1)
            rl.addWidget(btn)
            self.folders_rows_layout.addWidget(row)

    # --- Releases ---
    def _fetch_releases_async(self, force: bool = False) -> None:
        repo = self.build_cfg["repo"]
        if not force and repo in self.releases_cache:
            self._render_releases_list()
            return
        self.lbl_rel_status.setText(self._t("releases_loading"))
        worker = ReleasesWorker(repo)
        worker.finished_ok.connect(self._on_releases_loaded)
        worker.failed.connect(self._on_releases_failed)
        self._workers.append(worker)
        worker.start()

    def _on_releases_loaded(self, repo: str, items: list[ReleaseInfo]) -> None:
        self.releases_cache[repo] = items
        if repo == self.build_cfg["repo"]:
            self.lbl_rel_status.setText("")
            self._render_releases_list()

    def _on_releases_failed(self, repo: str, err: str) -> None:
        if repo == self.build_cfg["repo"]:
            self.lbl_rel_status.setText(self._t("releases_error", err=err))

    def _render_releases_list(self) -> None:
        self.rel_list.clear()
        self.btn_rel_install.setEnabled(False)
        self.lbl_rel_sel_title.setText(self._t("releases_select_hint"))
        self.lbl_rel_sha.setText("")
        self.txt_rel_notes.setMarkdown("")

        items = self.releases_cache.get(self.build_cfg["repo"], [])
        show_test = bool(self.cfg.get("show_prereleases", False))
        for rel in items:
            if rel.is_test and not show_test:
                continue
            badge = "[RC / BETA]" if rel.is_test else "[STABLE]"
            li = QListWidgetItem(f"{badge}  {rel.tag}  ·  {rel.published_at}")
            li.setData(Qt.UserRole, rel)
            self.rel_list.addItem(li)
        if self.rel_list.count() > 0:
            self.rel_list.setCurrentRow(0)

    def _on_release_selected(self, current: QListWidgetItem | None) -> None:
        if current is None:
            self.btn_rel_install.setEnabled(False)
            return
        rel: ReleaseInfo = current.data(Qt.UserRole)
        asset = rel.pick_primary_asset(self.build_id)
        self.lbl_rel_sel_title.setText(f"{rel.name}  ({rel.tag})")
        has_sha = bool(rel.checksums_url or (asset and asset.digest_sha256))
        asset_txt = f"{asset.name} ({asset.size / (1024*1024):.1f} MB)" if asset else "No ZIP asset"
        self.lbl_rel_sha.setText(
            f"{rel.published_at}  ·  {asset_txt}  ·  {self._t('releases_sha_yes') if has_sha else self._t('releases_sha_no')}"
        )
        self.txt_rel_notes.setMarkdown(rel.body or "_No release notes provided._")
        self.btn_rel_install.setEnabled(asset is not None)

    def _on_install_release(self) -> None:
        current = self.rel_list.currentItem()
        if current is None:
            return
        rel: ReleaseInfo = current.data(Qt.UserRole)
        asset = rel.pick_primary_asset(self.build_id)
        if asset is None:
            return
        ans = QMessageBox.question(
            self,
            self._t("releases_confirm_title"),
            self._t(
                "releases_confirm_body",
                build=self.build_cfg["display_name"],
                tag=rel.tag,
                asset=asset.name,
                target=self.build_cfg["install_dir"],
                backup=self.build_cfg["backups_dir"],
            ),
        )
        if ans != QMessageBox.Yes:
            return

        self.btn_rel_install.setEnabled(False)
        self.rel_progress.setVisible(True)
        self.rel_progress.setValue(0)
        worker = InstallWorker(copy.deepcopy(self.build_cfg), rel, asset)
        worker.progress.connect(lambda pct, msg: (self.rel_progress.setValue(pct), self.lbl_rel_status.setText(msg)))
        worker.finished_ok.connect(self._on_install_done)
        worker.failed.connect(self._on_install_failed)
        self._workers.append(worker)
        worker.start()

    def _on_install_done(self, backup_dir: str, sha: str) -> None:
        self.rel_progress.setValue(100)
        self.btn_rel_install.setEnabled(True)
        self._refresh_all()
        self._toast(f"Updated! SHA-256: {sha[:12]}…")

    def _on_install_failed(self, err: str) -> None:
        self.btn_rel_install.setEnabled(True)
        self.lbl_rel_status.setText(err)
        QMessageBox.critical(self, self._t("app_title"), err)

    # --- Game Settings (F10) + Presets + Diff Highlight ---
    def _load_build_settings_into_ui(self) -> None:
        ini_vals = read_settings_ini(Path(self.build_cfg["data_dir"]) / "settings.ini")
        env_vals = read_launch_env(self.build_cfg)
        self._disk_settings.clear()
        for key, (spec, combo, _frame, _ln, _ld, lbl_mod) in self.setting_widgets.items():
            val = ini_vals.get(key) if spec.source == "ini" else env_vals.get(key)
            eff = val or spec.default
            self._disk_settings[key] = eff
            combo.blockSignals(True)
            combo.setCurrentText(eff)
            combo.blockSignals(False)
            lbl_mod.setVisible(False)

    def _update_modified_badge(self, key: str) -> None:
        if key not in self.setting_widgets:
            return
        _spec, combo, _frame, _ln, _ld, lbl_mod = self.setting_widgets[key]
        changed = combo.currentText().strip() != self._disk_settings.get(key, "")
        lbl_mod.setVisible(changed)

    def _filter_settings(self, query: str) -> None:
        q = query.strip().lower()
        for spec, _combo, frame, lbl_name, lbl_desc, _mod in self.setting_widgets.values():
            hay = f"{spec.key} {lbl_name.text()} {lbl_desc.text()}".lower()
            frame.setVisible(not q or q in hay)

    def _apply_preset(self, mode: str) -> None:
        presets: dict[str, dict[str, str]] = {
            "8gb": {
                "LARP_RESOLUTION": "1920x1080",
                "display_mode": "windowed",
                "frame_rate": "60",
                "upscaler": "dlss",
                "upscaler_mode": "quality",
                "frame_generator": "dlss",
                "frame_generation": "2x",
                "reflex": "on",
                "texture_detail": "1 level down",
                "LARP_LAZY_PIPELINES": "1",
                "LARP_PRELOAD_THREADS": "4",
                "LARP_IN_WORLD_PIPELINE_WORKERS": "2",
                "LARP_DSTORAGE_WORKERS": "4",
                "LARP_PIPELINE_BANNER": "startup",
            },
            "smooth": {
                "LARP_RESOLUTION": "1920x1080",
                "display_mode": "windowed",
                "frame_rate": "60",
                "upscaler": "dlss",
                "upscaler_mode": "balanced",
                "frame_generator": "dlss",
                "frame_generation": "2x",
                "reflex": "on",
                "texture_detail": "1 level down",
                "LARP_LAZY_PIPELINES": "1",
                "LARP_PRELOAD_THREADS": "4",
                "LARP_IN_WORLD_PIPELINE_WORKERS": "2",
            },
            "quality": {
                "LARP_RESOLUTION": "1920x1080",
                "display_mode": "windowed",
                "frame_rate": "60",
                "upscaler": "dlss",
                "upscaler_mode": "quality",
                "frame_generator": "dlss",
                "frame_generation": "2x",
                "reflex": "on",
                "texture_detail": "full",
                "reflection_quality": "high",
                "global_illumination_quality": "high",
            },
        }
        for k, v in presets.get(mode, {}).items():
            if k in self.setting_widgets:
                self.setting_widgets[k][1].setCurrentText(v)
        self._toast(f"Preset applied ({mode}) — click Save to write")

    def _on_save_build_settings(self) -> None:
        ini_updates: dict[str, str] = {}
        env_updates: dict[str, str] = {}
        for key, (spec, combo, _frame, _ln, _ld, _mod) in self.setting_widgets.items():
            val = combo.currentText().strip()
            if not val:
                continue
            (ini_updates if spec.source == "ini" else env_updates)[key] = val
        try:
            backup = save_settings_with_backup(self.build_cfg, ini_updates, env_updates)
            self._load_build_settings_into_ui()
            self._toast(f"Saved (backup: {backup.name})")
        except Exception as exc:
            QMessageBox.critical(self, self._t("app_title"), self._t("settings_save_err", err=exc))

    # --- Hardware & PortWatch ---
    def _on_refresh_hardware_and_pw(self) -> None:
        self.hw = detect_hardware()
        self._refresh_hardware_view()
        self._refresh_home_page()
        if not self.headless:
            self._fetch_portwatch_async(force=True)

    def _refresh_hardware_view(self) -> None:
        hw = self.hw
        self.hw_cards["hw_cpu"][1].setText(f"{hw.cpu_model}\n{hw.cpu_cores}C / {hw.cpu_threads}T")
        vram_txt = f"{hw.vram_mib} MiB ({hw.vram_mib / 1024:.1f} GB)" if hw.vram_mib else "N/A"
        drv_txt = f" · Driver {hw.driver_version}" if hw.driver_version else ""
        self.hw_cards["hw_gpu"][1].setText(f"{hw.gpu_model}\nVRAM: {vram_txt}{drv_txt}")
        self.hw_cards["hw_ram"][1].setText(f"RAM: {hw.ram_gib} GiB  ·  Swap: {hw.swap_gib} GiB")
        self.hw_cards["hw_os"][1].setText(f"{hw.os_name}\nKernel {hw.kernel}")

        est = estimate_local_fps(hw, self.build_id)
        preset = est.preset_summary_ru if self.lang == "ru" else est.preset_summary_en
        warns = est.warnings_ru if self.lang == "ru" else est.warnings_en
        self.lbl_fps_values.setText(
            f"<b>{self._t('fps_native')}:</b> ~{est.base_low}–{est.base_high} FPS  &nbsp;|&nbsp;  "
            f"<b>{self._t('fps_fg2x')}:</b> ~{est.fg2x_low}–{est.fg2x_high} FPS<br>"
            f"<b>{self._t('fps_preset')}:</b> {preset}"
        )
        self.lbl_fps_warnings.setText("\n".join(f"• {w}" for w in warns))

        repo = self.build_cfg["repo"]
        if repo in self.portwatch_cache:
            self._render_portwatch(self.portwatch_cache[repo])
        elif self.headless:
            self.txt_pw_body.setPlainText(self._t("pw_offline"))
        else:
            self.txt_pw_body.setPlainText(self._t("pw_loading"))

    def _fetch_portwatch_async(self, force: bool = False) -> None:
        repo = self.build_cfg["repo"]
        if not force and repo in self.portwatch_cache:
            self._render_portwatch(self.portwatch_cache[repo])
            return
        self.txt_pw_body.setPlainText(self._t("pw_loading"))
        worker = PortWatchWorker(repo)
        worker.finished.connect(self._on_portwatch_loaded)
        self._workers.append(worker)
        worker.start()

    def _on_portwatch_loaded(self, repo: str, data: object) -> None:
        self.portwatch_cache[repo] = data if isinstance(data, dict) else None
        if repo == self.build_cfg["repo"]:
            self._render_portwatch(self.portwatch_cache[repo])

    def _render_portwatch(self, data: dict[str, Any] | None) -> None:
        if not data:
            self.txt_pw_body.setPlainText(self._t("pw_offline"))
            return
        lines = [
            f"{data.get('name')} ({data.get('repo')}) · updated: {data.get('updated', '')}",
            "",
            str(data.get("summary", "")),
        ]
        if data.get("highlights"):
            lines.append("\nHighlights:")
            lines.extend(f"  + {h}" for h in data["highlights"])
        if data.get("blockers"):
            lines.append("\nKnown blockers:")
            lines.extend(f"  - {b}" for b in data["blockers"])
        self.txt_pw_body.setPlainText("\n".join(lines))

    # --- Smart Logs Viewer ---
    def _refresh_logs_list(self) -> None:
        self.cmb_logs.blockSignals(True)
        self.cmb_logs.clear()
        logs_dir = Path(self.build_cfg["logs_dir"])
        logs = list_play_logs(logs_dir)
        for p in logs:
            self.cmb_logs.addItem(f"{p.parent.name} ({p.stat().st_size // 1024} KiB)", str(p))
        self.cmb_logs.blockSignals(False)
        if logs:
            self.cmb_logs.setCurrentIndex(0)
            self._load_selected_log()
        else:
            self.txt_log.setPlainText(self._t("logs_no_files", path=str(logs_dir)))

    def _load_selected_log(self) -> None:
        raw_path = self.cmb_logs.currentData()
        if not raw_path:
            return
        path = Path(str(raw_path))
        if not path.is_file():
            return
        try:
            size = path.stat().st_size
            with path.open("rb") as fh:
                if size > 400_000:
                    fh.seek(size - 400_000)
                text = fh.read().decode("utf-8", errors="replace")
            text = re.sub(r"\x1b\[[0-9;]*m", "", text)
            lines = text.splitlines()
            if self.chk_logs_hide_mfg.isChecked():
                lines = [ln for ln in lines if "setDynamicMFGParams" not in ln]
            if self.chk_logs_important.isChecked():
                pat = re.compile(r"(WARN|ERROR|exception|fps|ray tracing|streamline|dlss|manifest|card memory)", re.I)
                lines = [ln for ln in lines if pat.search(ln)]
            q = self.ed_logs_search.text().strip().lower()
            if q:
                lines = [ln for ln in lines if q in ln.lower()]

            p = self.pal
            html_lines: list[str] = []
            for ln in lines[-450:]:
                esc = html.escape(ln)
                low = ln.lower()
                if "error" in low or "exception" in low or "failed" in low:
                    html_lines.append(f'<span style="color:{p["err"]};">{esc}</span>')
                elif "warn" in low:
                    html_lines.append(f'<span style="color:{p["warn"]};">{esc}</span>')
                elif "fps," in low or "host ray tracing: on" in low or "warm manifest: loaded" in low:
                    html_lines.append(f'<span style="color:{p["ok"]};">{esc}</span>')
                else:
                    html_lines.append(esc)
            self.txt_log.setHtml(
                "<pre style='margin:0; font-family: JetBrains Mono, Fira Code, monospace; font-size:11px;'>"
                + "\n".join(html_lines)
                + "</pre>"
            )
            sb = self.txt_log.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception as exc:
            self.txt_log.setPlainText(f"Error reading {path}: {exc}")

    def _copy_diagnostic_summary(self) -> None:
        st = inspect_build(self.build_cfg)
        hw = self.hw
        summary = (
            f"Veloce Launcher v{__version__} Diagnostic Summary\n"
            f"Build: {self.build_cfg['display_name']} ({st.version_text})\n"
            f"OS: {hw.os_name} (kernel {hw.kernel})\n"
            f"CPU: {hw.cpu_model} ({hw.cpu_cores}C/{hw.cpu_threads}T)\n"
            f"GPU: {hw.gpu_model} ({hw.vram_mib} MiB, driver {hw.driver_version or 'n/a'})\n"
            f"RAM: {hw.ram_gib} GiB (swap {hw.swap_gib} GiB)\n"
            f"RT: {st.d3dcompiler_status} | DLSS: {st.dlss_status} | Cache: {st.cache_status}\n"
        )
        self._copy_text(summary)

    # --- Launcher Settings & Auto-Detect ---
    def _browse_path(self, edit: QLineEdit, is_file: bool) -> None:
        if is_file:
            path, _ = QFileDialog.getOpenFileName(self, self._t("btn_browse"), edit.text())
        else:
            path = QFileDialog.getExistingDirectory(self, self._t("btn_browse"), edit.text())
        if path:
            edit.setText(path)

    def _on_autodetect_builds(self) -> None:
        fresh = build_default_config(auto_discover=True)
        larp_d = discover_larp_install()
        vodka_d = discover_vodka_install()
        for bid in ("larp", "vodka"):
            self.cfg["builds"][bid].update(fresh["builds"][bid])
            for field in ("root_dir", "install_dir", "launch_script", "data_dir", "cache_dir"):
                self.path_edits[(bid, field)].setText(str(self.cfg["builds"][bid].get(field, "")))
        save_config(self.cfg)
        self._refresh_all()
        self._toast(
            f"LarpCity: {'OK' if larp_d else '—'} · VODKA: {'OK' if vodka_d else '—'}",
            icon_name="check_circle",
        )

    def _on_save_launcher_settings(self) -> None:
        for (bid, field), ed in self.path_edits.items():
            self.cfg["builds"][bid][field] = ed.text().strip()
        save_config(self.cfg)
        self._refresh_all()
        self._toast(self._t("launcher_saved"))
