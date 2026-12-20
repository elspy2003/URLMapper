"""主对话框：应用列表 + 每个应用的设置 + 实时活动。"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PyQt5.QtCore import QEvent, QFileInfo, QObject, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPalette
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import AppEntry, Store, ca_dir, export_apps_config, import_apps_config, port_available
from .. import __version__
from ..launcher import AppProcess, proxy_environment
from ..mitm import MitmManager
from ..proxy_server import ProxyServer
from ..resources import icon_path
from ..rules import Rule
from .cert_dialog import CertDialog
from .rule_dialog import RuleDialog

APP_ROLE = Qt.UserRole + 1
ACTIVITY_LIMIT = 200

FONT_MONO = "Consolas"

LIGHT_QSS = """
QDialog { background: #eef2f6; }
QWidget { color: #0f172a; }
QFrame#card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; }
QLabel#appTitle { font-size: 21px; font-weight: 700; color: #0b1220; }
QLabel#appTagline { color: #7b8794; font-size: 12px; }
QLabel#sectionTitle { color: #6b7785; font-size: 12px; font-weight: 600; }
QLabel#muted { color: #7b8794; }
QPushButton {
    background: #ffffff; border: 1px solid #d8e0ea; border-radius: 17px;
    padding: 7px 16px; min-height: 18px; color: #24303d;
}
QPushButton:hover { background: #eef3f9; border-color: #c8d3e0; }
QPushButton:pressed { background: #e6edf6; }
QPushButton:disabled { color: #a3adba; border-color: #e6ebf1; background: #f7f9fb; }
QPushButton#primary {
    background: #1f4e79; border: 1px solid #1f4e79; color: #ffffff;
    border-radius: 18px; padding: 8px 22px; min-height: 18px; font-weight: 700;
}
QPushButton#primary:hover { background: #2a5f91; }
QPushButton#primary:disabled { background: #b9c9da; border-color: #b9c9da; color: #f4f7fb; }
QPushButton#ruleToggle {
    border-radius: 11px; padding: 2px 8px; min-height: 16px; max-height: 16px;
    font-weight: 600; font-size: 12px;
    min-width: 58px;
}
QPushButton#ruleToggle:checked {
    background: #2e9d5b; border: 1px solid #2e9d5b; color: #ffffff;
}
QPushButton#ruleToggle:checked:hover { background: #268a4e; }
QPushButton#ruleToggle:unchecked {
    background: #f1f4f8; border: 1px solid #d8e0ea; color: #8a94a3;
}
QPushButton#ruleToggle:unchecked:hover { background: #e9eef5; }
QWidget#ruleCell { background: transparent; }
QWidget#appRow { background: transparent; }
QLabel#appRowName { font-size: 12px; font-weight: 600; color: #0f172a; }
QLabel#appRowDetail { font-size: 11px; color: #6b7785; }
QLabel#statusLed { border-radius: 6px; }
QLabel#statusLed[level="off"] { background: #cbd5e1; }
QLabel#statusLed[level="on-green"] { background: #2fbf71; }
QLabel#statusLed[level="on-red"] { background: #e5484d; }
QLabel#statusLed[level="on-yellow"] { background: #e8b93f; }
QListWidget {
    background: #fbfcfe; border: 1px solid #e6ebf1; border-radius: 12px; outline: none;
}
QListWidget::item { padding: 10px 8px; border-bottom: 1px solid #eef2f7; border-left: 3px solid transparent; }
QListWidget::item:hover { background: #f2f7fd; }
QListWidget::item:selected { background: #e8f2ff; border-left: 3px solid #2563eb; color: #0f172a; }
QTableWidget {
    background: #fbfcfe; border: 1px solid #e6ebf1; border-radius: 12px;
    gridline-color: #eef2f7; selection-background-color: #e8f2ff;
}
QHeaderView::section {
    background: #fbfcfe; color: #7b8794; border: none;
    border-right: 1px solid #e6ebf1; border-bottom: 1px solid #e6ebf1;
    padding: 8px; font-weight: 600; font-size: 12px;
}
QLineEdit {
    background: #ffffff; border: 1px solid #d8e0ea; border-radius: 10px;
    padding: 7px 10px; color: #0f172a; selection-background-color: #2563eb;
}
QLineEdit:focus { border-color: #10b981; }
QLineEdit:disabled { background: #f4f6f9; color: #9aa5b1; border-color: #e6ebf1; }
QCheckBox { spacing: 8px; color: #334155; }
QMenu { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 5px; }
QMenu::item:selected { background: #eef4fd; }
QToolTip { background: #ffffff; color: #0f172a; border: 1px solid #dbe3ec; padding: 6px; }
QSplitter::handle { background: transparent; }
QTableWidget QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QTableWidget QScrollBar::handle:vertical { background: #cfd8e3; border-radius: 4px; min-height: 30px; }
QTableWidget QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QTableWidget QScrollBar::handle:horizontal { background: #cfd8e3; border-radius: 4px; min-width: 30px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cfd8e3; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #cfd8e3; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""

DARK_QSS = """
QDialog { background: #0a0e13; }
QWidget { color: #e6edf3; }
QFrame#card { background: #11171f; border: 1px solid #1f2934; border-radius: 16px; }
QLabel#appTitle { font-size: 21px; font-weight: 700; color: #f0f6fc; }
QLabel#appTagline { color: #7d8794; font-size: 12px; }
QLabel#sectionTitle { color: #8d9aa8; font-size: 12px; font-weight: 600; }
QLabel#muted { color: #7d8794; }
QPushButton {
    background: #18202a; border: 1px solid #263241; border-radius: 17px;
    padding: 7px 16px; min-height: 18px; color: #dbe4ee;
}
QPushButton:hover { background: #1f2a36; border-color: #33465a; }
QPushButton:pressed { background: #141b23; }
QPushButton:disabled { color: #55606d; border-color: #1f2833; background: #121820; }
QPushButton#primary {
    background: #1f4e79; border: 1px solid #2f6396; color: #eaf3fb;
    border-radius: 18px; padding: 8px 22px; min-height: 18px; font-weight: 700;
}
QPushButton#primary:hover { background: #275d8e; border-color: #3a74aa; }
QPushButton#primary:disabled { background: #17344f; border-color: #17344f; color: #6c8ca8; }
QPushButton#ruleToggle {
    border-radius: 11px; padding: 2px 8px; min-height: 16px; max-height: 16px;
    font-weight: 600; font-size: 12px;
    min-width: 58px;
}
QPushButton#ruleToggle:checked {
    background: #2f9e5b; border: 1px solid #46b575; color: #ffffff;
}
QPushButton#ruleToggle:checked:hover { background: #37a866; }
QPushButton#ruleToggle:unchecked {
    background: #151b22; border: 1px solid #2a3542; color: #7d8794;
}
QPushButton#ruleToggle:unchecked:hover { background: #1c2530; }
QWidget#ruleCell { background: transparent; }
QWidget#appRow { background: transparent; }
QLabel#appRowName { font-size: 12px; font-weight: 600; color: #e6edf3; }
QLabel#appRowDetail { font-size: 11px; color: #7d8794; }
QLabel#statusLed { border-radius: 6px; }
QLabel#statusLed[level="off"] { background: #2a3644; }
QLabel#statusLed[level="on-green"] { background: #34c77b; }
QLabel#statusLed[level="on-red"] { background: #e5484d; }
QLabel#statusLed[level="on-yellow"] { background: #e8b93f; }
QListWidget {
    background: #0d131a; border: 1px solid #1c2530; border-radius: 12px; outline: none;
}
QListWidget::item { padding: 10px 8px; border-bottom: 1px solid #131a22; border-left: 3px solid transparent; }
QListWidget::item:hover { background: #131b24; }
QListWidget::item:selected {
    background: #12232c; border-left: 3px solid #2ee6a8; color: #eafff7;
}
QTableWidget {
    background: #0d131a; border: 1px solid #1c2530; border-radius: 12px;
    gridline-color: #151d26; selection-background-color: #16242e;
}
QHeaderView::section {
    background: #0d131a; color: #7d8794; border: none;
    border-right: 1px solid #1c2530; border-bottom: 1px solid #1c2530;
    padding: 8px; font-weight: 600; font-size: 12px;
}
QLineEdit {
    background: #0d131a; border: 1px solid #22303d; border-radius: 10px;
    padding: 7px 10px; color: #e6edf3; selection-background-color: #2f81f7;
}
QLineEdit:focus { border-color: #2ee6a8; }
QLineEdit:disabled { background: #0b1015; color: #5c6672; border-color: #1c242d; }
QCheckBox { spacing: 8px; color: #c9d4df; }
QMenu { background: #141a21; border: 1px solid #26313d; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 5px; color: #dbe4ee; }
QMenu::item:selected { background: #1d2833; }
QToolTip { background: #141a21; color: #dbe4ee; border: 1px solid #2a3542; padding: 6px; }
QSplitter::handle { background: transparent; }
QTableWidget QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QTableWidget QScrollBar::handle:vertical { background: #2a3542; border-radius: 4px; min-height: 30px; }
QTableWidget QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QTableWidget QScrollBar::handle:horizontal { background: #2a3542; border-radius: 4px; min-width: 30px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2a3542; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #2a3542; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""


def human_size(value: int | float) -> str:
    number = float(value or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if number < 1024 or unit == "GB":
            if unit == "B":
                return f"{number:.0f} B"
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} GB"


def detect_system_proxy() -> str:
    """读取 Windows 当前的系统代理地址（未启用返回空字符串）。"""
    if os.name != "nt":
        return ""
    try:
        import winreg
    except ImportError:  # pragma: no cover
        return ""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        ) as key:
            try:
                enabled = winreg.QueryValueEx(key, "ProxyEnable")[0]
            except OSError:
                enabled = 0
            if not enabled:
                return ""
            try:
                server = str(winreg.QueryValueEx(key, "ProxyServer")[0])
            except OSError:
                return ""
    except OSError:
        return ""
    if "=" in server:
        mapping = {}
        for part in server.split(";"):
            if "=" in part:
                scheme, _, address = part.partition("=")
                mapping[scheme.strip().lower()] = address.strip()
        server = mapping.get("https") or mapping.get("http") or ""
    server = server.strip()
    if not server:
        return ""
    if "://" in server:
        server = server.split("://", 1)[1]
    return server


class EventBridge(QObject):
    """把代理线程的事件安全地投递到 UI 线程。"""

    event = pyqtSignal(dict)


class LogDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("运行日志")
        self.resize(760, 420)
        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setStyleSheet(f"font-family: {FONT_MONO}; font-size: 12px;")
        layout.addWidget(self.text)

    def set_lines(self, lines: list[str]) -> None:
        self.text.setPlainText("\n".join(lines))
        self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())


class CopyableTable(QTableWidget):
    """支持 Ctrl+C 与右键菜单复制的表格。"""

    def __init__(self, rows: int, columns: int, parent=None):
        super().__init__(rows, columns, parent)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    def keyPressEvent(self, event):  # noqa: N802 - Qt 命名
        if event.matches(QKeySequence.Copy):
            self.copy_selection()
            event.accept()
            return
        super().keyPressEvent(event)

    def _row_text(self, row: int) -> str:
        cells = []
        for column in range(self.columnCount()):
            item = self.item(row, column)
            cells.append(item.text() if item is not None else "")
        return "\t".join(cells)

    def _selected_rows(self) -> list[int]:
        rows = sorted({index.row() for index in self.selectedIndexes()})
        if not rows and self.currentRow() >= 0:
            rows = [self.currentRow()]
        return rows

    def copy_selection(self) -> str:
        text = "\n".join(self._row_text(row) for row in self._selected_rows())
        if text:
            QApplication.clipboard().setText(text)
        return text

    def copy_column(self, column: int) -> str:
        rows = self._selected_rows() if self.selectedIndexes() else list(range(self.rowCount()))
        values = []
        for row in rows:
            item = self.item(row, column)
            if item is not None and item.text():
                values.append(item.text())
        text = "\n".join(values)
        if text:
            QApplication.clipboard().setText(text)
        return text

    def copy_all(self) -> str:
        text = "\n".join(self._row_text(row) for row in range(self.rowCount()))
        if text:
            QApplication.clipboard().setText(text)
        return text

    def _show_context_menu(self, position) -> None:
        menu = QMenu(self)
        copy_rows = menu.addAction("复制选中行")
        copy_addr = menu.addAction("复制地址")
        copy_all = menu.addAction("复制全部")
        for action in (copy_rows, copy_addr, copy_all):
            action.setEnabled(self.rowCount() > 0)
        chosen = menu.exec_(self.viewport().mapToGlobal(position))
        if chosen == copy_rows:
            self.copy_selection()
        elif chosen == copy_addr:
            self.copy_column(1)
        elif chosen == copy_all:
            self.copy_all()


class AppListRow(QWidget):
    """应用列表行：图标 + 名称/详情 + 红绿灯状态灯。"""

    _LEVELS = {
        "运行中": "on-green",
        "启动中": "on-yellow",
        "已退出": "on-red",
        "已结束": "on-red",
        "启动失败": "on-red",
    }

    def __init__(self, name: str, detail: str, state: str, icon: QIcon | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("appRow")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(8)

        self.icon_label = QLabel()
        self.icon_label.setFixedSize(28, 28)
        if icon is not None and not icon.isNull():
            pm = icon.pixmap(28, 28)
            # 系统图标有时返回 32x32（下一个可用尺寸），固定 28x28 的标签会把右侧裁掉
            dpr = pm.devicePixelRatio() or 1.0
            target = max(1, round(28 * dpr))
            if pm.width() != target or pm.height() != target:
                pm = pm.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
            self.icon_label.setPixmap(pm)

        self.name_label = QLabel(name)
        self.name_label.setObjectName("appRowName")
        self.detail_label = QLabel(detail)
        self.detail_label.setObjectName("appRowDetail")
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)
        text_col.addWidget(self.name_label)
        text_col.addWidget(self.detail_label)

        self.led = QLabel()
        self.led.setFixedSize(12, 12)
        self.led.setObjectName("statusLed")

        layout.addWidget(self.icon_label, 0, Qt.AlignVCenter)
        layout.addLayout(text_col, 1)
        layout.addWidget(self.led, 0, Qt.AlignVCenter)
        self.set_state(state)

    def set_name(self, name: str) -> None:
        self.name_label.setText(name)

    def set_detail(self, detail: str) -> None:
        self.detail_label.setText(detail)

    def set_state(self, state: str) -> None:
        """运行中=绿灯，已退出/已结束=红灯，未启动=熄灭，启动中=黄灯。"""
        self.led.setProperty("level", self._LEVELS.get(state, "off"))
        self.led.setToolTip(state)
        style = self.led.style()
        style.unpolish(self.led)
        style.polish(self.led)
        self.led.update()


class MainDialog(QDialog):
    ACTIVITY_DEFAULT_WIDTHS = [86, 380, 60, 170, 150]
    RULE_DEFAULT_WIDTHS = [96, 300, 300]

    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        self._servers: dict[str, ProxyServer] = {}
        self._procs: dict[str, AppProcess] = {}
        self._states: dict[str, str] = {}
        self._activity: dict[str, list[dict]] = {}
        self._log_lines: list[str] = []
        self._log_dialog: LogDialog | None = None
        self._loading = False
        self._last_dir = str(Path.home())
        self._mitm = MitmManager(ca_dir())
        self._icon_provider = QFileIconProvider()
        self._bridge = EventBridge(self)
        self._bridge.event.connect(self._on_proxy_event)
        self._app = QApplication.instance()
        self._light_palette = QPalette(self._app.palette())
        self._tray: QSystemTrayIcon | None = None
        self._tray_hint_shown = False
        self._pending_fit: list[tuple[QTableWidget, list[int]]] = []

        self.setWindowTitle("URLMapper · 应用下载地址与重定向")
        self.setMinimumSize(820, 580)
        self.resize(1010, 730)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        icon = icon_path()
        if icon is not None:
            self.setWindowIcon(QIcon(str(icon)))

        self._build_ui()
        self._apply_theme()
        self._setup_tray()
        self._restore_geometry()
        self._refresh_app_list()

    # ------------------------------------------------------------------ 主题
    def _dark_palette(self) -> QPalette:
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor("#0d1117"))
        palette.setColor(QPalette.WindowText, QColor("#e6edf3"))
        palette.setColor(QPalette.Base, QColor("#0f141a"))
        palette.setColor(QPalette.AlternateBase, QColor("#121920"))
        palette.setColor(QPalette.ToolTipBase, QColor("#141a21"))
        palette.setColor(QPalette.ToolTipText, QColor("#e6edf3"))
        palette.setColor(QPalette.Text, QColor("#e6edf3"))
        palette.setColor(QPalette.Button, QColor("#1b222b"))
        palette.setColor(QPalette.ButtonText, QColor("#dbe4ee"))
        palette.setColor(QPalette.BrightText, QColor("#ff7b72"))
        palette.setColor(QPalette.Link, QColor("#4c8dff"))
        palette.setColor(QPalette.Highlight, QColor("#1f6feb"))
        palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
            palette.setColor(QPalette.Disabled, role, QColor("#5c6672"))
        palette.setColor(QPalette.PlaceholderText, QColor("#6e7681"))
        return palette

    def _apply_theme(self) -> None:
        dark = self.store.theme == "dark"
        self._app.setPalette(self._dark_palette() if dark else self._light_palette)
        self._app.setStyleSheet(DARK_QSS if dark else LIGHT_QSS)
        self._apply_title_bar(dark)
        if hasattr(self, "theme_btn"):
            self.theme_btn.setText("切换浅色主题" if dark else "切换深色主题")
        if hasattr(self, "activity_hint"):
            self.activity_hint.setStyleSheet("font-size:12px;")
        if hasattr(self, "act_table"):
            self._rebuild_activity(self._current_id())
            app = self._current_app()
            if app is not None:
                self._update_action_state(app)

    def _apply_title_bar(self, dark: bool) -> None:
        """让 Windows 标题栏跟随深色主题（失败时静默忽略）。"""
        if os.name != "nt":
            return
        try:
            import ctypes

            value = ctypes.c_int(1 if dark else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                int(self.winId()), 20, ctypes.byref(value), ctypes.sizeof(value)
            )
        except Exception:
            pass

    def _toggle_theme(self) -> None:
        self.store.theme = "light" if self.store.theme == "dark" else "dark"
        self.store.save()
        self._apply_theme()

    # ------------------------------------------------------------------ 构建界面
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 10)
        root.setSpacing(10)

        root.addWidget(self._build_header())

        vertical = QSplitter(Qt.Vertical)
        top = QSplitter(Qt.Horizontal)
        top.addWidget(self._card(self._build_left()))
        top.addWidget(self._card(self._build_panel()))
        top.setStretchFactor(0, 0)
        top.setStretchFactor(1, 1)
        top.setSizes([292, 660])
        vertical.addWidget(top)
        vertical.addWidget(self._card(self._build_activity(), (12, 10, 12, 10)))
        vertical.setStretchFactor(0, 3)
        vertical.setStretchFactor(1, 2)
        vertical.setSizes([440, 230])
        root.addWidget(vertical, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(6, 0, 6, 0)
        bottom.setSpacing(10)
        self.tray_check = QCheckBox("最小化到托盘")
        self.tray_check.setChecked(self.store.minimize_to_tray)
        self.tray_check.toggled.connect(self._on_tray_toggled)
        self.theme_btn = QPushButton("切换浅色主题")
        self.theme_btn.clicked.connect(self._toggle_theme)
        bottom.addWidget(self.tray_check)
        bottom.addWidget(self.theme_btn)
        bottom.addStretch(1)
        root.addLayout(bottom)

        self._set_panel_enabled(False)

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(6, 0, 6, 2)
        layout.setSpacing(10)

        icon_label = QLabel()
        icon_file = icon_path()
        if icon_file is not None:
            icon_label.setPixmap(QIcon(str(icon_file)).pixmap(34, 34))
        layout.addWidget(icon_label)

        name = QLabel("URLMapper")
        name.setObjectName("appTitle")
        tagline = QLabel("按应用查看下载地址并重定向")
        tagline.setObjectName("appTagline")
        version = QLabel(f"v{__version__}")
        version.setObjectName("muted")

        layout.addWidget(name)
        layout.addSpacing(2)
        layout.addWidget(tagline)
        layout.addStretch(1)
        layout.addWidget(version)
        return header

    def _card(self, content: QWidget, margins: tuple[int, int, int, int] = (12, 12, 12, 12)) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*margins)
        layout.setSpacing(8)
        layout.addWidget(content)
        return card

    def _build_left(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(8)

        title = QLabel("应用")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        self.app_list = QListWidget()
        self.app_list.setIconSize(QSize(30, 30))
        self.app_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.app_list.currentRowChanged.connect(self._on_app_changed)
        layout.addWidget(self.app_list, 1)

        buttons = QHBoxLayout()
        self.add_btn = QPushButton("添加应用…")
        self.add_btn.clicked.connect(self._add_app)
        self.remove_btn = QPushButton("移除")
        self.remove_btn.clicked.connect(self._remove_app)
        buttons.addWidget(self.add_btn)
        buttons.addWidget(self.remove_btn)
        layout.addLayout(buttons)
        return box

    def _build_panel(self) -> QWidget:
        panel = QWidget()
        self.panel = panel
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        path_row = QHBoxLayout()
        path_label = QLabel("程序")
        path_label.setFixedWidth(56)
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.browse_btn = QPushButton("浏览…")
        self.browse_btn.clicked.connect(self._browse_program)
        path_row.addWidget(path_label)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_btn)
        layout.addLayout(path_row)

        args_row = QHBoxLayout()
        args_label = QLabel("参数")
        args_label.setFixedWidth(56)
        self.args_edit = QLineEdit()
        self.args_edit.setPlaceholderText("可留空；需要时按 Windows 习惯填写，如 --threads 8")
        self.args_edit.editingFinished.connect(self._on_args_edited)
        args_row.addWidget(args_label)
        args_row.addWidget(self.args_edit, 1)
        layout.addLayout(args_row)

        rules_label = QLabel("重定向地址")
        rules_label.setObjectName("sectionTitle")
        layout.addWidget(rules_label)

        self.rule_table = QTableWidget(0, 3)
        self.rule_table.setHorizontalHeaderLabels(["启用", "原地址", "改为"])
        self.rule_table.verticalHeader().setVisible(False)
        self.rule_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rule_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.rule_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rule_table.setShowGrid(False)
        self.rule_table.setToolTip("表头分隔线可拖动调整列宽，双击分隔线按内容自适应")
        self._setup_table_header(self.rule_table, self.RULE_DEFAULT_WIDTHS, "rule_widths")
        # 「启用」列固定宽度，保证按钮文字始终完整显示
        self.rule_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.rule_table.setColumnWidth(0, 96)
        self.rule_table.cellDoubleClicked.connect(lambda _row, _col: self._edit_rule())
        layout.addWidget(self.rule_table, 1)

        rule_buttons = QHBoxLayout()
        self.add_rule_btn = QPushButton("＋ 添加…")
        self.add_rule_btn.clicked.connect(self._add_rule)
        self.edit_rule_btn = QPushButton("编辑…")
        self.edit_rule_btn.clicked.connect(self._edit_rule)
        self.del_rule_btn = QPushButton("删除")
        self.del_rule_btn.clicked.connect(self._delete_rule)
        self.import_rules_btn = QPushButton("导入配置…")
        self.import_rules_btn.setToolTip("从 JSON 文件导入规则配置")
        self.export_rules_btn = QPushButton("导出配置…")
        self.export_rules_btn.setToolTip("把当前应用的规则导出为 JSON 文件")
        self.import_rules_btn.clicked.connect(self._import_config)
        self.export_rules_btn.clicked.connect(self._export_config)
        rule_buttons.addWidget(self.add_rule_btn)
        rule_buttons.addWidget(self.edit_rule_btn)
        rule_buttons.addWidget(self.del_rule_btn)
        rule_buttons.addSpacing(6)
        rule_buttons.addWidget(self.import_rules_btn)
        rule_buttons.addWidget(self.export_rules_btn)
        rule_buttons.addStretch(1)
        layout.addLayout(rule_buttons)

        mitm_row = QHBoxLayout()
        self.mitm_check = QCheckBox("解密 HTTPS（看到完整地址，支持跨域名改写）")
        self.mitm_check.toggled.connect(self._on_mitm_toggled)
        self.cert_btn = QPushButton("管理证书…")
        self.cert_btn.clicked.connect(self._open_cert_dialog)
        mitm_row.addWidget(self.mitm_check)
        mitm_row.addWidget(self.cert_btn)
        mitm_row.addStretch(1)
        layout.addLayout(mitm_row)

        upstream_row = QHBoxLayout()
        self.upstream_check = QCheckBox("经系统代理转发")
        self.upstream_check.toggled.connect(self._on_upstream_toggled)
        self.upstream_edit = QLineEdit()
        self.upstream_edit.setPlaceholderText("127.0.0.1:7897")
        self.upstream_edit.setFixedWidth(190)
        self.upstream_edit.editingFinished.connect(self._on_upstream_edited)
        upstream_row.addWidget(self.upstream_check)
        upstream_row.addWidget(self.upstream_edit)
        upper_hint = QLabel("（目标程序原本要靠代理才能联网时勾选）")
        upper_hint.setObjectName("muted")
        upstream_row.addWidget(upper_hint)
        upstream_row.addStretch(1)
        layout.addLayout(upstream_row)

        action_row = QHBoxLayout()
        self.start_btn = QPushButton("▶ 启动应用")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start_app)
        self.stop_btn = QPushButton("■ 结束应用")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_app)
        self.status_label = QLabel("未启动")
        self.status_label.setStyleSheet("color:#666;")
        action_row.addWidget(self.start_btn)
        action_row.addWidget(self.stop_btn)
        action_row.addStretch(1)
        action_row.addWidget(self.status_label)
        layout.addLayout(action_row)
        return panel

    def _build_activity(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(4)

        head = QHBoxLayout()
        title = QLabel("活动（实时显示下载目标地址）")
        title.setObjectName("sectionTitle")
        hint = QLabel("拖动表头分隔线可单独调整列宽，双击分隔线按内容自适应；右键表头可恢复默认")
        hint.setObjectName("muted")
        hint.setStyleSheet("font-size:12px;")
        self.activity_hint = hint
        self.clear_activity_btn = QPushButton("清空")
        self.clear_activity_btn.clicked.connect(self._clear_activity)
        self.log_btn = QPushButton("日志…")
        self.log_btn.clicked.connect(self._show_log)
        head.addWidget(title)
        head.addSpacing(10)
        head.addWidget(hint)
        head.addStretch(1)
        head.addWidget(self.clear_activity_btn)
        head.addWidget(self.log_btn)
        layout.addLayout(head)

        self.act_table = CopyableTable(0, 5)
        self.act_table.setHorizontalHeaderLabels(["时间", "地址", "动作", "改写为", "状态"])
        self.act_table.verticalHeader().setVisible(False)
        self.act_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.act_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.act_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.act_table.setWordWrap(False)
        self.act_table.setShowGrid(False)
        self.act_table.setTextElideMode(Qt.ElideMiddle)
        self.act_table.setToolTip("Ctrl+C 或右键可复制；拖动表头分隔线调整列宽，双击分隔线按内容自适应")
        self._setup_table_header(self.act_table, self.ACTIVITY_DEFAULT_WIDTHS, "activity_widths")
        header = self.act_table.horizontalHeader()
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self._show_activity_header_menu)
        layout.addWidget(self.act_table, 1)
        return box

    def _setup_table_header(self, table: QTableWidget, defaults: list[int], store_key: str) -> None:
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(False)
        header.setSectionsMovable(False)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(44)
        header.setMinimumHeight(26)
        header.setToolTip("拖动列与列之间的分隔线可单独调整宽度；双击分隔线按内容自适应")
        header.sectionHandleDoubleClicked.connect(lambda index: table.resizeColumnToContents(index))
        saved = self.store.window.get(store_key)
        widths = list(defaults)
        if isinstance(saved, list) and len(saved) == len(defaults) and all(
            isinstance(value, int) and value > 20 for value in saved
        ):
            widths = saved
        else:
            self._pending_fit.append((table, list(defaults)))
        for column, width in enumerate(widths):
            table.setColumnWidth(column, width)

    @staticmethod
    def _distribute_widths(table: QTableWidget, defaults: list[int]) -> None:
        available = max(0, table.viewport().width() - 2)
        total = sum(defaults)
        if available <= 0 or total <= 0:
            return
        ratio = available / total
        for column, width in enumerate(defaults):
            table.setColumnWidth(column, max(40, int(width * ratio)))

    def _show_activity_header_menu(self, position) -> None:
        header = self.act_table.horizontalHeader()
        menu = QMenu(self)
        reset_action = menu.addAction("恢复默认列宽")
        fit_action = menu.addAction("按内容自动调整")
        spread_action = menu.addAction("平均分配列宽")
        chosen = menu.exec_(header.mapToGlobal(position))
        if chosen == reset_action:
            for column, width in enumerate(self.ACTIVITY_DEFAULT_WIDTHS):
                self.act_table.setColumnWidth(column, width)
        elif chosen == fit_action:
            self.act_table.resizeColumnsToContents()
        elif chosen == spread_action:
            width = max(60, self.act_table.viewport().width() // self.act_table.columnCount())
            for column in range(self.act_table.columnCount()):
                self.act_table.setColumnWidth(column, width)

    # ------------------------------------------------------------------ 应用列表
    def _state_of(self, app: AppEntry) -> str:
        state = self._states.get(app.id)
        if state is None:
            state = "运行中" if app.id in self._procs else "未启动"
        return state

    def _item_text(self, app: AppEntry) -> str:
        return f"{app.name}\n{app.port} · {len(app.rules)} 条规则 · {self._state_of(app)}"

    def _refresh_app_list(self) -> None:
        current = self._current_id()
        self.app_list.blockSignals(True)
        self.app_list.clear()
        for app in self.store.apps:
            item = QListWidgetItem()
            item.setData(APP_ROLE, app.id)
            item.setToolTip(self._item_text(app).replace("\n", "  "))
            icon = None
            try:
                icon = self._icon_provider.icon(QFileInfo(app.path))
            except Exception:
                pass
            item.setSizeHint(QSize(0, 58))
            self.app_list.addItem(item)
            self.app_list.setItemWidget(
                item,
                AppListRow(app.name, f"{app.port} · {len(app.rules)} 条规则", self._state_of(app), icon),
            )
        self.app_list.blockSignals(False)

        if not self.store.apps:
            self._set_panel_enabled(False)
            self._fill_panel(None)
            return
        index = 0
        if current:
            for row, app in enumerate(self.store.apps):
                if app.id == current:
                    index = row
                    break
        self.app_list.setCurrentRow(index)
        self._on_app_changed()

    def _refresh_item(self, app: AppEntry) -> None:
        for row in range(self.app_list.count()):
            item = self.app_list.item(row)
            if item and item.data(APP_ROLE) == app.id:
                state = self._state_of(app)
                item.setToolTip(self._item_text(app).replace("\n", "  "))
                widget = self.app_list.itemWidget(item)
                if isinstance(widget, AppListRow):
                    widget.set_name(app.name)
                    widget.set_detail(f"{app.port} · {len(app.rules)} 条规则")
                    widget.set_state(state)
                return

    def _selected_item(self) -> QListWidgetItem | None:
        return self.app_list.currentItem()

    def _current_id(self) -> str | None:
        item = self._selected_item()
        if item is None:
            return None
        return item.data(APP_ROLE)

    def _current_app(self) -> AppEntry | None:
        app_id = self._current_id()
        return self.store.find(app_id) if app_id else None

    def _select_app(self, app_id: str) -> None:
        for row in range(self.app_list.count()):
            item = self.app_list.item(row)
            if item and item.data(APP_ROLE) == app_id:
                self.app_list.setCurrentRow(row)
                return

    def _on_app_changed(self) -> None:
        app = self._current_app()
        self._fill_panel(app)

    def _fill_panel(self, app: AppEntry | None) -> None:
        self._loading = True
        try:
            if app is None:
                self.path_edit.clear()
                self.args_edit.clear()
                self.rule_table.setRowCount(0)
                self.mitm_check.setChecked(False)
                self.upstream_check.setChecked(False)
                self.upstream_edit.clear()
                self.upstream_edit.setEnabled(False)
                self.act_table.setRowCount(0)
                self.status_label.setText("未选择应用")
                self.status_label.setStyleSheet(self._status_style(False))
                return

            self._set_panel_enabled(True)
            self.path_edit.setText(app.path)
            self.args_edit.setText(app.args)
            self.mitm_check.setChecked(app.mitm)
            self.upstream_check.setChecked(app.use_upstream)
            self.upstream_edit.setEnabled(app.use_upstream)
            if app.upstream:
                self.upstream_edit.setText(app.upstream)

            self.rule_table.setRowCount(0)
            self.rule_table.setRowCount(len(app.rules))
            for row, rule in enumerate(app.rules):
                self.rule_table.setCellWidget(row, 0, self._make_rule_toggle(app, rule))
                self.rule_table.setItem(row, 1, QTableWidgetItem(rule.from_addr))
                self.rule_table.setItem(row, 2, QTableWidgetItem(rule.to_addr))
            self._rebuild_activity(app.id)
            self._update_action_state(app)
        finally:
            self._loading = False

    def _set_panel_enabled(self, enabled: bool) -> None:
        for widget in (
            self.path_edit,
            self.args_edit,
            self.browse_btn,
            self.rule_table,
            self.add_rule_btn,
            self.edit_rule_btn,
            self.del_rule_btn,
            self.export_rules_btn,
            self.mitm_check,
            self.cert_btn,
            self.upstream_check,
            self.upstream_edit,
            self.start_btn,
            self.stop_btn,
        ):
            widget.setEnabled(enabled)
        # 导入配置在没有任何应用时也必须可用（导入后应用列表会自动出现）
        self.import_rules_btn.setEnabled(True)
        if not enabled:
            self.status_label.setText("先在左侧添加要重定向的应用")
            self.status_label.setStyleSheet(self._status_style(False))

    def _update_action_state(self, app: AppEntry) -> None:
        running = app.id in self._procs
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        state = self._states.get(app.id) or ("运行中" if running else "未启动")
        if running:
            self.status_label.setText(f"{state} · 代理端口 {app.port}")
        else:
            self.status_label.setText(state)
        self.status_label.setStyleSheet(self._status_style(running))

    def _status_style(self, running: bool) -> str:
        if running:
            if self._is_dark():
                return (
                    "color:#2ee6a8; background:#0f2b24; border:1px solid #1d5a49;"
                    " border-radius:11px; padding:3px 12px; font-weight:600;"
                )
            return (
                "color:#047857; background:#d1fae5; border:1px solid #a7f3d0;"
                " border-radius:11px; padding:3px 12px; font-weight:600;"
            )
        return f"color:{self._muted_color()}; padding:3px 12px;"

    # ------------------------------------------------------------------ 主题色
    def _is_dark(self) -> bool:
        return self.store.theme == "dark"

    def _muted_color(self) -> str:
        return "#7d8794" if self._is_dark() else "#7b8794"

    def _ok_color(self) -> str:
        return "#3fb950" if self._is_dark() else "#1e8449"

    def _error_color(self) -> QColor:
        return QColor("#f2777a" if self._is_dark() else "#c0392b")

    def _text_color(self) -> QColor:
        return QColor("#e6edf3" if self._is_dark() else "#0f172a")

    def _accent_color(self) -> QColor:
        return QColor("#58a6ff" if self._is_dark() else "#2563eb")

    # ------------------------------------------------------------------ 添加/移除应用
    def _add_app(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择要重定向的应用", self._last_dir, "程序 (*.exe);;所有文件 (*.*)"
        )
        if not path:
            return
        self._last_dir = str(Path(path).parent)
        existing = self.store.find_by_path(path)
        if existing is not None:
            self._select_app(existing.id)
            return
        try:
            app = self.store.add_app(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "添加失败", str(exc))
            return
        upstream = detect_system_proxy()
        if upstream:
            app.use_upstream = True
            app.upstream = upstream
            self.store.save()
        self._states[app.id] = "未启动"
        self._append_log(app.id, f"已添加应用：{path}")
        self._refresh_app_list()
        self._select_app(app.id)

    def _remove_app(self) -> None:
        app = self._current_app()
        if app is None:
            return
        if app.id in self._procs:
            answer = QMessageBox.question(
                self,
                "移除应用",
                f"「{app.name}」正在运行，移除会先结束它。继续吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            self._stop_app()
        self.store.remove_app(app.id)
        self._states.pop(app.id, None)
        self._activity.pop(app.id, None)
        self._refresh_app_list()

    def _browse_program(self) -> None:
        app = self._current_app()
        if app is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "选择程序", str(Path(app.path).parent), "程序 (*.exe);;所有文件 (*.*)"
        )
        if not path:
            return
        duplicate = self.store.find_by_path(path)
        if duplicate is not None and duplicate.id != app.id:
            QMessageBox.warning(self, "重复", "这个程序已经在列表里了。")
            return
        app.path = path
        app.name = Path(path).name
        self.store.save()
        self.path_edit.setText(path)
        self._refresh_app_list()
        self._select_app(app.id)

    def _on_args_edited(self) -> None:
        if self._loading:
            return
        app = self._current_app()
        if app is None:
            return
        app.args = self.args_edit.text().strip()
        self.store.save()

    # ------------------------------------------------------------------ 规则
    def _add_rule(self) -> None:
        app = self._current_app()
        if app is None:
            return
        dialog = RuleDialog(self, mitm_enabled=app.mitm)
        if dialog.exec_() != QDialog.Accepted:
            return
        rule = dialog.result_rule()
        if rule is None:
            return
        app.rules.append(rule)
        self.store.save()
        self._fill_panel(app)
        self._refresh_item(app)

    def _edit_rule(self) -> None:
        app = self._current_app()
        if app is None:
            return
        row = self.rule_table.currentRow()
        if row < 0 or row >= len(app.rules):
            QMessageBox.information(self, "编辑", "请先选中一条规则。")
            return
        dialog = RuleDialog(self, rule=app.rules[row], mitm_enabled=app.mitm)
        if dialog.exec_() != QDialog.Accepted:
            return
        rule = dialog.result_rule()
        if rule is None:
            return
        app.rules[row] = rule
        self.store.save()
        self._fill_panel(app)
        self._refresh_item(app)

    def _delete_rule(self) -> None:
        app = self._current_app()
        if app is None:
            return
        row = self.rule_table.currentRow()
        if row < 0 or row >= len(app.rules):
            QMessageBox.information(self, "删除", "请先选中一条规则。")
            return
        del app.rules[row]
        self.store.save()
        self._fill_panel(app)
        self._refresh_item(app)

    def _make_rule_toggle(self, app: AppEntry, rule: Rule) -> QWidget:
        """规则「启用」列：亮绿色按钮表示已启用，灰色「未启用」表示停用。"""
        holder = QWidget()
        holder.setObjectName("ruleCell")
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setAlignment(Qt.AlignCenter)
        button = QPushButton("已启用" if rule.enabled else "未启用")
        button.setObjectName("ruleToggle")
        button.setCheckable(True)
        button.setChecked(rule.enabled)
        button.setFixedWidth(78)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip("点击切换启用 / 停用")
        button.toggled.connect(
            lambda checked, a=app, r=rule, b=button: self._on_rule_toggled(a, r, checked, b)
        )
        layout.addWidget(button)
        return holder

    def _on_rule_toggled(self, app: AppEntry, rule: Rule, checked: bool, button: QPushButton) -> None:
        if self._loading:
            return
        rule.enabled = bool(checked)
        button.setText("已启用" if checked else "未启用")
        self.store.save()

    def _export_config(self) -> None:
        if not self.store.apps:
            QMessageBox.information(self, "导出配置", "当前没有应用可以导出。")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出全部应用配置", "urlmapper-config.json", "JSON 文件 (*.json)"
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            Path(path).write_text(
                json.dumps(export_apps_config(self.store.apps), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"无法写入文件：\n{exc}")
            return
        QMessageBox.information(
            self, "导出成功", f"已导出全部 {len(self.store.apps)} 个应用的配置：\n{path}"
        )

    def _import_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入全部应用配置", "", "JSON 文件 (*.json);;所有文件 (*)"
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导入失败", f"无法读取配置文件：\n{exc}")
            return
        try:
            new_apps = import_apps_config(data)
        except ValueError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        answer = QMessageBox.question(
            self,
            "导入配置",
            f"将用导入的 {len(new_apps)} 个应用替换当前全部 {len(self.store.apps)} 个应用"
            "（路径、参数、开关、规则）；正在运行的应用会先被结束。是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        for app_id in list(self._procs):
            proc = self._procs.get(app_id)
            if proc is not None:
                try:
                    proc.stop_and_wait()
                except Exception:  # noqa: BLE001
                    pass
            self._force_stop(app_id, "已结束", keep_state=True)
        self.store.apps = new_apps
        self.store.save()
        self._activity.clear()
        self._states.clear()
        self._refresh_app_list()
        QMessageBox.information(self, "导入成功", f"已导入 {len(new_apps)} 个应用的配置。")

    # ------------------------------------------------------------------ 选项
    def _on_mitm_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        app = self._current_app()
        if app is None:
            return
        app.mitm = bool(checked)
        self.store.save()
        if checked:
            try:
                installed = self._mitm.installed()
            except Exception:
                installed = False
            if not installed:
                answer = QMessageBox.question(
                    self,
                    "HTTPS 解密",
                    "解密需要目标程序信任本机 CA。\n是否现在打开证书管理去安装？（不装的话，"
                    "部分程序会因证书不受信任而报错，但隧道模式不受影响）",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes,
                )
                if answer == QMessageBox.Yes:
                    self._open_cert_dialog()

    def _on_upstream_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        app = self._current_app()
        if app is None:
            return
        app.use_upstream = bool(checked)
        self.upstream_edit.setEnabled(checked)
        if checked and not self.upstream_edit.text().strip():
            detected = detect_system_proxy()
            if detected:
                self.upstream_edit.setText(detected)
                app.upstream = detected
        self.store.save()

    def _on_upstream_edited(self) -> None:
        if self._loading:
            return
        app = self._current_app()
        if app is None:
            return
        app.upstream = self.upstream_edit.text().strip()
        self.store.save()

    def _open_cert_dialog(self) -> None:
        CertDialog(self._mitm, self).exec_()

    # ------------------------------------------------------------------ 启动/结束
    def _start_app(self) -> None:
        app = self._current_app()
        if app is None:
            return
        if app.id in self._procs or app.id in self._servers:
            return
        if not os.path.isfile(app.path):
            QMessageBox.warning(self, "找不到程序", f"文件不存在：\n{app.path}")
            return
        if not port_available(app.port):
            try:
                app.port = self.store.free_port(exclude_id=app.id)
            except RuntimeError as exc:
                QMessageBox.critical(self, "端口不可用", str(exc))
                return
            self.store.save()
            self._refresh_item(app)

        mitm = None
        cert_path = None
        if app.mitm:
            self._mitm.enabled = True
            cert_path = str(self._mitm.cert_path)
            try:
                installed = self._mitm.installed()
            except Exception:
                installed = False
            if not installed:
                QMessageBox.information(
                    self,
                    "HTTPS 解密未安装证书",
                    "已开启 HTTPS 解密，但 URLMapper CA 还没安装到 Windows 证书库。\n"
                    "部分程序会因证书不受信任而下载失败；可点「管理证书…」安装后再试。",
                )
            mitm = self._mitm

        upstream = app.upstream.strip() if app.use_upstream else ""
        if app.use_upstream and not upstream:
            QMessageBox.warning(self, "上游代理", "勾选了「经系统代理转发」但地址为空，本次将直连。")
            upstream = ""

        server = ProxyServer(
            app.port,
            lambda app=app: list(app.rules),
            self._make_event_handler(app.id),
            mitm=mitm,
            upstream=upstream,
        )
        try:
            server.start()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "代理启动失败", str(exc))
            return
        self._servers[app.id] = server

        env = proxy_environment(app.port, cert_path)
        proc = AppProcess(app.path, app.args, env, parent=self)
        proc.output.connect(lambda text, aid=app.id: self._append_log(aid, text))
        proc.finished.connect(lambda code, message, aid=app.id: self._on_proc_finished(aid, code, message))
        proc.started.connect(lambda aid=app.id: self._on_proc_started(aid))
        self._procs[app.id] = proc
        self._states[app.id] = "启动中"
        self._append_log(app.id, f"代理已启动：127.0.0.1:{app.port}；启动 {app.path}")
        self._refresh_item(app)
        self._update_action_state(app)
        proc.start()
        QTimer.singleShot(5000, lambda aid=app.id: self._verify_started(aid))

    def _verify_started(self, app_id: str) -> None:
        app = self.store.find(app_id)
        proc = self._procs.get(app_id)
        if app is None or proc is None:
            return
        if self._states.get(app_id) == "启动中" and not proc.running():
            message = "程序启动失败，请确认路径和权限。"
            self._append_log(app_id, message)
            QMessageBox.warning(self, "启动失败", message)
            self._force_stop(app_id, "启动失败")

    def _on_proc_started(self, app_id: str) -> None:
        app = self.store.find(app_id)
        self._states[app_id] = "运行中"
        if app is not None:
            self._refresh_item(app)
            if self._current_id() == app_id:
                self._update_action_state(app)
        self._append_log(app_id, "程序已启动")

    def _on_proc_finished(self, app_id: str, code: int, message: str) -> None:
        app = self.store.find(app_id)
        self._append_log(app_id, f"程序退出：{message}")
        self._states[app_id] = "已退出"
        self._force_stop(app_id, "已退出", keep_state=True)
        if app is not None:
            self._refresh_item(app)
            if self._current_id() == app_id:
                self._update_action_state(app)

    def _stop_app(self) -> None:
        app = self._current_app()
        if app is None:
            return
        proc = self._procs.get(app.id)
        if proc is not None:
            self._append_log(app.id, "正在结束程序…")
            proc.stop()
            QTimer.singleShot(3000, lambda aid=app.id: self._force_stop(aid, "已结束"))
        else:
            self._force_stop(app.id, "未启动")

    def _force_stop(self, app_id: str, state: str, keep_state: bool = False) -> None:
        server = self._servers.pop(app_id, None)
        if server is not None:
            try:
                server.stop()
            except Exception:
                pass
        proc = self._procs.pop(app_id, None)
        if proc is not None:
            try:
                proc.deleteLater()
            except Exception:
                pass
        if not keep_state:
            self._states[app_id] = state
        app = self.store.find(app_id)
        if app is not None:
            self._refresh_item(app)
            if self._current_id() == app_id:
                self._update_action_state(app)

    # ------------------------------------------------------------------ 事件
    def _make_event_handler(self, app_id: str):
        def handler(event: dict) -> None:
            payload = dict(event)
            payload["app"] = app_id
            self._bridge.event.emit(payload)

        return handler

    def _on_proxy_event(self, event: dict) -> None:
        kind = event.get("kind")
        if kind == "log":
            self._append_log(event.get("app"), f"[代理] {event.get('msg', '')}")
            return
        if kind != "traffic":
            return
        app_id = event.get("app")
        if not app_id:
            return
        buffer = self._activity.setdefault(app_id, [])
        eid = event.get("id")
        replaced = False
        for index, old in enumerate(buffer):
            if old.get("id") == eid:
                buffer[index] = event
                replaced = True
                break
        if not replaced:
            buffer.insert(0, event)
            del buffer[ACTIVITY_LIMIT:]
        if app_id != self._current_id():
            return
        if replaced:
            row = self._find_activity_row(eid)
            if row >= 0:
                self._set_activity_row(row, event)
        else:
            self._insert_activity_row(event)

    # ------------------------------------------------------------------ 活动表
    def _activity_values(self, event: dict) -> list[str]:
        status = event.get("status") or ""
        byte_count = int(event.get("bytes") or 0)
        if event.get("phase") == "end":
            if event.get("error"):
                note = event.get("note") or status or "失败"
                status = f"失败：{note}"
            elif byte_count:
                status = f"{status} · {human_size(byte_count)}"
        elif byte_count:
            status = f"{status} · {human_size(byte_count)}"
        return [
            str(event.get("time") or ""),
            str(event.get("addr") or ""),
            str(event.get("action") or ""),
            str(event.get("target") or "—"),
            status,
        ]

    def _insert_activity_row(self, event: dict) -> None:
        self.act_table.insertRow(0)
        self._set_activity_row(0, event)
        while self.act_table.rowCount() > ACTIVITY_LIMIT:
            self.act_table.removeRow(self.act_table.rowCount() - 1)

    def _set_activity_row(self, row: int, event: dict) -> None:
        values = self._activity_values(event)
        for column, value in enumerate(values):
            item = self.act_table.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.act_table.setItem(row, column, item)
            item.setText(value)
            item.setData(Qt.UserRole, event.get("id"))
            if column in (1, 3) and value:
                item.setToolTip(value)
        error = bool(event.get("error"))
        for column in range(5):
            item = self.act_table.item(row, column)
            if item is None:
                continue
            if error:
                item.setForeground(self._error_color())
            elif event.get("action") == "改写" and column in (2, 3):
                item.setForeground(self._accent_color())
            else:
                item.setForeground(self._text_color())
        if error:
            status_item = self.act_table.item(row, 4)
            if status_item is not None:
                status_item.setToolTip(str(event.get("note") or ""))

    def _find_activity_row(self, eid: str) -> int:
        for row in range(self.act_table.rowCount()):
            item = self.act_table.item(row, 0)
            if item is not None and item.data(Qt.UserRole) == eid:
                return row
        return -1

    def _rebuild_activity(self, app_id: str) -> None:
        self.act_table.setRowCount(0)
        buffer = self._activity.get(app_id, [])
        for event in reversed(buffer):
            self._insert_activity_row(event)
        if self.act_table.rowCount() == 0:
            self.act_table.setRowCount(0)

    def _clear_activity(self) -> None:
        app_id = self._current_id()
        if app_id:
            self._activity[app_id] = []
        self.act_table.setRowCount(0)

    # ------------------------------------------------------------------ 日志
    def _append_log(self, app_id: str | None, text: str) -> None:
        prefix = time.strftime("%H:%M:%S")
        for line in str(text).splitlines():
            line = line.rstrip()
            if not line:
                continue
            self._log_lines.append(f"{prefix}  {line}")
        del self._log_lines[:-1000]
        if self._log_dialog is not None:
            self._log_dialog.set_lines(self._log_lines)

    def _show_log(self) -> None:
        if self._log_dialog is None:
            self._log_dialog = LogDialog(self)
        self._log_dialog.set_lines(self._log_lines)
        self._log_dialog.show()
        self._log_dialog.raise_()
        self._log_dialog.activateWindow()

    # ------------------------------------------------------------------ 窗口
    def _restore_geometry(self) -> None:
        try:
            window = self.store.window
            if all(key in window for key in ("x", "y", "width", "height")):
                self.setGeometry(int(window["x"]), int(window["y"]), int(window["width"]), int(window["height"]))
            if window.get("maximized"):
                self.showMaximized()
        except Exception:
            pass

    # ------------------------------------------------------------------ 托盘
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_check.setChecked(False)
            self.tray_check.setEnabled(False)
            self.tray_check.setToolTip("当前系统没有可用的通知区域")
            return
        icon_file = icon_path()
        icon = QIcon(str(icon_file)) if icon_file else self.style().standardIcon(QStyle.SP_ComputerIcon)
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip("URLMapper · 应用下载地址与重定向")
        menu = QMenu(self)
        show_action = menu.addAction("显示主窗口")
        show_action.triggered.connect(self._restore_from_tray)
        quit_action = menu.addAction("退出 URLMapper")
        quit_action.triggered.connect(self._quit_from_tray)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        self._tray = tray

    def _on_tray_toggled(self, checked: bool) -> None:
        self.store.minimize_to_tray = bool(checked)
        self.store.save()
        if not checked and self._tray is not None:
            self._tray.hide()
        if checked and self._tray is not None:
            self._tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._restore_from_tray()

    def _hide_to_tray(self) -> None:
        if self._tray is None or not self.store.minimize_to_tray:
            return
        self.hide()
        self._tray.show()
        if not self._tray_hint_shown:
            self._tray.showMessage(
                "URLMapper",
                "已最小化到托盘，双击图标或右键「显示主窗口」可恢复。",
                QSystemTrayIcon.Information,
                2500,
            )
            self._tray_hint_shown = True

    def _restore_from_tray(self) -> None:
        if self._tray is not None:
            self._tray.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_from_tray(self) -> None:
        self._restore_from_tray()
        self.close()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if (
            event.type() == QEvent.WindowStateChange
            and self.isMinimized()
            and self.store.minimize_to_tray
            and self._tray is not None
        ):
            QTimer.singleShot(0, self._hide_to_tray)
        super().changeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().showEvent(event)
        if self._pending_fit:
            pending = list(self._pending_fit)
            self._pending_fit.clear()
            for table, defaults in pending:
                self._distribute_widths(table, defaults)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        running = [app_id for app_id, proc in self._procs.items() if proc.running()]
        if running:
            answer = QMessageBox.question(
                self,
                "退出",
                f"还有 {len(running)} 个应用在运行，关闭会结束它们。确定退出吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        for proc in list(self._procs.values()):
            try:
                proc.stop()
            except Exception:
                pass
        for server in list(self._servers.values()):
            try:
                server.stop()
            except Exception:
                pass
        self._procs.clear()
        self._servers.clear()
        if self._tray is not None:
            self._tray.hide()
        try:
            self.store.window = {
                "x": self.x(),
                "y": self.y(),
                "width": self.width(),
                "height": self.height(),
                "maximized": self.isMaximized(),
                "activity_widths": [self.act_table.columnWidth(i) for i in range(self.act_table.columnCount())],
                "rule_widths": [self.rule_table.columnWidth(i) for i in range(self.rule_table.columnCount())],
            }
            self.store.save()
        except Exception:
            pass
        event.accept()
