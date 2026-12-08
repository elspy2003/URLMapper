"""代理引擎集成测试：明文改写、CONNECT 隧道、HTTPS 解密。"""

import datetime
import socket
import ssl
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from urlmapper.mitm import MitmManager
from urlmapper.proxy_server import ProxyServer
from urlmapper.rules import Rule


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):  # noqa: N802 - http.server 约定
        self.server.requests.append((self.path, self.headers.get("Host", "")))
        body = ("hello from " + self.server.tag).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # 静默
        pass


class LocalServer:
    def __init__(self, tag: str, tls_cert: tuple[str, str] | None = None):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.tag = tag
        self.httpd.requests = []
        if tls_cert is not None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(*tls_cert)
            self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def requests(self):
        return self.httpd.requests

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def make_self_signed(hostname: str, workdir: Path) -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = workdir / f"{hostname}.crt"
    key_path = workdir / f"{hostname}.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(cert_path), str(key_path)


def recv_all(sock: socket.socket) -> bytes:
    chunks = []
    while True:
        try:
            chunk = sock.recv(65536)
        except (ConnectionResetError, OSError):
            break
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


def wait_for(predicate, timeout: float = 6.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    return None


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.events: list[dict] = []
        self.proxy: ProxyServer | None = None

    def tearDown(self):
        if self.proxy is not None:
            self.proxy.stop()
        self._tmp.cleanup()

    def start_proxy(self, rules, mitm=None, upstream=""):
        self.proxy = ProxyServer(
            free_port(),
            lambda: rules,
            self.events.append,
            mitm=mitm,
            upstream=upstream,
        )
        self.proxy.start()
        return self.proxy.port

    def test_plain_http_rewrite(self):
        upstream = LocalServer("plain")
        self.addCleanup(upstream.close)
        rules = [Rule(from_addr="example.test", to_addr=f"127.0.0.1:{upstream.port}")]
        port = self.start_proxy(rules)

        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            sock.sendall(
                b"GET http://example.test/hello?x=1 HTTP/1.1\r\n"
                b"Host: example.test\r\nConnection: close\r\n\r\n"
            )
            data = recv_all(sock)
        finally:
            sock.close()

        self.assertIn(b"200", data.split(b"\r\n", 1)[0])
        self.assertIn(b"hello from plain", data)
        self.assertIn("/hello?x=1", [path for path, _host in upstream.requests])

        end_event = wait_for(
            lambda: next((e for e in self.events if e.get("phase") == "end" and "example.test" in e.get("addr", "")), None)
        )
        self.assertIsNotNone(end_event)
        self.assertEqual(end_event["action"], "改写")
        self.assertIn(str(upstream.port), end_event["target"])

    def test_connect_tunnel_rewrite(self):
        cert, key = make_self_signed("secure.test", self.tmp)
        upstream = LocalServer("tls", (cert, key))
        self.addCleanup(upstream.close)
        rules = [Rule(from_addr="https://secure.test", to_addr=f"https://127.0.0.1:{upstream.port}")]
        port = self.start_proxy(rules)

        raw = socket.create_connection(("127.0.0.1", port), timeout=5)
        raw.sendall(b"CONNECT secure.test:443 HTTP/1.1\r\nHost: secure.test:443\r\n\r\n")
        response = b""
        while b"\r\n\r\n" not in response:
            response += raw.recv(4096)
        self.assertIn(b"200", response.split(b"\r\n", 1)[0])

        context = ssl._create_unverified_context()
        tls = context.wrap_socket(raw, server_hostname="secure.test")
        tls.sendall(b"GET /tunnel HTTP/1.1\r\nHost: secure.test\r\nConnection: close\r\n\r\n")
        data = recv_all(tls)
        tls.close()

        self.assertIn(b"hello from tls", data)
        self.assertIn("/tunnel", [path for path, _host in upstream.requests])

    def test_mitm_full_url_and_rewrite(self):
        cert, key = make_self_signed("secure.test", self.tmp)
        upstream = LocalServer("mitm", (cert, key))
        self.addCleanup(upstream.close)
        manager = MitmManager(self.tmp / "ca", enabled=True)
        rules = [
            Rule(
                from_addr="https://secure.test",
                to_addr=f"https://127.0.0.1:{upstream.port}",
                ignore_upstream_cert=True,
            )
        ]
        port = self.start_proxy(rules, mitm=manager)

        raw = socket.create_connection(("127.0.0.1", port), timeout=5)
        raw.sendall(b"CONNECT secure.test:443 HTTP/1.1\r\nHost: secure.test:443\r\n\r\n")
        response = b""
        while b"\r\n\r\n" not in response:
            response += raw.recv(4096)
        self.assertIn(b"200", response.split(b"\r\n", 1)[0])

        context = ssl.create_default_context(cafile=str(manager.cert_path))
        tls = context.wrap_socket(raw, server_hostname="secure.test")
        tls.sendall(b"GET /mitm?q=1 HTTP/1.1\r\nHost: secure.test\r\nConnection: close\r\n\r\n")
        data = recv_all(tls)
        tls.close()

        self.assertIn(b"hello from mitm", data)
        self.assertIn("/mitm?q=1", [path for path, _host in upstream.requests])
        # 默认保留原 Host 头（端口非 443 时会带上端口）
        self.assertTrue(any(host.startswith("secure.test") for _path, host in upstream.requests))

        end_event = wait_for(
            lambda: next(
                (
                    e
                    for e in self.events
                    if e.get("phase") == "end" and "/mitm?q=1" in e.get("addr", "")
                ),
                None,
            )
        )
        self.assertIsNotNone(end_event)
        self.assertEqual(end_event["status"], "200")
        self.assertEqual(end_event["action"], "改写")
        self.assertGreater(end_event["bytes"], 0)

    def test_no_rule_keeps_destination(self):
        upstream = LocalServer("direct")
        self.addCleanup(upstream.close)
        port = self.start_proxy([])
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            sock.sendall(
                f"GET http://127.0.0.1:{upstream.port}/raw HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{upstream.port}\r\nConnection: close\r\n\r\n".encode()
            )
            data = recv_all(sock)
        finally:
            sock.close()
        self.assertIn(b"hello from direct", data)
        self.assertIn("/raw", [path for path, _host in upstream.requests])


if __name__ == "__main__":
    unittest.main()
