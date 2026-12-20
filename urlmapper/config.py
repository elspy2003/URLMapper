"""应用列表与配置的持久化。"""

from __future__ import annotations

import json
import os
import socket
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .rules import Rule

BASE_PORT = 8899
PORT_SCAN_LIMIT = 400

_DATA_LOCK = threading.Lock()


def data_dir() -> Path:
    """配置与证书的保存目录，可用环境变量 ``URLMAPPER_DATA_DIR`` 覆盖（测试用）。"""
    override = os.environ.get("URLMAPPER_DATA_DIR")
    if override:
        root = Path(override)
    else:
        base = os.environ.get("APPDATA") or str(Path.home())
        root = Path(base) / "URLMapper"
    root.mkdir(parents=True, exist_ok=True)
    return root


def ca_dir() -> Path:
    path = data_dir() / "ca"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_config_path() -> Path:
    return data_dir() / "config.json"


def port_available(port: int) -> bool:
    if not (0 < port < 65536):
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", int(port)))
        except OSError:
            return False
    return True


@dataclass
class AppEntry:
    id: str
    name: str
    path: str
    args: str = ""
    port: int = 0
    mitm: bool = False
    use_upstream: bool = False
    upstream: str = ""
    rules: list[Rule] = field(default_factory=list)

    @property
    def enabled_rules(self) -> list[Rule]:
        return [rule for rule in self.rules if rule.enabled]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "path": self.path,
            "args": self.args,
            "port": self.port,
            "mitm": self.mitm,
            "use_upstream": self.use_upstream,
            "upstream": self.upstream,
            "rules": [rule.to_dict() for rule in self.rules],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AppEntry":
        rules = [Rule.from_dict(item) for item in data.get("rules", []) if isinstance(item, dict)]
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex),
            name=str(data.get("name") or Path(str(data.get("path", ""))).name or "应用"),
            path=str(data.get("path", "")),
            args=str(data.get("args", "")),
            port=int(data.get("port") or 0),
            mitm=bool(data.get("mitm", False)),
            use_upstream=bool(data.get("use_upstream", False)),
            upstream=str(data.get("upstream", "")),
            rules=rules,
        )


APPS_CONFIG_FORMAT = "urlmapper-config"


def export_apps_config(apps: list[AppEntry]) -> dict:
    """导出全部应用的完整信息（不含主题 / 窗口等界面设置）。"""
    return {"format": APPS_CONFIG_FORMAT, "version": 1, "apps": [app.to_dict() for app in apps]}


def import_apps_config(data: dict) -> list[AppEntry]:
    """解析并校验导入的配置文件，返回全部应用列表；失败时抛出 ValueError。"""
    if not isinstance(data, dict):
        raise ValueError("配置文件格式不正确")
    raw_apps = data.get("apps")
    if not isinstance(raw_apps, list):
        raise ValueError("配置文件缺少 apps 数组（旧版单应用配置不再支持）")
    if not raw_apps:
        raise ValueError("配置文件中没有应用")
    apps: list[AppEntry] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    seen_ports: set[int] = set()
    for index, raw in enumerate(raw_apps, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 个应用不是对象")
        path = str(raw.get("path", "")).strip()
        if not path:
            raise ValueError(f"第 {index} 个应用缺少程序路径")
        if path.lower() in seen_paths:
            raise ValueError(f"第 {index} 个应用的程序路径重复：{path}")
        seen_paths.add(path.lower())
        app_id = str(raw.get("id") or uuid.uuid4().hex)
        if app_id in seen_ids:
            raise ValueError(f"第 {index} 个应用的 id 重复")
        seen_ids.add(app_id)
        try:
            port = int(raw.get("port") or 0)
        except (TypeError, ValueError):
            port = -1
        if port < 1 or port > 65535:
            raise ValueError(f"第 {index} 个应用的端口无效")
        if port in seen_ports:
            raise ValueError(f"第 {index} 个应用的端口重复：{port}")
        seen_ports.add(port)
        raw_rules = raw.get("rules", [])
        if not isinstance(raw_rules, list):
            raise ValueError(f"第 {index} 个应用的 rules 必须是数组")
        rules: list[Rule] = []
        for rule_index, raw_rule in enumerate(raw_rules, 1):
            if not isinstance(raw_rule, dict):
                raise ValueError(f"第 {index} 个应用的第 {rule_index} 条规则不是对象")
            rule = Rule(
                from_addr=str(raw_rule.get("from", "")),
                to_addr=str(raw_rule.get("to", "")),
                enabled=bool(raw_rule.get("enabled", True)),
                ignore_upstream_cert=bool(raw_rule.get("ignore_upstream_cert", False)),
                send_target_host=bool(raw_rule.get("send_target_host", False)),
                note=str(raw_rule.get("note", "")),
            )
            problem = rule.problem()
            if problem:
                raise ValueError(f"第 {index} 个应用的第 {rule_index} 条规则无效：{problem}")
            rules.append(rule)
        apps.append(
            AppEntry(
                id=app_id,
                name=str(raw.get("name") or Path(path).name or "应用"),
                path=path,
                args=str(raw.get("args", "")),
                port=port,
                mitm=bool(raw.get("mitm", False)),
                use_upstream=bool(raw.get("use_upstream", False)),
                upstream=str(raw.get("upstream", "")),
                rules=rules,
            )
        )
    return apps


class Store:
    """config.json 的读写入口，UI 每次修改后调用 :meth:`save`。"""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_config_path()
        self.apps: list[AppEntry] = []
        self.window: dict = {}
        self.theme: str = "light"
        self.minimize_to_tray: bool = False
        self._load()

    # ---------- 读写 ----------
    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        apps = []
        seen_ids: set[str] = set()
        seen_ports: set[int] = set()
        changed = False
        for item in raw.get("apps", []):
            if not isinstance(item, dict):
                continue
            app = AppEntry.from_dict(item)
            if not app.id or app.id in seen_ids:
                # 手工编辑/旧配置里可能有重复 id，会导致选中第二个应用时取到第一个
                new_id = uuid.uuid4().hex
                while new_id in seen_ids:
                    new_id = uuid.uuid4().hex
                app.id = new_id
                changed = True
            seen_ids.add(app.id)
            if not (1 <= (app.port or 0) <= 65535) or app.port in seen_ports:
                port = BASE_PORT
                while port in seen_ports or any(other.port == port for other in apps) or not port_available(port):
                    port += 1
                app.port = port
                changed = True
            seen_ports.add(app.port)
            apps.append(app)
        self.apps = apps
        self.window = raw.get("window") if isinstance(raw.get("window"), dict) else {}
        theme = raw.get("theme")
        self.theme = theme if theme in ("light", "dark") else "dark"
        self.minimize_to_tray = bool(raw.get("minimize_to_tray", False))
        if changed:
            self.save()

    def save(self) -> None:
        payload = {
            "version": 1,
            "window": self.window,
            "theme": self.theme,
            "minimize_to_tray": self.minimize_to_tray,
            "apps": [app.to_dict() for app in self.apps],
        }
        with _DATA_LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    # ---------- 应用 ----------
    def add_app(self, path: str) -> AppEntry:
        entry = AppEntry(
            id=uuid.uuid4().hex,
            name=Path(path).name or "应用",
            path=path,
            port=self.free_port(),
        )
        self.apps.append(entry)
        self.save()
        return entry

    def remove_app(self, app_id: str) -> None:
        self.apps = [app for app in self.apps if app.id != app_id]
        self.save()

    def find(self, app_id: str) -> AppEntry | None:
        for app in self.apps:
            if app.id == app_id:
                return app
        return None

    def find_by_path(self, path: str) -> AppEntry | None:
        target = os.path.normcase(os.path.abspath(path))
        for app in self.apps:
            if os.path.normcase(os.path.abspath(app.path)) == target:
                return app
        return None

    def used_ports(self, exclude_id: str | None = None) -> set[int]:
        return {app.port for app in self.apps if app.id != exclude_id and app.port}

    def free_port(self, exclude_id: str | None = None, start: int = BASE_PORT) -> int:
        used = self.used_ports(exclude_id)
        for offset in range(PORT_SCAN_LIMIT):
            port = start + offset
            if port in used:
                continue
            if port_available(port):
                return port
        raise RuntimeError(f"{start}-{start + PORT_SCAN_LIMIT} 范围内没有可用端口")
