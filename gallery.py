"""Browse the archive without advancing the review or resubmitting a job."""

import time

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

import imaging
from station import PRINT_ONLY, basename, output_mode


class Gallery(QDialog):
    def __init__(self, host, initial=None):
        from app import View, button, combo, label, row

        super().__init__(host)
        self.h = host
        self.setWindowTitle("FocalCircuit   /   Photos and Print queue")
        self.resize(1080, 660)
        box = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by filename, shoot, printer or ID")
        self.status = combo(
            ["All jobs", "To review", "In progress", "Completed", "Skipped", "Reprints"]
        )
        self.count = label("")
        row(box, self.search, self.status, self.count)
        body = QHBoxLayout()
        box.addLayout(body, 1)
        self.jobs = QListWidget()
        self.jobs.setIconSize(QSize(114, 86))
        self.jobs.setMinimumWidth(390)
        self.jobs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(self.jobs, 5)
        right = QVBoxLayout()
        body.addLayout(right, 6)
        self.title = label("", "heading")
        self.title.setWordWrap(True)
        right.addWidget(self.title)
        self.preview = View()
        right.addWidget(self.preview, 1)
        self.caption = label("")
        self.caption.setWordWrap(True)
        right.addWidget(self.caption)
        self.info = label("")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.PlainText)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.info)
        self.review = button("Review photo", self.open_review)
        self.resume = button("Resume / reconcile", lambda: self.act(host.resume))
        self.folder = button("Open capture", self.open_folder)
        self.recover = button("Printer recovery", lambda: self.act(host.recovery))
        self.repeat = button("Reprint photos", lambda: self.act(host.reprint), True)
        row(
            box,
            self.review,
            self.folder,
            self.resume,
            self.recover,
            self.repeat,
            button("Close", self.accept),
        )
        self.by_id = {}
        self.token = None
        self.signature = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.fill)
        self.finished.connect(self.stop)
        self.jobs.currentItemChanged.connect(self.details)
        self.search.textChanged.connect(self.fill)
        self.status.currentIndexChanged.connect(self.fill)
        self.fill(initial=initial)
        self.timer.start(1800)

    def stop(self):
        self.timer.stop()
        self.token = None

    def selection(self):
        item = self.jobs.currentItem()
        return self.by_id.get(item.data(Qt.UserRole)) if item else None

    def act(self, fn):
        job = self.selection()
        if job:
            fresh = next(
                (j for j in self.h.station.rows() if j["id"] == job["id"]), None
            )
            if fresh:
                fn(fresh)
                self.fill()

    def open_folder(self):
        j = self.selection()
        if j:
            self.h.open_external(
                QDesktopServices.openUrl,
                QUrl.fromLocalFile(str(self.h.root / j.get("capture", j["id"]))),
            )

    def open_review(self):
        j = self.selection()
        if j and j["stage"] == "Review":
            self.accept()
            if not self.h.current or self.h.current["id"] != j["id"]:
                self.h.review(j)

    def details(self):
        j = self.selection()
        self.token = None
        for b in (self.folder, self.recover, self.repeat, self.review, self.resume):
            b.setEnabled(bool(j))
        self.preview.photo = None
        self.caption.clear()
        if not j:
            self.title.clear()
            self.info.clear()
            self.preview.setText("No photos match this view.")
            return
        stage = j["stage"]
        self.review.setEnabled(stage == "Review")
        self.repeat.setEnabled(stage == "Done")
        self.resume.setEnabled(stage not in ("Done", "Skipped", "Review"))
        local = output_mode(j["options"]) == PRINT_ONLY
        self.repeat.setText("Reprint photos" if local else "Reprint photos + QR")
        self.repeat.setToolTip(self.repeat.text())
        code = j.get("capture", j["id"])
        folder = self.h.root / code
        edited = folder / (basename(j) + "-photo.jpg")
        path = edited if edited.is_file() else folder / "original.jpg"
        self.title.setText(basename(j) + ".jpg")
        self.caption.setText(
            ("Edited print image" if path == edited else "Original capture")
            + "   •   "
            + stage
            + "   •   "
            + j.get("printer", "No printer assigned")
        )
        delivery = (
            "Print only • no QR"
            if local
            else f"QR {j.get('qr_printer', '')} spool {j.get('QR', '–')}   •   {j.get('url', 'No link yet')}"
        )
        self.info.setText(
            f"Capture {code}   •   Job {j['id']}\nPhoto spool {j.get('Photo', '–')}   •   {delivery}"
        )
        self.preview.setText("Loading…")
        token = self.token = object()

        def load():
            if token is self.token:
                self.h.run(
                    lambda: imaging.load(path, True),
                    lambda im: (
                        self.preview.display(im) if token is self.token else None
                    ),
                    lambda _: (
                        self.preview.setText("Image unavailable. Check the archive.")
                        if token is self.token
                        else None
                    ),
                )

        QTimer.singleShot(90, load)

    def fill(self, *_, initial=None):
        rows = self.h.station.rows()
        query = self.search.text().strip().casefold()
        index = self.status.currentIndex()
        signature = (
            query,
            index,
            [(j["id"], j["stage"], j.get("printer"), j.get("copies")) for j in rows],
        )
        if self.signature == signature:
            return
        self.signature = signature
        selected = self.selection()
        previous = initial or (selected and selected["id"])
        scroll = self.jobs.verticalScrollBar().value()
        self.by_id = {j["id"]: j for j in rows}
        self.jobs.blockSignals(True)
        self.jobs.clear()
        target = 0
        for j in rows:
            stage = j["stage"]
            if not (
                True,
                stage == "Review",
                stage not in ("Done", "Skipped", "Review"),
                stage == "Done",
                stage == "Skipped",
                "capture" in j,
            )[index]:
                continue
            code = j.get("capture", j["id"])
            opts = j["options"]
            stamp = j.get("PhotoSubmitted", 0) / 1e9 or j.get("received")
            when = (
                time.strftime("%b %d  %H:%M:%S", time.localtime(stamp))
                if stamp
                else "Archived"
            )
            kind = j.get("replacement") or ("Reprint" if "capture" in j else "")
            mode = ("Test", "Print only", "Live")[output_mode(opts)]
            text = (
                f"{basename(j)}.jpg\n{stage}   •   {when}   {kind}\n"
                f"{mode}   •   {opts['size']}   •   {j.get('copies', '–')} copies   •   {j.get('printer', '–')}"
            )
            if query not in (text + code + j["id"] + opts.get("shoot", "")).casefold():
                continue
            if j["id"] == previous:
                target = self.jobs.count()
            item = QListWidgetItem(QIcon(str(self.h.root / code / "thumb.jpg")), text)
            item.setData(Qt.UserRole, j["id"])
            item.setToolTip(text)
            self.jobs.addItem(item)
        self.count.setText(f"{self.jobs.count()} of {len(rows)}")
        self.jobs.setCurrentRow(target)
        if selected and selected["id"] == previous and initial is None:
            self.jobs.verticalScrollBar().setValue(scroll)
        self.jobs.blockSignals(False)
        self.details()
