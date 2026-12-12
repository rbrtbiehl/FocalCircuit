"""Local, window-only preview for Sony Remote on Windows."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap, QShortcut
from PySide6.QtWidgets import QCheckBox, QDialog, QPushButton, QVBoxLayout

from sony_windows import Mirror, WindowFrames, send_shortcut, show_sony


class RemotePreview(QDialog):
    def __init__(self, host):
        from app import View, button, combo, label, row

        super().__init__(host)
        self.host = host
        self.target = host.cam.target
        self.setWindowTitle("FocalCircuit   /   Live view   •   Sony Remote")
        screen = host.screen().availableGeometry()
        self.resize(min(910, screen.width() - 24), min(635, screen.height() - 48))
        self.backend = None
        self.method = None
        self.fallback_reason = ""
        layout = QVBoxLayout(self)
        self.methods = combo(["Automatic", "Window capture", "Windows thumbnail"])
        self.methods.setToolTip(
            "Automatic tries Window capture first, then switches to a Windows thumbnail if frames stop."
        )
        self.methods.setCurrentIndex(host.preview_method)
        self.status = label("Connecting to Sony Remote…")
        self.status.setTextFormat(Qt.PlainText)
        row(
            layout,
            self.methods,
            self.status,
            button("Reconnect", self.start),
            button("Show Remote", self.bring_forward),
        )
        self.view = View()
        self.view.setWordWrap(True)
        self.view.setTextFormat(Qt.PlainText)
        layout.addWidget(self.view, 1)
        self.message = label("")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.message)
        self.feed = button("Toggle Sony feed", self.toggle_feed)
        self.shortcut = QShortcut(host.shutter_shortcut.key(), self)
        self.shortcut.setAutoRepeat(False)
        self.shortcut.activated.connect(host.shortcut_release)
        self.keep_on_top = QCheckBox("Keep on top")
        self.keep_on_top.setToolTip(host.keep_on_top.toolTip())
        self.keep_on_top.setChecked(host.keep_on_top.isChecked())
        self.keep_on_top.clicked.connect(lambda: host.keep_on_top.click())
        host.keep_on_top.toggled.connect(self.keep_on_top.setChecked)
        row(
            layout,
            self.keep_on_top,
            self.feed,
            button("Shutter", host.release, True),
            button("Back to review", self.close),
        )
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.view.setFocusPolicy(Qt.ClickFocus)
        self.view.setFocus()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.poll)
        self.methods.currentIndexChanged.connect(self.start)
        self.finished.connect(self.cleanup)

    def stop(self):
        self.clock.stop()
        previous, self.backend = self.backend, None
        if previous is not None:
            previous.close()
        self.view.photo = None
        self.view.clear()

    def cleanup(self):
        self.stop()
        if self.host.remote_view is self:
            self.host.remote_view = None
            if self.host.note.text() == "Live view • Sony Remote":
                self.host.note.setText("Live view closed")
        self.deleteLater()

    def start(self):
        self.host.preview_method = self.methods.currentIndex()
        self.fallback_reason = ""
        self.host.note.setText("Live view • Sony Remote")
        self.connect_method(2 if self.host.preview_method == 2 else 1)

    def connect_method(self, method):
        self.stop()
        self.method = method
        self.view.setText("Opening Sony Remote…")
        self.message.setText(
            "Leave Remote restored. Ctrl+L toggles the feed. If the picture already moves, leave it on."
        )
        try:
            if method == 1:
                self.status.setText("Window capture • waiting for frames")
                self.backend = WindowFrames(self.target)
                self.clock.start(50)
            else:
                self.view.clear()
                self.backend = Mirror(int(self.winId()), self.target)
                self.status.setText("Windows thumbnail • check motion")
                self.message.setText(
                    self.fallback_reason
                    + "If blank, select Window capture or click Show Remote."
                )
                self.clock.start(250)
            self.poll()
        except Exception as exc:
            self.failed(exc)

    def failed(self, exc):
        self.stop()
        reason = str(exc)[:225] or type(exc).__name__
        if (
            self.method == 1
            and self.methods.currentIndex() == 0
            and not isinstance(exc, ValueError)
        ):
            self.fallback_reason = reason + " • "
            self.connect_method(2)
            return
        self.status.setText("Preview unavailable")
        self.view.setText("Check Sony Remote, then click Reconnect.")
        self.message.setText(self.fallback_reason + reason)
        self.host.note.setText("Live view • " + reason)

    def poll(self):
        if not self.backend:
            return
        try:
            if self.method == 2:
                self.backend.update(
                    self.view.geometry().getRect(), self.devicePixelRatioF()
                )
                return
            latest = self.backend.poll()
            if latest is None:
                return
            raw, width, height, count = latest
            if len(raw) != 4 * width * height:
                raise RuntimeError("Unexpected Windows preview frame size.")
            # Windows sends BGRA. RGB32 ignores any transparent alpha from the compositor.
            image = QImage(raw, width, height, 4 * width, QImage.Format_RGB32).copy()
            self.view.photo = QPixmap.fromImage(image)
            self.view.fit()
            self.status.setText(f"Window capture • frame {count} • {width} × {height}")
        except Exception as exc:
            self.failed(exc)

    def bring_forward(self):
        try:
            self.host.open_external(show_sony, self.target)
            self.message.setText(
                "Check for motion in Sony Remote. Return here and click Reconnect."
            )
        except Exception as exc:
            self.message.setText(str(exc)[:200])

    def toggle_feed(self):
        self.feed.setEnabled(False)
        owner = int(self.winId())

        def finished(message):
            if self.host.remote_view is self:
                self.message.setText(message)
                self.feed.setEnabled(True)

        self.host.run(
            lambda: send_shortcut("live", owner, selection=self.target),
            lambda _: finished(
                "Ctrl+L sent. Check for a moving picture in Sony Remote."
            ),
            lambda exc: finished(str(exc)),
        )
