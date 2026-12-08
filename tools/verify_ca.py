"""验证：安装 URLMapper CA 后，Windows 原生 TLS 客户端（curl/Schannel）能信任解密流量。

流程：临时 CA -> 未安装时请求（应失败）-> 安装 -> 再请求（应 200）-> 卸载。
"""

from __future__ import annotations

import datetime
import os
import ssl
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from urlmapper.mitm import MitmManager  # noqa: E402
from urlmapper.proxy_server import ProxyServer  # noqa: E402
from urlmapper.rules import Rule  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):  # noqa: N802
        body = b"ca-check-ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def make_self_signed(hostname: str, workdir: Path) -> tuple[str, str]:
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


def start_server(workdir: Path) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    cert, key = make_self_signed("127.0.0.1", workdir)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def curl(proxy_port: int, url: str) -> tuple[int, str]:
    env = dict(os.environ)
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    completed = subprocess.run(
        [
            "curl.exe",
            "-sS",
            "--max-time",
            "20",
            "--ssl-no-revoke",
            "--proxy",
            f"http://127.0.0.1:{proxy_port}",
            "-o",
            os.devnull,
            "-w",
            "%{http_code}",
            url,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    return completed.returncode, (completed.stdout + completed.stderr).strip()


def powershell_check(proxy_port: int, url: str) -> str:
    script = (
        "$ProgressPreference='SilentlyContinue';"
        "try {"
        f"$r = Invoke-WebRequest -Uri '{url}' -Proxy 'http://127.0.0.1:{proxy_port}' "
        "-UseBasicParsing -TimeoutSec 20;"
        "Write-Output ('HTTP ' + $r.StatusCode)"
        "} catch { Write-Output ('ERR ' + $_.Exception.Message) }"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (completed.stdout + completed.stderr).strip()


def free_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="urlmapper-ca-"))
    manager = MitmManager(tmp / "ca", enabled=True)
    server = start_server(tmp)
    proxy = ProxyServer(
        free_port(),
        lambda: [
            Rule(
                from_addr="https://example.test",
                to_addr=f"https://127.0.0.1:{server.server_address[1]}",
                ignore_upstream_cert=True,
            )
        ],
        lambda event: None,
        mitm=manager,
    )
    proxy.start()
    try:
        code_before, out_before = curl(proxy.port, "https://example.test/ca-check")
        print("before install:", code_before, out_before[:120])

        ok, message = manager.install()
        print("install:", ok)
        if not ok or not manager.installed():
            print("install failed:", message[:300])
            return 1

        code_after, out_after = curl(proxy.port, "https://example.test/ca-check")
        print("after install (curl --ssl-no-revoke):", code_after, out_after[:120])
        print("after install (PowerShell/.NET):", powershell_check(proxy.port, "https://example.test/ca-check"))
        return 0 if out_after.endswith("200") else 1
    finally:
        try:
            manager.uninstall()
            print("uninstalled:", not manager.installed())
        except Exception as exc:  # noqa: BLE001
            print("uninstall error:", exc)
        proxy.stop()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    sys.exit(main())
