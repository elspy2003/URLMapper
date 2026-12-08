"""重定向地址的解析与匹配。

规则由「原地址」和「改为」两段文本组成，两个都支持三种写法：

* 完整 URL：``https://cas-bridge.xethub.hf.co`` / ``https://cas-bridge.xethub.hf.co/v1/``
* 主机名（可带端口、可带路径）：``cas-bridge.xethub.hf.co`` / ``cas-bridge.xethub.hf.co:8443``
* 原地址还支持通配符 ``*.xethub.hf.co``，或正则 ``re:^(.+\\.)?xethub\\.hf\\.co$``

匹配顺序为「列表里第一条命中即生效」，只改写一次，不会链式叠加。
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

DEFAULT_PORTS = {"http": 80, "https": 443}

# 主机名里允许出现的字符；通配符和正则前缀单独放行。
_HOST_RE = re.compile(r"^[A-Za-z0-9_.\-:*?\[\]]+$")


class AddressError(ValueError):
    """地址格式不正确。"""


@dataclass(frozen=True)
class Endpoint:
    scheme: str = ""
    host: str = ""
    port: Optional[int] = None
    path: str = ""

    @property
    def effective_port(self) -> int:
        if self.port:
            return self.port
        return DEFAULT_PORTS.get(self.scheme, 443)


def split_host_port(text: str) -> tuple[str, Optional[int]]:
    """拆分 ``host`` / ``host:port`` / ``[v6]:port``。"""
    text = text.strip()
    if not text:
        raise AddressError("地址不能为空")
    if text.startswith("["):
        end = text.find("]")
        if end < 0:
            raise AddressError("IPv6 地址缺少 ']'")
        host = text[1:end]
        rest = text[end + 1:]
        if rest.startswith(":") and rest[1:].isdigit():
            return host, int(rest[1:])
        if rest:
            raise AddressError("IPv6 地址后面的端口无效")
        return host, None
    # 只有一个冒号且后面是数字，才认为是端口；正则/通配符里的冒号不拆。
    if text.count(":") == 1:
        host, _, port_text = text.rpartition(":")
        if port_text.isdigit():
            return host, int(port_text)
    return text, None


def parse_endpoint(text: str, default_scheme: str = "https") -> Endpoint:
    """把用户输入解析成 :class:`Endpoint`，非法输入抛 :class:`AddressError`。"""
    text = (text or "").strip()
    if not text:
        raise AddressError("地址不能为空")

    if "://" in text:
        parts = urlsplit(text)
        scheme = (parts.scheme or "").lower()
        if scheme not in DEFAULT_PORTS:
            raise AddressError(f"不支持的协议：{scheme or '(空)'}")
        if not parts.hostname:
            raise AddressError("地址缺少主机名")
        try:
            port = parts.port
        except ValueError as exc:  # 端口越界等
            raise AddressError(f"端口无效：{exc}") from exc
        path = parts.path or ""
        if parts.query:
            path += "?" + parts.query
        host = parts.hostname
        return Endpoint(scheme=scheme, host=host, port=port, path=path)

    head, sep, tail = text.partition("/")
    host, port = split_host_port(head)
    path = ("/" + tail) if sep else ""
    return Endpoint(scheme="", host=host, port=port, path=path)


def host_matches(pattern: str, host: str) -> bool:
    """主机名匹配：精确、通配符或 ``re:`` 正则。"""
    pattern = (pattern or "").strip()
    host = (host or "").strip()
    if not pattern or not host:
        return False
    if pattern.lower().startswith("re:"):
        try:
            return re.fullmatch(pattern[3:], host, re.IGNORECASE) is not None
        except re.error:
            return False
    if any(ch in pattern for ch in "*?[]"):
        return fnmatch.fnmatchcase(host.lower(), pattern.lower())
    return pattern.lower() == host.lower()


@dataclass
class Rule:
    """一条重定向规则。"""

    from_addr: str = ""
    to_addr: str = ""
    enabled: bool = True
    ignore_upstream_cert: bool = False
    send_target_host: bool = False
    note: str = ""

    # ---------- 解析结果（带缓存） ----------
    def source(self) -> Optional[Endpoint]:
        try:
            return parse_endpoint(self.from_addr)
        except (AddressError, ValueError):
            return None

    def dest(self) -> Optional[Endpoint]:
        try:
            return parse_endpoint(self.to_addr)
        except (AddressError, ValueError):
            return None

    def problem(self) -> str:
        """返回这条规则的问题描述，空字符串表示没问题。"""
        if not self.from_addr.strip():
            return "原地址为空"
        if not self.to_addr.strip():
            return "改为的地址为空"
        src = self.source()
        if src is None:
            return "原地址格式不正确"
        dst = self.dest()
        if dst is None:
            return "改为的地址格式不正确"
        if "*" in dst.host or "?" in dst.host or dst.host.lower().startswith("re:"):
            return "改为的地址不能使用通配符或正则"
        if not dst.host:
            return "改为的地址缺少主机名"
        if dst.scheme and src.scheme and dst.scheme != src.scheme:
            return "原地址与改为的地址协议不一致（HTTP 无法跳转到 HTTPS）"
        return ""

    # ---------- 匹配与改写 ----------
    def matches(self, host: str, port: int, path: str = "") -> bool:
        if not self.enabled:
            return False
        src = self.source()
        if src is None:
            return False
        if src.port is not None and int(src.port) != int(port):
            return False
        if not host_matches(src.host, host):
            return False
        if src.path:
            if not path:
                # 隧道模式看不到路径，带路径的规则不参与。
                return False
            if not path.lower().startswith(src.path.lower()):
                return False
        return True

    def rewrite(self, host: str, port: int, path: str = "") -> tuple[str, int, str]:
        """返回改写后的 (主机, 端口, 路径)。"""
        dst = self.dest()
        if dst is None:
            return host, port, path
        src = self.source()
        new_host = dst.host
        new_port = dst.port if dst.port else port
        new_path = path
        if src is not None and src.path and dst.path:
            new_path = dst.path + path[len(src.path):]
        return new_host, new_port, new_path

    def summary(self) -> str:
        return f"{self.from_addr} → {self.to_addr}"

    # ---------- 序列化 ----------
    def to_dict(self) -> dict:
        return {
            "from": self.from_addr,
            "to": self.to_addr,
            "enabled": self.enabled,
            "ignore_upstream_cert": self.ignore_upstream_cert,
            "send_target_host": self.send_target_host,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Rule":
        if not isinstance(data, dict):
            return cls()
        return cls(
            from_addr=str(data.get("from", "")),
            to_addr=str(data.get("to", "")),
            enabled=bool(data.get("enabled", True)),
            ignore_upstream_cert=bool(data.get("ignore_upstream_cert", False)),
            send_target_host=bool(data.get("send_target_host", False)),
            note=str(data.get("note", "")),
        )


def apply_rules(rules: list[Rule], host: str, port: int, path: str = ""):
    """按顺序找第一条命中的规则，返回 ``(主机, 端口, 路径, 命中的规则或 None)``。"""
    for rule in rules or []:
        if rule.matches(host, port, path):
            new_host, new_port, new_path = rule.rewrite(host, port, path)
            return new_host, new_port, new_path, rule
    return host, port, path, None


def format_address(scheme: str, host: str, port: int, path: str = "") -> str:
    """把目标格式化成便于阅读的地址。"""
    scheme = scheme or "https"
    default = DEFAULT_PORTS.get(scheme, 443)
    if port == default:
        base = f"{scheme}://{host}"
    else:
        base = f"{scheme}://{host}:{port}"
    return base + (path or "")
