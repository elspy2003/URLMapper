"""生成界面截图（开发辅助）：使用示例数据渲染主对话框与规则对话框。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from urlmapper.config import Store  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402
from urlmapper.ui.main_dialog import MainDialog  # noqa: E402
from urlmapper.ui.rule_dialog import RuleDialog  # noqa: E402

OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "shots"


def demo_events(app_id: str) -> list[dict]:
    return [
        {
            "kind": "traffic",
            "app": app_id,
            "id": "e1",
            "phase": "end",
            "time": "22:58:03",
            "addr": "https://cas-bridge.xethub.hf.co:443",
            "action": "改写",
            "target": "cas-bridge_2.xethub.hf.co:443",
            "status": "完成",
            "bytes": 0,
        },
        {
            "kind": "traffic",
            "app": app_id,
            "id": "e2",
            "phase": "end",
            "time": "22:58:01",
            "addr": "https://hf-mirror.com/api/models?limit=10",
            "action": "直达",
            "target": "",
            "status": "200",
            "bytes": 18432,
        },
        {
            "kind": "traffic",
            "app": app_id,
            "id": "e3",
            "phase": "start",
            "time": "22:57:58",
            "addr": "https://cas-bridge.xethub.hf.co/v1/reconstructions/abc",
            "action": "改写",
            "target": "cas-bridge_2.xethub.hf.co:443",
            "status": "连接中",
            "bytes": 0,
        },
        {
            "kind": "traffic",
            "app": app_id,
            "id": "e4",
            "phase": "end",
            "time": "22:57:41",
            "addr": "http://example.com/file.zip",
            "action": "直达",
            "target": "",
            "status": "200",
            "bytes": 1048576,
        },
    ]


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="urlmapper-shot-")
    os.environ["URLMAPPER_DATA_DIR"] = tmp
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    store = Store()
    first = store.add_app(r"C:\Windows\System32\notepad.exe")
    first.name = "下载器.exe"
    first.rules.append(
        Rule(from_addr="https://cas-bridge.xethub.hf.co", to_addr="https://cas-bridge_2.xethub.hf.co")
    )
    first.rules.append(Rule(from_addr="*.hf.co", to_addr="127.0.0.1:9000"))
    second = store.add_app(sys.executable)
    second.name = "HF Downloader.exe"
    store.save()

    dialog = MainDialog(store)
    dialog.resize(980, 700)
    dialog.show()
    app.processEvents()
    QTest.qWait(300)
    app.processEvents()

    dialog.app_list.setCurrentRow(0)
    app.processEvents()
    for event in demo_events(first.id):
        dialog._on_proxy_event(event)
    app.processEvents()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dialog.grab().save(str(OUT_DIR / "ui-main.png"))
    print("saved", OUT_DIR / "ui-main.png")

    dialog._toggle_theme()
    app.processEvents()
    QTest.qWait(300)
    app.processEvents()
    dialog.grab().save(str(OUT_DIR / "ui-main-dark.png"))
    print("saved", OUT_DIR / "ui-main-dark.png")
    dialog._toggle_theme()
    app.processEvents()

    rule_dialog = RuleDialog(
        dialog,
        rule=Rule(
            from_addr="https://cas-bridge.xethub.hf.co",
            to_addr="https://cas-bridge_2.xethub.hf.co",
        ),
    )
    rule_dialog.show()
    app.processEvents()
    rule_dialog.grab().save(str(OUT_DIR / "ui-rule-dialog.png"))
    print("saved", OUT_DIR / "ui-rule-dialog.png")


if __name__ == "__main__":
    main()
