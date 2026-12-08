# URLMapper

**See and redirect the exact download URLs an app uses — per app, no system proxy changes.**

URLMapper is a small Windows desktop tool. It launches a chosen program with its own local
HTTP/HTTPS proxy, shows every request that program makes (host, path, size), and rewrites the
destination by rule, e.g. `https://huggingface.co` → `https://hf-mirror.com`.

中文简介：给指定应用单独起一个本地代理，实时看到它下载时访问的地址，并按规则改到镜像/别名主机；
默认「隧道模式」零配置，需要看完整 URL 或跨域名改写时再开启 HTTPS 解密。

## Features

- Per-app proxy: each app gets its own local port, only traffic it starts is affected.
- Live activity table: host, full URL (when decrypted), rule hit, HTTP status and bytes.
- Rules: `from URL → to URL`, wildcard / `re:` host patterns, optional path prefix rewrite.
- Two modes:
  - **Tunnel** (default): only swaps the CONNECT target, no certificate needed. Works when the
    replacement host presents a certificate valid for the original host (same-domain aliases).
  - **HTTPS decryption** (optional): local CA, full URLs, cross-domain and self-signed targets.
    Injects `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` / `NODE_EXTRA_CA_CERTS`
    into the launched app.
- Optional upstream proxy chaining (e.g. `127.0.0.1:7897`).
- Light / dark theme, draggable columns, copy rows with Ctrl+C, minimize to tray.
- Single-file exe, no Python required on the target machine.

## Screenshots

![main light](screenshots/main-light.png)

![main dark](screenshots/main-dark.png)

![activity](screenshots/activity.png)

## Quick start

1. Download `URLMapper.exe` from Releases, double-click it.
2. **添加应用…** → choose the program.
3. **＋ 添加…** a rule, e.g. `https://huggingface.co` → `https://hf-mirror.com`.
   For mirrors tick **向目标发送目标主机名** (rewrite Host) — without it many mirrors answer
   200 with an empty body.
4. For cross-domain rewrites tick **解密 HTTPS** and install the local CA once.
5. **▶ 启动应用**, then use the app normally.

The target program must be started from URLMapper so it inherits the proxy environment.

## Build from source

```powershell
python -m pip install -r requirements.txt pyinstaller
python -m unittest discover -s tests
powershell -ExecutionPolicy Bypass -File build.ps1
```

`dist/URLMapper.exe` is a single-file build (PyInstaller, onefile, windowed).

## How it works

The launcher injects `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY=http://127.0.0.1:<port>` and starts the
program with `QProcess`. A local asyncio proxy logs CONNECT/HTTP requests and applies the app's
rules. With decryption enabled, the proxy mints per-host certificates from a local CA and
re-writes the request target (and optionally the Host header) before forwarding upstream.

## Limitations

- Only programs that honour `HTTP(S)_PROXY` are supported.
- Tunnel mode cannot see paths and needs the replacement host to serve a valid certificate for
  the original hostname.
- Decryption may not work with clients using pinned certificates or built-in root stores.
- No UDP/QUIC, no hosts-file or driver-level interception.

## License

MIT — see [LICENSE](LICENSE).
