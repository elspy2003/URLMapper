"""资源路径：兼容源码运行与 PyInstaller 单文件打包。"""

from __future__ import annotations

import sys
from pathlib import Path


def base_dir() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parents[1]


def icon_path() -> Path | None:
    path = base_dir() / "assets" / "icon.ico"
    return path if path.exists() else None
