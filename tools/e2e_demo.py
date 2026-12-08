"""端到端冒烟：真实启动一个下载进程，经本工具代理并被重定向，顺带产出截图。"""

from __future__ import annotations

import datetime
import os
import random
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from urlmapper.config import Store  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402
from urlmapper.ui.main_dialog import MainDialog  # noqa: E402

OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "shots"
PAYLOAD = bytes(random.getrandbits(8) for _ in range(1024 * 1024))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):  # noqa: N802
        self.server.seen.append(self.headers.get("Host", ""))
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(PAYLOAD)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(PAYLOAD)

    def log_message(self, *args):
        pass


def make_cert(hostname: str, workdir: Path) -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = workdir / "server.crt"
    key_path = workdir / "server.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(cert_path), str(key_path)


def start_tls_server(tmp: Path):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    httpd.seen = []
    cert, key = make_cert("127.0.0.1", tmp)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


def main() -> int:
    tmp_dir = Path(tempfile.mkdtemp(prefix="urlmapper-e2e-"))
    os.environ["URLMAPPER_DATA_DIR"] = str(tmp_dir / "data")
    server = start_tls_server(tmp_dir)
    upstream_port = server.server_address[1]

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    store = Store()
    entry = store.add_app(sys.executable)
    entry.name = "HF 下载器（演示）"
    entry.args = f'"{ROOT / "tools" / "demo_target.py"}" https://download.test/data.bin'
    entry.mitm = True
    entry.rules.append(
        Rule(
            from_addr="https://download.test",
            to_addr=f"https://127.0.0.1:{upstream_port}",
            ignore_upstream_cert=True,
        )
    )
    store.save()

    dialog = MainDialog(store)
    dialog.resize(980, 700)
    dialog.show()
    dialog.app_list.setCurrentRow(0)
    app.processEvents()

    # 自动化环境里免掉「安装证书」提示（客户端通过 SSL_CERT_FILE 信任本工具 CA）。
    dialog._mitm.installed = lambda: True  # type: ignore[method-assign]

    dialog._start_app()
    deadline = time.monotonic() + 40
    hit = None
    while time.monotonic() < deadline:
        app.processEvents()
        hit = next(
            (
                event
                for event in dialog._activity.get(entry.id, [])
                if "/data.bin" in event.get("addr", "") and event.get("phase") in ("start", "progress", "end")
            ),
            None,
        )
        if hit is not None and any("status: 200" in line for line in dialog._log_lines):
            break
        time.sleep(0.05)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    capture = ROOT / "tools" / "capture_window.ps1"
    shot_path = OUT_DIR / "ui-e2e.png"
    if capture.exists():
        child = subprocess.Popen(
            [
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(capture),
                "-ProcessId",
                str(os.getpid()),
                "-OutPath",
                str(shot_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and child.poll() is None:
            app.processEvents()
            time.sleep(0.05)
        if child.poll() is None:
            child.kill()
        app.processEvents()
    else:
        dialog.grab().save(str(shot_path))
    print("screenshot:", shot_path)

    ok = False
    if hit is not None:
        print("activity addr:", hit.get("addr"))
        print("activity action:", hit.get("action"), "target:", hit.get("target"))
        ok = True
    print("---- log lines ----")
    for line in dialog._log_lines:
        print("LOG", line)
    print("---- end log ----")
    print("state:", dialog._states.get(entry.id))
    payload_ok = any("status: 200 bytes: 1048576" in line for line in dialog._log_lines)
    print("payload_ok:", payload_ok)
    print("upstream_hosts:", server.seen[:3])

    dialog._stop_app()
    app.processEvents()
    dialog.close()
    server.shutdown()
    server.server_close()
    return 0 if (ok and payload_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
