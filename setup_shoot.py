"""Operator-driven setup with explicit live test actions."""

import io
import json
import shutil
import time
import uuid
from urllib.parse import urlsplit

import requests
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import imaging
import printers
from calibration_ui import Match, build_pair
from station import atomic, prefix, upload, verify


def check_site(url, user, password):
    loc = urlsplit(url)
    if (
        loc.scheme != "https"
        or not loc.hostname
        or loc.username is not None
        or loc.query
        or loc.fragment
        or not user
        or not password
    ):
        raise ValueError("Use an HTTPS site root and a dedicated uploader account.")
    response = requests.get(
        url.rstrip("/") + "/wp-json/wp/v2/users/me",
        auth=(user, password),
        timeout=(5, 10),
        allow_redirects=False,
    )
    if response.status_code != 200 or not response.json().get("id"):
        raise ValueError("WordPress did not authenticate the station account.")


def disk(root):
    free = shutil.disk_usage(root).free / 2**30
    if free < 1:
        raise RuntimeError("Less than 1 GiB available. Free archive space.")
    return f"{free:.1f} GiB free"


def verify_ready(root, camera, names, size):
    space = disk(root)
    if not camera:
        raise RuntimeError("Reconnect and retest the camera.")
    available = printers.backend(False).counts(names, size)
    if len(available) != 2:
        raise RuntimeError("Check both paper sizes, borderless settings and queues.")
    return space


class Setup(QDialog):
    def __init__(self, h):
        from app import View, button, combo, label, row

        super().__init__(h)
        self.h = h
        self.busy = False
        self.armed = False
        self.code = uuid.uuid4().hex
        self.folder = h.root / self.code
        self.folder.mkdir()
        self.setWindowTitle("FocalCircuit   /   Shoot setup")
        self.resize(810, 635)
        box = QVBoxLayout(self)
        self.title = label("", "heading")
        box.addWidget(self.title)
        self.pages = QStackedWidget()
        box.addWidget(self.pages, 1)
        self.message = label(
            "Checks are live. No prints or uploads until explicitly selected."
        )
        self.message.setWordWrap(True)
        box.addWidget(self.message)
        self.titles = []

        def page(title, guide):
            self.titles.append(title)
            w = QWidget()
            self.pages.addWidget(w)
            layout = QVBoxLayout(w)
            info = label(guide)
            info.setWordWrap(True)
            layout.addWidget(info)
            return layout

        p = page(
            "Station and WordPress",
            "Check archive space and authenticate. Use an approved test subject. The delivery test creates one public WordPress image.",
        )
        self.shoot = QLineEdit(h.preset.get("shoot", ""))
        self.shoot.setPlaceholderText("Shoot name")
        self.prefix = QLineEdit(h.preset.get("prefix", ""))
        self.prefix.setPlaceholderText("Public filename prefix")
        self.example = label("")
        row(p, self.shoot, self.prefix)
        p.addWidget(self.example)
        self.shoot.textEdited.connect(lambda text: self.prefix.setText(prefix(text)))
        self.prefix.textChanged.connect(
            lambda value: self.example.setText(
                "Next file • " + h.station.next_name(value) + ".jpg"
                if prefix(value)
                else "Choose a public filename prefix"
            )
        )
        self.prefix.textChanged.emit(self.prefix.text())
        self.site = QLineEdit(h.site.text())
        self.user = QLineEdit(h.user.text())
        self.password = QLineEdit(h.password.text())
        self.password.setEchoMode(QLineEdit.Password)
        for text, field in [
            ("HTTPS WordPress root", self.site),
            ("Uploader username", self.user),
            ("Application password • session only", self.password),
        ]:
            p.addWidget(label(text))
            p.addWidget(field)
        self.size = combo(list(imaging.SIZES))
        self.size.setCurrentText("4x6")
        self.stock = combo(
            [
                imaging.DEFAULT_PAPER,
                "Canon Photo Paper Glossy",
                "Canon Photo Paper Plus Semi-gloss",
            ]
        )
        self.stock.setEditable(True)
        row(p, label("Paper type"), self.stock)
        row(p, label("Borderless stock"), self.size)
        p.addStretch()
        p.addWidget(button("Check station and sign in", self.login, True))
        p = page(
            "Connect and test the shutter",
            "Linux can use direct USB. For Sony Remote choose a dedicated, empty JPEG folder. Arm capture and take one new photo. Use the physical release to test tethering.",
        )
        self.cam = label(h.camera.text())
        h.cam.status.connect(self.cam.setText)
        p.addWidget(self.cam)
        row(
            p,
            button("USB", h.usb),
            button("Sony USB folder", h.watch),
            button("Disconnect", h.cam.stop.set),
            button("Arm capture", self.arm),
            button("USB shutter", self.shutter),
        )
        self.view = View()
        self.base = None
        self.graphic = None
        self.view.drag.connect(self.drag)
        p.addWidget(self.view, 1)
        self.visible_logo = QCheckBox("Show logo")
        self.width_logo = QSpinBox()
        self.opacity = QSpinBox()
        self.width_logo.setRange(1, 100)
        self.opacity.setRange(0, 100)
        for spin in (self.width_logo, self.opacity):
            spin.setSuffix(" %")
            spin.valueChanged.connect(self.redraw)
        self.visible_logo.toggled.connect(self.redraw)
        row(
            p,
            button("Load PNG", self.add_logo),
            self.visible_logo,
            label("Width"),
            self.width_logo,
            label("Opacity"),
            self.opacity,
        )
        p.addWidget(
            label(
                "Drag on the test photo to position your logo. Turn it off without losing its placement."
            )
        )
        self.approve = button(
            "Approve this test photo",
            self.freeze,
            True,
        )
        self.approve.setEnabled(False)
        p.addWidget(self.approve)
        p = page(
            "Choose two printers",
            "Select exactly two physical queues loaded with matching photo stock. Each receives one test image with color patches. Check actual edge coverage.",
        )
        self.loaded = QCheckBox("Both printers and driver presets match this stock")
        p.addWidget(self.loaded)
        self.queues = QListWidget()
        self.queues.setSelectionMode(QAbstractItemView.MultiSelection)
        p.addWidget(self.queues)
        row(
            p,
            button("Discover printers", self.discover),
            button("Print one target on each", self.targets, True),
        )
        p = page(
            "Inspect and match",
            "Confirm both physical sheets arrived. Compare them side by side. Use the matching tool to photograph and measure the targets or approve the uncorrected pair.",
        )
        self.assignment = label("")
        p.addWidget(self.assignment)
        p.addWidget(button("Open color matching", self.match))
        self.paper = QCheckBox(
            "Both sheets are borderless and the color match is acceptable"
        )
        p.addWidget(self.paper)
        p.addStretch()
        p.addWidget(
            button("Upload this public test image and print one QR", self.publish, True)
        )
        p = page(
            "Scan the printed QR",
            "Scan the actual printed sheet with a signed-out phone. Verify the image and filename. This test upload remains on WordPress until removed.",
        )
        self.url = label("")
        self.url.setWordWrap(True)
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        p.addWidget(self.url)
        self.preview = View()
        p.addWidget(self.preview, 1)
        self.scanned = QCheckBox("I scanned the print and the correct photo opened")
        p.addWidget(self.scanned)
        p.addWidget(button("Run final checks and start shoot", self.finish, True))
        from assistance import guide

        box.addWidget(button("Help • F1", lambda: guide("Shoot setup")))
        self.advance(self.message.text(), 0)

    def advance(self, note, index=None):
        index = self.pages.currentIndex() + 1 if index is None else index
        self.pages.setCurrentIndex(index)
        if index == 1:
            self.arm()
        self.message.setText(note)
        self.title.setText(f"{index + 1} / 5     {self.titles[index]}")

    def task(self, fn, done):
        if self.busy:
            return
        self.busy = True
        self.pages.setEnabled(False)
        self.message.setText("Checking…")

        def complete(value):
            self.busy = False
            self.pages.setEnabled(True)
            done(value)

        def failed(ex):
            self.busy = False
            self.pages.setEnabled(True)
            self.message.setText("Check setup • " + str(ex)[:180])

        self.h.run(fn, complete, failed)

    def reject(self):
        if not self.busy:
            super().reject()

    def login(self):
        if not self.shoot.text().strip() or not prefix(self.prefix.text()):
            self.message.setText("Enter a shoot name and public filename prefix.")
            return
        paper = self.stock.currentText().strip()
        if not paper:
            self.message.setText("Enter the loaded paper type.")
            return
        self.loaded.setText(
            f"Both printers set to {self.size.currentText()} • {paper} • Standard • Borderless"
        )
        self.filename = prefix(self.prefix.text()) + "-test-" + self.code[:8]
        self.o = dict(
            self.h.preset,
            shoot=self.shoot.text().strip(),
            prefix=prefix(self.prefix.text()),
            site=self.site.text().strip().rstrip("/"),
            user=self.user.text(),
            size=self.size.currentText(),
            paper=paper,
            test=False,
        )
        self.visible_logo.setChecked(self.o.get("logo_on", True))
        self.width_logo.setValue(self.o["width"])
        self.opacity.setValue(self.o["opacity"])
        self.pw = self.password.text()

        def test():
            space = disk(self.h.root)
            check_site(self.o["site"], self.o["user"], self.pw)
            return space + " • WordPress authenticated"

        self.task(test, self.advance)

    def arm(self):
        self.armed = True
        self.approve.setEnabled(False)
        self.message.setText("Waiting for the next tethered JPEG…")

    def shutter(self):
        self.arm()
        self.h.release()

    def receive(self, data):
        self.armed = False

        def render():
            raw = imaging.load(io.BytesIO(data), True)
            atomic(self.folder / "original.jpg", data)
            return imaging.crop(raw, self.o, True)

        def ready(im):
            self.base = im
            if self.o["overlay"] and (self.h.root / self.o["overlay"]).is_file():
                self.graphic = Image.open(self.h.root / self.o["overlay"]).convert(
                    "RGBA"
                )
            self.redraw()
            self.approve.setEnabled(True)
            self.message.setText(
                "Inspect crop, logo and focus. Rearm to replace the test shot."
            )

        self.task(render, ready)

    def add_logo(self):
        name = self.h.choose_logo()
        if name:
            self.o["overlay"] = name
            self.graphic = Image.open(self.h.root / name).convert("RGBA")
            self.visible_logo.setChecked(True)
            self.redraw()

    def redraw(self):
        if self.base is None:
            return
        self.o.update(
            width=self.width_logo.value(),
            opacity=self.opacity.value(),
            logo_on=self.visible_logo.isChecked(),
        )
        self.view.display(imaging.render(self.base, self.o, self.graphic))

    def drag(self, dx, dy):
        if self.base and self.graphic and self.visible_logo.isChecked():
            imaging.move_logo(self.o, self.base, self.graphic, dx, dy)
            self.redraw()

    def freeze(self):
        def render():
            raw = imaging.load(self.folder / "original.jpg")
            shot = imaging.render(
                imaging.crop(raw, self.o, web=True), self.o, self.graphic
            )
            self.path = self.folder / (self.filename + ".jpg")
            shot.save(self.path, quality=92, subsampling=0)
            shot.thumbnail((1280, 1280))
            return shot

        def ready(shot):
            self.shot = shot
            self.advance("Inspect paper and quality settings.")

        self.task(render, ready)

    def discover(self):
        def fill(names):
            self.queues.clear()
            self.queues.addItems(names)
            self.message.setText("Select two different printers.")

        self.task(printers.names, fill)

    def targets(self):
        if not self.loaded.isChecked():
            self.message.setText("Check the loaded stock and each driver preset first.")
            return
        self.names = [i.text() for i in self.queues.selectedItems()]
        if any(name in self.h.station.service() for name in self.names):
            self.message.setText(
                "A selected printer is out of service. Restore it in Printer recovery first."
            )
            return
        if len(self.names) != 2:
            self.message.setText("Choose exactly two printers.")
            return
        if (
            QMessageBox.question(
                self,
                "Two test sheets",
                "Print one "
                + self.o["size"]
                + " target each on "
                + " and ".join(self.names)
                + "?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        self.o["pool"] = self.names
        self.assignment.setText("A • " + self.names[0] + "     B • " + self.names[1])
        self.task(
            lambda: build_pair(
                self.folder / uuid.uuid4().hex,
                self.shot,
                self.names,
                self.o["size"],
                printers.backend(False),
            ),
            lambda _: self.advance(
                "Both jobs submitted. Check physical sheets before continuing."
            ),
        )

    def match(self):
        dialog = Match(self.h, live=True)
        dialog.test = False
        dialog.paper = self.o["paper"]
        dialog.shot = self.shot
        for i, c in enumerate((dialog.a, dialog.b)):
            c.clear()
            c.addItems(self.names)
            c.setCurrentIndex(i)
            c.setEnabled(False)
        dialog.size.setCurrentText(self.o["size"])
        dialog.size.setEnabled(False)
        dialog.exec()
        dialog.deleteLater()

    def publish(self):
        if not self.paper.isChecked():
            self.message.setText("Inspect and approve both sheets first.")
            return
        if (
            QMessageBox.question(
                self,
                "Public test",
                "Publish "
                + self.filename
                + ".jpg to "
                + self.o["site"]
                + " and print one QR on "
                + self.names[0]
                + "?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return

        def deliver():
            driver = printers.backend(False)
            if self.names[0] not in driver.counts(self.names, self.o["size"]):
                raise ValueError("Printer A unavailable")
            record = self.folder / "delivery.json"
            if record.exists():
                state = json.loads(record.read_text())
                if "url" not in state or state.get("printing"):
                    raise RuntimeError(
                        "Uncertain result. Check WordPress and printer before starting a new test."
                    )
            else:
                atomic(record, b"{}")
                media, url = upload(self.path, self.o, self.pw)
                state = dict(media=media, url=url)
                atomic(record, json.dumps(state).encode())
            verify(self.path, state["url"], self.o["site"])
            qr = self.folder / (self.filename + "-QR.png")
            imaging.sheet(state["url"], self.o["size"], self.filename).save(
                qr, dpi=(300, 300)
            )
            state["printing"] = True
            atomic(record, json.dumps(state).encode())
            state["spool"] = driver.submit(self.names[0], qr, 1)
            atomic(record, json.dumps(state).encode())
            return state["url"]

        def ready(url):
            self.url.setText(url)
            self.preview.display(self.shot)
            self.advance("Verified file bytes, capture ID and WordPress domain.")

        self.task(deliver, ready)

    def finish(self):
        if not self.scanned.isChecked():
            self.message.setText("Scan and confirm the printed QR first.")
            return
        h = self.h

        def test():
            check_site(self.o["site"], self.o["user"], self.pw)
            verify(
                self.path,
                json.loads((self.folder / "delivery.json").read_text())["url"],
                self.o["site"],
            )
            return verify_ready(
                h.root,
                h.cam.thread and h.cam.thread.is_alive() and not h.cam.stop.is_set(),
                self.names,
                self.o["size"],
            )

        def ready(space):
            h.site.setText(self.o["site"])
            h.user.setText(self.o["user"])
            h.password.setText(self.pw)
            h.pool.clear()
            h.pool.addItems(self.names)
            h.pool.selectAll()
            h.output.setCurrentIndex(1)
            h.preset.update(
                {
                    k: self.o[k]
                    for k in (
                        "size",
                        "paper",
                        "shoot",
                        "prefix",
                        "logo_on",
                        "overlay",
                        "opacity",
                        "width",
                        "x",
                        "y",
                    )
                }
            )
            h.opts.update(size=self.o["size"], paper=self.o["paper"])
            h.configure()
            atomic(
                self.folder / "ready.json",
                json.dumps(
                    dict(
                        site=self.o["site"],
                        printers=self.names,
                        size=self.o["size"],
                        paper=self.o["paper"],
                        verified=time.time(),
                    )
                ).encode(),
            )
            h.ready.setText(
                "Ready for shoot • " + self.o["size"] + " • " + self.o["paper"]
            )
            h.note.setText(
                space + " • Phone scan confirmed • Both printer tests approved"
            )
            self.accept()

        self.task(test, ready)
