"""HTTPS 解密所需的本地 CA 与叶证书。"""

from __future__ import annotations

import datetime
import hashlib
import ipaddress
import os
import re
import socket
import ssl
import subprocess
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
CA_COMMON_NAME = "URLMapper Local CA"
LEAF_DAYS = 30
SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


class CertError(Exception):
    """证书相关操作失败。"""


def _certutil(args: list[str], timeout: float = 90) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["certutil", *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


class MitmManager:
    """负责生成/安装 CA，并按主机名签发叶证书。"""

    def __init__(self, directory: Path, enabled: bool = False):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cert_path = self.dir / "ca.pem"
        self.key_path = self.dir / "ca-key.pem"
        self.leaves_dir = self.dir / "leaves"
        self.leaves_dir.mkdir(parents=True, exist_ok=True)
        self.enabled = enabled
        self._lock = threading.Lock()
        self._contexts: dict[str, ssl.SSLContext] = {}
        self._ca_cert: x509.Certificate | None = None
        self._ca_key = None
        self._load_or_create_ca()

    # --------------------------------------------------------------- CA 基础
    def _load_or_create_ca(self) -> None:
        if self.cert_path.exists() and self.key_path.exists():
            try:
                self._ca_cert = x509.load_pem_x509_certificate(self.cert_path.read_bytes())
                self._ca_key = serialization.load_pem_private_key(self.key_path.read_bytes(), password=None)
                return
            except Exception:  # 文件损坏则重建
                pass
        self._create_ca()

    def _create_ca(self) -> None:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, CA_COMMON_NAME),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "URLMapper"),
            ]
        )
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256())
        )
        self.cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        self.key_path.write_bytes(
            key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        try:
            os.chmod(self.key_path, 0o600)
        except OSError:
            pass
        self._ca_cert = cert
        self._ca_key = key

    @property
    def ca_cert(self) -> x509.Certificate:
        assert self._ca_cert is not None
        return self._ca_cert

    def thumbprint(self) -> str:
        return self.ca_cert.fingerprint(hashes.SHA1()).hex().upper()

    def sha256_fingerprint(self) -> str:
        return self.ca_cert.fingerprint(hashes.SHA256()).hex().upper()

    def subject(self) -> str:
        return self.ca_cert.subject.rfc4514_string()

    # --------------------------------------------------------------- 安装/卸载
    def installed(self) -> bool:
        if not self.cert_path.exists():
            return False
        try:
            result = _certutil(["-user", "-store", "Root", self.thumbprint()])
        except (OSError, subprocess.SubprocessError):
            return False
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode == 0 and "Cannot find" not in output and self.thumbprint() in output.upper()

    def install(self) -> tuple[bool, str]:
        if not self.cert_path.exists():
            raise CertError("CA 证书尚未生成")
        try:
            result = _certutil(["-user", "-addstore", "-f", "Root", str(self.cert_path)])
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"调用 certutil 失败：{exc}"
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        return result.returncode == 0, output or "已执行安装命令"

    def uninstall(self) -> tuple[bool, str]:
        try:
            result = _certutil(["-user", "-delstore", "Root", self.thumbprint()])
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"调用 certutil 失败：{exc}"
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        return result.returncode == 0, output or "已执行卸载命令"

    def export_to(self, dest: Path) -> Path:
        dest = Path(dest)
        dest.write_bytes(self.cert_path.read_bytes())
        return dest

    # --------------------------------------------------------------- 叶证书
    def leaf_context(self, hostname: str) -> ssl.SSLContext:
        key = hostname.strip().lower()
        cached = self._contexts.get(key)
        if cached is not None:
            return cached
        with self._lock:
            cached = self._contexts.get(key)
            if cached is not None:
                return cached
            pem_path = self._create_leaf(hostname)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(str(pem_path))
            try:
                context.set_alpn_protocols(["http/1.1"])
            except NotImplementedError:  # pragma: no cover
                pass
            self._contexts[key] = context
            return context

    def _create_leaf(self, hostname: str) -> Path:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        try:
            san: x509.GeneralName = x509.IPAddress(ipaddress.ip_address(hostname))
        except ValueError:
            san = x509.DNSName(hostname)
        safe = SAFE_NAME.sub("_", hostname)[:60]
        digest = hashlib.sha1(hostname.encode("utf-8", "replace")).hexdigest()[:10]
        pem_path = self.leaves_dir / f"{safe}-{digest}.pem"

        cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname[:64])]))
            .issuer_name(self.ca_cert.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=LEAF_DAYS))
            .add_extension(x509.SubjectAlternativeName([san]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=True,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(self._ca_key.public_key()), critical=False
            )
            .sign(self._ca_key, hashes.SHA256())
        )

        pem_path.write_bytes(
            cert.public_bytes(serialization.Encoding.PEM)
            + key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        return pem_path
