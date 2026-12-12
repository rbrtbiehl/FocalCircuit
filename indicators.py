"""Recent observed status. No probe submits a job or uploads a photograph."""

import shutil
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

import printers
from setup_shoot import check_site
from station import PRINT_ONLY, output_mode


class Indicators(QWidget):
    def __init__(self, window):
        super().__init__()
        self.h = window
        self.layout_row = QHBoxLayout(self)
        self.layout_row.setContentsMargins(0, 0, 0, 0)
        self.fields = {}
        self.busy = set()
        self.observed = {}
        self.last_shot = 0
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.refresh)
        self.tick.start(2500)
        self.refresh()

    def light(self, key, state, text, tip):
        if key not in self.fields:
            if key == "cam":
                w = QPushButton()
                w.setCursor(Qt.PointingHandCursor)
                w.clicked.connect(lambda: self.h.camera_connection())
            elif key.startswith("queue-"):
                w = QPushButton()
                w.setCursor(Qt.PointingHandCursor)
                w.clicked.connect(
                    lambda _=False: self.h.open_printers(w.property("queue"))
                )
            else:
                w = QLabel()
                w.setTextFormat(Qt.PlainText)
            self.fields[key] = w
            self.layout_row.addWidget(w)
        w = self.fields[key]
        w.show()
        if key.startswith("queue-"):
            text = text.replace("&", "&&")
            tip += " Click to configure printers."
        if key == "cam":
            tip += " Click for camera settings and capture source."
        w.setText("●  " + text)
        w.setToolTip(tip)
        color = {
            "ok": "#72e4b5",
            "warn": "#ffcb80",
            "bad": "#ff909a",
            "idle": "#bbc3dc",
        }[state]
        w.setStyleSheet(
            f"background:#1b2035;color:{color};padding:5px 9px;border-radius:6px;font-size:13px"
        )

    def probe(self, key, period, fn):
        now = time.monotonic()
        stamp, value = self.observed.get(key, (0, None))
        if key not in self.busy and (not stamp or now - stamp >= period):
            self.busy.add(key)

            def done(result):
                self.observed[key] = (time.monotonic(), result)
                self.busy.discard(key)
                self.refresh()

            self.h.run(fn, done, lambda _: done(False))
        return value if now - stamp < period + 16 else None

    def refresh(self):
        if not self.tick.isActive():
            return
        h = self.h
        if not h.cam.connected or h.cam.stop.is_set():
            self.light(
                "cam",
                "bad",
                "Camera offline",
                "Connect the USB cable and check PC Remote mode.",
            )
        else:
            recent = self.last_shot and time.monotonic() - self.last_shot < 30
            self.light(
                "cam",
                "ok" if recent else "warn",
                (
                    (
                        "Simulator"
                        if h.cam.mode == "sim"
                        else "USB • "
                        + (h.cam.model.split()[0] if h.cam.model else "camera")
                    )
                    if h.cam.direct
                    else {"folder": "Folder", "ftps": "FTPS", "remote": "Remote"}[
                        h.cam.mode
                    ]
                )
                + (" • recent" if recent else " • listening"),
                str(h.cam.model or h.cam.folder or "")
                + (
                    " • New JPEG received in the last 30 seconds."
                    if recent
                    else " • Take a fresh photo to verify transfer."
                ),
            )
        pool = tuple(h.preset.get("pool", []))
        size = h.preset["size"]
        maintenance = h.station.service()
        for k, w in self.fields.items():
            if k.startswith("queue-"):
                w.hide()
        if not pool:
            self.light(
                "queue-empty",
                "idle",
                "Printers • not set",
                "Choose the printer pool in Shoot setup.",
            )
        else:
            counts = self.probe(
                ("printers", pool, size),
                8,
                lambda: printers.backend(False).counts(pool, size),
            )
            for i, name in enumerate(pool):
                text = name if len(name) < 20 else name[:9] + "…" + name[-7:]
                key = "queue-" + str(i)
                if name in maintenance:
                    self.light(key, "warn", text + " • service", maintenance[name])
                elif counts is None:
                    self.light(key, "warn", text + " • checking", name)
                elif not counts or name not in counts:
                    self.light(
                        key,
                        "bad",
                        text + " • check",
                        name + " unavailable or lacks matching borderless media",
                    )
                else:
                    self.light(
                        key,
                        "ok",
                        text + f" • {counts[name]} jobs",
                        name
                        + " • accepting "
                        + size
                        + " photo jobs. Verify the physical tray.",
                    )
                self.fields[key].setProperty("queue", name)
        site, user, password = (
            h.preset.get("site"),
            h.preset.get("user"),
            h.password.text(),
        )
        if output_mode(h.preset) == PRINT_ONLY:
            self.light(
                "wp", "idle", "WordPress • off", "Print only. No uploads or QR sheets."
            )
        elif (
            h.preset["test"]
            or not site
            or not password
            or user != h.user.text()
            or site != h.site.text().strip()
        ):
            self.light(
                "wp",
                "idle",
                "WordPress • inactive",
                "Apply the HTTPS site and application password in Live output.",
            )
        else:
            result = self.probe(
                ("wp", site, user, hash(password)),
                30,
                lambda: check_site(site, user, password) or True,
            )
            state, text = (
                ("warn", "checking")
                if result is None
                else ("ok", "online")
                if result
                else ("bad", "check access")
            )
            self.light(
                "wp",
                state,
                "WordPress • " + text,
                "Last authenticated account check for "
                + site
                + ". Upload permissions are tested in Shoot setup.",
            )
        try:
            space = shutil.disk_usage(h.root).free / 2**30
            self.light(
                "disk",
                "bad" if space < 1 else "warn" if space < 10 else "ok",
                f"{space:.1f} GiB free",
                "Archive • " + str(h.root),
            )
        except OSError:
            self.light("disk", "bad", "Check drive", "Archive volume inaccessible.")
