"""诊断：让 Strata 自己的 setup.download 走本工具代理，观察它拿到的响应（0 字节问题）。"""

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
import sys, pathlib
sys.path.insert(0, sys.argv[1])
import setup

orig = setup._urlopen

def traced(req, timeout=None):
    resp = orig(req, timeout=timeout)
    headers = {k: resp.headers.get(k) for k in ("Content-Length", "Content-Range", "Location", "ETag")}
    print("REQ", req.get_method(), "range=", req.headers.get("Range"), "->", resp.status, headers,
          "url=", resp.geturl()[:70], flush=True)
    return resp

setup._urlopen = traced
dst = pathlib.Path(sys.argv[3])
try:
    setup.download(sys.argv[2], dst)
    print("SIZE", dst.stat().st_size if dst.exists() else "missing", flush=True)
except BaseException as exc:
    print("ERR", type(exc).__name__, str(exc)[:300], flush=True)
part = dst.with_name(dst.name + ".part")
print("PART", part.stat().st_size if part.exists() else "none", flush=True)
"""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-strata-dl-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    events = []
    rules = [
        Rule(
            from_addr="https://huggingface.co",
            to_addr="https://hf-mirror.com",
            send_target_host=True,
        )
    ]
    proxy = ProxyServer(free_port(), lambda: rules, events.append, mitm=manager)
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
            "STRATA_DL_CONNECTIONS": "2",
        }
    )
    dst = tmp / "probe.gguf"
    try:
        try:
            completed = subprocess.run(
                [STRATA_PY, "-c", CODE, STRATA_DIR, URL, str(dst)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=30,
            )
            print("rc", completed.returncode)
            print(completed.stdout[-3000:])
            print(completed.stderr[-800:])
        except subprocess.TimeoutExpired as exc:
            print("timeout after 30s (expected while downloading 11 GB)")
            if exc.stdout:
                print(str(exc.stdout)[-2000:])
        if dst.exists():
            print("final size", dst.stat().st_size)
        part = dst.with_name(dst.name + ".part")
        if part.exists():
            print("part size", part.stat().st_size)
        for event in events[-8:]:
            if event.get("phase") == "end":
                print("EVENT", event.get("addr", "")[:70], event.get("status"), event.get("bytes"), event.get("note", "")[:40])
        return 0
    finally:
        proxy.stop()


if __name__ == "__main__":
    sys.exit(main())
