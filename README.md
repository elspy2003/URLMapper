# URLMapper

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D4.svg)](#install)
[![Release](https://img.shields.io/github/v/release/elspy2003/URLMapper)](https://github.com/elspy2003/URLMapper/releases)

**按应用查看下载地址并重定向到镜像的 Windows 小工具 —— 不用改系统代理，也不用装 Python。**
**See and redirect the exact download URLs an app uses — per app, no system proxy changes.**

URLMapper is a Windows desktop tool that launches a chosen program with its own local HTTP/HTTPS
proxy, shows every download URL that program requests (host, path, size, status), and rewrites the
destination by rule. Typical use: when `huggingface.co` or `github.com` is unavailable or slow on
your network, you find a working mirror yourself and tell URLMapper to redirect that app to it —
for example `https://huggingface.co` → `https://hf-mirror.com`, or
`https://github.com` → `https://gh-proxy.org/https://github.com`.

> 中文一句话：**URLMapper 可以按应用显示它实际访问的下载地址，并把这些地址按你的规则改到镜像。**
> 当 `github.com`、`huggingface.co` 打不开或很慢时，**自己找一个可用镜像写进「改为」**，
> 再点「启动应用」即可（工具本身不提供镜像，详见下文「原链接不可用时」）。

中文使用说明（便携包内也带一份）：[deploy/使用说明.txt](deploy/使用说明.txt) ·
中文免责声明：[docs/DISCLAIMER.zh-CN.md](docs/DISCLAIMER.zh-CN.md)

**适合 / Use cases**

- 想知道某个应用下载模型或更新时到底访问了哪些 URL；
- Hugging Face / GitHub 等原链接**不可用或很慢**，想手动改到自己找到的可用镜像；
- 下载出现 0 字节、403、301 或反复重试，需要看清真实请求和目标地址；
- 只想影响指定的一个应用，不想动系统代理。

**关键词 / Keywords**: URLMapper, Windows, HTTP/HTTPS proxy, download URL viewer, URL redirector,
per-app proxy, mirror, Hugging Face mirror, hf-mirror, GitHub mirror, gh-proxy, Strata, download
troubleshooting, 下载地址查看, 下载重定向, 镜像, 按应用代理, HTTPS 解密.

## Intended use

URLMapper is meant for local debugging, mirroring downloads on your own machines, and network
experiments (for example pointing a downloader at a mirror). It is **not** a tool for bypassing
access controls, paywalls, DRM or authentication, and it must not be used to intercept traffic
without the consent of the people involved.

## Features

- Per-app proxy: each app gets its own local port, only traffic it starts is affected.
- Live activity table: host, full URL (when decrypted), rule hit, HTTP status and bytes.
- Rules: `from URL → to URL`, wildcard / `re:` host patterns, optional path prefix rewrite.
  Every rule row has an enable button: bright green "已启用" when active, grey "未启用" when off.
  Each app in the list has a traffic-light LED: green = running, red = exited, off = not started,
  yellow = starting.
  Export / import **all apps' configuration** (every app's id, name, path, arguments, port, switch
  flags and rules) as JSON with the **导出配置… / 导入配置…** buttons next to the rule buttons.
  Import replaces the whole app list; theme/window settings are not part of the file.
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

## Install

### Portable (no installation)

1. Download `URLMapper-portable.zip` from Releases and extract it anywhere — or just grab
   `URLMapper.exe`.
2. Run `URLMapper.exe`. Settings are stored in `%APPDATA%\URLMapper`.

### One-command install (current user, no administrator)

From the extracted folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This copies the program to `%LOCALAPPDATA%\Programs\URLMapper` and creates a Start Menu shortcut.
You can pre-configure a mirror rule for one application at the same time:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -AppPath "D:\Path\YourApp.exe" -DesktopShortcut
```

Uninstall (settings and certificates are kept unless you pass `-RemoveData`):

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

### Manual

Download `URLMapper.exe` from Releases, double-click it, and follow Quick start below.

## Quick start

1. Download `URLMapper.exe` from Releases, double-click it.
2. **添加应用…** → choose the program.
3. **＋ 添加…** a rule, e.g. `https://huggingface.co` → `https://hf-mirror.com`.
   For mirrors tick **向目标发送目标主机名** (rewrite Host) — without it many mirrors answer
   200 with an empty body.
4. For cross-domain rewrites tick **解密 HTTPS** and install the local CA once.
5. **▶ 启动应用**, then use the app normally.

The target program must be started from URLMapper so it inherits the proxy environment.

## When the original link is unavailable: redirect to a mirror

If the original host is unreachable or too slow on your network (for example `github.com` or
`huggingface.co`), URLMapper can send the request to a mirror **that you choose**:

1. **Find a mirror yourself.** Look for a mirror that is reachable from your network and that you
   trust, and check its usage notes and terms. URLMapper does not provide or maintain mirrors.
2. Add a rule mapping the original address to that mirror:
   - Hugging Face: From `https://huggingface.co` → To `https://hf-mirror.com`.
   - GitHub: From `https://github.com` → To `https://gh-proxy.org/https://github.com`
     (this kind of GitHub download proxy expects the original URL as a path prefix; see
     Rule semantics below for how slashes are handled).
3. Tick **向目标发送目标主机名** (rewrite Host) and enable **解密 HTTPS** (install the local CA
   once). Cross-domain/path rewrites do not take effect in tunnel mode.
4. Click **▶ 启动应用** and retry the download. If the mirror still does not work, find another
   mirror and edit the rule's **To** address.

URLMapper does **not** provide, recommend, monitor or guarantee any mirror. Availability,
content, safety, legality and terms of a mirror are the mirror operator's responsibility. The
addresses above are only format examples and may change or disappear; verify a mirror yourself
before using it, and do not use an unknown mirror. Do not use URLMapper to bypass access
controls, paywalls or authentication; if the original service works, prefer not to redirect.

## Rule semantics

- **Full URL in From** (`http://` or `https://`): the rule is a literal string prefix replacement.
  The request URL is compared with **From** as plain text; when it starts with that text, the prefix
  is replaced with **To** and the remaining characters are appended verbatim. No slash is added or
  removed and no validation is done.
  - `https://github.com` → `https://gh-proxy.org/https://github.com` turns
    `https://github.com/a/b` into `https://gh-proxy.org/https://github.com/a/b`.
  - With `.../github.com/` as **To**, the same request becomes
    `https://gh-proxy.org/https://github.com//a/b`.
  - With `https://github.com/` as **From** and `https://gh-proxy.org` as **To**, it becomes
    `https://gh-proxy.orga/b`.
  - Target scheme written in **To** is honoured (`https://` connects with TLS, `http://` plain).
- **Host-only From** (`github.com`, `*.xethub.hf.co`, `re:...`): the original host/port matching is
  kept; the host and port are replaced and the path is preserved.
- Path rewriting only works with **HTTPS decryption** enabled; tunnel mode can only swap the
  target host.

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

## Security and privacy

- The proxy binds to `127.0.0.1` only; configuration, logs and certificates stay on the machine.
  There is no telemetry and nothing is uploaded.
- The local CA private key is stored in `%APPDATA%\URLMapper\ca`; keep `ca-key.pem` private and
  never share it.
- Decryption installs a root CA into the **current user** certificate store. Install it only when
  you need HTTPS decryption, and uninstall it from the app's certificate dialog when you are done.
- Only launch programs through URLMapper that you trust.

## Disclaimer

This software is provided "as is", without warranty of any kind, express or implied, including
but not limited to the warranties of merchantability, fitness for a particular purpose and
non-infringement. In no event shall the authors or copyright holders be liable for any claim,
damages or other liability, whether in an action of contract, tort or otherwise, arising from,
out of or in connection with the software or the use or other dealings in the software.

- Use URLMapper only on devices and applications that you own or are authorised to test, and
  comply with all applicable laws, regulations, corporate policies and third-party terms of
  service.
- HTTPS interception may be restricted in some jurisdictions or by some software agreements.
  You are responsible for determining whether your use is permitted.
- Installing a local CA reduces the security of any client that trusts it. The authors are not
  responsible for misuse, key leakage, data loss or service interruptions.
- This project is not affiliated with, endorsed by or sponsored by Hugging Face, Inc.,
  ModelScope, Strata, or any other third-party project mentioned in the documentation. All
  trademarks belong to their respective owners and are used for identification only.

## License

MIT — see [LICENSE](LICENSE).
