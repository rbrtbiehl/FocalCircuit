import hashlib
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QLockFile, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QDesktopServices,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QKeySequenceEdit,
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
import portrait
import printers
from assistance import TIPS, Context, guide
from camera import Camera, sony_remote_photo
from station import (
    OUTPUT_LABELS,
    PRINT_ONLY,
    PUBLISH,
    TEST,
    Station,
    atomic,
    basename,
    output_mode,
)

BASE = Path(__file__).resolve().parent
DEFAULT = {
    **imaging.NEUTRAL,
    "shadows": 0,
    "highlights": 0,
    "vibrance": 0,
    "sharpness": 0,
    "profiles": {},
    "size": "4x6",
    "paper": imaging.DEFAULT_PAPER,
    "pan": 50,
    "width": 30,
    "opacity": 100,
    "x": 0.95,
    "y": 0.95,
    "overlay": "",
    "logo_on": True,
    "test": True,
    "print_only": False,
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
    b.setToolTip(TIPS.get(title, title))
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


COLOR_KEYS = (*imaging.NEUTRAL, "shadows", "highlights", "vibrance", "sharpness")


class Window(QMainWindow):
    result = Signal(object, object, object)

    def __init__(self, root):
        super().__init__()
        self.setWindowTitle("FocalCircuit   /   Event station   •   0.1.0-alpha.2")
        self.setWindowIcon(QIcon(str(BASE / "icon.svg")))
        self.resize(1270, 790)
        self.station = Station(root)
        self.root = self.station.root
        self.settings = self.root / "preset.json"
        self.preset = dict(DEFAULT, profiles={})
        if self.settings.exists():
            self.preset.update(json.loads(self.settings.read_text()))
        self.preset.update(test=True, print_only=False)
        self.opts = self.preset.copy()
        self.current = None
        self.raw = self.graphic = None
        self.revision = 0
        self.active = set()
        self.delivery = ThreadPoolExecutor(2)
        self.retry = {}
        self.profiles = self.preset.get("profiles", {})
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.timer.start(1800)
        self.workers = ThreadPoolExecutor(4)
        self.intake = ThreadPoolExecutor(1)
        self.result.connect(self.finish, Qt.QueuedConnection)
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
        self.trigger = button("Shutter", self.release, True)
        self.trigger.setMinimumWidth(140)
        self.shutter_shortcut = QShortcut(self)
        self.shutter_shortcut.setAutoRepeat(False)
        self.shutter_shortcut.activated.connect(self.shortcut_release)
        self.trigger_pending = None
        self.set_key(self.preset.get("hotkey", "F8"), False)
        self.live = button("Live view", self.toggle)
        self.live.setCheckable(True)
        row(
            box,
            logo,
            self.camera,
            button("USB", self.usb),
            button("Sony USB folder", self.watch),
            button("Disconnect", self.cam.stop.set),
            self.live,
            self.trigger,
            button("Import JPEG", self.browse),
        )
        self.wizard = None
        self.ready = label("Setup not verified")
        self.pause = button("Pause output", self.toggle_pause)
        self.pause.setCheckable(True)
        self.cam.status.connect(self.camera_change)
        row(
            box,
            button("Shoot setup", self.setup_shoot, True),
            self.ready,
            button("Pickup", self.pickup),
            self.pause,
            button("Hotkey", self.key_dialog),
            button("Help • F1", guide),
        )
        self.controls = QWidget()
        self.camera_row = QGridLayout(self.controls)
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
        self.jobs.setFixedHeight(145)
        self.jobs.setIconSize(QSize(66, 46))
        self.jobs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.jobs.itemClicked.connect(self.select)
        row(
            left,
            button("Print queue", self.queue_manager),
            button("Printer recovery", self.recovery),
            button("Reprint…", self.reprint),
            button("Resume / reconcile", self.resume),
            button("New test shot", self.demo),
        )
        left.addWidget(self.jobs)
        side = QVBoxLayout()
        body.addLayout(side)
        tabs = QTabWidget()
        self.tabs = tabs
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
        self.ai = combo(["Fixed profile", "Local Auto", "AI Suggest", "AI Auto"])
        self.ai.setCurrentIndex(self.preset.get("auto", 0))
        self.ai.currentIndexChanged.connect(self.mode_change)
        edit.addWidget(self.ai)
        self.size = combo(list(imaging.SIZES))
        self.size.setCurrentText(self.opts["size"])
        self.size.currentTextChanged.connect(lambda v: self.change("size", v))
        before = button("Hold for original", lambda: None)
        before.pressed.connect(lambda: self.draw(True))
        before.released.connect(self.draw)
        row(edit, self.size, before)
        self.histogram = QLabel()
        self.histogram.setFixedHeight(60)
        edit.addWidget(self.histogram)
        edit.addWidget(label("LIGHT   /   COLOR"))
        self.sliders = {}
        for k, caption, lo, hi in [
            ("pan", "Crop position", 0, 100),
            ("exposure", "Exposure × .01 EV", -150, 150),
            ("shadows", "Shadows", -100, 100),
            ("highlights", "Highlights", -100, 100),
            ("warmth", "Warmth", -50, 50),
            ("tint", "Tint", -50, 50),
            ("contrast", "Contrast", -70, 70),
            ("vibrance", "Vibrance", -100, 100),
            ("sharpness", "Sharpen", 0, 150),
            ("saturation", "Saturation", -100, 100),
            ("width", "Overlay size", 1, 100),
            ("opacity", "Opacity", 0, 100),
        ]:
            if k == "width":
                edit.addWidget(label("GRAPHIC   /   OVERLAY"))
                self.logo_on = QCheckBox("Show logo")
                self.logo_on.setToolTip(
                    "Hide without losing the file, opacity or placement. Save as capture preset to keep it off."
                )
                self.logo_on.toggled.connect(
                    lambda active: self.change("logo_on", active)
                )
                edit.addWidget(self.logo_on)
                row(
                    edit,
                    button("Load PNG", self.overlay),
                    button("Clear", lambda: self.set_graphic("")),
                )
                edit.addWidget(label("Drag on the photo to position the graphic."))
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setToolTip(
                {
                    "exposure": "100 = one stop brighter",
                    "pan": "Move the full-bleed crop. Portrait screening repeats after a crop change.",
                    "width": "Percentage of the cropped photo width, limited by available height",
                    "opacity": "0 hides the graphic, 100 preserves its original opacity",
                    "shadows": "Darken or brighten the darker tones",
                    "highlights": "Adjust bright areas. Clipped detail may not recover.",
                    "vibrance": "Adjust muted colors more than intense colors",
                    "warmth": "Shift between cool blue and warm red",
                    "tint": "Balance green and magenta",
                    "contrast": "Change the separation of light and dark",
                    "saturation": "Change all colors. −100 gives grayscale",
                    "sharpness": "Enhance detail around edges",
                }.get(k, caption)
            )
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
                    button(
                        "Reset color",
                        lambda: self.apply(
                            dict(
                                imaging.NEUTRAL,
                                shadows=0,
                                highlights=0,
                                vibrance=0,
                                sharpness=0,
                            )
                        ),
                    ),
                )
        edit.addWidget(button("Save as capture preset", self.save_preset))
        edit.addStretch()

        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.model = QLineEdit("gpt-4.1-mini")
        for text, w in [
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
        self.output = combo(OUTPUT_LABELS)
        setup.addWidget(self.output)
        self.wordpress = QWidget()
        wp_form = QVBoxLayout(self.wordpress)
        wp_form.setContentsMargins(0, 0, 0, 0)
        self.site = QLineEdit(self.preset["site"])
        self.user = QLineEdit(self.preset["user"])
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        for text, w in [
            ("Site URL • https://", self.site),
            ("WordPress user", self.user),
            ("Application password • session only", self.password),
        ]:
            wp_form.addWidget(label(text))
            wp_form.addWidget(w)
        setup.addWidget(self.wordpress)
        self.wordpress.hide()
        self.output.currentIndexChanged.connect(
            lambda mode: self.wordpress.setVisible(mode == PUBLISH)
        )
        setup.addWidget(label("Select matching borderless queues"))
        self.pool = QListWidget()
        self.pool.setSelectionMode(QAbstractItemView.MultiSelection)
        setup.addWidget(self.pool)
        setup.addWidget(button("Discover printers", self.discover))
        setup.addWidget(button("Check media and queues", self.check))
        setup.addWidget(button("Apply output settings", self.configure))
        setup.addWidget(button("Match printers…", self.match))
        self.quality = label("")
        self.quality.setWordWrap(True)
        side.addWidget(self.quality)
        self.override = button("Approve flagged portrait", self.allow)
        self.override.hide()
        side.addWidget(self.override)
        self.copies = QSpinBox()
        self.copies.setRange(1, 99)
        self.ai.setToolTip(
            "Fixed repeats the preset. Local Auto works offline. Both AI modes send reduced photos to OpenAI with a session key."
        )
        self.site.setToolTip(
            "Use the canonical HTTPS root. Exclude wp-admin and wp-json."
        )
        self.password.setToolTip(
            "Enter a revocable WordPress application password. Kept in memory only."
        )
        self.view.setToolTip(
            "Check the crop. Drag on the photo to move the visible logo."
        )
        self.qr_note = label("+ 1 QR sheet")
        row(side, label("Photo copies"), self.copies, self.qr_note)
        self.send = button("Create test proofs", self.confirm, True)
        self.skip = button("Skip", self.skip_job)
        row(side, self.skip, self.send)
        from indicators import Indicators

        self.lights = Indicators(self)
        box.insertWidget(2, self.lights)
        self.sync()
        self.refresh()
        self.next_job()

    def run(self, fn, success, failure=None, intake=False, delivery=False):
        future = (
            self.delivery if delivery else self.intake if intake else self.workers
        ).submit(fn)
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
        j = self.get_selected()
        folder = self.root / j.get("capture", j["id"]) if j else self.root
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def set_key(self, text, save=True):
        seq = QKeySequence.fromString(text, QKeySequence.PortableText)
        if seq.count() != 1 or seq[0].key() in (
            Qt.Key_F1,
            Qt.Key_Escape,
            Qt.Key_Return,
            Qt.Key_Enter,
            Qt.Key_Tab,
            Qt.Key_unknown,
        ):
            raise ValueError(
                "Choose one key or combination. F1 and navigation keys are reserved."
            )
        self.shutter_shortcut.setKey(seq)
        self.trigger.setText("●  Shutter   " + seq.toString(QKeySequence.NativeText))
        if save:
            self.preset["hotkey"] = seq.toString(QKeySequence.PortableText)
            atomic(self.settings, json.dumps(self.preset).encode())

    def key_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Shutter shortcut")
        layout = QVBoxLayout(dlg)
        layout.addWidget(label("Press one key or combination. The default is F8."))
        edit = QKeySequenceEdit(self.shutter_shortcut.key())
        edit.setMaximumSequenceLength(1)
        layout.addWidget(edit)

        def save():
            try:
                self.set_key(edit.keySequence().toString(QKeySequence.PortableText))
            except ValueError as error:
                QMessageBox.information(dlg, "Shortcut", str(error))
                return
            dlg.accept()

        row(
            layout,
            button("Reset to F8", lambda: edit.setKeySequence(QKeySequence("F8"))),
            button("Save shortcut", save, True),
        )
        dlg.exec()
        dlg.deleteLater()

    def shortcut_release(self):
        if QApplication.activeModalWidget() or isinstance(
            QApplication.focusWidget(),
            (QLineEdit, QKeySequenceEdit, QAbstractSpinBox, QComboBox),
        ):
            return
        self.release()

    def release(self):
        if self.trigger_pending:
            return

        def message(text):
            self.note.setText(text)
            if self.wizard:
                self.wizard.message.setText(text)

        if not self.cam.connected or self.cam.stop.is_set():
            message("Connect a USB camera first. Press F1 for setup help.")
            return
        if self.cam.folder and sys.platform != "win32":
            message("Use the camera shutter or switch to direct USB control.")
            return
        token = object()
        self.trigger_pending = token
        self.trigger.setEnabled(False)

        def timeout(
            reason="No JPEG received. Inspect camera and folder before retrying.",
        ):
            if token is self.trigger_pending:
                self.trigger_pending = None
                self.trigger.setEnabled(True)
                message(reason)

        QTimer.singleShot(12000, timeout)
        message("Waiting for the camera JPEG…")
        if self.cam.folder:
            self.run(sony_remote_photo, lambda _: None, lambda e: timeout(str(e)))
        else:
            self.cam.commands.put("capture")

    def usb(self):
        if sys.platform == "win32":
            self.watch()
        else:
            self.cam.start()

    def watch(self):
        path = QFileDialog.getExistingDirectory(
            self, "Select the Sony USB tether output folder • new JPEGs only"
        )
        if not path:
            return
        if Path(path).resolve().is_relative_to(self.root.resolve()):
            QMessageBox.warning(
                self,
                "Choose a separate folder",
                "Keep the Sony USB transfer folder outside Pictures/FocalCircuit.",
            )
            return
        self.cam.start(path)

    def settings_camera(self, controls):
        while self.camera_row.count():
            self.camera_row.takeAt(0).widget().deleteLater()
        for index, (key, (value, choices)) in enumerate(controls.items()):
            c = combo(choices)
            c.setCurrentText(value)
            c.textActivated.connect(lambda v, k=key: self.cam.commands.put((k, v)))
            self.camera_row.addWidget(label(key), index // 4, (index % 4) * 2)
            self.camera_row.addWidget(c, index // 4, (index % 4) * 2 + 1)
        self.controls.setVisible(bool(controls))

    def toggle(self):
        if not self.cam.connected or self.cam.folder:
            self.live.setChecked(False)
            self.note.setText(
                "Live view needs direct USB. Use Sony Remote for Windows live view."
            )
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
        opts = dict(self.preset, test=True, print_only=False, demo=True)
        self.run(
            lambda: self.station.ingest(buf.getvalue(), opts), self.arrived, intake=True
        )

    def receive(self, data, source):
        self.lights.last_shot = time.monotonic()
        self.lights.refresh()
        self.trigger_pending = None
        self.trigger.setEnabled(True)
        if self.wizard and self.wizard.armed:
            self.wizard.receive(data)
            return
        opts = self.preset.copy()
        self.run(
            lambda: self.station.ingest(data, opts, source or None),
            self.arrived,
            intake=True,
        )

    def arrived(self, j):
        self.refresh()
        if not self.current and not self.wizard:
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
                        basename(j) + ("  ↻" if "capture" in j else ""),
                        o["size"],
                        ("Test", "Print only", "Live")[output_mode(o)],
                        j["stage"],
                        str(j.get("copies", "–")) + " copies",
                        j.get("printer", ""),
                    ]
                )
            )
            item.setData(Qt.UserRole, j["id"])
            folder = self.root / j.get("capture", j["id"])
            item.setIcon(QIcon(str(folder / "thumb.jpg")))
            item.setToolTip(
                j["id"]
                + "   "
                + (
                    time.strftime("%H:%M:%S", time.localtime(j["PhotoSubmitted"] / 1e9))
                    if "PhotoSubmitted" in j
                    else ""
                )
            )
            self.jobs.addItem(item)
            if j["id"] == selected:
                self.jobs.setCurrentItem(item)

    def next_job(self):
        self.current = None
        self.quality.clear()
        self.override.hide()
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
        self.quality.setText("Checking portrait…")
        self.override.hide()
        self.revision += 1
        self.raw = None
        self.send.setEnabled(False)
        self.skip.setEnabled(True)
        self.copies.setValue(1)
        self.title.setText("Review  /  " + basename(j) + ".jpg")
        self.view.photo = None
        self.view.setText("Loading…")
        self.opts = {**DEFAULT, **j["options"]}
        if not self.preset["test"] and not self.opts.get("demo"):
            self.opts.update(
                {
                    k: self.preset[k]
                    for k in ("site", "pool", "test", "user", "print_only")
                }
            )
            if output_mode(j["options"]) == PRINT_ONLY:
                self.opts.update(print_only=True, site="", user="")
        else:
            self.opts["test"] = True
        self.advice.setText("No suggestion")
        self.sync()

        def loaded(im):
            if self.current is not j:
                return
            self.raw = im
            self.set_graphic(self.opts["overlay"])
            if self.opts.get("demo"):
                self.quality.setText("Test pattern • portrait check skipped")
                self.send.setEnabled(True)
            else:
                self.screen()
            self.adjust()

        self.run(
            lambda: imaging.load(self.root / j["id"] / "original.jpg", True), loaded
        )

    def screen(self):
        token = object()
        self.screening = token
        j = self.current
        self.send.setEnabled(False)
        self.override.hide()
        self.quality.setText("Checking eyes and gaze…")
        im = imaging.crop(self.raw, self.opts, True)

        def done(result):
            if j is not self.current or token is not self.screening:
                return
            n, flags = result
            self.send.setEnabled(not flags)
            self.override.setVisible(bool(flags))
            self.quality.setText(
                ("HOLD • " + " / ".join(flags))
                if flags
                else f"{n} face(s) • No blink or gaze warning"
            )
            self.quality.setStyleSheet("color:#ffc886" if flags else "color:#a9e4cc")
            j["portrait"] = {"count": n, "flags": flags, "approved": not flags}

        self.run(
            lambda: portrait.check(im),
            done,
            lambda ex: done((0, ["Check unavailable • inspect eyes manually"])),
        )

    def allow(self):
        if self.current and self.current.get("portrait"):
            self.current["portrait"]["approved"] = True
            self.override.hide()
            self.quality.setText("Portrait approved by operator")
            self.send.setEnabled(True)

    def sync(self):
        self.size.setEnabled(self.preset["test"])
        self.size.setToolTip(self.opts.get("paper", imaging.DEFAULT_PAPER))
        self.logo_on.blockSignals(True)
        self.logo_on.setChecked(self.opts.get("logo_on", True))
        self.logo_on.blockSignals(False)
        self.size.blockSignals(True)
        self.size.setCurrentText(self.opts["size"])
        self.size.blockSignals(False)
        for k, (s, v) in self.sliders.items():
            s.blockSignals(True)
            s.setValue(self.opts[k])
            v.setText(str(s.value()))
            s.blockSignals(False)
        mode = output_mode(self.opts)
        self.send.setToolTip(
            (
                "Create local proofs only.",
                "Send only the selected photo copies to the printer. No upload or QR.",
                "Print photos, upload publicly, verify and print one QR page.",
            )[mode]
        )
        self.send.setText(
            ("Create test proofs", "Print photos", "Publish && print")[mode]
        )
        self.mode.setText(
            ("TEST • Files only", "PRINT ONLY • No upload", "LIVE • Public upload")[
                mode
            ]
        )
        self.qr_note.setText("No QR" if mode == PRINT_ONLY else "+ 1 QR sheet")
        self.copies.setToolTip(
            "Photo copies only. No QR sheet."
            if mode == PRINT_ONLY
            else "Photo count only. One separate QR sheet is generated for the order."
        )

    def change(self, key, value):
        if key == "size" and value != self.preset["size"]:
            self.ready.setText("Check media • size changed")
        self.opts[key] = value
        if key in ("size", "pan") and self.raw and not self.opts.get("demo"):
            self.screen()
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
            out = im if original else imaging.render(im, self.opts, self.graphic)
            self.view.display(out)
            from PIL import ImageDraw

            hist = Image.new("RGB", (320, 56), "#1b2035")
            d = ImageDraw.Draw(hist)
            levels = out.convert("L").histogram()
            peak = max(levels)
            for i, n in enumerate(levels):
                d.line(
                    (i * 1.25, 55, i * 1.25, 55 - 52 * (n / peak) ** 0.4),
                    fill="#a9b8ff",
                    width=2,
                )
            self.histogram.setPixmap(
                QPixmap.fromImage(
                    QImage(hist.tobytes(), 320, 56, 960, QImage.Format_RGB888).copy()
                )
            )

    def choose_logo(self):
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
                return name
            except Exception as ex:
                QMessageBox.warning(self, "Cannot load logo", str(ex))

    def overlay(self):
        name = self.choose_logo()
        if name:
            self.logo_on.setChecked(True)
            self.set_graphic(name)

    def set_graphic(self, name):
        self.graphic = Image.open(self.root / name).convert("RGBA") if name else None
        if self.graphic:
            self.graphic.thumbnail((1200, 1200))
        self.change("overlay", name)

    def drag(self, dx, dy):
        if self.graphic and self.raw and self.opts.get("logo_on", True):
            imaging.move_logo(
                self.opts, imaging.crop(self.raw, self.opts, True), self.graphic, dx, dy
            )
            self.revision += 1
            self.draw()

    def mode_change(self, index):
        self.preset["auto"] = index
        atomic(self.settings, json.dumps(self.preset).encode())
        if self.raw:
            self.apply({k: self.preset[k] for k in COLOR_KEYS})
            self.adjust()

    def adjust(self):
        if self.ai.currentIndex() == 1:
            preview = imaging.render(imaging.crop(self.raw, self.opts, True), self.opts)
            deltas = imaging.local(preview)
            self.apply(
                {
                    k: max(
                        self.sliders[k][0].minimum(),
                        min(self.sliders[k][0].maximum(), self.opts[k] + v),
                    )
                    for k, v in deltas.items()
                }
            )
        elif self.ai.currentIndex() >= 2 and not self.opts.get("demo"):
            if not self.key.text():
                self.note.setText("AI needs a session key • using fixed profile")
            else:
                self.analyze()

    def save_preset(self):
        for k in self.opts:
            if k in (
                *COLOR_KEYS,
                "size",
                "pan",
                "overlay",
                "logo_on",
                "width",
                "opacity",
                "x",
                "y",
            ):
                self.preset[k] = self.opts[k]
        atomic(self.settings, json.dumps(self.preset).encode())
        self.note.setText("Preset saved for future captures")

    def analyze(self):
        if not self.raw or not self.key.text() or self.ai.currentIndex() < 2:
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
                or self.ai.currentIndex() < 2
            ):
                return
            if time.monotonic() - start > 5:
                return failed(None)
            self.suggestion = (rev, data)
            self.advice.setText(
                "Suggested changes  •  "
                + "   ".join(f"{k} {v:+}" for k, v in data.items())
            )
            if self.ai.currentIndex() == 3:
                self.accept()

        def failed(ex):
            if rev == self.revision:
                self.advice.setText("AI unavailable • current settings retained")

        self.run(lambda: imaging.advise(im, key, model), done, failed)

    def accept(self):
        rev, data = getattr(self, "suggestion", (-1, {}))
        if rev == self.revision and self.ai.currentIndex() >= 2:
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

    def camera_change(self, text):
        if text.startswith("Disconnected"):
            self.lights.last_shot = 0
            self.trigger_pending = None
            self.trigger.setEnabled(True)
            self.ready.setText("Check camera")

    def setup_shoot(self):
        from setup_shoot import Setup

        if self.current or self.active or self.pause.isChecked():
            self.note.setText(
                "Finish current reviews and active jobs, then resume output before setup."
            )
            return
        self.wizard = Setup(self)
        self.wizard.exec()
        self.wizard.deleteLater()
        self.wizard = None
        self.next_job()

    def toggle_pause(self):
        paused = self.pause.isChecked()
        self.pause.setText("Resume output" if paused else "Pause output")
        self.station.paused = paused
        self.note.setText(
            "Paused • Submitted spool jobs may finish. Captures continue."
            if paused
            else "Output resumed"
        )
        if not paused:
            for j in reversed(self.station.rows()):
                if j["stage"] == "Held":
                    self.station.save(j, j.pop("resume"))
                    self.launch(j)

    def pickup(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Pickup   /   Photo orders")
        dialog.resize(950, 690)
        box = QVBoxLayout(dialog)
        search = QLineEdit()
        search.setPlaceholderText("Search by filename or printer")
        box.addWidget(search)
        jobs = QListWidget()
        jobs.setIconSize(QSize(160, 108))
        box.addWidget(jobs, 1)

        def fill():
            item = jobs.currentItem()
            current = item.data(Qt.UserRole) if item else None
            scroll = jobs.verticalScrollBar().value()
            jobs.clear()
            for j in sorted(
                self.station.rows(),
                key=lambda j: j.get("PhotoSubmitted", 0),
                reverse=True,
            ):
                if "PhotoSubmitted" not in j or j.get("picked"):
                    continue
                code = j.get("capture", j["id"])
                stamp = time.strftime(
                    "%b %d  %H:%M:%S", time.localtime(j["PhotoSubmitted"] / 1e9)
                )
                text = (
                    f"{stamp}     {j['printer']}     {j['copies']} photos     "
                    + (
                        (
                            "Photos ready • no QR"
                            if output_mode(j["options"]) == PRINT_ONLY
                            else "QR complete"
                        )
                        if j["stage"] == "Done"
                        else "Waiting • " + j["stage"]
                    )
                    + "\n"
                    + basename(j)
                    + ".jpg"
                    + ("    Reprint" if "capture" in j else "")
                )
                if search.text().lower() not in text.lower():
                    continue
                item = QListWidgetItem(QIcon(str(self.root / code / "thumb.jpg")), text)
                item.setData(Qt.UserRole, j["id"])
                jobs.addItem(item)
                if current == j["id"]:
                    jobs.setCurrentItem(item)
            jobs.verticalScrollBar().setValue(scroll)

        def picked():
            item = jobs.currentItem()
            if not item:
                return
            j = next(
                j for j in self.station.rows() if j["id"] == item.data(Qt.UserRole)
            )
            if j["stage"] != "Done":
                QMessageBox.information(
                    dialog, "Still pending", "Wait for this order to finish first."
                )
                return
            j["picked"] = time.time()
            self.station.save(j, "Done")
            fill()

        box.addWidget(button("Mark selected order collected", picked, True))
        search.textChanged.connect(fill)
        timer = QTimer(dialog)
        timer.timeout.connect(fill)
        timer.start(3000)
        fill()
        dialog.exec()
        dialog.deleteLater()

    def configure(self):
        mode = self.output.currentIndex()
        if self.active and mode != output_mode(self.preset):
            self.note.setText("Wait for active jobs to finish before changing output.")
            return False
        if (
            mode == PUBLISH
            and self.current
            and output_mode(self.current["options"]) == PRINT_ONLY
        ):
            self.note.setText(
                "Finish this print-only review before enabling public delivery."
            )
            return False
        values = dict(
            test=mode == TEST,
            print_only=mode == PRINT_ONLY,
            site=self.site.text().strip() if mode != PRINT_ONLY else "",
            user=self.user.text() if mode != PRINT_ONLY else "",
            pool=[i.text() for i in self.pool.selectedItems()],
        )
        if mode != TEST and not values["pool"]:
            self.note.setText("Discover and select a borderless printer first.")
            return False
        if mode == PUBLISH and (
            not values["site"].startswith("https://")
            or not self.password.text()
            or not values["user"]
        ):
            self.note.setText(
                "Enter HTTPS site, user, application password and select printers."
            )
            return False
        if mode != PUBLISH:
            self.password.clear()
        self.ready.setText("Setup not verified")
        if not values["test"]:
            values["size"] = self.opts["size"]
        self.preset.update(values)
        self.opts.update(values)
        if self.opts.get("demo"):
            self.opts["test"] = True
        self.sync()
        atomic(self.settings, json.dumps(self.preset).encode())
        self.note.setText("Output updated for displayed and future photos")
        self.lights.refresh()
        return True

    def skip_job(self):
        if self.current:
            self.station.save(self.current, "Skipped")
            self.refresh()
            self.next_job()

    def confirm(self):
        if not self.current or not self.raw or not self.send.isEnabled():
            return
        j = self.current
        if not self.opts["test"] and imaging.stock_key(
            self.opts["size"], self.opts.get("paper", imaging.DEFAULT_PAPER)
        ) != imaging.stock_key(self.preset["size"], self.preset["paper"]):
            self.note.setText(
                "Load the correct stock in Shoot setup before approving this capture."
            )
            return
        self.opts["profiles"] = json.loads(json.dumps(self.profiles))
        j.update(options=self.opts.copy(), copies=self.copies.value())
        self.station.save(j, "Render")
        self.launch(j)
        self.next_job()

    def drain(self):
        if (
            isinstance(QApplication.activeModalWidget(), QInputDialog)
            or self.wizard
            or self.pause.isChecked()
            or output_mode(self.preset) != PUBLISH
            or not self.password.text()
        ):
            return
        for j in reversed(self.station.rows()):
            if (
                j["stage"] not in ("Publish", "Verify", "Check upload")
                or output_mode(j["options"]) != PUBLISH
            ):
                continue
            if j["id"] in self.active or self.retry.get(j["id"], 0) > time.monotonic():
                continue
            if (
                j["options"]["size"] != self.preset["size"]
                or j["options"].get("paper") != self.preset.get("paper")
                or j["options"]["site"] != self.preset["site"]
                or j["options"]["user"] != self.preset["user"]
            ):
                continue
            self.retry[j["id"]] = time.monotonic() + 30
            self.launch(j)
            break

    def launch(self, j):
        if j["id"] in self.active:
            return
        if self.pause.isChecked():
            if j["stage"] != "Held":
                j["resume"] = j["stage"]
                self.station.save(j, "Held")
            self.refresh()
            return
        if j["stage"] == "Held":
            self.station.save(j, j.pop("resume"))
        if not j["options"]["test"] and imaging.stock_key(
            j["options"]["size"], j["options"].get("paper", imaging.DEFAULT_PAPER)
        ) != imaging.stock_key(self.preset["size"], self.preset["paper"]):
            self.note.setText("Held for matching paper • " + j["options"]["size"])
            return
        mode = output_mode(j["options"])
        if mode != TEST and self.preset["test"]:
            self.note.setText("Apply the original output mode before resuming.")
            return
        if mode == PUBLISH and output_mode(self.preset) != PUBLISH:
            self.note.setText("WordPress is off. This publishing job stays queued.")
            return
        if (
            mode == PUBLISH
            and j["stage"] in ("Render", "Publish", "Check upload")
            and (
                self.site.text().strip() != j["options"]["site"]
                or self.user.text() != j["options"]["user"]
            )
        ):
            self.note.setText("Restore original WordPress account before resuming.")
            return
        self.active.add(j["id"])
        password = self.password.text() if mode == PUBLISH else ""
        self.refresh()

        def end(message):
            self.active.discard(j["id"])
            self.refresh()
            self.note.setText(j["id"][:8] + " • " + message)

        self.run(
            lambda: self.station.process(j, password, defer=True),
            lambda _: end(j["stage"]),
            lambda ex: end(j["stage"] + " • " + str(ex)[:130]),
            delivery=j["stage"] in ("Publish", "Verify", "Check upload"),
        )

    def reprint(self, j=None):
        j = j or self.get_selected()
        if not j or j["stage"] != "Done":
            self.note.setText("Select a completed photo to reprint.")
            return
        mode = output_mode(j["options"])
        if (mode != TEST and self.preset["test"]) or (
            mode == PUBLISH and output_mode(self.preset) != PUBLISH
        ):
            QMessageBox.information(
                self,
                "Check output",
                "Apply " + OUTPUT_LABELS[mode] + " before reprinting this order.",
            )
            return
        if not j["options"]["test"] and imaging.stock_key(
            j["options"]["size"], j["options"].get("paper", imaging.DEFAULT_PAPER)
        ) != imaging.stock_key(self.preset["size"], self.preset["paper"]):
            QMessageBox.warning(
                self,
                "Different paper size",
                "Run Shoot setup for "
                + j["options"]["size"]
                + " before reprinting this photo.",
            )
            return
        n, ok = QInputDialog.getInt(
            self,
            "Reprint • " + basename(j) + ".jpg",
            ("Test proof" if j["options"]["test"] else "Print now")
            + " • "
            + j["options"]["size"]
            + (
                " photos only • no QR"
                if mode == PRINT_ONLY
                else " photos plus ONE matching QR sheet"
            ),
            1,
            1,
            99,
        )
        if ok:
            try:
                self.launch(
                    self.station.reprint(
                        j, n, self.preset["pool"], json.loads(json.dumps(self.profiles))
                    )
                )
            except Exception as ex:
                QMessageBox.warning(self, "Reprint held", str(ex))

    def recovery(self, j=None):
        from recovery import Recovery

        dlg = Recovery(self, j or self.get_selected())
        dlg.exec()
        dlg.deleteLater()

    def queue_manager(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("FocalCircuit   /   Print queue")
        dialog.resize(980, 620)
        box = QVBoxLayout(dialog)
        search = QLineEdit()
        search.setPlaceholderText("Find capture ID, printer, stage or job ID")
        status = combo(["All jobs", "In progress", "Completed", "Reprints"])
        row(box, search, status)
        jobs = QListWidget()
        jobs.setIconSize(QSize(100, 75))
        box.addWidget(jobs)
        info = label("Select a capture")
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(info)

        def selection():
            item = jobs.currentItem()
            if item:
                return next(
                    (
                        j
                        for j in self.station.rows()
                        if j["id"] == item.data(Qt.UserRole)
                    ),
                    None,
                )

        def details():
            j = selection()
            if not j:
                return
            code = j.get("capture", j["id"])
            local = output_mode(j["options"]) == PRINT_ONLY
            delivery = (
                "Print only • no QR"
                if local
                else f"QR {j.get('qr_printer', '')} spool {j.get('QR', '–')}   •   {j.get('url', 'Awaiting delivery')}"
            )
            info.setText(
                f"{basename(j)}.jpg   •   Capture {code}   •   Job {j['id']}\nPhoto spool {j.get('Photo', '–')}   •   {delivery}"
            )
            repeat.setText("Reprint photos" if local else "Reprint photos + QR")
            repeat.setToolTip(repeat.text())
            repeat.setEnabled(j["stage"] == "Done")

        def fill():
            selected = jobs.currentItem()
            previous = selected.data(Qt.UserRole) if selected else None
            scroll = jobs.verticalScrollBar().value()
            jobs.clear()
            repeat.setEnabled(False)
            info.setText("Select a capture")
            for j in self.station.rows():
                stage = j["stage"]
                if not (
                    True,
                    stage not in ("Done", "Skipped"),
                    stage == "Done",
                    "capture" in j,
                )[status.currentIndex()]:
                    continue
                code = j.get("capture", j["id"])
                when = (
                    time.strftime("%H:%M:%S", time.localtime(j["PhotoSubmitted"] / 1e9))
                    if "PhotoSubmitted" in j
                    else "Pending"
                )
                text = "   •   ".join(
                    (
                        basename(j) + ".jpg",
                        when,
                        (
                            j.get("replacement") + " only"
                            if j.get("replacement")
                            else "Reprint"
                            if "capture" in j
                            else "Original"
                        ),
                        ("TEST", "PRINT ONLY", "LIVE")[output_mode(j["options"])],
                        j["options"]["size"],
                        str(j.get("copies", "–")) + " copies",
                        j.get("printer", "Unassigned"),
                        stage,
                    )
                )
                if search.text().lower() not in (text + code + j["id"]).lower():
                    continue
                item = QListWidgetItem(QIcon(str(self.root / code / "thumb.jpg")), text)
                item.setData(Qt.UserRole, j["id"])
                jobs.addItem(item)
                if j["id"] == previous:
                    jobs.setCurrentItem(item)
            jobs.verticalScrollBar().setValue(scroll)

        repeat = button(
            "Reprint photos + QR",
            lambda: self.reprint(selection()) if selection() else None,
            True,
        )
        row(
            box,
            button(
                "Resume / reconcile",
                lambda: self.resume(selection()) if selection() else None,
            ),
            button(
                "Open capture",
                lambda: (
                    QDesktopServices.openUrl(
                        QUrl.fromLocalFile(
                            str(
                                self.root
                                / selection().get("capture", selection()["id"])
                            )
                        )
                    )
                    if selection()
                    else None
                ),
            ),
            button("Printer recovery", lambda: self.recovery(selection())),
            repeat,
        )
        jobs.currentItemChanged.connect(details)
        search.textChanged.connect(fill)
        status.currentIndexChanged.connect(fill)
        timer = QTimer(dialog)
        timer.timeout.connect(fill)
        timer.start(2000)
        fill()
        dialog.exec()
        timer.stop()
        dialog.deleteLater()

    def resume(self, j=None):
        j = j or self.get_selected()
        if (
            not j
            or j["id"] in self.active
            or j["stage"] in ("Done", "Review", "Skipped")
        ):
            return
        stage = j["stage"]
        if output_mode(j["options"]) == PUBLISH and output_mode(self.preset) != PUBLISH:
            self.note.setText("Restore Live output to resume this publishing order.")
            return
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
                self.station.save(j, self.station.next_stage(j, kind))
            else:
                limit = j["copies"] if kind == "Photo" else 1
                n, ok = QInputDialog.getInt(
                    self, "Old job must be canceled", "Remaining sheets", 1, 1, limit
                )
                if not ok:
                    return
                j.setdefault("recovery", []).append(
                    {
                        "prior_spool": j.get(kind),
                        "remaining": n,
                        "printer": j.get("qr_printer")
                        if kind == "QR"
                        else j.get("printer"),
                        "at": time.time(),
                    }
                )
                if kind == "Photo":
                    j["copies"] = n
                self.station.save(j, kind)
        self.launch(j)

    def match(self):
        from calibration_ui import Match

        Match(self).exec()

    def closeEvent(self, event):
        if self.active:
            self.note.setText("Wait for current output jobs to settle before closing.")
            event.ignore()
            return
        self.timer.stop()
        self.lights.tick.stop()
        self.cam.stop.set()
        event.accept()


def main():
    if "--self-test" in sys.argv:
        import os

        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    context = Context(app)
    app.installEventFilter(context)
    if "--self-test" in sys.argv:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            window = Window(folder)
            window.show()
            from assistance import Help

            help_window = Help(window, "Camera connection")
            assert "USB" in help_window.text.toPlainText()
            help_window.close()
            app.processEvents()
            if sys.platform == "linux":
                import gphoto2 as gp

                abilities = gp.CameraAbilitiesList()
                abilities.load()
                assert any("Sony" in entry.model for entry in abilities)
            assert portrait.check(Image.new("RGB", (512, 512)))[0] == 0
            window.demo()
            deadline = time.monotonic() + 30
            while not window.send.isEnabled() and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.02)
            assert window.send.isEnabled()
            window.confirm()
            while window.active and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.02)
            assert window.station.rows()[0]["stage"] == "Done"
            window.close()
            window.station.db.close()
        return 0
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
    sys.modules["app"] = sys.modules[__name__]
    sys.exit(main())
