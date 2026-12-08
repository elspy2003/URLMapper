"""诊断：用 Strata 自带的 Python + 本工具代理，检查 HEAD / Range 行为（0 字节下载问题）。"""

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

STRATA_PY = r"D:\Program Files\Strata\control\python\python.exe"
STRATA_DIR = r"D:\Program Files\Strata\control"
URL = (
    "https://huggingface.co/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/resolve/"
    "357051619a8805c032e58a9976cea9bddb0832cd/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf"
)

CODE = r"""
import sys, urllib.request
sys.path.insert(0, sys.argv[1])
import setup
url = sys.argv[2]
try:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "strata-setup"})
    with setup._urlopen(req, timeout=30) as r:
        keys = ("Content-Length", "Content-Range", "Location", "ETag")
        print("HEAD", r.status, {k: r.headers.get(k) for k in keys}, "url=", r.geturl()[:90])
except Exception as exc:
    print("HEAD ERR", type(exc).__name__, repr(exc)[:300])
try:
    print("range_total", setup.range_total(url))
except Exception as exc:
    print("RANGE ERR", type(exc).__name__, repr(exc)[:300])
"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-strata-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    rules = [
        Rule(
            from_addr="https://huggingface.co",
            to_addr="https://hf-mirror.com",
            send_target_host=True,
        )
    ]
    proxy = ProxyServer(free_port(), lambda: rules, lambda event: None, mitm=manager)
    proxy.start()
    env = dict(os.environ)
    env.update(
        {
            "HTTPS_PROXY": f"http://127.0.0.1:{proxy.port}",
            "HTTP_PROXY": f"http://127.0.0.1:{proxy.port}",
            "https_proxy": f"http://127.0.0.1:{proxy.port}",
            "http_proxy": f"http://127.0.0.1:{proxy.port}",
            "NO_PROXY": "localhost,127.0.0.1",
            "no_proxy": "localhost,127.0.0.1",
            "SSL_CERT_FILE": str(manager.cert_path),
            "REQUESTS_CA_BUNDLE": str(manager.cert_path),
        }
    )
    try:
        completed = subprocess.run(
            [STRATA_PY, "-c", CODE, STRATA_DIR, URL],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=120,
        )
        print("rc", completed.returncode)
        print(completed.stdout[-2000:])
        print(completed.stderr[-800:])
        return 0 if "HEAD 200" in completed.stdout or "HEAD 302" in completed.stdout else 1
    finally:
        proxy.stop()


if __name__ == "__main__":
    sys.exit(main())
