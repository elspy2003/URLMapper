"""诊断：经 URLMapper 解密代理访问 huggingface.co 的 resolve 下载地址，检查 302 跳转与文件内容。"""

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

URL = sys.argv[1] if len(sys.argv) > 1 else "https://huggingface.co/bert-base-uncased/resolve/main/config.json"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-hfdl-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    ok, _ = manager.install()
    print("CA installed:", ok and manager.installed())
    rules = [
        Rule(
            from_addr="https://huggingface.co",
            to_addr="https://hf-mirror.com",
            send_target_host=True,
        )
    ]
    proxy = ProxyServer(free_port(), lambda: rules, lambda event: None, mitm=manager)
    proxy.start()
    out = tmp / "file.bin"
    try:
        args = [
            "curl.exe",
            "-sS",
            "-L",
            "--max-time",
            "60",
            "--ssl-no-revoke",
            "--proxy",
            f"http://127.0.0.1:{proxy.port}",
            "-o",
            str(out),
            "-w",
            "code=%{http_code} redirects=%{num_redirects} final=%{url_effective} size=%{size_download}",
            URL,
        ]
        completed = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("stdout:", completed.stdout.strip())
        print("stderr:", completed.stderr.strip()[:300])
        print("saved bytes:", out.stat().st_size if out.exists() else 0)
        if out.exists() and out.stat().st_size < 400:
            print("body:", out.read_bytes()[:300])
        return 0 if completed.stdout.find("code=200") >= 0 else 1
    finally:
        proxy.stop()
        manager.uninstall()
        print("CA uninstalled:", not manager.installed())


if __name__ == "__main__":
    sys.exit(main())
