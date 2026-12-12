"""Run without arguments for a camera-free demo. See README before using --usb."""

import argparse
import sys
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from tether import FIELDS, SonyUSB, save_original

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "docs/brand/event-station-hero.webp"


class Simulator:
    """Static sample in memory. Does not load the USB library."""

    pending = False

    def open(self):
        self.data = SAMPLE.read_bytes()
        return "Sony a7R IV   /   Demo"

    def settings(self):
        return {
            "ISO": "400",
            "F_NUMBER": "f/4",
            "SHUTTER_SPEED": "1/160 s",
            "WHITE_BALANCE": "Daylight",
            "FOCUS_MODE": "AF-S",
            "CAPTURE_MODE": "Single",
            "IMAGE_SAVE_DESTINATION": "Memory only",
        }

    def preview(self):
        return self.data

    def shoot(self, stop):
        self.pending = not stop.wait(0.16)

    def poll(self):
        if self.pending:
            self.pending = False
            return self.data

    def close(self):
        pass


class Session(QThread):
    ready = Signal(str, str)
    settings = Signal(dict)
    frame = Signal(bytes)
    photo = Signal(bytes, str)
    notice = Signal(str)
    failed = Signal(str)

    def __init__(self, backend, folder):
        super().__init__()
        self.backend, self.folder = backend, folder
        self.stop = threading.Event()
        self.live = threading.Event()
        self.request = threading.Event()

    def run(self):
        try:
            model = self.backend.open()
            if self.folder:
                self.folder.mkdir(parents=True, exist_ok=False)
            self.settings.emit(self.backend.settings())
            self.ready.emit(model, str(self.folder or "Sample image in memory"))
            deadline = last_read = last_frame = 0
            misses = 0
            while not self.stop.wait(0.07):
                data = self.backend.poll()
                if data is not None:
                    self.live.clear()
                    self.request.clear()
                    name = (
                        save_original(self.folder, data).name
                        if self.folder
                        else "Demo shot"
                    )
                    self.photo.emit(data, name)
                    deadline = 0
                elif deadline:
                    if time.monotonic() > deadline:
                        raise RuntimeError(
                            "No file after release. Verify before reconnecting."
                        )
                elif self.request.is_set():
                    self.request.clear()
                    self.backend.shoot(self.stop)
                    deadline = time.monotonic() + 12
                elif self.live.is_set() and time.monotonic() - last_frame > 0.12:
                    buf = self.backend.preview()
                    last_frame = time.monotonic()
                    if buf:
                        self.frame.emit(buf)
                        misses = 0
                    else:
                        misses += 1
                        if misses >= 10:
                            self.live.clear()
                            self.notice.emit(
                                "Preview unavailable. Try the physical shutter."
                            )
                            misses = 0
                if time.monotonic() - last_read > 2 and not deadline:
                    self.settings.emit(self.backend.settings())
                    last_read = time.monotonic()
        except Exception as exc:  # noqa: BLE001 - report all errors crossing the native worker boundary
            self.failed.emit(str(exc))
        finally:
            try:
                self.backend.close()
            except Exception as exc:  # noqa: BLE001 - report cleanup failures to the operator
                self.failed.emit(str(exc))


def label(text, name=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w


class Panel(QWidget):
    def __init__(self, usb=False):
        super().__init__()
        self.usb = usb
        self.session = self.pix = None
        self.count = 0
        self.setWindowTitle("FocalCircuit   /   Camera trial")
        self.setWindowIcon(QIcon(str(ROOT / "icon.svg")))
        self.resize(1050, 615)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 20)
        outer.setSpacing(16)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QIcon(str(ROOT / "logo.svg")).pixmap(184, 44))
        header.addWidget(logo)
        header.addStretch()
        header.addWidget(
            label(
                "USB TRIAL   /   REAL CAMERA" if usb else "SIMULATOR   /   NO CAMERA",
                "mode",
            )
        )
        outer.addLayout(header)
        body = QHBoxLayout()
        body.setSpacing(22)
        outer.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 1)
        self.view = label("Connect one camera in USB PC Remote mode.", "screen")
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.view.setMinimumSize(320, 230)
        left.addWidget(self.view, 1)
        strip = QHBoxLayout()
        self.caption = label("Waiting for connection")
        self.counter = label("0 received", "muted")
        strip.addWidget(self.caption, 1)
        strip.addWidget(self.counter)
        left.addLayout(strip)
        side = QFrame()
        side.setFixedWidth(302)
        side.setObjectName("side")
        body.addWidget(side)
        controls = QVBoxLayout(side)
        controls.setContentsMargins(17, 17, 17, 17)
        controls.setSpacing(12)
        self.model = label("Camera disconnected", "title")
        controls.addWidget(self.model)
        self.link = QPushButton("Connect USB" if usb else "Start demo")
        self.link.clicked.connect(self.toggle)
        controls.addWidget(self.link)
        controls.addSpacing(5)
        controls.addWidget(label("CAMERA SETTINGS   /   READ ONLY", "small"))
        self.values = {}
        for key, name in FIELDS.items():
            row = QHBoxLayout()
            row.addWidget(label(name, "muted"))
            self.values[key] = value = label("—")
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            row.addWidget(value, 1)
            controls.addLayout(row)
        controls.addStretch()
        self.live = QPushButton("Live view" if usb else "Sample preview")
        self.live.setCheckable(True)
        self.live.clicked.connect(self.preview)
        self.capture = QPushButton(
            "Take one photo     F8" if usb else "Simulate shot     F8"
        )
        self.capture.setObjectName("primary")
        self.capture.clicked.connect(self.shoot)
        key = QShortcut(QKeySequence("F8"), self)
        key.setAutoRepeat(False)
        key.activated.connect(self.shoot)
        for btn in (self.live, self.capture):
            btn.setEnabled(False)
            controls.addWidget(btn)
        self.status = label(
            "Use Single Shooting, JPEG Fine and a writable card. Check backup on the body."
            if usb
            else "Starting simulator…",
            "muted",
        )
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(self.status)
        self.setStyleSheet("""
            QWidget {background:#101321;color:#f4f6fc;font:14px 'Segoe UI',sans-serif}
            QFrame#side {background:#191f34;border-radius:12px}
            QLabel {background:transparent}
            #title {font-weight:600;font-size:18px}
            #screen {background:#080b14;color:#bbc3dc}
            #muted {color:#bbc3dc}
            #small,#mode {font-size:12px;font-weight:600;color:#a9b8ff}
            #mode {padding:8px 12px;border:1px solid #414c76;border-radius:6px}
            QPushButton {background:#293350;padding:10px;border-radius:7px}
            QPushButton:checked {background:#314175;color:#d6deff}
            QPushButton#primary {background:#3657f4;color:white;font-weight:600;padding:14px}
            QPushButton:hover,QPushButton#primary:hover {background:#4a66ec}
            QPushButton:disabled,QPushButton#primary:disabled {background:#24293c;color:#8992ae}
        """)
        if not usb:
            self.toggle()

    def toggle(self):
        self.link.setEnabled(False)
        self.capture.setEnabled(False)
        self.live.setEnabled(False)
        if self.session is not None:
            self.status.setText("Disconnecting…")
            self.session.stop.set()
            return
        self.status.setText("Connecting…")
        self.pix = None
        self.view.setText("Waiting for preview")
        self.caption.setText("Connecting")
        self.problem = ""
        folder = None
        if self.usb:
            base = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
            if not base:
                self.status.setText("No Pictures folder available.")
                self.link.setEnabled(True)
                return
            folder = Path(base) / "FocalCircuit-USB-Trials" / uuid.uuid4().hex[:12]
        self.session = worker = Session(SonyUSB() if self.usb else Simulator(), folder)
        worker.ready.connect(self.connected)
        worker.settings.connect(self.readback)
        worker.frame.connect(self.frame)
        worker.photo.connect(self.received)
        worker.notice.connect(self.no_preview)
        worker.failed.connect(self.failure)
        worker.finished.connect(self.disconnected)
        worker.start()

    def readback(self, values):
        for key, item in self.values.items():
            item.setText(values.get(key, "—"))
            item.setToolTip(item.text())

    def connected(self, model, destination):
        self.model.setText(model)
        self.link.setText("Disconnect")
        self.link.setEnabled(True)
        self.capture.setEnabled(True)
        self.live.setEnabled(True)
        self.caption.setText("Ready for a physical shutter press")
        self.status.setText(
            "Trial folder   •   " + destination
            if self.usb
            else "Static sample   •   No device access, files, printing or uploads"
        )
        if not self.usb:
            self.live.click()

    def preview(self):
        if self.live.isChecked():
            self.caption.setText("USB preview" if self.usb else "Sample preview")
            self.session.live.set()
        else:
            self.session.live.clear()
            self.caption.setText("Preview paused")

    def shoot(self):
        if self.capture.isEnabled():
            self.capture.setEnabled(False)
            self.live.setEnabled(False)
            self.link.setEnabled(False)
            self.caption.setText("Waiting for the next file…")
            self.session.request.set()

    def frame(self, data):
        if (
            self.live.isChecked()
            and self.capture.isEnabled()
            and not self.display(data)
        ):
            self.no_preview("Cannot decode preview. Check camera.")

    def no_preview(self, reason):
        self.session.live.clear()
        self.live.setChecked(False)
        self.caption.setText(reason)

    def received(self, data, name):
        self.live.setChecked(False)
        self.count += 1
        self.counter.setText(f"{self.count} received")
        self.caption.setText(
            name if self.display(data) else "Check file • preview failed"
        )
        if not self.session.stop.is_set():
            for btn in (self.live, self.capture, self.link):
                btn.setEnabled(True)

    def display(self, data):
        pix = QPixmap()
        if not pix.loadFromData(data):
            return False
        self.pix = pix
        self.fit()
        return True

    def fit(self):
        if self.pix:
            self.view.setPixmap(
                self.pix.scaled(
                    self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def failure(self, reason):
        self.problem = "Stopped   •   " + reason
        if self.session.folder and self.session.folder.exists():
            self.problem += "   •   Check " + str(self.session.folder)

    def disconnected(self):
        self.session.deleteLater()
        self.session = None
        self.model.setText("Camera disconnected")
        self.status.setText(self.problem or "Disconnected")
        self.caption.setText("Disconnected")
        self.readback({})
        self.link.setText("Connect USB" if self.usb else "Start demo")
        self.link.setEnabled(True)
        self.capture.setEnabled(False)
        self.live.setChecked(False)
        self.live.setEnabled(False)

    def closeEvent(self, event):
        if self.session is not None:
            if self.link.isEnabled():
                self.toggle()
            if not self.session.stop.is_set() or not self.session.wait(2500):
                self.status.setText(
                    "Wait for the current camera operation before closing."
                )
                event.ignore()
                return
        event.accept()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--usb", action="store_true", help="Enable real camera trial")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = Panel(args.usb)
    window.show()
    sys.exit(app.exec())
