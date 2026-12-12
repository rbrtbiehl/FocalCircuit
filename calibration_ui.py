import json
import uuid

from PIL import Image, ImageDraw
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QVBoxLayout

import calibration
import imaging
import printers
from station import atomic


def build_pair(folder, shot, names, size, driver, profile=None):
    folder.mkdir()
    available = driver.counts(names, size)
    if not all(n in available for n in names):
        raise ValueError("Both queues must be ready and borderless")
    for i, n in enumerate(names):
        page = calibration.target(size, shot, ("A   " if not i else "B   ") + n)
        if i and profile:
            page = calibration.correct(page, profile)
        path = folder / ("B.png" if i else "A.png")
        page.save(path, dpi=(300, 300))
        job = driver.submit(n, path, 1)
        (folder / (path.stem + ".txt")).write_text(str(job), encoding="utf8")
    return folder


class Match(QDialog):
    def __init__(self, host, live=False):
        from app import View, button, combo, label, row

        super().__init__(host)
        self.host = host
        self.paper = host.preset.get("paper", imaging.DEFAULT_PAPER)
        self.setWindowTitle("FocalCircuit   /   Match printers")
        self.resize(980, 720)
        self.test = not live and host.output.currentIndex() == 0
        names = (
            ["PIXMA A", "PIXMA B"]
            if self.test
            else [i.text() for i in host.pool.selectedItems()]
        )
        self.a = combo(names)
        self.b = combo(names)
        if len(names) > 1:
            self.b.setCurrentIndex(1)
        self.size = combo(list(imaging.SIZES))
        self.size.setCurrentText(host.size.currentText())
        box = QVBoxLayout(self)
        row(box, label("Reference A"), self.a, label("Adjust B"), self.b, self.size)
        self.shot = (
            imaging.render(imaging.crop(host.raw, host.opts, True), host.opts)
            if host.raw
            else Image.linear_gradient("L").resize((900, 600)).convert("RGB")
        )
        self.text = label(
            "Photograph A on the left and B on the right together under diffuse light. Lock exposure and white balance."
        )
        self.text.setWordWrap(True)
        box.addWidget(self.text)
        self.view = View()
        self.view.mousePressEvent = self.mark
        self.view.mouseMoveEvent = lambda e: None
        self.view.display(self.shot)
        box.addWidget(self.view, 1)
        self.photo = None
        self.profile = None
        self.points = []
        self.status = label(
            "Use identical ink, paper and quality settings. A stays uncorrected."
        )
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        row(
            box,
            button("Make proofs" if self.test else "Print targets", self.print_pair),
            button("Load pair photo", self.load),
            button("Reset marks", self.reset),
            button("AI review", self.ai),
        )
        row(
            box,
            button("Clear match", self.clear),
            button("Test correction", lambda: self.print_pair(True)),
            button("Save B correction", self.save, True),
        )
        for c in (self.a, self.b, self.size):
            c.currentIndexChanged.connect(self.reset)

    def reset(self):
        self.points = []
        self.profile = None
        if self.photo:
            self.view.display(self.photo)
            self.status.setText("Click A top left cross, then clockwise. Repeat for B.")

    def print_pair(self, corrected=False):
        names = [self.a.currentText(), self.b.currentText()]
        if not all(names) or names[0] == names[1]:
            self.status.setText("Select two different queues in Output first.")
            return
        if corrected and not self.profile:
            return
        size = self.size.currentText()
        if (
            not self.test
            and QMessageBox.question(
                self,
                "Print two sheets",
                f"Print one {size} target each on {names[0]} and {names[1]}?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        folder = self.host.root / ("match-" + uuid.uuid4().hex)
        profile = self.profile if corrected else None
        self.status.setText("Preparing targets…")
        self.host.run(
            lambda: build_pair(
                folder, self.shot, names, size, printers.backend(self.test), profile
            ),
            lambda path: self.status.setText("Check sheets • " + str(path)),
            lambda e: self.status.setText(
                "Check both printers before retrying • " + str(e)
            ),
        )

    def load(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "One photo containing both prints",
            "",
            "JPEG (*.jpg *.jpeg *.JPG *.JPEG)",
        )
        if path:
            try:
                self.photo = imaging.load(path, True)
            except Exception as ex:
                self.status.setText(str(ex))
                return
            self.reset()

    def mark(self, event):
        if not self.photo or len(self.points) >= 8:
            return
        pix = self.view.pixmap()
        p = event.position()
        u = (p.x() - (self.view.width() - pix.width()) / 2) / pix.width()
        v = (p.y() - (self.view.height() - pix.height()) / 2) / pix.height()
        if not (0 <= u < 1 and 0 <= v < 1):
            return
        self.points.append((round(u * self.photo.width), round(v * self.photo.height)))
        marked = self.photo.copy()
        d = ImageDraw.Draw(marked)
        for x, y in self.points:
            d.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#3657f4")
        self.view.display(marked)
        i = len(self.points)
        if i < 8:
            self.status.setText(
                ("A" if i < 4 else "B")
                + " • "
                + ["top left", "top right", "bottom right", "bottom left"][i % 4]
            )
            return
        try:
            self.panel, self.profile = calibration.compare(self.photo, self.points)
            self.view.display(self.panel)
            self.status.setText(
                f"Mean channel difference {self.profile['mean_error']} / 255   •   Suggested RGB multipliers {self.profile['gains']}   •   Test before saving"
            )
        except ValueError as e:
            self.status.setText(str(e))

    def ai(self):
        if not self.profile:
            return
        key = self.host.key.text()
        model = self.host.model.text()
        if not key:
            self.status.setText("Enter a session key in AI color first.")
            return
        panel = self.panel
        self.host.run(
            lambda: calibration.assess(panel, key, model),
            lambda advice: (
                self.status.setText(advice)
                if self.profile and panel is self.panel
                else None
            ),
            lambda e: self.status.setText("AI unavailable. Inspect patches manually."),
        )

    def clear(self):
        self.host.profiles.get(self.b.currentText(), {}).pop(
            imaging.stock_key(self.size.currentText(), self.paper), None
        )
        self.persist("Match removed")

    def persist(self, text):
        self.host.preset["profiles"] = self.host.profiles
        atomic(self.host.settings, json.dumps(self.host.preset).encode())
        self.status.setText(text)

    def save(self):
        if self.profile and self.a.currentText() != self.b.currentText():
            self.host.profiles.setdefault(self.b.currentText(), {})[
                imaging.stock_key(self.size.currentText(), self.paper)
            ] = dict(self.profile, reference=self.a.currentText())
            self.persist(
                "Correction saved for B on this size. Web exports are unchanged."
            )
