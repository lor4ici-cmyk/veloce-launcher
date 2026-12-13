"""Reusable smooth Qt6 widgets: Toast notifications, fade transitions, and Setup Wizard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class FlowLayout(QLayout):
    """Responsive wrapping layout so chips, filters, and action buttons never clip horizontally."""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, h_spacing: int = 8, v_spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def __del__(self) -> None:
        while self.count():
            self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0

        for item in self._items:
            w = item.widget()
            if w is not None and not w.isVisible():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > eff.right() and line_h > 0:
                x = eff.x()
                y = y + line_h + self._v_space
                next_x = x + hint.width() + self._h_space
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()

from launcher.discovery import check_system_deps, discover_larp_install, discover_vodka_install
from launcher.i18n import tr
from launcher.icons import svg_pixmap


def fade_in_widget(widget: QWidget, duration_ms: int = 160, disabled: bool = False) -> None:
    """Apply a crisp non-blocking opacity fade-in and release the effect on finish."""
    if disabled:
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.25)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    widget._fade_anim = anim  # type: ignore[attr-defined]
    anim.start()


class ToastNotification(QFrame):
    """Floating bottom-right toast banner with smooth opacity animation."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("ToastFrame")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(8)
        self.ico = QLabel()
        self.ico.setStyleSheet("background: transparent;")
        self.lbl = QLabel()
        self.lbl.setStyleSheet("font-size: 12.5px; font-weight: 500; background: transparent;")
        lay.addWidget(self.ico)
        lay.addWidget(self.lbl)

        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.hide()

    def show_message(self, text: str, icon_name: str = "check_circle", color: str = "#22c55e", headless: bool = False) -> None:
        self.ico.setPixmap(svg_pixmap(icon_name, color, 16))
        self.lbl.setText(text)
        self.adjustSize()
        self.reposition()
        if headless:
            return
        self._timer.stop()
        self._anim.stop()
        self.show()
        self.raise_()
        self._anim.setDuration(170)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(2600)

    def reposition(self) -> None:
        p = self.parentWidget()
        if p is None:
            return
        margin = 20
        self.move(max(margin, p.width() - self.width() - margin), max(margin, p.height() - self.height() - margin))

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setDuration(220)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        try:
            self._anim.finished.disconnect()
        except Exception:
            pass
        self._anim.finished.connect(self.hide)
        self._anim.start()


class SetupWizardDialog(QDialog):
    """Out-of-the-box setup wizard for new Arch / CachyOS installations."""

    def __init__(self, parent: QWidget, cfg: dict[str, Any], lang: str, palette: dict[str, str]) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.lang = lang
        self.pal = palette
        self.open_releases_requested = False

        self.setWindowTitle(tr("wizard_title", lang))
        self.setMinimumWidth(560)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = QLabel(tr("wizard_title", lang))
        title.setProperty("class", "PageTitle")
        sub = QLabel(tr("wizard_sub", lang))
        sub.setWordWrap(True)
        sub.setProperty("class", "Secondary")
        lay.addWidget(title)
        lay.addWidget(sub)

        # System deps summary
        deps = check_system_deps()
        missing = [d for d in deps if not d.found]
        dep_card = QFrame()
        dep_card.setProperty("class", "RowCard")
        dl = QVBoxLayout(dep_card)
        dl.setContentsMargins(12, 10, 12, 10)
        if not missing:
            lbl_dep = QLabel(tr("wizard_deps_ok", lang, count=len(deps)))
            lbl_dep.setStyleSheet(f"color: {palette['ok']}; font-weight: 600; background: transparent;")
            dl.addWidget(lbl_dep)
        else:
            lbl_dep = QLabel(tr("wizard_deps_missing", lang, names=", ".join(d.name for d in missing)))
            lbl_dep.setStyleSheet(f"color: {palette['warn']}; font-weight: 600; background: transparent;")
            lbl_dep.setWordWrap(True)
            dl.addWidget(lbl_dep)
        lay.addWidget(dep_card)

        # Target root directory selector
        bid = str(cfg.get("selected_build", "vodka"))
        b = cfg["builds"][bid]
        row = QHBoxLayout()
        self.ed_root = QLineEdit(str(b.get("root_dir", str(Path.home() / "Games" / bid))))
        btn_br = QPushButton(tr("btn_browse", lang))
        btn_br.clicked.connect(self._browse)
        row.addWidget(self.ed_root, 1)
        row.addWidget(btn_br)
        lay.addLayout(row)

        btn_auto = QPushButton(tr("btn_autodetect", lang))
        btn_auto.clicked.connect(self._autodetect)
        lay.addWidget(btn_auto)

        # Footer buttons
        foot = QHBoxLayout()
        btn_rel = QPushButton(tr("wizard_go_releases", lang))
        btn_rel.setObjectName("PrimaryBtn")
        btn_rel.clicked.connect(self._finish_to_releases)
        btn_ok = QPushButton(tr("btn_save", lang))
        btn_ok.clicked.connect(self._apply_and_accept)
        foot.addStretch(1)
        foot.addWidget(btn_ok)
        foot.addWidget(btn_rel)
        lay.addLayout(foot)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("btn_browse", self.lang), self.ed_root.text())
        if path:
            self.ed_root.setText(path)

    def _autodetect(self) -> None:
        bid = str(self.cfg.get("selected_build", "vodka"))
        found = discover_vodka_install() if bid == "vodka" else discover_larp_install()
        if found:
            self.cfg["builds"][bid].update(found)
            self.ed_root.setText(found["root_dir"])

    def _apply_paths(self) -> None:
        bid = str(self.cfg.get("selected_build", "vodka"))
        root = Path(self.ed_root.text().strip())
        b = self.cfg["builds"][bid]
        b["root_dir"] = str(root)
        if bid == "vodka":
            b["install_dir"] = str(root / "app")
            b["cache_dir"] = str(root / "cache")
            b["data_dir"] = str(root / "data/7952987A")
            b["logs_dir"] = str(root / "logs")
            b["backups_dir"] = str(root / "backups")
            b["pfx_dir"] = str(root / "pfx")
        else:
            b["install_dir"] = str(root / "Larp")
            b["cache_dir"] = str(root / "cache")

    def _apply_and_accept(self) -> None:
        self._apply_paths()
        self.accept()

    def _finish_to_releases(self) -> None:
        self._apply_paths()
        self.open_releases_requested = True
        self.accept()
