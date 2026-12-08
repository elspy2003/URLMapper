"""添加/编辑一条重定向规则。"""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from ..rules import Rule


class RuleDialog(QDialog):
    def __init__(self, parent=None, rule: Rule | None = None, mitm_enabled: bool = False):
        super().__init__(parent)
        self.setWindowTitle("编辑重定向" if rule else "添加重定向")
        self.setMinimumWidth(600)
        self.setMinimumHeight(300)
        self._mitm_enabled = mitm_enabled
        self._enabled = rule.enabled if rule else True
        self._result: Rule | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setLabelAlignment(form.labelAlignment())
        self.from_edit = QLineEdit(rule.from_addr if rule else "")
        self.from_edit.setPlaceholderText("https://cas-bridge.xethub.hf.co  或  cas-bridge.xethub.hf.co")
        self.to_edit = QLineEdit(rule.to_addr if rule else "")
        self.to_edit.setPlaceholderText("https://cas-bridge_2.xethub.hf.co  或  cas-bridge_2.xethub.hf.co")
        form.addRow("原地址", self.from_edit)
        form.addRow("改为", self.to_edit)
        layout.addLayout(form)

        self.ignore_cert = QCheckBox("忽略目标证书错误（目标使用自签名证书时勾选，仅解密模式生效）")
        self.ignore_cert.setChecked(bool(rule.ignore_upstream_cert) if rule else False)
        layout.addWidget(self.ignore_cert)

        self.send_host = QCheckBox("向目标发送目标主机名（改写 Host 头，镜像站通常需要）")
        self.send_host.setChecked(bool(rule.send_target_host) if rule else False)
        layout.addWidget(self.send_host)

        hint = QLabel(
            "地址可只填主机名，原地址支持 * 通配（如 *.xethub.hf.co）或 re: 正则；"
            "带路径的规则只在开启「解密 HTTPS」后才会命中。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#666;")
        layout.addWidget(hint)

        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color:#c0392b;")
        layout.addWidget(self.error)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("确定")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.from_edit.setFocus()

    def _on_accept(self) -> None:
        rule = Rule(
            from_addr=self.from_edit.text().strip(),
            to_addr=self.to_edit.text().strip(),
            enabled=self._enabled,
            ignore_upstream_cert=self.ignore_cert.isChecked(),
            send_target_host=self.send_host.isChecked(),
        )
        problem = rule.problem()
        if problem:
            self.error.setText(problem)
            return
        self._result = rule
        self.accept()

    def result_rule(self) -> Rule | None:
        return self._result
