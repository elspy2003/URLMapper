"""验证：解密模式 + Host 改写，把 https://huggingface.co 导到 hf-mirror.com 是否可用。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from urlmapper.mitm import MitmManager  # noqa: E402
from urlmapper.proxy_server import ProxyServer  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402

URL = "https://huggingface.co/api/models?limit=1"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def curl(proxy_port: int, insecure: bool) -> tuple[int, str]:
    env = dict(os.environ)
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    args = [
        "curl.exe",
        "-sS",
        "--max-time",
        "30",
        "--ssl-no-revoke",
        "--proxy",
        f"http://127.0.0.1:{proxy_port}",
        "-w",
        "\n%{http_code}",
        URL,
    ]
    if insecure:
        args.insert(2, "-k")
    completed = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return completed.returncode, (completed.stdout + completed.stderr).strip()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-hf-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    installed = False
    try:
        ok, _message = manager.install()
        installed = ok and manager.installed()
        print("CA installed:", installed)
        rules = [
            Rule(
                from_addr="https://huggingface.co",
                to_addr="https://hf-mirror.com",
                send_target_host=True,
            )
        ]
        proxy = ProxyServer(free_port(), lambda: rules, lambda event: None, mitm=manager)
        proxy.start()
        try:
            code, out = curl(proxy.port, insecure=False)
            print("MITM + Host rewrite:", code, out[:160])
            return 0 if out.rstrip().endswith("200") else 1
        finally:
            proxy.stop()
    finally:
        if installed:
            manager.uninstall()


if __name__ == "__main__":
    sys.exit(main())
