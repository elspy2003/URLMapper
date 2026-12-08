"""URLMapper 入口：双击 exe 后只保留一个窗口。"""

from __future__ import annotations

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import QApplication

from urlmapper.config import Store
from urlmapper.resources import icon_path
from urlmapper.ui.main_dialog import MainDialog

LOCAL_SERVER_NAME = "URLMapper.SingleInstance"


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(True)
    app.setApplicationName("URLMapper")
    app.setApplicationDisplayName("URLMapper")
    icon = icon_path()
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))

    socket = QLocalSocket()
    socket.connectToServer(LOCAL_SERVER_NAME)
    if socket.waitForConnected(300):
        socket.write(b"show")
        socket.flush()
        socket.waitForBytesWritten(300)
        return 0

    QLocalServer.removeServer(LOCAL_SERVER_NAME)
    server = QLocalServer()
    server.listen(LOCAL_SERVER_NAME)

    store = Store()
    window = MainDialog(store)

    def bring_to_front() -> None:
        connection = server.nextPendingConnection()
        if connection is not None:
            connection.deleteLater()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    server.newConnection.connect(bring_to_front)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
