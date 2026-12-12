from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QTextBrowser,
    QVBoxLayout,
)

TIPS = {
    "Printer recovery": "Isolate a printer, reroute waiting work or replace only damaged sheets.",
    "Take out of service": "Prevent new submissions to this device. The operating system may still finish earlier work.",
    "Check and restore": "Verify queue eligibility and confirm a good physical test print before restoring the device.",
    "Open maintenance": "Open system printer settings for maintenance and spool management.",
    "Route selected": "Change the next unsubmitted output for this order only.",
    "Route all waiting": "Apply a pool override to waiting and future submissions. This does not cancel system jobs.",
    "Replace photos only": "Replace damaged photo sheets without repeating the QR or upload.",
    "Replace QR only": "Replace a damaged QR using the archived verified file.",
    "Camera": "Choose Direct USB, folder intake, wireless FTPS, Imaging Edge or a simulator.",
    "Updates": "Check for newer FocalCircuit releases and install a verified Windows package between shoots.",
    "Setup tips": "Open the Windows checklist for cameras, printers and a rehearsal without WordPress.",
    "Refresh": "Find open Sony Remote camera windows again. Close camera selection and settings dialogs first.",
    "Choose folder…": "Choose a dedicated folder for new, complete JPEGs. Existing files are ignored.",
    "Connect": "Start the selected source. Verify the connection with a fresh test shot.",
    "Disconnect": "Let transfers finish, then stop the selected source.",
    "Live view": "Open the camera feed for Direct USB or mirror the selected Imaging Edge window.",
    "Replace queue…": "Choose a different installed printer for this pool. Check media, then apply. Use Printer recovery for existing jobs.",
    "Keep on top": "Keep FocalCircuit above ordinary windows during capture. Maximize the station and disable Viewer previews in Sony Remote. Show Remote temporarily releases this setting.",
    "Toggle Sony feed": "Send Ctrl+L once to the Sony Remote window. It toggles live view on or off.",
    "Show Remote": "Bring Sony Remote to the front so you can check that the picture is moving.",
    "Reconnect": "Try the selected preview method again. This does not trigger the camera.",
    "Back to review": "Close the live preview and return to the station. JPEG intake stays active.",
    "Photos": "Browse queued, completed and skipped photos with previews. Looking at a past order does not reprint it.",
    "Review photo": "Return to the selected pending image for editing and approval.",
    "Printers": "Show installed queues, configure driver preferences and check media before applying output settings.",
    "System printers": "Open system printer settings to add or troubleshoot a queue.",
    "Printing preferences": "Open the current printer’s driver. Set photo size, borderless, Standard and the correct stock.",
    "Shutter": "Request one exposure using Direct USB or the selected Imaging Edge window.",
    "Hotkey": "Choose the shutter key (default F8) and adjust the Windows Sony autofocus hold. Use Single Shooting.",
    "Shutter settings": "Set the Windows autofocus hold for Sony Remote. Start at 800 ms in Single Shooting.",
    "Import JPEG": "Create new captures from existing JPEGs. Check the queue first to avoid duplicate orders.",
    "Shoot setup": "Choose file proofs, physical photos without WordPress, or publishing with printed QR sheets.",
    "Pickup": "Match delayed QR pages to photo orders using the printed filename. Mark handed-out orders collected.",
    "Pause output": "Hold new output. Existing system jobs and requests can finish. Intake and editing continue.",
    "Open files": "Open the selected capture folder. Do not rename or edit archived files.",
    "Print queue": "Find an order by public filename, printer, stage, capture ID or job ID.",
    "Reprint…": "Reprint the requested quantity. Print-only orders never include a QR sheet.",
    "Resume / reconcile": "Check actual output before advancing an uncertain job. Never resend an entire batch without checking.",
    "New test shot": "Generate a local pattern. No upload, physical printing or portrait screening.",
    "Hold for original": "Press and hold to compare the original crop with your edited preview.",
    "Load PNG": "Copy a transparent PNG into the archive. Drag the image preview to position it.",
    "Clear": "Remove the graphic. To hide it temporarily, turn off Show logo instead.",
    "Auto tone": "Estimate a local correction for the current photo without sending data online.",
    "Reset color": "Reset tone and color adjustments without removing the overlay.",
    "Save as capture preset": "Use this look and overlay on future captures. Existing jobs keep their own settings.",
    "Analyze this photo": "Send a reduced photo to OpenAI with your session key. API fees can apply.",
    "Apply suggestion": "Apply only the most recent suggestion for this edit.",
    "Forget key": "Remove the OpenAI key from the input field. Previously sent requests may still finish.",
    "Discover printers": "Refresh system queues. Check ports and use matching paper across selected physical printers.",
    "Check media and queues": "Show eligible queues and current job counts. Check actual paper manually.",
    "Apply output settings": "Use these delivery settings for the displayed capture and future shots. Live uploads are public.",
    "Match printers…": "Compare two printed reference charts and save a correction for printer B.",
    "Approve flagged portrait": "Override only after visually inspecting all faces. Skip and retake if needed.",
    "Skip": "Keep the original on disk without uploading or printing this capture.",
    "Arm capture": "Listen for one new USB-tethered JPEG. Take a fresh photo after arming.",
    "Test shutter": "Arm and request one exposure. For folder and wireless sources, press the camera shutter.",
    "Approve this test photo": "Freeze the displayed crop and logo for both test targets and the WordPress test.",
    "AI review": "Send the two cropped chart panels for an optional cloud quality check.",
    "Test correction": "Print both charts again with the proposed change applied only to B.",
    "Save B correction": "Use these RGB gains on future photo jobs for B with this exact stock.",
    "Check station and sign in": "Check archive space and authenticate against the configured HTTPS WordPress account.",
    "Print one target on each": "One physical print per selected printer. Verify names, size, stock and borderless mode first.",
    "Upload this public test image and print one QR": "Publishes the test image and prints one QR on A after verifying the original JPEG.",
    "Run final checks and start shoot": "After scanning the paper QR, verify station readiness and enable live output.",
    "Help • F1": "Open the searchable operator guide. External reference links require an internet connection.",
}


class Help(QDialog):
    def __init__(self, parent=None, topic="Start here"):
        super().__init__(parent)
        self.setWindowTitle("FocalCircuit   /   Operator guide")
        self.resize(970, 680)
        chunks = (
            (Path(__file__).parent / "GUIDE.md")
            .read_text(encoding="utf8")
            .split("\n## ")[1:]
        )
        self.sections = dict(s.split("\n", 1) for s in chunks)
        box = QVBoxLayout(self)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search help • Enter finds next on this page")
        box.addWidget(self.find)
        body = QHBoxLayout()
        box.addLayout(body, 1)
        self.menu = QListWidget()
        self.menu.setFixedWidth(285)
        self.menu.setWordWrap(True)
        body.addWidget(self.menu)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.setStyleSheet("padding:15px;background:#1b2035;font-size:15px")
        body.addWidget(self.text, 1)
        self.menu.currentTextChanged.connect(self.read)
        self.find.textChanged.connect(self.filter)
        self.find.returnPressed.connect(self.next_hit)
        self.filter("")
        self.menu.setCurrentRow(
            next((i for i, k in enumerate(self.sections) if k.startswith(topic)), 0)
        )

    def filter(self, query):
        self.menu.clear()
        self.menu.addItems(
            [
                k
                for k, v in self.sections.items()
                if query.casefold() in (k + v).casefold()
            ]
        )
        if self.menu.count():
            self.menu.setCurrentRow(0)
        else:
            self.text.setPlainText(
                "No topics found. Try USB, paper, QR, offline or color."
            )

    def read(self, title):
        self.text.setMarkdown("## " + title + "\n" + self.sections.get(title, ""))
        self.text.moveCursor(QTextCursor.Start)
        self.next_hit()

    def next_hit(self):
        query = self.find.text()
        if query and not self.text.find(query):
            self.text.moveCursor(QTextCursor.Start)
            self.text.find(query)


def guide(topic="Start here"):
    dlg = Help(QApplication.activeWindow(), topic)
    dlg.exec()
    dlg.deleteLater()


class Context(QObject):
    def eventFilter(self, obj, e):
        if e.type() == QEvent.KeyPress and e.key() == Qt.Key_F1:
            w = QApplication.activeWindow()
            if isinstance(w, Help):
                w.find.setFocus()
                return True
            topic = "Start here"
            if w and (
                "Camera connection" in w.windowTitle()
                or "Live view" in w.windowTitle()
                or (hasattr(w, "tether") and w.tether.visible)
            ):
                topic = "Camera connection"
            elif hasattr(w, "pages"):
                topic = [
                    "Shoot setup",
                    "Camera connection",
                    "Paper",
                    "Color matching",
                    "Shoot setup",
                ][w.pages.currentIndex()]
            elif w and "Updates" in w.windowTitle():
                topic = "Updates"
            elif w and "Printer recovery" in w.windowTitle():
                topic = "Printer recovery"
            elif w and "Match printers" in w.windowTitle():
                topic = "Color matching"
            elif w and (
                "Print queue" in w.windowTitle() or "Pickup" in w.windowTitle()
            ):
                topic = "Queue"
            elif hasattr(w, "tabs"):
                topic = ["Develop", "AI and portrait", "Paper"][w.tabs.currentIndex()]
            guide(topic)
            return True
        return False
