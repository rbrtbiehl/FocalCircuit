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
    QCheckBox,
    QDialog,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import imaging
import printers
from calibration_ui import Match, build_pair
from connections import PrinterList
from station import (
    OUTPUT_LABELS,
    PRINT_ONLY,
    PUBLISH,
    TEST,
    atomic,
    output_mode,
    prefix,
    upload,
    verify,
)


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
    if not names or set(available) != set(names):
        raise RuntimeError("Check paper size, borderless settings and queues.")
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
            "Shoot and output",
            "Choose Test for files only, Print only for paper, or Live for public JPEG links and printed QR sheets.",
        )
        self.output = combo(OUTPUT_LABELS)
        self.output.setCurrentIndex(
            PRINT_ONLY if h.preset["test"] else output_mode(h.preset)
        )
        row(p, label("Output"), self.output)
        self.shoot = QLineEdit(h.preset.get("shoot", ""))
        self.shoot.setPlaceholderText("Shoot name")
        self.prefix = QLineEdit(h.preset.get("prefix", ""))
        self.prefix.setPlaceholderText("Filename prefix")
        self.example = label("")
        row(p, self.shoot, self.prefix)
        p.addWidget(self.example)
        self.shoot.textEdited.connect(lambda text: self.prefix.setText(prefix(text)))
        self.prefix.textChanged.connect(self.file_example)
        self.site = QLineEdit(h.site.text())
        self.user = QLineEdit(h.user.text())
        self.password = QLineEdit(h.password.text())
        self.password.setEchoMode(QLineEdit.Password)
        self.wordpress = QWidget()
        form = QVBoxLayout(self.wordpress)
        form.setContentsMargins(0, 0, 0, 0)
        for text, field in [
            ("HTTPS WordPress root", self.site),
            ("Uploader username", self.user),
            ("Application password • session only", self.password),
        ]:
            row(form, label(text), field)
        p.addWidget(self.wordpress)
        self.size = combo(list(imaging.SIZES))
        self.size.setCurrentText(h.preset["size"])
        self.stock = combo(
            [
                imaging.DEFAULT_PAPER,
                "Canon Photo Paper Glossy",
                "Canon Photo Paper Plus Semi-gloss",
            ]
        )
        self.stock.setEditable(True)
        self.stock.setCurrentText(h.preset["paper"])
        row(p, label("Paper type"), self.stock)
        row(p, label("Borderless stock"), self.size)
        p.addStretch()
        self.start = button("Check station and sign in", self.login, True)
        p.addWidget(self.start)
        p = page(
            "Connect and test the shutter",
            "Open Camera. For Direct USB, scan, select your camera and click Connect. For folder or Imaging Edge, match the JPEG folder. When ready or listening, press the camera shutter once. This step is already armed.",
        )
        self.cam = label(h.camera_status)
        self.cam.setWordWrap(True)
        h.cam.status.connect(self.cam.setText)
        row(
            p,
            self.cam,
            button("Camera", h.camera_connection),
            button("Shutter settings", h.key_dialog),
        )
        row(p, button("Arm capture", self.arm), button("Test shutter", self.shutter))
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
            "Choose printers",
            "Select separate Windows queues and check their ports. Use the same paper and size, Standard quality and borderless color on each. The next print action sends one target per selected printer.",
        )
        self.loaded = QCheckBox("Both printers and driver presets match this stock")
        p.addWidget(self.loaded)
        self.queues = PrinterList()
        p.addWidget(self.queues)
        p.addWidget(self.queues.detail)
        row(
            p,
            button("System printers", lambda: h.preferences()),
            button("Printing preferences", lambda: h.preferences(self.queues)),
            button("Check media and queues", lambda: h.check(self)),
        )
        row(
            p,
            button("Discover printers", self.discover),
            button("Print one target on each", self.targets, True),
        )
        p = page(
            "Inspect and match",
            "Check each physical sheet for correct edges and color. With two printers, compare the sheets side by side or use color matching.",
        )
        self.assignment = label("")
        p.addWidget(self.assignment)
        self.match_button = button("Open color matching", self.match)
        p.addWidget(self.match_button)
        self.paper = QCheckBox(
            "All test sheets are borderless and the color is acceptable"
        )
        p.addWidget(self.paper)
        p.addStretch()
        self.continue_button = button(
            "Upload this public test image and print one QR", self.publish, True
        )
        p.addWidget(self.continue_button)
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

        box.addWidget(
            button(
                "Help • F1",
                lambda: guide(
                    [
                        "Shoot setup",
                        "Camera connection",
                        "Paper",
                        "Color matching",
                        "Shoot setup",
                    ][self.pages.currentIndex()]
                ),
            )
        )
        self.output.currentIndexChanged.connect(self.change_output)
        self.change_output()

    def file_example(self):
        key = prefix(self.prefix.text())
        suffix = "-proof" if self.output.currentIndex() == TEST else ""
        self.example.setText(
            "Next file • " + self.h.station.next_name(key, suffix) + ".jpg"
            if key
            else "Choose a filename prefix"
        )

    def change_output(self):
        mode = self.output.currentIndex()
        self.wordpress.setVisible(mode == PUBLISH)
        self.steps = (1, 4, 5)[mode]
        self.file_example()
        self.start.setText(
            ("Save test setup", "Continue to camera", "Check station and sign in")[mode]
        )
        self.start.setToolTip(
            (
                "Save the name and stock for file proofs. No camera, printer or website required.",
                "Check disk space. No WordPress login, upload or QR sheet.",
                "Check disk space and authenticate the WordPress user.",
            )[mode]
        )
        self.continue_button.setText(
            "Start print-only shoot"
            if mode == PRINT_ONLY
            else "Upload this public test image and print one QR"
        )
        self.continue_button.setToolTip(self.continue_button.text())
        self.advance(
            (
                "Test • saves local proofs only. No physical printing or publishing.",
                "Print only • choose one or two printers after the camera test. Nothing goes to WordPress.",
                "Live • use an approved test subject. The delivery test creates a public WordPress image.",
            )[mode],
            0,
        )

    def advance(self, note, index=None):
        index = self.pages.currentIndex() + 1 if index is None else index
        self.pages.setCurrentIndex(index)
        if index == 1:
            self.arm()
        self.message.setText(note)
        self.title.setText(f"{index + 1} / {self.steps}     {self.titles[index]}")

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
        if self.h.cam.direct and self.h.trigger_pending:
            self.message.setText("Wait for the shutter request to finish.")
            return
        if not self.busy:
            if self.armed:
                self.h.end_trigger()
            super().reject()

    def login(self):
        if not self.shoot.text().strip() or not prefix(self.prefix.text()):
            self.message.setText("Enter a shoot name and filename prefix.")
            return
        paper = self.stock.currentText().strip()
        if not paper:
            self.message.setText("Enter the loaded paper type.")
            return
        mode = self.output.currentIndex()
        self.queue_prompt = (
            "Select one or two printers."
            if mode == PRINT_ONLY
            else "Select two different printers."
        )
        self.loaded.setText(
            f"Selected printers use {self.size.currentText()} • {paper} • Standard • Borderless"
        )
        self.filename = prefix(self.prefix.text()) + "-test-" + self.code[:8]
        self.o = dict(
            self.h.preset,
            shoot=self.shoot.text().strip(),
            prefix=prefix(self.prefix.text()),
            site=self.site.text().strip().rstrip("/") if mode == PUBLISH else "",
            user=self.user.text() if mode == PUBLISH else "",
            size=self.size.currentText(),
            paper=paper,
            test=mode == TEST,
            print_only=mode == PRINT_ONLY,
        )
        self.visible_logo.setChecked(self.o.get("logo_on", True))
        self.width_logo.setValue(self.o["width"])
        self.opacity.setValue(self.o["opacity"])
        self.pw = self.password.text() if mode == PUBLISH else ""

        def test():
            space = disk(self.h.root)
            if mode != PUBLISH:
                return space + " • WordPress off"
            check_site(self.o["site"], self.o["user"], self.pw)
            return space + " • WordPress authenticated"

        def checked(note):
            if mode == TEST:
                h = self.h
                h.preset.update(
                    {k: self.o[k] for k in ("size", "paper", "shoot", "prefix")}
                )
                h.opts.update(size=self.o["size"], paper=paper)
                h.output.setCurrentIndex(TEST)
                h.configure()
                h.note.setText(
                    note + " • Test setup saved. Import a JPEG or connect a camera."
                )
                self.accept()
            else:
                self.advance(note)

        self.task(test, checked)

    def arm(self):
        self.armed = True
        self.approve.setEnabled(False)
        self.message.setText("Waiting for the next tethered JPEG…")

    def shutter(self):
        self.arm()
        self.h.release()

    def receive(self, data, stored=None):
        self.armed = False

        def render():
            try:
                raw = imaging.load(io.BytesIO(data), True)
                atomic(self.folder / "original.jpg", data)
                return imaging.crop(raw, self.o, True)
            except Exception as exc:
                if stored:
                    return exc
                raise

        def ready(im):
            if stored:
                self.h.tether.finish(stored, im if isinstance(im, Exception) else None)
                if isinstance(im, Exception):
                    return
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
            self.advance(self.queue_prompt + " Inspect paper and quality settings.")
            self.discover()

        self.task(render, ready)

    def discover(self):
        selected = (
            {i.text() for i in self.queues.selectedItems()}
            if self.queues.count()
            else set(self.h.preset["pool"])
        )

        def fill(devices):
            self.queues.populate(devices, selected)
            self.loaded.setChecked(False)
            self.message.setText(
                self.queue_prompt
                if devices
                else "Open System printers to install a queue, then discover again."
            )

        self.task(printers.connections, fill)

    def targets(self):
        if issue := self.queues.duplicate_port():
            self.message.setText(issue)
            return
        if not self.loaded.isChecked():
            self.message.setText("Check the loaded stock and each driver preset first.")
            return
        self.names = [i.text() for i in self.queues.selectedItems()]
        if any(name in self.h.station.service() for name in self.names):
            self.message.setText(
                "A selected printer is out of service. Restore it in Printer recovery first."
            )
            return
        if len(self.names) != 2 and not (self.o["print_only"] and len(self.names) == 1):
            self.message.setText(self.queue_prompt)
            return
        if (
            QMessageBox.question(
                self,
                "Print test sheets",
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
        self.assignment.setText(
            "     ".join(f"{letter} • {name}" for letter, name in zip("AB", self.names))
        )
        self.match_button.setVisible(len(self.names) == 2)
        self.task(
            lambda: build_pair(
                self.folder / uuid.uuid4().hex,
                self.shot,
                self.names,
                self.o["size"],
                printers.backend(False),
            ),
            lambda _: self.advance(
                "Targets submitted. Check physical sheets before continuing."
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
            self.message.setText("Inspect and approve all test sheets first.")
            return
        if self.o["print_only"]:
            self.finish()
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
        local = self.o["print_only"]
        if not self.paper.isChecked():
            self.message.setText("Inspect and approve all test sheets first.")
            return
        if not local and not self.scanned.isChecked():
            self.message.setText("Scan and confirm the printed QR first.")
            return
        h = self.h

        def test():
            if not local:
                check_site(self.o["site"], self.o["user"], self.pw)
                verify(
                    self.path,
                    json.loads((self.folder / "delivery.json").read_text())["url"],
                    self.o["site"],
                )
            return verify_ready(
                h.root,
                h.cam.thread
                and h.cam.thread.is_alive()
                and (not h.cam.session or h.cam.connected)
                and not h.cam.stop.is_set(),
                self.names,
                self.o["size"],
            )

        def ready(space):
            if not local:
                h.site.setText(self.o["site"])
                h.user.setText(self.o["user"])
            h.password.setText(self.pw)
            h.discovery += 1
            h.pool.populate(self.queues.devices, self.names)
            h.output.setCurrentIndex(output_mode(self.o))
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
            if not h.configure():
                self.message.setText(h.note.text())
                return
            atomic(
                self.folder / "ready.json",
                json.dumps(
                    dict(
                        site=self.o["site"],
                        print_only=local,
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
                space
                + (
                    " • Print only • WordPress and QR off"
                    if local
                    else " • Phone scan confirmed • Both printer tests approved"
                )
            )
            self.accept()

        self.task(test, ready)
