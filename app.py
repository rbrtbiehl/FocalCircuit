import hashlib
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QLockFile, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import imaging
import printers
from camera import Camera
from station import Station, atomic

BASE = Path(__file__).resolve().parent
DEFAULT = {
    **imaging.NEUTRAL,
    "size": "4x6",
    "pan": 50,
    "width": 30,
    "opacity": 100,
    "x": 0.95,
    "y": 0.95,
    "overlay": "",
    "test": True,
    "pool": [],
    "site": "",
    "user": "",
}
STYLE = """
QWidget {background:#101321;color:#f4f6fc;font:14px "Segoe UI","Ubuntu Sans"; }
QLabel#heading{font-size:20px;font-weight:600}
QLabel#muted{color:#bbc3dc;font-size:13px}
QPushButton,QLineEdit,QSpinBox,QComboBox,QListWidget,QTabBar::tab{background:#242b46;border:1px solid #36405e;border-radius:7px;padding:8px}
QPushButton:hover,QTabBar::tab:selected{background:#35426b}
QPushButton#primary {background:#3657f4;color:white;border:none;font-weight:bold;padding:13px}
QPushButton#primary:hover {background:#5170ff}
QPushButton:disabled,QPushButton#primary:disabled{background:#1b2035;color:#727d9f}
QListWidget::item {padding:9px;border-radius:6px}
QListWidget::item:selected {background:#3657f4}
QTabWidget::pane{border:none}
QSlider::groove:horizontal {height:5px;background:#384364;border-radius:2px}
QSlider::handle:horizontal {width:14px;margin:-5px 0;background:#a9b8ff;border-radius:7px}
QSlider::sub-page:horizontal{background:#3657f4}
QMessageBox QLabel{min-width:250px}
"""


def button(title, fn, primary=False):
    b = QPushButton(title)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(lambda: fn())
    return b


def label(title, style="muted"):
    l = QLabel(title)
    l.setObjectName(style)
    return l


def row(layout, *widgets):
    box = QHBoxLayout()
    for w in widgets:
        box.addWidget(w)
    layout.addLayout(box)


def combo(items):
    c = QComboBox()
    c.addItems(items)
    return c


class View(QLabel):
    drag = Signal(float, float)

    def __init__(self):
        super().__init__("Import a JPEG or connect a camera")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(300, 220)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setStyleSheet("background:#090c16;border-radius:10px;color:#bbc3dc")
        self.photo = None

    def display(self, im):
        self.photo = QPixmap.fromImage(
            QImage(
                im.tobytes(), im.width, im.height, 3 * im.width, QImage.Format_RGB888
            ).copy()
        )
        self.fit()

    def fit(self):
        if self.photo:
            self.setPixmap(
                self.photo.scaled(
                    self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )

    def resizeEvent(self, e):
        self.fit()

    def mousePressEvent(self, e):
        self.origin = e.position()

    def mouseMoveEvent(self, e):
        if self.photo:
            shift = e.position() - self.origin
            self.origin = e.position()
            self.drag.emit(
                shift.x() / self.pixmap().width(), shift.y() / self.pixmap().height()
            )


class Window(QMainWindow):
    result = Signal(object, object, object)

    def __init__(self, root):
        super().__init__()
        self.setWindowTitle("FocalCircuit   /   Event station   •   0.1 alpha")
        self.setWindowIcon(QIcon(str(BASE / "icon.svg")))
        self.resize(1270, 790)
        self.station = Station(root)
        self.root = self.station.root
        self.settings = self.root / "preset.json"
        self.preset = DEFAULT.copy()
        if self.settings.exists():
            self.preset.update(json.loads(self.settings.read_text()))
        self.preset["test"] = True
        self.opts = self.preset.copy()
        self.current = None
        self.raw = self.graphic = None
        self.revision = 0
        self.active = set()
        self.workers = ThreadPoolExecutor(4)
        self.intake = ThreadPoolExecutor(1)
        self.result.connect(self.finish)
        self.cam = Camera()
        self.cam.image.connect(self.receive)
        self.cam.frame.connect(self.frame)
        self.cam.controls.connect(self.settings_camera)
        main = QWidget()
        self.setCentralWidget(main)
        box = QVBoxLayout(main)
        box.setContentsMargins(20, 16, 20, 14)
        logo = QLabel()
        logo.setPixmap(QIcon(str(BASE / "logo.svg")).pixmap(189, 46))
        self.camera = label("Camera disconnected")
        self.cam.status.connect(self.camera.setText)
        self.live = button("Live view", self.toggle)
        self.live.setCheckable(True)
        row(
            box,
            logo,
            self.camera,
            button("USB", self.usb),
            button("Watch folder", self.watch),
            button("Disconnect", self.cam.stop.set),
            self.live,
            button("Shutter", lambda: self.cam.commands.put("capture")),
            button("Import JPEG", self.browse),
        )
        self.controls = QWidget()
        self.camera_row = QHBoxLayout(self.controls)
        self.controls.hide()
        box.addWidget(self.controls)
        body = QHBoxLayout()
        body.setSpacing(18)
        box.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 1)
        self.title = label("Capture review", "heading")
        self.mode = label("TEST • Files only")
        row(left, self.title, self.mode, button("Open files", self.open_folder))
        self.view = View()
        self.view.drag.connect(self.drag)
        left.addWidget(self.view, 1)
        self.note = label("Ready • Originals stay on this device")
        self.note.setWordWrap(True)
        left.addWidget(self.note)
        self.jobs = QListWidget()
        self.jobs.setFixedHeight(126)
        self.jobs.itemClicked.connect(self.select)
        row(
            left,
            label("JOB HISTORY"),
            button("Resume / reconcile", self.resume),
            button("New test shot", self.demo),
        )
        left.addWidget(self.jobs)
        side = QVBoxLayout()
        body.addLayout(side)
        tabs = QTabWidget()
        tabs.setFixedWidth(376)
        side.addWidget(tabs)

        def tab(name):
            wrap = QScrollArea()
            wrap.setWidgetResizable(True)
            inner = QWidget()
            wrap.setWidget(inner)
            tabs.addTab(wrap, name)
            return QVBoxLayout(inner)

        edit = tab("Develop")
        ai = tab("AI color")
        setup = tab("Output")
        self.size = combo(list(imaging.SIZES))
        self.size.setCurrentText(self.opts["size"])
        self.size.currentTextChanged.connect(lambda v: self.change("size", v))
        before = button("Hold for original", lambda: None)
        before.pressed.connect(lambda: self.draw(True))
        before.released.connect(self.draw)
        row(edit, self.size, before)
        self.sliders = {}
        for k, caption, lo, hi in [
            ("pan", "Crop position", 0, 100),
            ("exposure", "Exposure × .01 EV", -150, 150),
            ("warmth", "Warmth", -50, 50),
            ("tint", "Tint", -50, 50),
            ("contrast", "Contrast", -70, 70),
            ("saturation", "Saturation", -100, 100),
            ("width", "Overlay size", 1, 100),
            ("opacity", "Opacity", 0, 100),
        ]:
            if k == "width":
                row(
                    edit,
                    button("Load PNG", self.overlay),
                    button("Clear", lambda: self.set_graphic("")),
                )
                edit.addWidget(label("Drag on the photo to position the graphic."))
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            v = label("")
            v.setFixedWidth(34)
            s.valueChanged.connect(
                lambda value, key=k, field=v: (
                    field.setText(str(value)),
                    self.change(key, value),
                )
            )
            self.sliders[k] = (s, v)
            row(edit, label(caption), s, v)
            if k == "saturation":
                row(
                    edit,
                    button("Auto tone", self.tone),
                    button("Reset color", lambda: self.apply(imaging.NEUTRAL)),
                )
        edit.addWidget(button("Save as capture preset", self.save_preset))
        edit.addStretch()
        self.ai = combo(["Off", "Suggest", "Auto"])
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.model = QLineEdit("gpt-4.1-mini")
        for text, w in [
            ("OpenAI • session only", self.ai),
            ("Vision model", self.model),
            ("API key", self.key),
        ]:
            ai.addWidget(label(text))
            ai.addWidget(w)
        msg = label(
            "Enabling AI sends a 768 px photo without the overlay to OpenAI. Faces may be visible. API charges may apply. Auto tone stays offline."
        )
        msg.setWordWrap(True)
        ai.addWidget(msg)
        ai.addWidget(button("Analyze this photo", self.analyze))
        self.advice = label("No suggestion")
        self.advice.setWordWrap(True)
        ai.addWidget(self.advice)
        ai.addWidget(button("Apply suggestion", self.accept))
        ai.addWidget(button("Forget key", self.key.clear))
        ai.addStretch()
        self.output = combo(
            ["Test • local proofs only", "Live • public WordPress + print"]
        )
        setup.addWidget(self.output)
        self.site = QLineEdit(self.preset["site"])
        self.user = QLineEdit(self.preset["user"])
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        for text, w in [
            ("Site URL • https://", self.site),
            ("WordPress user", self.user),
            ("Application password • session only", self.password),
        ]:
            setup.addWidget(label(text))
            setup.addWidget(w)
        setup.addWidget(label("Select matching borderless queues"))
        self.pool = QListWidget()
        self.pool.setSelectionMode(QAbstractItemView.MultiSelection)
        setup.addWidget(self.pool)
        setup.addWidget(button("Discover printers", self.discover))
        setup.addWidget(button("Check media and queues", self.check))
        setup.addWidget(button("Apply output settings", self.configure))
        self.copies = QSpinBox()
        self.copies.setRange(1, 99)
        row(side, label("Photo copies"), self.copies, label("+ 1 QR sheet"))
        self.send = button("Create test proofs", self.confirm, True)
        self.skip = button("Skip", self.skip_job)
        row(side, self.skip, self.send)
        self.sync()
        self.refresh()
        self.next_job()

    def run(self, fn, success, failure=None, intake=False):
        future = (self.intake if intake else self.workers).submit(fn)
        future.add_done_callback(lambda f: self.result.emit(f, success, failure))

    def finish(self, f, success, failure):
        try:
            success(f.result())
        except Exception as ex:
            if failure:
                failure(ex)
            else:
                self.note.setText("Check station • " + str(ex)[:160])

    def open_folder(self):
        item = self.jobs.currentItem()
        QDesktopServices.openUrl(
            QUrl.fromLocalFile(
                str(self.root / (item.data(Qt.UserRole) if item else ""))
            )
        )

    def usb(self):
        if sys.platform == "win32":
            self.note.setText(
                "Connect with Sony Imaging Edge Remote, then watch its JPEG output folder."
            )
        else:
            self.cam.start()

    def watch(self):
        path = QFileDialog.getExistingDirectory(
            self, "Choose dedicated tether folder • imports existing JPEGs too"
        )
        if path and not Path(path).is_relative_to(self.root):
            self.cam.start(path)

    def settings_camera(self, controls):
        while self.camera_row.count():
            self.camera_row.takeAt(0).widget().deleteLater()
        for key, (value, choices) in controls.items():
            c = combo(choices)
            c.setCurrentText(value)
            c.textActivated.connect(lambda v, k=key: self.cam.commands.put((k, v)))
            self.camera_row.addWidget(label(key))
            self.camera_row.addWidget(c)
        self.controls.setVisible(bool(controls))

    def toggle(self):
        self.cam.live = self.live.isChecked()

    def frame(self, data):
        if not self.current and self.cam.live:
            try:
                self.view.display(imaging.load(io.BytesIO(data), True))
            except Exception:
                self.note.setText("Cannot decode live view")

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import photos", "", "JPEG (*.jpeg *.jpg *.JPG *.JPEG)"
        )
        for path in paths:
            opts = self.preset.copy()
            self.run(
                lambda p=path, o=opts: self.station.ingest(Path(p).read_bytes(), o),
                self.arrived,
                intake=True,
            )

    def demo(self):
        im = Image.linear_gradient("L").resize((1800, 1200))
        im = Image.merge(
            "RGB",
            (
                im,
                im.transpose(Image.Transpose.ROTATE_180),
                im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).point(
                    lambda p: 255 - p // 2
                ),
            ),
        )
        buf = io.BytesIO()
        im.save(buf, "JPEG")
        opts = dict(self.preset, test=True, demo=True)
        self.run(
            lambda: self.station.ingest(buf.getvalue(), opts), self.arrived, intake=True
        )

    def receive(self, data, source):
        opts = self.preset.copy()
        self.run(
            lambda: self.station.ingest(data, opts, source or None),
            self.arrived,
            intake=True,
        )

    def arrived(self, j):
        self.refresh()
        if not self.current:
            self.next_job()

    def refresh(self):
        current = self.jobs.currentItem()
        selected = current.data(Qt.UserRole) if current else ""
        self.jobs.clear()
        for j in self.station.rows():
            o = j["options"]
            item = QListWidgetItem(
                "   •   ".join(
                    [
                        j["id"][:8].upper(),
                        o["size"],
                        "Test" if o["test"] else "Live",
                        j["stage"],
                        str(j.get("copies", "–")) + " copies",
                        j.get("printer", ""),
                    ]
                )
            )
            item.setData(Qt.UserRole, j["id"])
            self.jobs.addItem(item)
            if j["id"] == selected:
                self.jobs.setCurrentItem(item)

    def next_job(self):
        self.current = None
        self.revision += 1
        self.send.setEnabled(False)
        self.skip.setEnabled(False)
        self.opts = self.preset.copy()
        self.sync()
        self.title.setText("Ready for capture")
        self.copies.setValue(1)
        self.raw = None
        self.view.photo = None
        self.view.setText("Import a JPEG or take a test shot")
        for j in reversed(self.station.rows()):
            if j["stage"] == "Review":
                self.review(j)
                return

    def select(self, item):
        j = self.get_selected()
        if j and j["stage"] == "Review":
            self.review(j)

    def get_selected(self):
        item = self.jobs.currentItem()
        if item:
            return next(
                (j for j in self.station.rows() if j["id"] == item.data(Qt.UserRole)),
                None,
            )

    def review(self, j):
        self.current = j
        self.revision += 1
        self.raw = None
        self.send.setEnabled(False)
        self.skip.setEnabled(True)
        self.copies.setValue(1)
        self.title.setText("Review  /  " + j["id"][:8].upper())
        self.view.photo = None
        self.view.setText("Loading…")
        self.opts = j["options"].copy()
        if not self.preset["test"] and not self.opts.get("demo"):
            self.opts.update(
                {k: self.preset[k] for k in ("site", "pool", "test", "user")}
            )
        else:
            self.opts["test"] = True
        self.advice.setText("No suggestion")
        self.sync()

        def loaded(im):
            if self.current is not j:
                return
            self.raw = im
            self.set_graphic(self.opts["overlay"])
            self.send.setEnabled(True)
            if self.ai.currentIndex() and not self.opts.get("demo"):
                self.analyze()

        self.run(
            lambda: imaging.load(self.root / j["id"] / "original.jpg", True), loaded
        )

    def sync(self):
        self.size.blockSignals(True)
        self.size.setCurrentText(self.opts["size"])
        self.size.blockSignals(False)
        for k, (s, v) in self.sliders.items():
            s.blockSignals(True)
            s.setValue(self.opts[k])
            v.setText(str(s.value()))
            s.blockSignals(False)
        test = self.opts["test"]
        self.send.setText("Create test proofs" if test else "Publish && print")
        self.mode.setText("TEST • Files only" if test else "LIVE • Public upload")

    def change(self, key, value):
        self.opts[key] = value
        self.revision += 1
        self.draw()

    def apply(self, data):
        self.opts.update(data)
        self.revision += 1
        self.sync()
        self.draw()

    def tone(self):
        if self.raw:
            self.apply(imaging.local(imaging.crop(self.raw, self.opts, True)))

    def draw(self, original=False):
        if self.raw:
            im = imaging.crop(self.raw, self.opts, True)
            self.view.display(
                im if original else imaging.render(im, self.opts, self.graphic)
            )

    def overlay(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Add transparent overlay", "", "PNG (*.png *.PNG)"
        )
        if path:
            try:
                data = Path(path).read_bytes()
                with Image.open(io.BytesIO(data)) as im:
                    if im.format != "PNG" or im.width * im.height > 25000000:
                        raise ValueError("Choose a PNG up to 25 MP")
                    im.load()
                name = hashlib.sha256(data).hexdigest() + ".png"
                atomic(self.root / name, data)
                self.set_graphic(name)
            except Exception as ex:
                self.note.setText(str(ex))

    def set_graphic(self, name):
        self.graphic = Image.open(self.root / name).convert("RGBA") if name else None
        if self.graphic:
            self.graphic.thumbnail((1200, 1200))
        self.change("overlay", name)

    def drag(self, dx, dy):
        if self.graphic and self.raw:
            im = imaging.crop(self.raw, self.opts, True)
            f = min(
                im.width * self.opts["width"] / 100 / self.graphic.width,
                im.height / self.graphic.height,
            )
            for k, d, used in [
                ("x", dx, f * self.graphic.width / im.width),
                ("y", dy, f * self.graphic.height / im.height),
            ]:
                self.opts[k] = max(0, min(1, self.opts[k] + d / max(0.001, 1 - used)))
            self.revision += 1
            self.draw()

    def save_preset(self):
        for k in self.opts:
            if k not in ("site", "user", "test", "pool"):
                self.preset[k] = self.opts[k]
        atomic(self.settings, json.dumps(self.preset).encode())
        self.note.setText("Preset saved for future captures")

    def analyze(self):
        if not self.raw or not self.key.text() or not self.ai.currentIndex():
            self.advice.setText("Select a mode, enter a key and load a photo.")
            return
        rev = self.revision
        key, model = self.key.text(), self.model.text()
        im = imaging.render(imaging.crop(self.raw, self.opts, True), self.opts)
        self.advice.setText("Analyzing…")
        start = time.monotonic()

        def done(data):
            if (
                rev != self.revision
                or self.key.text() != key
                or not self.ai.currentIndex()
            ):
                return
            if time.monotonic() - start > 5:
                return failed(None)
            self.suggestion = (rev, data)
            self.advice.setText(
                "Suggested changes  •  "
                + "   ".join(f"{k} {v:+}" for k, v in data.items())
            )
            if self.ai.currentIndex() == 2:
                self.accept()

        def failed(ex):
            if rev == self.revision:
                self.advice.setText("AI unavailable • current settings retained")

        self.run(lambda: imaging.advise(im, key, model), done, failed)

    def accept(self):
        rev, data = getattr(self, "suggestion", (-1, {}))
        if rev == self.revision and self.ai.currentIndex():
            self.apply(
                {
                    k: max(
                        self.sliders[k][0].minimum(),
                        min(self.sliders[k][0].maximum(), self.opts[k] + v),
                    )
                    for k, v in data.items()
                }
            )
            self.note.setText("AI adjustments applied • review before printing")

    def discover(self):
        def fill(values):
            self.pool.clear()
            self.pool.addItems(values)
            for i in range(self.pool.count()):
                item = self.pool.item(i)
                item.setSelected(item.text() in self.preset["pool"])

        self.run(printers.names, fill)

    def check(self):
        pool = [i.text() for i in self.pool.selectedItems()]
        size = self.size.currentText()
        self.run(
            lambda: printers.backend(False).counts(pool, size),
            lambda counts: self.note.setText(
                "Eligible queues • "
                + (str(counts) if counts else "None. Check borderless defaults.")
            ),
        )

    def configure(self):
        values = dict(
            test=not self.output.currentIndex(),
            site=self.site.text().strip(),
            user=self.user.text(),
            pool=[i.text() for i in self.pool.selectedItems()],
        )
        if not values["test"] and (
            not values["site"].startswith("https://")
            or not self.password.text()
            or not values["user"]
            or not values["pool"]
        ):
            self.note.setText(
                "Enter HTTPS site, user, application password and select printers."
            )
            return
        self.preset.update(values)
        self.opts.update(values)
        if self.opts.get("demo"):
            self.opts["test"] = True
        self.sync()
        atomic(self.settings, json.dumps(self.preset).encode())
        self.note.setText("Output updated for displayed and future photos")

    def skip_job(self):
        if self.current:
            self.station.save(self.current, "Skipped")
            self.refresh()
            self.next_job()

    def confirm(self):
        if not self.current or not self.raw:
            return
        j = self.current
        j.update(options=self.opts.copy(), copies=self.copies.value())
        self.station.save(j, "Render")
        self.launch(j)
        self.next_job()

    def launch(self, j):
        if j["id"] in self.active:
            return
        if (
            not j["options"]["test"]
            and j["stage"] in ("Render", "Publish")
            and (
                self.site.text().strip() != j["options"]["site"]
                or self.user.text() != j["options"]["user"]
            )
        ):
            self.note.setText("Restore original WordPress account before resuming.")
            return
        self.active.add(j["id"])
        password = self.password.text()
        self.refresh()

        def end(message):
            self.active.discard(j["id"])
            self.refresh()
            self.note.setText(j["id"][:8] + " • " + message)

        self.run(
            lambda: self.station.process(j, password),
            lambda _: end(j["stage"]),
            lambda ex: end(j["stage"] + " • " + str(ex)[:130]),
        )

    def resume(self):
        j = self.get_selected()
        if (
            not j
            or j["id"] in self.active
            or j["stage"] in ("Done", "Review", "Skipped")
        ):
            return
        stage = j["stage"]
        if stage == "Check upload":
            url, ok = QInputDialog.getText(
                self,
                "Check WordPress media",
                "Paste existing HTTPS file URL or enter ABSENT after checking for duplicates",
            )
            if not ok:
                return
            if url == "ABSENT":
                self.station.save(j, "Publish")
            elif url.startswith("https://"):
                j["url"] = url
                self.station.save(j, "Verify")
            else:
                return
        elif stage.startswith(("Check ", "Waiting ")):
            kind = stage.split()[1]
            ans = QMessageBox.question(
                self,
                "Reconcile " + kind,
                "All sheets printed? Yes advances. No lets you specify the remaining quantity after canceling the old job.",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if ans == QMessageBox.Cancel:
                return
            if ans == QMessageBox.Yes:
                self.station.save(j, "QR" if kind == "Photo" else "Done")
            else:
                limit = j["copies"] if kind == "Photo" else 1
                n, ok = QInputDialog.getInt(
                    self, "Old job must be canceled", "Remaining sheets", 1, 1, limit
                )
                if not ok:
                    return
                if kind == "Photo":
                    j["copies"] = n
                self.station.save(j, kind)
        self.launch(j)

    def closeEvent(self, event):
        if self.active:
            self.note.setText("Wait for current output jobs to settle before closing.")
            event.ignore()
            return
        self.cam.stop.set()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    root = Path.home() / "Pictures" / "FocalCircuit"
    root.mkdir(exist_ok=True, parents=True)
    lock = QLockFile(str(root / "station.lock"))
    if not lock.tryLock(100):
        QMessageBox.warning(
            None, "FocalCircuit", "Another station is running or the folder is locked."
        )
        return
    window = Window(root)
    window.show()
    if "--demo" in sys.argv:
        window.demo()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
