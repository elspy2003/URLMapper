"""用真实域名验证隧道模式：把 cas-bridge.xethub.hf.co 改到 cas-bridge_2.xethub.hf.co。

只发一个根路径请求，能建立 TLS 并拿到 HTTP 状态码即说明：不改证书、不改系统设置，
仅在 CONNECT 层换目标主机就能工作（两个域名共用 *.xethub.hf.co 证书）。
"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from urlmapper.proxy_server import ProxyServer  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402

ORIGINAL = "https://cas-bridge.xethub.hf.co/"
REPLACEMENT = "https://cas-bridge_2.xethub.hf.co/"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fetch(proxy_port: int | None, url: str) -> tuple[int, str]:
    args = [
        "curl.exe",
        "-sS",
        "--max-time",
        "25",
        "--ssl-no-revoke",
        "-o",
        "NUL",
        "-w",
        "%{http_code}",
    ]
    if proxy_port is not None:
        args += ["--proxy", f"http://127.0.0.1:{proxy_port}"]
    args.append(url)
    completed = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return completed.returncode, (completed.stdout + completed.stderr).strip()


def main() -> int:
    rules = [Rule(from_addr="https://cas-bridge.xethub.hf.co", to_addr="https://cas-bridge_2.xethub.hf.co")]
    proxy = ProxyServer(free_port(), lambda: rules, lambda event: None)
    proxy.start()
    try:
        direct_code, direct_out = fetch(None, REPLACEMENT)
        print("direct cas-bridge_2:", direct_code, direct_out[:100])
        code, out = fetch(proxy.port, ORIGINAL)
        print("via URLMapper (rewritten):", code, out[:100])
        return 0 if out.endswith(tuple(f"{n:03d}" for n in range(100, 600))) else 1
    finally:
        proxy.stop()


if __name__ == "__main__":
    sys.exit(main())
