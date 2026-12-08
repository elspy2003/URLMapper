"""端到端演示用的目标程序：通过环境变量里的代理下载一个 URL。"""

from __future__ import annotations

import os
import ssl
import sys
import urllib.request

url = sys.argv[1] if len(sys.argv) > 1 else "https://example.com/"
proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or os.environ.get("HTTP_PROXY")
print("HTTPS_PROXY:", proxy, flush=True)
print("SSL_CERT_FILE:", os.environ.get("SSL_CERT_FILE"), flush=True)
print("下载目标:", url, flush=True)

context = ssl.create_default_context()
handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})]
if url.startswith("https://"):
    handlers.append(urllib.request.HTTPSHandler(context=context))
opener = urllib.request.build_opener(*handlers)

with opener.open(urllib.request.Request(url), timeout=30) as response:
    payload = response.read()
    print("status:", response.status, "bytes:", len(payload), flush=True)
