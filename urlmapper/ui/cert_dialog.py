"""本机 CA 的管理对话框：安装、卸载、导出。"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..mitm import MitmManager


class CertDialog(QDialog):
    def __init__(self, mitm: MitmManager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("HTTPS 解密证书")
        self.setMinimumWidth(620)
        self.mitm = mitm

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        intro = QLabel(
            "开启「解密 HTTPS」后，代理会用下面这张本机 CA 现场签发各网站的证书，"
            "从而看到完整下载地址，也能把请求改到任意域名/IP。\n"
            "只有信任这张 CA 的程序才会接受解密后的连接；不安装时，解密对它们会失败，"
            "但隧道模式不受影响。"
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        self.subject_edit = QLineEdit(mitm.subject())
        self.subject_edit.setReadOnly(True)
        self.sha1_edit = QLineEdit(mitm.thumbprint())
        self.sha1_edit.setReadOnly(True)
        self.sha256_edit = QLineEdit(mitm.sha256_fingerprint())
        self.sha256_edit.setReadOnly(True)
        self.path_edit = QLineEdit(str(mitm.cert_path))
        self.path_edit.setReadOnly(True)
        self.status_label = QLabel("")
        form.addRow("证书名称", self.subject_edit)
        form.addRow("SHA-1 指纹", self.sha1_edit)
        form.addRow("SHA-256", self.sha256_edit)
        form.addRow("证书文件", self.path_edit)
        form.addRow("安装状态", self.status_label)
        layout.addLayout(form)

        note = QLabel(
            "安装只写入「当前用户」证书库，不需要管理员权限；Windows 可能弹一次安全警告，点『是』即可。"
            "不想用了随时可以在这里卸载。"
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#666;")
        layout.addWidget(note)

        buttons_row = QHBoxLayout()
        self.install_btn = QPushButton("安装到 Windows 证书库")
        self.uninstall_btn = QPushButton("卸载")
        self.export_btn = QPushButton("导出 .pem…")
        self.open_dir_btn = QPushButton("打开所在目录")
        buttons_row.addWidget(self.install_btn)
        buttons_row.addWidget(self.uninstall_btn)
        buttons_row.addWidget(self.export_btn)
        buttons_row.addWidget(self.open_dir_btn)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row)

        close_box = QDialogButtonBox(QDialogButtonBox.Close)
        close_box.button(QDialogButtonBox.Close).setText("关闭")
        close_box.rejected.connect(self.reject)
        layout.addWidget(close_box)

        self.install_btn.clicked.connect(self._install)
        self.uninstall_btn.clicked.connect(self._uninstall)
        self.export_btn.clicked.connect(self._export)
        self.open_dir_btn.clicked.connect(self._open_dir)

        self._refresh()

    def _refresh(self) -> None:
        installed = False
        try:
            installed = self.mitm.installed()
        except Exception:
            installed = False
        if installed:
            self.status_label.setText("已安装（当前用户）")
            self.status_label.setStyleSheet("color:#1e8449;")
        else:
            self.status_label.setText("未安装")
            self.status_label.setStyleSheet("color:#b9770e;")
        self.install_btn.setEnabled(not installed)
        self.uninstall_btn.setEnabled(installed)

    def _install(self) -> None:
        try:
            ok, output = self.mitm.install()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "安装失败", str(exc))
            return
        self._refresh()
        if ok and self.mitm.installed():
            QMessageBox.information(self, "安装完成", "证书已安装到当前用户证书库，现在可以开启 HTTPS 解密。")
        elif ok:
            QMessageBox.warning(self, "结果未知", f"certutil 已执行，但没确认到证书：\n{output[:800]}")
        else:
            QMessageBox.warning(self, "未安装", f"安装没有成功：\n{output[:800]}")

    def _uninstall(self) -> None:
        try:
            ok, output = self.mitm.uninstall()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "卸载失败", str(exc))
            return
        self._refresh()
        if ok:
            QMessageBox.information(self, "已卸载", "证书已从当前用户证书库移除。")
        else:
            QMessageBox.warning(self, "卸载失败", output[:800])

    def _export(self) -> None:
        default = str(Path.home() / "Desktop" / "URLMapper-CA.pem")
        path, _ = QFileDialog.getSaveFileName(self, "导出 CA 证书", default, "PEM 证书 (*.pem *.crt);;所有文件 (*.*)")
        if not path:
            return
        try:
            self.mitm.export_to(Path(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "已导出", f"已保存到：\n{path}")

    def _open_dir(self) -> None:
        try:
            os.startfile(str(self.mitm.dir))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "无法打开目录", str(exc))
