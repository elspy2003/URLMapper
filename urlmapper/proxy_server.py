"""本地 HTTP/HTTPS 代理引擎。

工作方式
--------
* 应用被本工具启动时，环境变量里的 ``HTTPS_PROXY`` 指向本机端口；
* 对 ``CONNECT`` 请求，默认做「透明隧道」：只把连接的目标主机换掉，TLS 端到端不变，
  因此不需要安装证书，也不会破坏证书校验（目标需能对原域名出示有效证书）；
* 打开 HTTPS 解密后，代理用本地 CA 现场签发对应主机的证书，能看到完整 URL，
  也能把请求转发到完全不同的域名/IP（此时 Host 头可选择性改写）。

所有流量信息以 dict 事件的形式通过 ``on_event`` 回调抛给 UI 线程。
"""

from __future__ import annotations

import asyncio
import ssl
import threading
import time
import uuid
from typing import Callable, Optional
from urllib.parse import urlsplit

from .rules import Rule, apply_rules, format_address

HEAD_LIMIT = 256 * 1024
HEAD_TIMEOUT = 60
CONNECT_TIMEOUT = 20
TLS_TIMEOUT = 25
RELAY_GRACE = 120
PROGRESS_INTERVAL = 1.2


class ProxyError(Exception):
    """代理层的可预期错误。"""


def _now() -> str:
    return time.strftime("%H:%M:%S")


def parse_request_head(head: bytes) -> tuple[str, str, str, list[tuple[str, str]]]:
    try:
        text = head.decode("latin-1")
    except Exception as exc:  # pragma: no cover - latin-1 不会失败
        raise ProxyError(f"请求头编码无效：{exc}") from exc
    lines = text.split("\r\n")
    if not lines or not lines[0]:
        raise ProxyError("空请求")
    parts = lines[0].split(" ")
    if len(parts) < 2:
        raise ProxyError("请求行无效")
    method = parts[0].upper()
    target = parts[1]
    version = parts[2] if len(parts) > 2 else "HTTP/1.1"
    headers: list[tuple[str, str]] = []
    for line in lines[1:]:
        if not line:
            continue
        if ":" not in line:
            continue
        name, _, value = line.partition(":")
        headers.append((name.strip(), value.strip()))
    return method, target, version, headers


def header_get(headers: list[tuple[str, str]], name: str, default: str = "") -> str:
    low = name.lower()
    for key, value in headers:
        if key.lower() == low:
            return value
    return default


def parse_response_head(head: bytes) -> tuple[str, list[tuple[str, str]]]:
    text = head.decode("latin-1")
    lines = text.split("\r\n")
    status_line = lines[0] if lines else "HTTP/1.1 502 Bad Gateway"
    headers: list[tuple[str, str]] = []
    for line in lines[1:]:
        if not line:
            continue
        if ":" not in line:
            continue
        name, _, value = line.partition(":")
        headers.append((name.strip(), value.strip()))
    return status_line, headers


def status_code_of(status_line: str) -> str:
    parts = status_line.split(" ")
    if len(parts) >= 2 and parts[1].isdigit():
        return parts[1]
    return "?"


def split_authority(authority: str) -> tuple[str, int]:
    authority = authority.strip()
    if not authority:
        raise ProxyError("缺少目标地址")
    if authority.startswith("["):
        end = authority.find("]")
        if end < 0:
            raise ProxyError("IPv6 地址格式无效")
        host = authority[1:end]
        rest = authority[end + 1:]
        if rest.startswith(":") and rest[1:].isdigit():
            return host, int(rest[1:])
        return host, 443
    if ":" in authority:
        host, _, port_text = authority.rpartition(":")
        if port_text.isdigit():
            return host, int(port_text)
    return authority, 443


def _rebuild_response_head(status_line: str, headers: list[tuple[str, str]]) -> bytes:
    skip = {"connection", "keep-alive", "proxy-connection"}
    lines = [status_line]
    for name, value in headers:
        if name.lower() in skip:
            continue
        lines.append(f"{name}: {value}")
    lines.append("Connection: close")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")


class ProxyServer:
    """在独立线程里运行一个 asyncio 代理，监听 ``127.0.0.1:port``。"""

    def __init__(
        self,
        port: int,
        rules_provider: Callable[[], list[Rule]],
        on_event: Callable[[dict], None],
        mitm=None,
        upstream: str = "",
    ):
        self.port = int(port)
        self._rules_provider = rules_provider
        self._on_event = on_event
        self._mitm = mitm
        self.upstream = (upstream or "").strip()
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Optional[asyncio.AbstractServer] = None
        self._tasks: set[asyncio.Task] = set()
        self._ready = threading.Event()
        self._error: Optional[BaseException] = None
        self._serving = False

    # ------------------------------------------------------------------ 生命周期
    def start(self, timeout: float = 8.0) -> int:
        if self._thread and self._thread.is_alive():
            return self.port
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(target=self._run, name=f"urlmapper-proxy-{self.port}", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise ProxyError("代理启动超时")
        if self._error is not None:
            raise ProxyError(f"代理启动失败：{self._error}")
        return self.port

    def stop(self, timeout: float = 6.0) -> None:
        loop = self._loop
        if loop is not None and self._serving:
            def _shutdown() -> None:
                self._serving = False
                if self._server is not None:
                    self._server.close()
                for task in list(self._tasks):
                    task.cancel()
                loop.stop()

            try:
                loop.call_soon_threadsafe(_shutdown)
            except RuntimeError:
                pass
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
            if thread.is_alive():
                # 极端情况下不要卡住 UI，线程是 daemon，交给解释器回收。
                pass
        self._thread = None
        self._loop = None
        self._server = None
        self._serving = False
        self._tasks.clear()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._serving)

    # ------------------------------------------------------------------ 线程入口
    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            self._server = loop.run_until_complete(
                asyncio.start_server(self._client, "127.0.0.1", self.port, limit=HEAD_LIMIT, reuse_address=False)
            )
            self._serving = True
        except BaseException as exc:  # noqa: BLE001 - 统一交给 start() 报错
            self._error = exc
            self._ready.set()
            loop.close()
            return
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            try:
                pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ 事件
    def _emit(self, event: dict) -> None:
        try:
            self._on_event(event)
        except Exception:
            pass

    def _traffic(
        self,
        eid: str,
        phase: str,
        addr: str,
        action: str,
        target: str,
        status: str,
        note: str = "",
        byte_count: int = 0,
        error: bool = False,
    ) -> None:
        self._emit(
            {
                "kind": "traffic",
                "id": eid,
                "phase": phase,
                "time": _now(),
                "addr": addr,
                "action": action,
                "target": target,
                "status": status,
                "note": note,
                "bytes": byte_count,
                "error": error,
            }
        )

    def _log(self, level: str, message: str) -> None:
        self._emit({"kind": "log", "level": level, "msg": message, "time": _now()})

    # ------------------------------------------------------------------ 请求分发
    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        try:
            await self._dispatch(reader, writer)
        except asyncio.CancelledError:
            raise
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        except ProxyError as exc:
            await self._send_error(writer, 400, str(exc))
        except asyncio.TimeoutError:
            self._log("warn", "请求超时")
        except Exception as exc:  # noqa: BLE001 - 单条连接出错不应影响整体
            self._log("error", f"代理处理出错：{exc!r}")
        finally:
            if task is not None:
                self._tasks.discard(task)
            await self._close_writer(writer)

    async def _dispatch(self, reader, writer) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HEAD_TIMEOUT)
        except asyncio.LimitOverrunError as exc:
            raise ProxyError("请求头过大") from exc
        method, target, version, headers = parse_request_head(head)
        if method == "CONNECT":
            await self._handle_connect(reader, writer, target)
        else:
            await self._handle_plain(reader, writer, method, target, version, headers)

    # ------------------------------------------------------------------ 隧道模式
    async def _handle_connect(self, reader, writer, authority: str) -> None:
        host, port = split_authority(authority)
        rules = self._rules_provider()
        _new_scheme, new_host, new_port, _new_path, rule = apply_rules(rules, "https", host, port, "", tunnel=True)
        addr = format_address("https", host, port)
        action = "改写" if rule else "直达"
        target_text = f"{new_host}:{new_port}" if rule else ""

        if self._mitm is not None and self._mitm.enabled:
            await self._send_connect_ok(writer)
            await self._mitm_exchange(reader, writer, host, port)
            return

        eid = uuid.uuid4().hex[:10]
        self._traffic(eid, "start", addr, action, target_text, "连接中")
        try:
            up_reader, up_writer = await self._open_tcp(new_host, new_port)
        except Exception as exc:  # noqa: BLE001
            self._traffic(eid, "end", addr, action, target_text, "失败", str(exc), error=True)
            await self._send_error(writer, 502, f"无法连接 {new_host}:{new_port}：{exc}")
            return

        await self._send_connect_ok(writer)
        self._traffic(eid, "progress", addr, action, target_text, "隧道已建立")
        stats = {"up": 0, "down": 0}
        try:
            await self._relay(reader, writer, up_reader, up_writer, stats, eid, addr, action, target_text)
        finally:
            await self._close_writer(up_writer)
            self._traffic(eid, "end", addr, action, target_text, "完成", byte_count=stats["down"])

    async def _relay(self, cr, cw, sr, sw, stats: dict, eid: str, addr: str, action: str, target_text: str) -> None:
        async def copy(src, dst, key: str) -> None:
            last = 0.0
            try:
                while True:
                    data = await src.read(65536)
                    if not data:
                        break
                    dst.write(data)
                    await dst.drain()
                    stats[key] += len(data)
                    now = time.monotonic()
                    if now - last >= PROGRESS_INTERVAL:
                        last = now
                        self._traffic(
                            eid, "progress", addr, action, target_text,
                            "传输中",
                            byte_count=stats["down"] + stats["up"],
                        )
            except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
                pass
            finally:
                try:
                    if not dst.transport.is_closing():
                        dst.write_eof()
                except Exception:
                    pass

        up_task = asyncio.create_task(copy(cr, sw, "up"))
        down_task = asyncio.create_task(copy(sr, cw, "down"))
        done, pending = await asyncio.wait({up_task, down_task}, return_when=asyncio.FIRST_COMPLETED)
        if pending:
            await asyncio.wait(pending, timeout=RELAY_GRACE)
        for task in list(done) + list(pending):
            if not task.done():
                task.cancel()

    # ------------------------------------------------------------------ 明文 HTTP
    async def _handle_plain(self, reader, writer, method, target, version, headers) -> None:
        if target.lower().startswith("http://"):
            parts = urlsplit(target)
            host = parts.hostname or ""
            port = parts.port or 80
            path = (parts.path or "/")
            if parts.query:
                path += "?" + parts.query
        else:
            host_header = header_get(headers, "Host")
            host, port = split_authority(host_header or "")
            if header_get(headers, "Host") and ":" not in (host_header or ""):
                port = 80
            path = target if target.startswith("/") else "/" + target
        if not host:
            raise ProxyError("请求缺少 Host")

        rules = self._rules_provider()
        new_scheme, new_host, new_port, new_path, rule = apply_rules(rules, "http", host, port, path)
        addr = format_address("http", host, port, path)
        action = "改写" if rule else "直达"
        target_text = format_address(new_scheme, new_host, new_port, new_path) if rule else ""
        eid = uuid.uuid4().hex[:10]
        self._traffic(eid, "start", addr, action, target_text, "连接中")

        body = await self._read_request_body(reader, headers)
        if body is None:
            self._traffic(eid, "end", addr, action, target_text, "跳过", "暂不支持分块上传", error=True)
            await self._send_error(writer, 501, "暂不支持分块上传的请求体")
            return

        host_for_header = new_host if (rule and rule.send_target_host) else host
        default_new_port = 443 if new_scheme == "https" else 80
        if new_port == default_new_port:
            host_value = host_for_header
        else:
            host_value = f"{host_for_header}:{new_port}"
        lines = [f"{method} {new_path} {version}"]
        for name, value in headers:
            low = name.lower()
            if low in ("host", "connection", "keep-alive", "proxy-connection"):
                continue
            lines.append(f"{name}: {value}")
        lines.append(f"Host: {host_value}")
        lines.append("Connection: close")
        request = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body

        try:
            if new_scheme == "https":
                up_reader, up_writer = await self._open_tls(
                    new_host, new_port, bool(rule and rule.ignore_upstream_cert)
                )
            elif self.upstream:
                url = f"http://{new_host}" + ("" if new_port == 80 else f":{new_port}") + new_path
                request = request.replace(
                    f"{method} {new_path} {version}".encode("latin-1"),
                    f"{method} {url} {version}".encode("latin-1"),
                    1,
                )
                up_reader, up_writer = await self._open_upstream_raw()
            else:
                up_reader, up_writer = await self._open_tcp(new_host, new_port)
        except Exception as exc:  # noqa: BLE001
            self._traffic(eid, "end", addr, action, target_text, "失败", str(exc), error=True)
            await self._send_error(writer, 502, f"无法连接 {new_host}:{new_port}：{exc}")
            return

        try:
            up_writer.write(request)
            await up_writer.drain()
            response_head = await asyncio.wait_for(up_reader.readuntil(b"\r\n\r\n"), HEAD_TIMEOUT)
            status_line, response_headers = parse_response_head(response_head)
            code = status_code_of(status_line)
            writer.write(_rebuild_response_head(status_line, response_headers))
            await writer.drain()
            stats = {"down": 0, "up": 0}
            length = header_get(response_headers, "Content-Length")
            if length.isdigit():
                await self._pump(up_reader, writer, stats, eid, addr, action, target_text, limit=int(length))
            else:
                await self._pump(up_reader, writer, stats, eid, addr, action, target_text)
            self._traffic(eid, "end", addr, action, target_text, code, byte_count=stats["down"])
        except Exception as exc:  # noqa: BLE001
            self._traffic(eid, "end", addr, action, target_text, "失败", str(exc), error=True)
        finally:
            await self._close_writer(up_writer)

    # ------------------------------------------------------------------ HTTPS 解密
    async def _mitm_exchange(self, reader, writer, host: str, port: int) -> None:
        try:
            context = self._mitm.leaf_context(host)
        except Exception as exc:  # noqa: BLE001
            self._log("error", f"生成本地证书失败（{host}）：{exc}")
            await self._send_error(writer, 502, "本地证书生成失败")
            return
        try:
            await writer.start_tls(context, ssl_handshake_timeout=TLS_TIMEOUT)
        except Exception as exc:  # noqa: BLE001
            self._log("warn", f"HTTPS 解密握手失败（{host}）：{exc}")
            return

        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HEAD_TIMEOUT)
        except Exception:
            return
        method, target, version, headers = parse_request_head(head)
        if target.lower().startswith("https://") or target.lower().startswith("http://"):
            parts = urlsplit(target)
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
        else:
            path = target or "/"

        rules = self._rules_provider()
        new_scheme, new_host, new_port, new_path, rule = apply_rules(rules, "https", host, port, path)
        addr = format_address("https", host, port, path)
        action = "改写" if rule else "直达"
        target_text = format_address(new_scheme, new_host, new_port, new_path) if rule else ""
        eid = uuid.uuid4().hex[:10]
        self._traffic(eid, "start", addr, action, target_text, "连接中")

        body = await self._read_request_body(reader, headers)
        if body is None:
            self._traffic(eid, "end", addr, action, target_text, "跳过", "暂不支持分块上传", error=True)
            await self._send_error(writer, 501, "暂不支持分块上传的请求体")
            return

        host_for_header = new_host if (rule and rule.send_target_host) else host
        default_new_port = 443 if new_scheme == "https" else 80
        host_value = host_for_header if new_port == default_new_port else f"{host_for_header}:{new_port}"
        lines = [f"{method} {new_path} {version}"]
        for name, value in headers:
            low = name.lower()
            if low in ("host", "connection", "keep-alive", "proxy-connection"):
                continue
            lines.append(f"{name}: {value}")
        lines.append(f"Host: {host_value}")
        lines.append("Connection: close")
        request = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body

        ignore_cert = bool(rule and rule.ignore_upstream_cert)
        try:
            if new_scheme == "https":
                up_reader, up_writer = await self._open_tls(new_host, new_port, ignore_cert)
            else:
                up_reader, up_writer = await self._open_tcp(new_host, new_port)
        except Exception as exc:  # noqa: BLE001
            self._traffic(eid, "end", addr, action, target_text, "失败", str(exc), error=True)
            await self._send_error(writer, 502, f"无法连接 {new_host}:{new_port}：{exc}")
            return

        try:
            up_writer.write(request)
            await up_writer.drain()
            response_head = await asyncio.wait_for(up_reader.readuntil(b"\r\n\r\n"), HEAD_TIMEOUT)
            status_line, response_headers = parse_response_head(response_head)
            code = status_code_of(status_line)
            writer.write(_rebuild_response_head(status_line, response_headers))
            await writer.drain()
            stats = {"down": 0, "up": 0}
            length = header_get(response_headers, "Content-Length")
            if length.isdigit():
                await self._pump(up_reader, writer, stats, eid, addr, action, target_text, limit=int(length))
            else:
                await self._pump(up_reader, writer, stats, eid, addr, action, target_text)
            self._traffic(eid, "end", addr, action, target_text, code, byte_count=stats["down"])
        except Exception as exc:  # noqa: BLE001
            self._traffic(eid, "end", addr, action, target_text, "失败", str(exc), error=True)
        finally:
            await self._close_writer(up_writer)

    # ------------------------------------------------------------------ 基础能力
    async def _read_request_body(self, reader, headers) -> bytes | None:
        length = header_get(headers, "Content-Length")
        if length:
            if not length.isdigit():
                raise ProxyError("Content-Length 无效")
            try:
                return await asyncio.wait_for(reader.readexactly(int(length)), HEAD_TIMEOUT)
            except asyncio.IncompleteReadError:
                raise ProxyError("请求体不完整") from None
        encoding = header_get(headers, "Transfer-Encoding").lower()
        if "chunked" in encoding:
            return None
        return b""

    async def _pump(self, reader, writer, stats: dict, eid: str, addr: str, action: str, target_text: str, limit: int | None = None) -> None:
        last = 0.0
        remaining = limit
        while True:
            if remaining is not None:
                if remaining <= 0:
                    break
                chunk = min(65536, remaining)
            else:
                chunk = 65536
            data = await reader.read(chunk)
            if not data:
                break
            writer.write(data)
            await writer.drain()
            stats["down"] += len(data)
            if remaining is not None:
                remaining -= len(data)
            now = time.monotonic()
            if now - last >= PROGRESS_INTERVAL:
                last = now
                self._traffic(
                    eid, "progress", addr, action, target_text,
                    "接收中", byte_count=stats["down"],
                )

    async def _open_tcp(self, host: str, port: int):
        if self.upstream:
            up_host, up_port = split_authority(self.upstream)
            if "://" in up_host:
                up_host = up_host.split("://", 1)[1]
            reader, writer = await asyncio.wait_for(asyncio.open_connection(up_host, up_port), CONNECT_TIMEOUT)
            writer.write(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("latin-1"))
            await writer.drain()
            response = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), CONNECT_TIMEOUT)
            first_line = response.split(b"\r\n", 1)[0]
            if b" 200 " not in first_line + b" ":
                await self._close_writer(writer)
                raise ProxyError(f"上游代理拒绝连接：{first_line.decode('latin-1', 'replace')}")
            return reader, writer
        return await asyncio.wait_for(asyncio.open_connection(host, port), CONNECT_TIMEOUT)

    async def _open_upstream_raw(self):
        up_host, up_port = split_authority(self.upstream)
        if "://" in up_host:
            up_host = up_host.split("://", 1)[1]
        return await asyncio.wait_for(asyncio.open_connection(up_host, up_port), CONNECT_TIMEOUT)

    async def _open_tls(self, host: str, port: int, ignore_cert: bool = False):
        if ignore_cert:
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        else:
            context = ssl.create_default_context()
        reader, writer = await self._open_tcp(host, port)
        try:
            await writer.start_tls(context, server_hostname=host, ssl_handshake_timeout=TLS_TIMEOUT)
        except Exception:
            await self._close_writer(writer)
            raise
        return reader, writer

    async def _send_connect_ok(self, writer) -> None:
        writer.write(b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: URLMapper\r\n\r\n")
        await writer.drain()

    async def _send_error(self, writer, code: int, message: str) -> None:
        try:
            body = message.encode("utf-8", "replace")
            head = (
                f"HTTP/1.1 {code} URLMapper\r\n"
                "Content-Type: text/plain; charset=utf-8\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("latin-1")
            writer.write(head + body)
            await writer.drain()
        except Exception:
            pass

    @staticmethod
    async def _close_writer(writer) -> None:
        try:
            if not writer.is_closing():
                writer.close()
            await asyncio.wait_for(writer.wait_closed(), 2)
        except Exception:
            pass
