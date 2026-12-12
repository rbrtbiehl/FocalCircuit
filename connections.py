"""Windows camera routing and printer queue selection for the station and wizard."""

from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

import sony_windows as sony
from assistance import guide
from station import atomic


def tip(text):
    view = QLabel(text)
    view.setTextFormat(Qt.PlainText)
    view.setWordWrap(True)
    view.setObjectName("muted")
    view.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return view


class CameraConnection(QDialog):
    """Bind a single Remote window for commands and a folder for JPEG intake."""

    def __init__(self, host):
        from app import button, label, row

        super().__init__(host.wizard or host)
        self.host = host
        self.cam = host.cam
        self.setWindowTitle("FocalCircuit   /   Camera connection")
        self.resize(670, 445)
        layout = QVBoxLayout(self)
        layout.addWidget(label("1   Connect in Sony Imaging Edge Remote", "heading"))
        layout.addWidget(
            tip(
                "Use USB PC Remote mode. Select the camera in Remote. Set JPEG Fine and Single Shooting. "
                "Under Tools → Settings → Preview, turn off Viewer and external program previews."
            )
        )
        self.sources = QComboBox()
        self.sources.setMinimumWidth(260)
        self.sources.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.sources.setToolTip(
            "Live view, Shutter and the hotkey use this Remote window. Choose a separate JPEG folder for each camera."
        )
        self.refresh_button = button("Refresh", self.refresh)
        row(
            layout,
            self.sources,
            self.refresh_button,
            button("Show Remote", self.show_source),
        )
        self.source_info = tip("")
        layout.addWidget(self.source_info)
        layout.addWidget(label("2   Match Remote’s JPEG destination", "heading"))
        self.saved = host.root / "camera-folder.txt"
        try:
            last = self.saved.read_text(encoding="utf8")
        except (OSError, UnicodeError):
            last = ""
        self.path = QLineEdit(str(self.cam.folder or last))
        self.path.setPlaceholderText("Local folder where Remote saves new photos")
        self.path.setToolTip(
            "Match the exact destination in Sony Remote. Only new .JPG and .JPEG files enter review."
        )
        self.browse = button("Choose folder…", self.choose)
        row(layout, self.path, self.browse)
        layout.addWidget(
            tip(
                "Use an empty local folder outside the station archive. The picker shows folders only. "
                "Older shots can be opened with Import JPEG. Disconnect between cameras after transfers finish."
            )
        )
        layout.addWidget(label("3   Verify a new photo", "heading"))
        layout.addWidget(
            tip(
                "Click Connect, wait for the camera light to say listening, then press the camera shutter. "
                "Confirm one matching photo enters review. A folder alone cannot confirm the USB cable."
            )
        )
        self.message = tip("")
        layout.addWidget(self.message)
        self.connect_button = button("Connect", self.connect_camera, True)
        self.disconnect_button = button("Disconnect", self.disconnect_camera)
        row(
            layout,
            button("Setup tips", lambda: guide("Camera connection")),
            self.disconnect_button,
            button("Close", self.reject),
            self.connect_button,
        )
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.cam.status.connect(self.status)
        self.refresh()
        self.status(host.camera_status)

    def status(self, text):
        active = self.cam.connected and not self.cam.stop.is_set()
        running = self.cam.thread and self.cam.thread.is_alive()
        busy = active or bool(running and not self.cam.stop.is_set())
        self.disconnect_button.setEnabled(busy)
        for control in (
            self.sources,
            self.refresh_button,
            self.browse,
            self.path,
            self.connect_button,
        ):
            control.setEnabled(not busy)
        self.message.setText(
            text + (" • Disconnect to change the connection." if busy else "")
        )

    def refresh(self):
        preferred = self.cam.target or self.sources.currentData()
        self.sources.clear()
        self.sources.addItem("Automatic • one Remote window", None)
        try:
            windows = sony.remote_windows()
        except Exception as exc:
            windows = []
            self.source_info.setText(
                str(exc)[:225] + " Folder intake can work independently."
            )
        for hwnd, pid, title in windows:
            self.sources.addItem(f"{title}  •  {pid} / {hwnd}", (hwnd, pid))
            if preferred == (hwnd, pid):
                self.sources.setCurrentIndex(self.sources.count() - 1)
        if windows:
            self.source_info.setText(
                "Choose the window that saves to the folder below. Use Show Remote to verify."
                if len(windows) > 1
                else "Remote detected. Keep the window restored for Live view."
            )
            if len(windows) == 1 and not preferred:
                self.sources.setCurrentIndex(1)
        if preferred and self.sources.currentData() != preferred:
            self.sources.addItem("Previous Remote window unavailable", preferred)
            self.sources.setCurrentIndex(self.sources.count() - 1)
            self.source_info.setText(
                "The selected window closed. Disconnect, then refresh and select the new window."
            )

    def show_source(self):
        try:
            self.host.open_external(sony.show_sony, self.sources.currentData())
        except Exception as exc:
            self.message.setText(str(exc)[:210])

    def choose(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Sony Remote JPEG destination", self.path.text()
        )
        if folder:
            self.path.setText(folder)

    def disconnect_camera(self):
        if self.host.trigger_pending or self.host.sony_busy:
            self.message.setText(
                "Wait for the shutter request to finish before disconnecting."
            )
            return
        if self.host.remote_view:
            self.host.remote_view.close()
        self.cam.stop.set()
        self.cam.target = None
        self.host.lights.refresh()
        self.disconnect_button.setEnabled(False)
        self.message.setText("Disconnecting…")

    def connect_camera(self):
        if self.cam.thread and self.cam.thread.is_alive():
            self.message.setText("Wait for the previous connection to stop.")
            return
        try:
            raw = self.path.text().strip()
            if not raw or not Path(raw).is_absolute() or raw.startswith(("//", "\\\\")):
                raise ValueError("Choose a local Sony Remote folder on this computer.")
            folder = Path(raw).resolve(strict=True)
            if not folder.is_dir() or folder.is_relative_to(self.host.root.resolve()):
                raise ValueError("Choose a folder outside the FocalCircuit archive.")
            target = self.sources.currentData()
            if target is not None:
                sony.remote_window(target)
            elif self.sources.count() > 2:
                raise ValueError("Select one Remote window for this camera.")
            atomic(self.saved, str(folder).encode("utf8"))
        except (OSError, ValueError, RuntimeError) as exc:
            self.message.setText(str(exc)[:220])
            return
        if self.host.remote_view:
            self.host.remote_view.close()
        self.cam.target = target
        self.host.lights.last_shot = 0
        self.host.ready.setText("Check camera")
        self.cam.start(str(folder))
        self.host.camera_message(
            "Connecting to "
            + str(folder)
            + " • Wait for listening before taking a photo."
        )
        self.accept()


class PrinterList(QListWidget):
    """Keep original queue names as routing IDs. Show driver and port separately."""

    def __init__(self):
        super().__init__()
        self.devices = {}
        self.setSelectionMode(QAbstractItemView.MultiSelection)
        self.setToolTip(
            "Click to include or exclude a queue. Select only different physical printers with the same paper."
        )
        self.detail = tip("Discover printers to see their Windows ports and drivers.")
        self.currentItemChanged.connect(self.describe)
        self.itemSelectionChanged.connect(self.describe)

    def describe(self, *_):
        item = self.currentItem()
        if item:
            self.detail.setText(
                f"{len(self.selectedItems())} selected   •   {item.toolTip() or item.text()}"
            )
        else:
            self.detail.setText(
                "Click a queue to see its port and include it in the pool."
                if self.count()
                else "No queues found. Check System printers first."
            )

    def populate(self, devices, selected, focus=None):
        self.devices = devices
        self.clear()
        current = None
        for name, (port, driver) in devices.items():
            self.addItem(name)
            item = self.item(self.count() - 1)
            item.setToolTip(
                f"{name}   •   {port or 'Port unknown'}   •   {driver or 'Driver unknown'}"
            )
            item.setData(Qt.UserRole, port)
            item.setSelected(name in selected)
            if name == focus or (current is None and item.isSelected()):
                current = item
        if current:
            self.setCurrentItem(current, QItemSelectionModel.NoUpdate)
            self.scrollToItem(current)
        self.describe()

    def duplicate_port(self):
        used = set()
        for item in self.selectedItems():
            port = (item.data(Qt.UserRole) or "").strip().upper()
            if port.startswith("USB") and port[3:].isdigit():
                if port in used:
                    return f"Two queues use {port}. Select a different physical printer for the second queue."
                used.add(port)
        return ""

    def replace_current(self):
        source = self.currentItem()
        if not source or not source.isSelected():
            self.detail.setText(
                "Focus a selected printer first. Click its status light or choose it in this list."
            )
            return
        choices = {
            self.item(i).toolTip(): self.item(i)
            for i in range(self.count())
            if not self.item(i).isSelected()
        }
        if not choices:
            self.detail.setText(
                "No spare queue. Add a printer in System printers, then discover again."
            )
            return
        choice, ok = QInputDialog.getItem(
            self,
            "Replace queue",
            "Replace " + source.text() + " with",
            list(choices),
            0,
            False,
        )
        if ok and choice in choices:
            target = choices[choice]
            source.setSelected(False)
            target.setSelected(True)
            self.setCurrentItem(target, QItemSelectionModel.NoUpdate)
            self.scrollToItem(target)
            self.detail.setText(
                self.duplicate_port()
                or "Selected "
                + target.text()
                + ". Check media and apply the change. Use Printer recovery for queued jobs."
            )
