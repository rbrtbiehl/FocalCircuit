"""Guided operator actions. A route never cancels or moves a submitted OS job."""

import json
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QInputDialog,
    QListWidget,
    QMessageBox,
    QVBoxLayout,
)

import imaging
import printers
from station import PRINT_ONLY, basename, output_mode

PROBLEMS = {
    "Banding, streaks or missing colors": "Isolate the printer. Check ink and run a nozzle check in Canon Maintenance. If the pattern has gaps, run normal cleaning and recheck. Use the vendor manual for further service. Match color again after a passing sheet.",
    "Paper jam or partial batch": "Take the printer out of service. Stop the old job in the system queue before clearing the jam. Follow the printer display. Count good sheets and use Reconcile to send only the remainder.",
    "Offline or unplugged": "Check power, cable, USB hub and queue status. Avoid duplicate system queues. Redirect pending work, then check the printer before restoring it.",
    "Wrong paper, crop or white edge": "Verify actual stock, guides, feed, driver size, borderless and Standard quality. Confirm a physical edge test. Never redirect to a mismatched stock.",
    "Low ink or waste ink warning": "Use the Canon maintenance utility to inspect the warning. Follow the model instructions and service any fault before printing the nozzle check.",
    "Unreadable or missing QR": "Compare the public filename with the order. Verify the link on a phone. Check black nozzles and disable driver scaling. Replace the QR only for a completed order.",
    "Duplicate or uncertain output": "Pause new output. Inspect the printer, system queue and spool number. Do not repeat a pending job. Confirm completion or cancel it in the system before reconciling.",
    "WordPress or internet failure": "Keep shooting. The upload queue retries offline requests. For Check upload search WordPress by exact filename before reconciling. Never substitute another file.",
    "Disk full or missing file": "Pause output and stop capture. Back up the archive before freeing unrelated space. Restore missing originals and their matching files from backup. Never replace a damaged file with a different capture.",
}


class Recovery(QDialog):
    def __init__(self, h, selected=None):
        from app import button, combo, label, row
        from assistance import guide

        super().__init__(h)
        self.h = h
        self.st = h.station
        self.test = h.preset["test"]
        self.names = ["PIXMA A", "PIXMA B"] if self.test else h.preset["pool"]
        self.setWindowTitle("FocalCircuit   /   Printer recovery")
        self.resize(930, 680)
        box = QVBoxLayout(self)
        box.addWidget(
            label(
                "Printer recovery   /   "
                + ("Test queues" if self.test else "Live queues"),
                "heading",
            )
        )
        self.issue = combo(list(PROBLEMS))
        self.steps = label("")
        self.steps.setWordWrap(True)
        self.issue.currentTextChanged.connect(lambda v: self.steps.setText(PROBLEMS[v]))
        self.steps.setText(PROBLEMS[self.issue.currentText()])
        box.addWidget(self.issue)
        box.addWidget(self.steps)
        self.printer = combo(self.names)
        self.dest = combo(["Automatic"] + self.names)
        row(
            box,
            self.printer,
            button("Take out of service", self.isolate),
            button("Open maintenance", self.maintenance),
            button("Check and restore", self.restore),
        )
        self.summary = label("")
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        self.list = QListWidget()
        box.addWidget(self.list, 1)
        self.info = label(
            "Choose a job or redirect the pool. Submitted sheets need separate reconciliation."
        )
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        row(
            box,
            label("Destination"),
            self.dest,
            button("Route selected", self.single),
            button("Route all waiting", self.all_jobs),
            button("Refresh", self.fill),
        )
        self.qr_button = button("Replace QR only", lambda: self.replace("QR"))
        self.list.currentRowChanged.connect(self.update_qr)
        row(
            box,
            button("Reconcile", self.reconcile),
            button("Replace photos only", lambda: self.replace("Photo")),
            self.qr_button,
            button("Help", lambda: guide("Printer recovery")),
        )
        self.fill()
        if selected and selected["id"] in self.ids:
            self.list.setCurrentRow(self.ids.index(selected["id"]))

    def update_qr(self, index):
        self.qr_button.setEnabled(index >= 0 and self.ids[index] not in self.local_ids)

    def fill(self):
        blocked = self.st.service()
        self.summary.setText(
            "   •   ".join(n + " — " + blocked.get(n, "In pool") for n in self.names)
            + "   |   Routing • "
            + self.st.destination("*test" if self.test else "*")
        )
        previous = self.list.currentRow()
        self.list.clear()
        self.ids = []
        self.local_ids = set()
        self.qr_button.setEnabled(False)
        for j in self.st.rows():
            if output_mode(j["options"]) != output_mode(self.h.preset) or j[
                "stage"
            ] in ("Review", "Skipped"):
                continue
            self.ids.append(j["id"])
            delivery = "QR " + j.get("qr_printer", "—")
            if output_mode(j["options"]) == PRINT_ONLY:
                self.local_ids.add(j["id"])
                delivery = "Print only"
            self.list.addItem(
                f"{basename(j)}.jpg   •   {j['stage']}   •   {j['copies']} photos   •   {j.get('printer') or 'Unassigned'}   •   {delivery}   •   {j['id'][:8]}"
            )
        if 0 <= previous < len(self.ids):
            self.list.setCurrentRow(previous)

    def selected(self):
        i = self.list.currentRow()
        if i < 0:
            self.info.setText("Select an order first.")
            return
        return next((j for j in self.st.rows() if j["id"] == self.ids[i]), None)

    def maintenance(self):
        url = (
            "ms-settings:printers"
            if sys.platform == "win32"
            else "http://localhost:631/printers/"
        )
        if not self.h.open_external(QDesktopServices.openUrl, QUrl(url)):
            self.info.setText(
                "Open your OS printer settings or Canon maintenance utility."
            )

    def isolate(self):
        name = self.printer.currentText()
        if not name:
            return
        self.st.maintenance(name, self.issue.currentText())
        self.h.ready.setText("Printer service • " + name)
        self.fill()
        self.info.setText(
            "Removed from new scheduling. Inspect any spool jobs already submitted. Use Route all waiting to retry eligible orders."
        )

    def restore(self):
        name = self.printer.currentText()
        if not name:
            return
        size = self.h.preset["size"]

        def restored(counts):
            if name not in counts:
                self.info.setText(
                    "Printer unavailable or wrong stock. Keep it out of service."
                )
                return
            if (
                QMessageBox.question(
                    self,
                    "Return to pool",
                    f"Have you checked the queue, physical stock and a clean test sheet on {name}?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.st.maintenance(name, None)
                self.info.setText(
                    "Printer restored. Choose Automatic and Route all waiting to restore load balancing."
                )
                self.fill()

        self.h.run(
            lambda: printers.backend(self.test).counts([name], size),
            restored,
            lambda e: self.info.setText(str(e)),
        )

    def dest_name(self):
        return self.dest.currentText() if self.dest.currentIndex() > 0 else None

    def single(self):
        j = self.selected()
        if not j:
            return
        if j["stage"] == "Done":
            self.info.setText("Choose a replacement action for a finished batch.")
            return
        try:
            self.st.redirect(j["id"], self.dest_name())
        except ValueError as e:
            self.info.setText(str(e))
            return
        if j["stage"].startswith(("Waiting", "Check")):
            self.info.setText(
                "Next destination saved. Reconcile the old job before replacing any sheets."
            )
        elif (
            j["stage"] in ("Photo", "QR", "Render", "Held")
            and j["id"] not in self.h.active
        ):
            self.h.launch(j)
            self.info.setText("Requested routing. Check status before retrying.")
        else:
            self.info.setText(
                "Destination saved for the next unsubmitted stage. Existing system jobs are unchanged."
            )
        self.fill()

    def all_jobs(self):
        dest = self.dest_name()
        if (
            QMessageBox.question(
                self,
                "Change routing",
                f"Use {dest or 'automatic balancing'} for waiting and future work in this pool? This replaces individual routing overrides. Already submitted jobs are unchanged.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        try:
            self.st.redirect("*", dest, test=self.test)
        except ValueError as e:
            self.info.setText(str(e))
            return
        for j in reversed(self.st.rows()):
            if (
                output_mode(j["options"]) == output_mode(self.h.preset)
                and j["options"].get("prefix") == self.h.preset.get("prefix")
                and j["options"].get("site") == self.h.preset.get("site")
                and j["stage"] in ("Photo", "QR", "Render")
                and j["id"] not in self.h.active
            ):
                self.h.launch(j)
        self.info.setText(
            "Routing updated. Paused jobs remain held. Reconcile all uncertain jobs separately."
        )
        self.fill()

    def reconcile(self):
        j = self.selected()
        if not j:
            return
        if j["id"] in self.h.active:
            self.info.setText(
                "A submission is still being tracked. Isolate the affected printer first and wait for the monitor to stop."
            )
            return
        self.h.resume(j)
        self.fill()

    def replace(self, kind):
        j = self.selected()
        if not j or j["stage"] != "Done":
            self.info.setText(
                "For unfinished batches use Reconcile. Replacement is only for completed jobs."
            )
            return
        o = j["options"]
        if not self.test and imaging.stock_key(
            o["size"], o.get("paper", imaging.DEFAULT_PAPER)
        ) != imaging.stock_key(self.h.preset["size"], self.h.preset["paper"]):
            self.info.setText("Restore the original paper type and size first.")
            return
        dest = self.dest_name()
        if dest in self.st.service():
            self.info.setText("Choose an available destination.")
            return
        n = 1
        if kind == "Photo":
            n, ok = QInputDialog.getInt(
                self, "Damaged sheets", "Number of replacement photos", 1, 1, 99
            )
            if not ok:
                return
        if (
            QMessageBox.question(
                self,
                "Replacement",
                f"Send {n} × {kind} only for {basename(j)}.jpg to {dest or 'the active pool'}?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        try:
            new = self.st.reprint(
                j, n, self.names, json.loads(json.dumps(self.h.profiles)), kind
            )
            if dest:
                self.st.redirect(new["id"], dest)
            self.h.launch(new)
            self.fill()
        except Exception as ex:
            self.info.setText(str(ex))
