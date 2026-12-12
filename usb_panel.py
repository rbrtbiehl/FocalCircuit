"""Station-side USB controller. Live frames never go to the photo intake queue."""

import time
import uuid
from threading import Event

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from usb_driver import FIELDS


class Tether(QObject):
    changed = Signal()
    notice = Signal(str)
    readings = Signal()

    def __init__(self, h, stack):
        from app import View, label

        super().__init__(h)
        self.h, self.cam, self.stack = h, h.cam, stack
        self.ticket = None
        self.archiving = set()
        self.frames = 0
        self.inbox = h.root / "camera-inbox"
        self.cam.usb.connect(self.handle)
        self.page = QWidget()
        stack.addWidget(self.page)
        box = QHBoxLayout(self.page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(18)
        left = QVBoxLayout()
        box.addLayout(left, 1)
        self.caption = label("Live view", "heading")
        self.view = View()
        self.message = label("")
        self.message.setWordWrap(True)
        left.addWidget(self.caption)
        left.addWidget(self.view, 1)
        left.addWidget(self.message)
        right = QVBoxLayout()
        box.addLayout(right)
        self.controls = Controls(self)
        self.controls.setFixedWidth(354)
        right.addWidget(self.controls)
        right.addStretch()

    @property
    def visible(self):
        return self.stack.currentWidget() == self.page

    def toggle(self):
        if self.visible:
            self.hide()
            return
        if not self.cam.command("preview", True):
            self.h.camera_message(
                "Choose Camera and connect a source before opening Live view."
            )
            return
        self.frames = 0
        self.view.photo = None
        self.view.setText("Waiting for the first frame…")
        self.caption.setText(self.cam.model)
        self.message.setText(
            "Frame here, then use the camera shutter or the station shortcut."
        )
        self.h.live.setText("Back to review")
        self.stack.setCurrentWidget(self.page)
        self.changed.emit()

    def hide(self):
        if self.visible:
            self.cam.command("preview", False)
            self.h.live.setText("Live view")
            self.stack.setCurrentIndex(0)
            self.view.photo = None
            self.view.clear()

    def request(self, physical=False):
        h, cam = self.h, self.cam
        if not cam.connected or cam.stop.is_set() or not cam.direct:
            h.camera_message("Open Camera and connect first.")
            return
        if physical and cam.mode != "sim":
            return
        if h.trigger_pending or cam.pending or cam.changing or self.archiving:
            h.camera_message("Wait for the current camera operation.")
            return
        ticket = uuid.uuid4().hex
        cam.command(
            "physical" if physical else "shoot",
            ticket,
            time.monotonic() + 5,
            cam.sequence,
        )
        if not physical:
            self.ticket = ticket
            h.trigger_pending = Event()
            h.trigger.setEnabled(False)
        h.camera_message("Waiting for one JPEG. Do not press both shutters.")
        self.changed.emit()

    def handle(self, session, event):
        cam, h = self.cam, self.h
        kind, *args = event
        if session != cam.session or cam.stop.is_set():
            return  # late files remain recoverable on disk
        if kind == "ready":
            cam.model, cam.settings = args
            cam.connected = True
            cam.status.emit("Connected • " + cam.model)
            if any(self.inbox.glob("*.jpg")):
                h.camera_message(
                    "Camera ready • Unclaimed JPEGs in camera-inbox. Disconnect to recover."
                )
            self.readings.emit()
        elif kind == "warning":
            h.camera_message(args[0])
        elif kind == "queue":
            cam.pending = args[0]
        elif kind == "settings":
            cam.settings, note = args
            cam.changing = False
            h.camera_message(note)
            self.readings.emit()
        elif kind == "rejected":
            if args[0] == self.ticket:
                h.end_trigger()
            h.camera_message(args[1])
        elif kind == "released" and args[0] == self.ticket:
            h.camera_message("Shutter sent once • Waiting for the camera’s JPEG.")
        elif kind == "file":
            key, name, size, request, reason, data = args
            cam.sequence = int(key.rsplit("_", 1)[1])
            cam.last = f"{name or 'JPEG'}  •  {size[0]} × {size[1]}  •  {time.strftime('%H:%M:%S')}"
            if request and self.ticket == request:
                h.end_trigger()
            elif request:
                reason = "Expired shutter request."
            if reason:
                cam.command("received", key)
                h.camera_message(
                    reason + " Open Camera → Recover JPEG after disconnecting."
                )
            elif key not in self.archiving:
                self.archiving.add(key)
                h.receive(data, "usb:" + key, stored=key)
        elif kind == "frame":
            cam.command("frame-read")
            if self.visible:
                pix = QPixmap()
                if not pix.loadFromData(args[0], "JPEG"):
                    self.hide()
                    h.camera_message(
                        "Invalid preview frame. The camera is still listening for photos."
                    )
                else:
                    self.frames += 1
                    self.caption.setText(f"{cam.model}   •   Live   /   {self.frames}")
                    self.view.photo = pix
                    self.view.fit()
            return
        elif kind == "preview-error":
            self.hide()
            h.camera_message(args[0])
        self.changed.emit()

    def finish(self, key, error=None):
        self.archiving.discard(key)
        if self.cam.session in key:
            self.cam.command("received", key)
        if error is None:
            try:
                # Only the extra staging copy is removed after a durable commit.
                (self.inbox / (key + ".jpg")).unlink(missing_ok=True)
            except OSError as exc:
                error = exc
        if error is not None:
            self.h.camera_message(f"Check camera-inbox • {str(error)[:140]}")
        self.changed.emit()

    def disconnected(self):
        self.cam.changing = False
        self.cam.connected = False
        self.cam.pending = 0
        self.cam.settings = {}
        self.hide()
        self.readings.emit()
        self.changed.emit()


class Controls(QWidget):
    def __init__(self, tether):
        from app import button, label, row

        super().__init__()
        self.tether = tether
        self.cam = tether.cam
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.title = label("Camera settings", "heading")
        box.addWidget(self.title)
        grid = QGridLayout()
        box.addLayout(grid)
        self.fields = {}
        for i, (key, title) in enumerate(FIELDS.items()):
            grid.addWidget(label(title), i, 0)
            if i < 5:
                widget = QComboBox()
                widget.setSizeAdjustPolicy(
                    QComboBox.AdjustToMinimumContentsLengthWithIcon
                )
                widget.setMinimumContentsLength(10)
                widget.activated.connect(lambda index, k=key: self.apply(k, index))
            else:
                widget = QLabel()
                widget.setTextFormat(Qt.PlainText)
            grid.addWidget(widget, i, 1)
            self.fields[key] = widget
        self.refresh = button("Read settings", lambda: self.submit("refresh"))
        self.body = button("Simulate body shutter", lambda: self.tether.request(True))
        row(box, self.refresh, self.body)
        self.status = label("")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        box.addWidget(self.status)
        tether.readings.connect(self.populate)
        tether.changed.connect(self.update_state)
        self.populate()

    def populate(self):
        for key, widget in self.fields.items():
            label, current, choices = self.cam.settings.get(key, ("—", None, []))
            if isinstance(widget, QComboBox):
                widget.clear()
                widget.addItem(label, current)
                for value, text in choices:
                    if current != value:
                        widget.addItem(text, value)
                widget.setToolTip(
                    "Choose a value to apply it to the camera."
                    if choices
                    else "Read only in this camera mode."
                )
            else:
                widget.setText(label)
        self.update_state()

    def update_state(self):
        c = self.cam
        busy = bool(
            c.changing
            or c.pending
            or self.tether.h.trigger_pending
            or self.tether.archiving
        )
        idle = c.connected and not c.stop.is_set() and not busy
        for widget in self.fields.values():
            if isinstance(widget, QComboBox):
                widget.setEnabled(idle and widget.count() > 1)
        self.refresh.setEnabled(idle)
        self.body.setVisible(c.mode == "sim")
        self.body.setEnabled(idle)
        self.status.setText(
            f"Queued {c.pending}   /   Saving {len(self.tether.archiving)}   /   Received {c.sequence}\n{c.last or 'Waiting for first JPEG'}"
        )

    def submit(self, *args):
        if self.cam.command(*args):
            self.cam.changing = True
            self.tether.changed.emit()

    def apply(self, key, index):
        field = self.fields[key]
        if index > 0 and field.isEnabled():
            value = field.itemData(index)
            field.setCurrentIndex(0)
            self.submit("set", key, value)
