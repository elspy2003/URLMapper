"""启动目标程序，并把代理与证书环境变量注入给它。"""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

PROXY_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)
CA_VARS = (
    "SSL_CERT_FILE",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "NODE_EXTRA_CA_CERTS",
    "GIT_SSL_CAINFO",
    "AWS_CA_BUNDLE",
    "PIP_CERT",
)


def split_args(text: str) -> list[str]:
    """按 Windows 命令行习惯拆分参数（反斜杠按字面处理，引号内可含空格）。"""
    args: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for char in text or "":
        if quote:
            if char == quote:
                quote = None
            else:
                current.append(char)
            continue
        if char in "\"'":
            quote = char
        elif char.isspace():
            if current:
                args.append("".join(current))
                current = []
        else:
            current.append(char)
    if current:
        args.append("".join(current))
    return args


def proxy_environment(port: int, ca_cert: str | None = None) -> dict[str, str]:
    """生成需要覆盖的环境变量。"""
    proxy = f"http://127.0.0.1:{int(port)}"
    env = {name: proxy for name in PROXY_VARS}
    env["NO_PROXY"] = "localhost,127.0.0.1,::1"
    env["no_proxy"] = "localhost,127.0.0.1,::1"
    if ca_cert:
        for name in CA_VARS:
            env[name] = ca_cert
    return env


class AppProcess(QObject):
    """对 QProcess 的薄封装：启动、读输出、结束。"""

    started = pyqtSignal()
    finished = pyqtSignal(int, str)
    output = pyqtSignal(str)

    def __init__(self, program: str, args_text: str, env_overrides: dict[str, str], parent=None):
        super().__init__(parent)
        self.program = program
        self._failure = ""
        self._proc = QProcess(self)
        self._proc.setProgram(program)
        # Windows 上直接交给系统解析参数，避免自行拆分时破坏含空格/反斜杠的路径。
        if args_text and hasattr(self._proc, "setNativeArguments"):
            self._proc.setNativeArguments(args_text)
        else:
            self._proc.setArguments(split_args(args_text))
        self._proc.setWorkingDirectory(str(Path(program).parent))
        self._proc.setProcessChannelMode(QProcess.MergedChannels)

        environment = QProcessEnvironment.systemEnvironment()
        for key, value in env_overrides.items():
            environment.insert(key, value)
        self._proc.setProcessEnvironment(environment)

        self._proc.started.connect(self.started.emit)
        self._proc.readyReadStandardOutput.connect(self._read_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)

    def start(self) -> None:
        self._proc.start()

    def _read_output(self) -> None:
        data = bytes(self._proc.readAllStandardOutput())
        if data:
            self.output.emit(data.decode("utf-8", "replace"))

    def _on_error(self, error) -> None:
        if error == QProcess.FailedToStart:
            self._failure = self._proc.errorString() or "程序启动失败"

    def _on_finished(self, code: int, status) -> None:
        message = self._failure or ("正常退出" if code == 0 else f"退出码 {code}")
        self.finished.emit(int(code), message)

    def running(self) -> bool:
        return self._proc.state() != QProcess.NotRunning

    def pid(self) -> int:
        return int(self._proc.processId())

    def stop(self) -> None:
        if not self.running():
            return
        self._proc.terminate()
        QTimer.singleShot(2500, self._force_kill)

    def stop_and_wait(self, msec: int = 2000) -> None:
        """终止进程并等待退出（用于替换整个应用列表之前）。"""
        if not self.running():
            return
        self._proc.terminate()
        if not self._proc.waitForFinished(msec):
            self._proc.kill()
            self._proc.waitForFinished(1500)

    def _force_kill(self) -> None:
        if self.running():
            self._proc.kill()
