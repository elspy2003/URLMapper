"""向指定数据目录写入演示配置，用于截图与演示（不会影响真实配置）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from urlmapper.config import Store  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402


def main() -> None:
    data_dir = Path(sys.argv[1])
    theme = sys.argv[2] if len(sys.argv) > 2 else "light"
    os.environ["URLMAPPER_DATA_DIR"] = str(data_dir)

    store = Store()
    store.apps.clear()
    store.theme = theme
    store.minimize_to_tray = False
    store.window = {}

    first = store.add_app(r"C:\Windows\System32\notepad.exe")
    first.name = "下载器.exe"
    first.mitm = False
    first.rules.append(
        Rule(from_addr="https://cas-bridge.xethub.hf.co", to_addr="https://cas-bridge_2.xethub.hf.co")
    )
    first.rules.append(Rule(from_addr="*.hf.co", to_addr="127.0.0.1:9000"))

    second = store.add_app(sys.executable)
    second.name = "HF Downloader.exe"
    store.save()
    print("seeded", data_dir, theme)


if __name__ == "__main__":
    main()
