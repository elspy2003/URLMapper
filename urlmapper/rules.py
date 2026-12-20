"""重定向地址的解析与匹配。

规则由「原地址」和「改为」两段文本组成：

* 原地址以 ``http://`` / ``https://`` 开头：按**字符串前缀**匹配完整 URL，
  命中后把开头这段原样替换成「改为」，其余部分直接拼接；不补 ``/``、不做校验。
  例：``https://github.com`` → ``https://gh-proxy.org/https://github.com``。
* 其他写法（主机名、通配符 ``*.xethub.hf.co``、正则 ``re:...``）：按主机匹配，
  只替换主机/端口，路径保持不变；带路径的规则需开启 HTTPS 解密。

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

    def is_url_rule(self) -> bool:
        """原地址是带协议的完整 URL 时，按字符串字面替换。"""
        return self.from_addr.strip().lower().startswith(("http://", "https://"))

    def problem(self) -> str:
        """返回这条规则的问题描述，空字符串表示没问题。"""
        if not self.from_addr.strip():
            return "原地址为空"
        if not self.to_addr.strip():
            return "改为的地址为空"
        if self.is_url_rule():
            # 完整 URL 规则按字符串直接替换，不校验格式
            return ""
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


def _split_rewritten_url(text: str, fallback_scheme: str):
    """把字面替换后的 URL 解析成 ``(scheme, host, port, path)``；解析不了返回 None。"""
    candidate = (text or "").strip()
    if not candidate.lower().startswith(("http://", "https://")):
        candidate = f"{fallback_scheme or 'https'}://" + candidate
    try:
        parts = urlsplit(candidate)
        scheme = (parts.scheme or "").lower()
        if scheme not in DEFAULT_PORTS or not parts.hostname:
            return None
        port = parts.port or DEFAULT_PORTS[scheme]
    except ValueError:
        return None
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return scheme, parts.hostname, port, path


def apply_rules(
    rules: list[Rule],
    scheme: str,
    host: str,
    port: int,
    path: str = "",
    tunnel: bool = False,
):
    """按顺序找第一条命中的规则，返回 ``(scheme, 主机, 端口, 路径, 命中的规则或 None)``。

    * 原地址带协议：把完整 URL 当字符串，命中前缀后用「改为」直接替换前缀、其余原样拼接。
    * 原地址不带协议：保持原来的主机匹配 / 主机替换逻辑。
    """
    original_url = format_address(scheme, host, port, path)
    for rule in rules or []:
        if not rule.enabled:
            continue
        if rule.is_url_rule():
            src = rule.from_addr.strip()
            dst = rule.to_addr.strip()
            candidates = [original_url]
            if tunnel and not original_url.endswith("/"):
                candidates.append(original_url + "/")
            for candidate in candidates:
                if not candidate.startswith(src):
                    continue
                new_url = dst + candidate[len(src):]
                parsed = _split_rewritten_url(new_url, scheme)
                if parsed is None:
                    continue
                new_scheme, new_host, new_port, new_path = parsed
                if tunnel:
                    # 隧道模式看不到路径：只有「改为」不带额外路径时才能只换主机
                    if new_path not in ("", "/") or new_scheme != scheme:
                        continue
                    new_path = ""
                return new_scheme, new_host, new_port, new_path, rule
            continue
        if rule.matches(host, port, path):
            new_host, new_port, new_path = rule.rewrite(host, port, path)
            return scheme, new_host, new_port, new_path, rule
    return scheme, host, port, path, None


def format_address(scheme: str, host: str, port: int, path: str = "") -> str:
    """把目标格式化成便于阅读的地址。"""
    scheme = scheme or "https"
    default = DEFAULT_PORTS.get(scheme, 443)
    if port == default:
        base = f"{scheme}://{host}"
    else:
        base = f"{scheme}://{host}:{port}"
    return base + (path or "")
