"""诊断：hf-mirror 的 302 会跳到 cas-bridge.xethub.hf.co；验证改到 cas-bridge_2 是否还能取到文件。"""

from __future__ import annotations

import os
import re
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

RESOLVE = "https://hf-mirror.com/bert-base-uncased/resolve/main/pytorch_model.bin"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def curl(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["curl.exe", "-sS", "--ssl-no-revoke", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def signed_url() -> str:
    completed = curl(["-I", "--max-time", "30", RESOLVE])
    match = re.search(r"(?im)^location:\s*(https://cas-bridge[^\r\n]+)", completed.stdout)
    if not match:
        raise SystemExit("no location header:\n" + completed.stdout[:500] + completed.stderr[:300])
    return match.group(1).strip()


def main() -> int:
    url = signed_url()
    print("signed host:", url.split("/")[2][:80])

    direct = curl(["-o", os.devnull, "--max-time", "40", "-w", "direct code=%{http_code} bytes=%{size_download}", "--range", "0-1023", url])
    print(direct.stdout.strip() or direct.stderr[:200])

    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-cas-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    manager.install()
    rules = [
        Rule(
            from_addr="https://cas-bridge.xethub.hf.co",
            to_addr="https://cas-bridge_2.xethub.hf.co",
        )
    ]
    proxy = ProxyServer(free_port(), lambda: rules, lambda event: None, mitm=manager)
    proxy.start()
    try:
        proxied = curl(
            [
                "--proxy",
                f"http://127.0.0.1:{proxy.port}",
                "-o",
                os.devnull,
                "--max-time",
                "60",
                "-w",
                "proxied code=%{http_code} bytes=%{size_download}",
                "--range",
                "0-1023",
                url,
            ]
        )
        print(proxied.stdout.strip() or proxied.stderr[:300])
        return 0 if "proxied code=200" in proxied.stdout or "proxied code=206" in proxied.stdout else 1
    finally:
        proxy.stop()
        manager.uninstall()
        print("CA uninstalled:", not manager.installed())


if __name__ == "__main__":
    sys.exit(main())
