"""无头 GUI 冒烟测试：主窗口能创建、应用能加载、活动表能渲染。"""

import os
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
            self.assertIn("1 条规则", dialog.app_list.item(0).text())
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


if __name__ == "__main__":
    unittest.main()
