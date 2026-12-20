"""无头 GUI 冒烟测试：主窗口能创建、应用能加载、活动表能渲染。"""

import os
import json
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QPushButton  # noqa: E402

from urlmapper.config import Store  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402
from urlmapper.ui.main_dialog import MainDialog  # noqa: E402


class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name) / "config.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty_state(self):
        dialog = MainDialog(self.store)
        try:
            self.assertEqual(dialog.app_list.count(), 0)
            self.assertFalse(dialog.start_btn.isEnabled())
            # 空列表时「导入配置…」仍可用，「导出配置…」无可导出内容而禁用
            self.assertTrue(dialog.import_rules_btn.isEnabled())
            self.assertFalse(dialog.export_rules_btn.isEnabled())
        finally:
            dialog.close()

    def test_import_config_works_from_empty_list(self):
        from unittest.mock import patch

        from PyQt5.QtWidgets import QFileDialog, QMessageBox

        from urlmapper.config import AppEntry, export_apps_config

        payload = export_apps_config(
            [
                AppEntry(id="e1", name="msedge.exe", path=r"C:\Edge\msedge.exe", port=8900),
                AppEntry(id="e2", name="demo.exe", path=r"D:\demo.exe", port=8901),
            ]
        )
        path = Path(self._tmp.name) / "import.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        dialog = MainDialog(self.store)
        try:
            self.assertEqual(dialog.app_list.count(), 0)
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), patch.object(
                QMessageBox, "question", return_value=QMessageBox.Yes
            ), patch.object(QMessageBox, "information", return_value=None):
                dialog._import_config()
            self.assertEqual(dialog.app_list.count(), 2)
            self.assertEqual([a.name for a in self.store.apps], ["msedge.exe", "demo.exe"])
            self.assertEqual(dialog.path_edit.text(), r"C:\Edge\msedge.exe")
            self.assertTrue(dialog.export_rules_btn.isEnabled())
            self.assertTrue(dialog.start_btn.isEnabled())
        finally:
            dialog.close()

    def test_app_entry_rendering(self):
        app = self.store.add_app(str(Path(__file__).resolve()))
        app.rules.append(Rule(from_addr="cas-bridge.xethub.hf.co", to_addr="cas-bridge_2.xethub.hf.co"))
        self.store.save()

        dialog = MainDialog(self.store)
        try:
            self.assertEqual(dialog.app_list.count(), 1)
            self.assertEqual(dialog.rule_table.rowCount(), 1)
            self.assertEqual(dialog.rule_table.item(0, 1).text(), "cas-bridge.xethub.hf.co")
            widget = dialog.app_list.itemWidget(dialog.app_list.item(0))
            self.assertIn("1 条规则", widget.detail_label.text())
        finally:
            dialog.close()

    def test_activity_rendering(self):
        app = self.store.add_app(str(Path(__file__).resolve()))
        self.store.save()
        dialog = MainDialog(self.store)
        try:
            dialog._on_proxy_event(
                {
                    "kind": "traffic",
                    "app": app.id,
                    "id": "abc",
                    "phase": "start",
                    "time": "10:00:00",
                    "addr": "https://cas-bridge.xethub.hf.co/m/a",
                    "action": "改写",
                    "target": "cas-bridge_2.xethub.hf.co:443",
                    "status": "连接中",
                }
            )
            self.assertEqual(dialog.act_table.rowCount(), 1)
            dialog._on_proxy_event(
                {
                    "kind": "traffic",
                    "app": app.id,
                    "id": "abc",
                    "phase": "end",
                    "time": "10:00:00",
                    "addr": "https://cas-bridge.xethub.hf.co/m/a",
                    "action": "改写",
                    "target": "cas-bridge_2.xethub.hf.co:443",
                    "status": "200",
                    "bytes": 2048,
                }
            )
            self.assertEqual(dialog.act_table.rowCount(), 1)
            self.assertIn("200", dialog.act_table.item(0, 4).text())
        finally:
            dialog.close()

    def test_theme_toggle_persists(self):
        dialog = MainDialog(self.store)
        try:
            self.assertEqual(self.store.theme, "dark")
            dialog._toggle_theme()
            self.assertEqual(self.store.theme, "light")
            self.assertIn("深色", dialog.theme_btn.text())
            dialog._toggle_theme()
            self.assertEqual(self.store.theme, "dark")
        finally:
            dialog.close()
        self.assertEqual(Store(Path(self._tmp.name) / "config.json").theme, "dark")

    def test_copy_activity_row(self):
        app = self.store.add_app(str(Path(__file__).resolve()))
        self.store.save()
        dialog = MainDialog(self.store)
        try:
            dialog._on_proxy_event(
                {
                    "kind": "traffic",
                    "app": app.id,
                    "id": "copy-me",
                    "phase": "end",
                    "time": "10:00:00",
                    "addr": "https://cas-bridge.xethub.hf.co/v1/a.bin",
                    "action": "改写",
                    "target": "cas-bridge_2.xethub.hf.co:443",
                    "status": "200",
                    "bytes": 1024,
                }
            )
            dialog.act_table.selectRow(0)
            text = dialog.act_table.copy_selection()
            self.assertIn("cas-bridge_2.xethub.hf.co", text)
            self.assertEqual(QApplication.clipboard().text(), text)
        finally:
            dialog.close()

    def test_activity_widths_persist(self):
        dialog = MainDialog(self.store)
        dialog.act_table.setColumnWidth(1, 321)
        dialog.close()
        reloaded = Store(Path(self._tmp.name) / "config.json")
        self.assertEqual(reloaded.window.get("activity_widths", [])[1], 321)

    def test_all_headers_interactive(self):
        from PyQt5.QtWidgets import QHeaderView

        dialog = MainDialog(self.store)
        try:
            header = dialog.act_table.horizontalHeader()
            for column in range(dialog.act_table.columnCount()):
                self.assertEqual(header.sectionResizeMode(column), QHeaderView.Interactive)
            header.resizeSection(0, 180)
            self.assertEqual(dialog.act_table.columnWidth(0), 180)
            self.assertGreaterEqual(header.minimumSectionSize(), 40)

            rule_header = dialog.rule_table.horizontalHeader()
            self.assertEqual(rule_header.sectionResizeMode(0), QHeaderView.Fixed)
            self.assertEqual(dialog.rule_table.columnWidth(0), 96)
            for column in range(1, dialog.rule_table.columnCount()):
                self.assertEqual(rule_header.sectionResizeMode(column), QHeaderView.Interactive)
        finally:
            dialog.close()

    def test_rule_toggle_button(self):
        app = self.store.add_app(str(Path(__file__).resolve()))
        app.rules.append(Rule(from_addr="https://a.test", to_addr="https://b.test"))
        self.store.save()
        dialog = MainDialog(self.store)
        try:
            holder = dialog.rule_table.cellWidget(0, 0)
            self.assertIsNotNone(holder)
            button = holder.findChild(QPushButton)
            self.assertIsNotNone(button)
            from PyQt5.QtWidgets import QHeaderView

            self.assertEqual(dialog.rule_table.horizontalHeader().sectionResizeMode(0), QHeaderView.Fixed)
            self.assertEqual(dialog.rule_table.columnWidth(0), 96)
            self.assertGreaterEqual(dialog.rule_table.columnWidth(0), button.width() + 12)
            self.assertTrue(button.isChecked())
            self.assertEqual(button.text(), "已启用")

            button.click()
            self.assertFalse(button.isChecked())
            self.assertEqual(button.text(), "未启用")
            self.assertFalse(app.rules[0].enabled)
            self.assertFalse(Store(Path(self._tmp.name) / "config.json").apps[0].rules[0].enabled)

            button.click()
            self.assertTrue(button.isChecked())
            self.assertEqual(button.text(), "已启用")
            self.assertTrue(Store(Path(self._tmp.name) / "config.json").apps[0].rules[0].enabled)
        finally:
            dialog.close()

    def test_selecting_second_app_updates_path_and_rules(self):
        first = self.store.add_app(r"C:\fake\strata-desktop.exe")
        first.rules.append(Rule(from_addr="https://huggingface.co", to_addr="https://hf-mirror.com"))
        second = self.store.add_app(r"C:\fake\msedge.exe")
        second.rules.append(Rule(from_addr="https://github.com", to_addr="https://gh-proxy.org/https://github.com"))
        self.store.save()
        dialog = MainDialog(self.store)
        try:
            dialog.app_list.setCurrentRow(1)
            self.app.processEvents()
            self.assertEqual(dialog.path_edit.text(), r"C:\fake\msedge.exe")
            self.assertEqual(dialog.rule_table.item(0, 1).text(), "https://github.com")
            self.assertEqual(dialog._current_app().id, second.id)

            dialog.app_list.setCurrentRow(0)
            self.app.processEvents()
            self.assertEqual(dialog.path_edit.text(), r"C:\fake\strata-desktop.exe")
            self.assertEqual(dialog.rule_table.item(0, 1).text(), "https://huggingface.co")
        finally:
            dialog.close()

    def test_duplicate_ids_in_config_do_not_break_selection(self):
        (Path(self._tmp.name) / "config.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "apps": [
                        {"id": "dup", "name": "strata-desktop.exe", "path": r"D:\Strata\strata-desktop.exe", "port": 8899},
                        {"id": "dup", "name": "msedge.exe", "path": r"C:\Edge\msedge.exe", "port": 8900},
                    ],
                }
            ),
            encoding="utf-8",
        )
        store = Store(Path(self._tmp.name) / "config.json")
        dialog = MainDialog(store)
        try:
            dialog.app_list.setCurrentRow(1)
            self.app.processEvents()
            self.assertEqual(dialog.path_edit.text(), r"C:\Edge\msedge.exe")
            self.assertEqual(dialog._current_app().name, "msedge.exe")
        finally:
            dialog.close()

    def test_export_import_all_apps_handlers(self):
        from unittest.mock import patch

        from PyQt5.QtWidgets import QFileDialog, QMessageBox

        first = self.store.add_app(r"C:\fake\strata-desktop.exe")
        first.args = "--threads 8"
        first.mitm = True
        first.rules.append(Rule(from_addr="https://github.com/", to_addr="https://gh-proxy.org/https://github.com/", send_target_host=True))
        second = self.store.add_app(r"C:\fake\msedge.exe")
        second.rules.append(Rule(from_addr="https://huggingface.co", to_addr="https://hf-mirror.com"))
        self.store.theme = "dark"
        self.store.save()
        dialog = MainDialog(self.store)
        try:
            path = Path(self._tmp.name) / "all.json"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), patch.object(
                QMessageBox, "information", return_value=None
            ):
                dialog._export_config()
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(data["apps"]), 2)
            self.assertNotIn("theme", data)

            # 打乱当前配置：只剩一个应用且路径被改掉
            self.store.apps = [self.store.apps[0]]
            self.store.apps[0].path = r"C:\changed.exe"
            self.store.save()
            dialog._refresh_app_list()
            self.assertEqual(dialog.app_list.count(), 1)

            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), patch.object(
                QMessageBox, "question", return_value=QMessageBox.Yes
            ), patch.object(QMessageBox, "information", return_value=None):
                dialog._import_config()
            self.assertEqual(dialog.app_list.count(), 2)
            self.assertEqual([a.path for a in self.store.apps], [r"C:\fake\strata-desktop.exe", r"C:\fake\msedge.exe"])
            self.assertEqual(self.store.theme, "dark")  # 界面设置不受影响
            self.assertEqual(dialog.path_edit.text(), r"C:\fake\strata-desktop.exe")
        finally:
            dialog.close()

    def test_app_status_traffic_light(self):
        app = self.store.add_app(r"C:\fake\demo.exe")
        dialog = MainDialog(self.store)
        try:
            widget = dialog.app_list.itemWidget(dialog.app_list.item(0))
            self.assertIsNotNone(widget)
            pixmap = widget.icon_label.pixmap()
            if pixmap is not None:
                self.assertLessEqual(pixmap.width() / pixmap.devicePixelRatio(), 28.01)
            self.assertEqual(widget.led.property("level"), "off")
            self.assertEqual(widget.led.toolTip(), "未启动")

            dialog._states[app.id] = "运行中"
            dialog._refresh_item(app)
            self.assertEqual(widget.led.property("level"), "on-green")
            self.assertEqual(widget.led.toolTip(), "运行中")

            dialog._states[app.id] = "已退出"
            dialog._refresh_item(app)
            self.assertEqual(widget.led.property("level"), "on-red")
            self.assertEqual(widget.led.toolTip(), "已退出")

            dialog._states[app.id] = "启动中"
            dialog._refresh_item(app)
            self.assertEqual(widget.led.property("level"), "on-yellow")

            dialog._states[app.id] = "未启动"
            dialog._refresh_item(app)
            self.assertEqual(widget.led.property("level"), "off")
        finally:
            dialog.close()


if __name__ == "__main__":
    unittest.main()
