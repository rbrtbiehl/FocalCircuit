"""Windows camera routing and printer queue selection for the station and wizard."""

import multiprocessing
import time
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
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
    """Pick one transport and show only the controls it actually provides."""

    def __init__(self, host):
        from app import button, label, row
        from usb_panel import Controls

        super().__init__(host.wizard or host)
        self.host = host
        self.cam = host.cam
        self.setWindowTitle("FocalCircuit   /   Camera connection")
        self.resize(665, 330)
        self.waiting_for_usb = False
        layout = QVBoxLayout(self)
        self.route = QComboBox()
        for key, text in (
            ("usb", "Direct USB   /   Sony Alpha"),
            ("folder", "Watch a folder   /   Tether or FTPS"),
            ("ftps", "Wireless   /   Secure FTP receiver"),
            ("remote", "Imaging Edge   /   Windows bridge"),
            ("sim", "Simulator   /   Local proofs"),
        ):
            self.route.addItem(text, key)
        self.route.setCurrentIndex(self.route.findData(self.cam.mode))
        row(layout, label("Camera", "heading"), self.route)
        self.hint = tip("")
        layout.addWidget(self.hint)
        self.scan_process = None
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll_scan)
        self.auto_scan = QTimer(self)
        self.auto_scan.setSingleShot(True)
        self.auto_scan.timeout.connect(self.scan)
        self.finished.connect(self.stop_scan)
        self.usb_picker = QWidget()
        picker = QVBoxLayout(self.usb_picker)
        picker.setContentsMargins(0, 0, 0, 0)
        self.scan_button = button("Scan for cameras", self.scan)
        row(picker, label("USB cameras", "heading"), self.scan_button)
        self.bodies = QListWidget()
        self.bodies.setAccessibleName("USB cameras")
        self.bodies.setFixedHeight(96)
        self.bodies.itemSelectionChanged.connect(self.update_state)
        self.bodies.itemDoubleClicked.connect(self.connect_camera)
        picker.addWidget(self.bodies)
        self.steps = tip("Scan for cameras, choose a body and click Connect.")
        picker.addWidget(self.steps)
        layout.addWidget(self.usb_picker)
        self.cam.progress.connect(self.progress)
        self.bridge = QWidget()
        box = QVBoxLayout(self.bridge)
        box.setContentsMargins(0, 0, 0, 0)
        self.sources = QComboBox()
        self.sources.setMinimumWidth(260)
        self.sources.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.refresh_button = button("Refresh", self.refresh)
        self.show_button = button("Show Remote", self.show_source)
        row(
            box,
            self.sources,
            self.refresh_button,
            self.show_button,
        )
        self.source_info = tip("")
        box.addWidget(self.source_info)
        self.copy_remote = button("Copy Remote report", self.copy_remote_report)
        self.copy_remote.setToolTip(
            "Copy window counts and detection checks. Excludes titles, paths and photos."
        )
        self.use_folder = button(
            "Use folder only",
            lambda: self.route.setCurrentIndex(self.route.findData("folder")),
        )
        self.use_folder.setToolTip(
            "Keep the JPEG folder and shoot with the camera. No F8 or Live view."
        )
        row(box, self.copy_remote, self.use_folder)
        layout.addWidget(self.bridge)
        self.folder_panel = QWidget()
        box = QVBoxLayout(self.folder_panel)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(label("JPEG destination", "heading"))
        self.saved = host.root / "camera-folder.txt"
        try:
            last = self.saved.read_text(encoding="utf8")
        except (OSError, UnicodeError):
            last = ""
        self.path = QLineEdit(
            str(
                last
                if self.cam.mode not in ("folder", "remote")
                else self.cam.folder or last
            )
        )
        self.path.setPlaceholderText("Local folder for completed JPEGs")
        self.browse = button("Choose folder…", self.choose)
        row(box, self.path, self.browse)
        box.addWidget(
            tip(
                "Choose an empty local folder outside the archive. Wait for listening before shooting. Existing files stay out of Review."
            )
        )
        layout.addWidget(self.folder_panel)
        self.wifi = QWidget()
        box = QVBoxLayout(self.wifi)
        box.setContentsMargins(0, 0, 0, 0)
        self.local = QLineEdit(
            self.cam.credentials.host if self.cam.credentials else ""
        )
        self.local.setPlaceholderText("Station IPv4")
        self.peer = QLineEdit(self.cam.peer)
        self.peer.setPlaceholderText("Camera IPv4")
        row(box, self.local, self.peer)
        self.password = QLineEdit(
            self.cam.credentials.password if self.cam.credentials else ""
        )
        self.password.setReadOnly(True)
        self.password.setEchoMode(QLineEdit.Password)
        self.prepare = button("Save cacert.pem…", self.certificate)
        row(box, self.prepare, self.password, button("Show / hide", self.show_password))
        box.addWidget(
            tip(
                "Save the public certificate to the card root and import it on the camera. Use the station IP, port 2121, user camera and the password above. Set Secure Protocol on, passive mode, Standard folder, JPEG only. Never ignore a certificate error."
            )
        )
        box.addWidget(
            tip(
                "Connect starts a listener on the specified private network. Allow only the selected camera. Disconnect stops the server. A new app launch requires a fresh certificate and password."
            )
        )
        layout.addWidget(self.wifi)
        self.controls = Controls(host.tether)
        layout.addWidget(self.controls)
        self.info = tip("")
        layout.addWidget(self.info)
        layout.addStretch()
        self.message = tip("")
        self.message.setStyleSheet("color:#99e7c5")
        layout.addWidget(self.message)
        self.diagnostics = QWidget()
        details = QVBoxLayout(self.diagnostics)
        details.setContentsMargins(0, 6, 0, 10)
        self.usb_details = tip("")
        self.usb_details.setStyleSheet(
            "background:#191f35; color:#dbe3ff; padding:12px; border-radius:7px"
        )
        details.addWidget(self.usb_details)
        self.copy_usb = button("Copy USB report", self.copy_report)
        self.use_bridge = button(
            "Use Imaging Edge bridge",
            lambda: self.route.setCurrentIndex(self.route.findData("remote")),
        )
        row(details, self.copy_usb, self.use_bridge)
        layout.addWidget(self.diagnostics)
        self.connect_button = button("Connect", self.connect_camera, True)
        self.disconnect_button = button("Disconnect", self.disconnect_camera)
        self.recover_button = button("Recover JPEG", self.recover)
        row(
            layout,
            button("Setup tips", lambda: guide("Camera connection")),
            self.recover_button,
            self.disconnect_button,
            button("Close", self.reject),
            self.connect_button,
        )
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.route.currentIndexChanged.connect(self.select_route)
        self.cam.status.connect(self.status)
        host.tether.changed.connect(self.update_state)
        host.tether.notice.connect(self.message.setText)
        self.status(host.camera_status)
        self.select_route()

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule_scan()

    def schedule_scan(self):
        self.auto_scan.stop()
        if (
            self.isVisible()
            and self.route.currentData() == "usb"
            and not self.cam.running()
            and not self.cam.connected
            and not self.scan_process
            and not self.bodies.count()
        ):
            self.auto_scan.start(450)

    def stop_scan(self):
        self.auto_scan.stop()
        self.poll_timer.stop()
        if self.scan_process is not None:
            process, self.scan_process = self.scan_process, None
            self.reader.close()
            process.join(0.05)
            if process.is_alive():
                process.terminate()
                process.join(0.4)
            if not process.is_alive():
                process.close()

    def scan(self):
        from camera_worker import scan_usb

        self.auto_scan.stop()
        if (
            not self.isVisible()
            or self.route.currentData() != "usb"
            or self.cam.running()
            or self.cam.connected
            or self.scan_process
            or self.host.sony_busy
            or self.host.trigger_pending
        ):
            return
        self.bodies.clear()
        self.cam.usb_report = ""
        self.copy_usb.setText("Copy USB report")
        self.steps.setText("Scanning USB devices…")
        self.message.clear()
        ctx = multiprocessing.get_context("spawn")
        self.reader, writer = ctx.Pipe(False)
        process = ctx.Process(target=scan_usb, args=(writer,), daemon=True)
        try:
            process.start()
        except (OSError, RuntimeError):
            self.reader.close()
            self.show_scan([], "", "Could not start USB scan. Check setup.")
            return
        finally:
            writer.close()
        self.scan_process = process
        self.deadline = time.monotonic() + 15
        self.poll_timer.start(60)
        self.update_state()

    def poll_scan(self):
        if not self.scan_process:
            return
        result = ([], "", "USB scan stopped. Check the cable and scan again.")
        try:
            if self.reader.poll():
                result = self.reader.recv()
            elif self.scan_process.is_alive() and time.monotonic() < self.deadline:
                return
        except (EOFError, OSError):
            pass
        self.stop_scan()
        self.show_scan(*result)

    def show_scan(self, rows, report, error):
        self.auto_scan.stop()
        self.cam.usb_report = report
        self.bodies.clear()
        for label, key in rows:
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, key)
            if key is None:
                item.setFlags(Qt.NoItemFlags)
            self.bodies.addItem(item)
        self.bodies.setCurrentRow(-1)
        count = sum(key is not None for _, key in rows)
        self.steps.setText(
            error
            or (
                f"{count} available • Select a camera, then Connect."
                if count
                else "No controllable camera. Check PC Remote mode and scan again."
            )
        )
        self.update_state()

    def progress(self, session, stage):
        if self.waiting_for_usb and session == self.cam.session:
            self.steps.setText(
                " → ".join(dict.fromkeys([*self.steps.text().split(" → "), stage]))
            )

    def selected_body(self):
        items = self.bodies.selectedItems()
        return items[0].data(Qt.UserRole) if items else None

    def select_route(self):
        mode = self.route.currentData()
        if not self.cam.running() and not self.cam.connected:
            self.message.setText(
                self.host.camera_status if mode == self.cam.mode else ""
            )
        if mode != "usb":
            self.stop_scan()
            self.bodies.clear()
        else:
            self.schedule_scan()
        self.bridge.setVisible(mode == "remote")
        self.wifi.setVisible(mode == "ftps")
        self.password.setEchoMode(QLineEdit.Password)
        self.folder_panel.setVisible(mode in ("remote", "folder"))
        self.hint.setText(
            {
                "usb": "Close Imaging Edge. Set PC Remote to USB, Single Shooting and JPEG Fine. Select a camera and click Connect or double-click its row.",
                "ftps": "Optional transfer only • Use a private camera network. Enter the station and camera addresses before saving the certificate.",
                "sim": "Practice Live view, settings and F8 without a camera. Sample photos are limited to local proofs.",
                "folder": "Use the camera shutter. Select the same folder as Remote or your transfer app. Save JPEGs with unique names and no subfolders. F8 and Live view are off.",
                "remote": "Keep Sony Remote open with the camera controls visible. Match its Image Save Settings folder below. Turn off both previews in Tools → Settings → Preview.",
            }[mode]
        )
        if mode == "remote":
            self.refresh()
        self.update_state()

    def update_state(self):
        busy = self.cam.running() or self.cam.connected
        for item in (self.local, self.peer, self.prepare):
            item.setEnabled(not busy)
        self.disconnect_button.setEnabled(busy and not self.cam.stop.is_set())
        for control in (
            self.route,
            self.sources,
            self.refresh_button,
            self.use_folder,
            self.browse,
            self.path,
            self.connect_button,
        ):
            control.setEnabled(not busy)
        usb = self.route.currentData() == "usb"
        self.usb_picker.setVisible(usb and not self.cam.connected)
        self.scan_button.setEnabled(not busy and self.scan_process is None)
        self.bodies.setEnabled(not busy and self.scan_process is None)
        if usb:
            self.connect_button.setEnabled(
                not busy
                and self.scan_process is None
                and self.selected_body() is not None
            )
        self.controls.setVisible(self.cam.direct and self.cam.connected)
        self.connect_button.setVisible(not busy)
        self.disconnect_button.setVisible(busy)
        self.info.setVisible(self.route.currentData() == "sim" and not busy)
        self.info.setText(
            "Try the body shutter button, then compare it with F8. The simulator never opens a USB device."
        )
        self.recover_button.setEnabled(
            not busy and not self.host.tether.archiving and not self.host.wizard
        )

        show_report = (
            usb
            and bool(self.cam.usb_report)
            and not busy
            and (
                not self.bodies.count()
                or any(
                    self.bodies.item(i).data(Qt.UserRole) is None
                    for i in range(self.bodies.count())
                )
            )
        )
        self.diagnostics.setVisible(show_report)
        if show_report:
            self.info.hide()
            self.usb_details.setText(self.cam.usb_report)
            self.usb_details.ensurePolished()
            self.usb_details.setMinimumHeight(
                self.usb_details.heightForWidth(max(430, self.width() - 60)) + 12
            )
            self.diagnostics.layout().invalidate()
            self.layout().invalidate()
            self.resize(self.width(), max(self.height(), self.sizeHint().height() + 24))

    def copy_report(self):
        from updates import VERSION

        QApplication.clipboard().setText(
            f"FocalCircuit {VERSION} • Direct USB\n" + self.cam.usb_report
        )
        self.copy_usb.setText("USB report copied")

    def status(self, text):
        self.message.setText(text)
        self.update_state()
        self.message.setStyleSheet(
            "color:#ffd594" if text.startswith("Disconnected") else "color:#99e7c5"
        )
        if text.startswith("Connected") and self.waiting_for_usb:
            self.waiting_for_usb = False
            self.accept()
        if text.startswith("Disconnected"):
            if self.waiting_for_usb:
                self.bodies.clear()
                self.steps.setText(self.steps.text() + " → Failed. Scan again.")
            elif self.cam.mode == "usb":
                self.steps.setText("Scan for cameras to reconnect.")
            self.waiting_for_usb = False
            QTimer.singleShot(120, self, self.update_state)

    def show_password(self):
        self.password.setEchoMode(
            QLineEdit.Normal
            if self.password.echoMode() == QLineEdit.Password
            else QLineEdit.Password
        )

    def certificate(self):
        from wireless import Credentials, private_ip

        try:
            address = private_ip(self.local.text())
            self.cam.peer = private_ip(self.peer.text())
            if self.cam.peer == address:
                raise ValueError(
                    "The camera and station must have different addresses."
                )
            filename, _ = QFileDialog.getSaveFileName(
                self,
                "Export public camera certificate",
                "cacert.pem",
                "Certificate (*.pem)",
            )
            if not filename:
                return
            if Path(filename).name != "cacert.pem":
                raise ValueError("Use the filename cacert.pem.")
            creds = self.cam.credentials
            if not creds or creds.host != address:
                creds = Credentials(address)
            Path(filename).write_bytes(creds.public)
            self.cam.credentials = creds
            self.password.setText(creds.password)
            self.message.setText(
                "Public certificate saved. Import it on the camera and configure the server."
            )
        except Exception as exc:
            self.message.setText(str(exc)[:190])

    def recover(self):
        inbox = self.host.tether.inbox
        if not any(inbox.glob("*.jpg")):
            self.message.setText(
                "No unclaimed JPEGs. Check camera-inbox for partial transfers and compare the card."
            )
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Recover one unclaimed original as a local proof",
            str(inbox),
            "JPEG (*.jpg)",
        )
        if not path:
            return
        photo = Path(path)
        if (
            photo.is_symlink()
            or photo.resolve().parent != inbox.resolve()
            or photo.suffix.lower() != ".jpg"
        ):
            self.message.setText("Select a JPEG inside camera-inbox.")
            return
        key = photo.stem
        h = self.host
        h.tether.archiving.add(key)
        h.run(
            photo.read_bytes,
            lambda data: h.receive(data, "usb:" + key, stored=key, recovery=True),
            lambda error: h.tether.finish(key, error),
            intake=True,
        )
        self.accept()

    def copy_remote_report(self):
        from updates import VERSION

        QApplication.clipboard().setText(
            f"FocalCircuit {VERSION} • Imaging Edge\n" + sony.remote_report()
        )
        self.copy_remote.setText("Remote report copied")

    def refresh(self):
        self.copy_remote.setText("Copy Remote report")
        if not self.cam.running() and not self.cam.connected:
            self.message.clear()
        preferred = self.cam.target or self.sources.currentData()
        self.sources.clear()
        self.sources.addItem("Automatic • one Remote window", None)
        try:
            windows = sony.remote_windows()
            if not windows:
                raise ValueError(
                    "No shooting window found. Refresh or use folder only."
                )
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            windows = []
            self.source_info.setText(str(exc)[:225])
            self.sources.setItemText(0, "No Remote window found")
        self.source_info.setStyleSheet("" if windows else "color:#ffd594")
        self.show_button.setEnabled(bool(windows))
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
            if windows:
                self.source_info.setText(
                    "The selected window closed. Choose the new window and check it with Show Remote."
                )
        self.bridge.layout().invalidate()
        self.layout().invalidate()
        self.resize(self.width(), max(self.height(), self.sizeHint().height() + 12))

    def show_source(self):
        try:
            self.host.open_external(sony.show_sony, self.sources.currentData())
        except Exception as exc:
            self.message.setText(str(exc)[:210])

    def choose(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Local JPEG destination", self.path.text()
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
        if self.cam.pending or self.host.tether.archiving:
            self.message.setText("Wait for the camera transfer to finish.")
            return
        self.host.tether.hide()
        self.cam.disconnect()
        self.host.lights.refresh()
        self.disconnect_button.setEnabled(False)
        self.message.setText("Disconnecting…")

    def connect_camera(self):
        if self.cam.thread and self.cam.thread.is_alive():
            self.message.setText("Wait for the previous connection to stop.")
            return
        mode = self.route.currentData()
        if (
            self.host.sony_busy
            or self.host.trigger_pending
            or self.host.tether.archiving
        ):
            self.message.setText("Wait for the previous capture to finish.")
            return
        if mode == "usb" and (self.scan_process or self.selected_body() is None):
            self.message.setText("Scan for cameras and select an available body first.")
            return
        if mode == "sim" and (self.host.wizard or not self.host.preset["test"]):
            self.message.setText("Use the simulator in Test mode outside Shoot setup.")
            return
        if mode == "ftps":
            from wireless import private_ip

            try:
                if not self.cam.credentials or self.cam.credentials.host != private_ip(
                    self.local.text()
                ):
                    raise ValueError("Save the camera certificate first.")
                self.cam.peer = private_ip(self.peer.text())
                if self.cam.peer == self.cam.credentials.host:
                    raise ValueError(
                        "The camera and station must have different addresses."
                    )
            except ValueError as exc:
                self.message.setText(str(exc))
                return
        if mode in ("usb", "sim", "ftps"):
            if self.host.remote_view:
                self.host.remote_view.close()
            self.host.lights.last_shot = 0
            self.host.ready.setText("Check camera")
            self.cam.status.emit("Connecting • Wait for camera ready before shooting.")
            self.waiting_for_usb = mode == "usb"
            self.copy_usb.setText("Copy USB report")
            if mode == "usb":
                self.auto_scan.stop()
                self.steps.setText("Checking selection")
                self.cam.start(
                    self.host.tether.inbox, mode, selection=self.selected_body()
                )
            else:
                self.cam.start(self.host.tether.inbox, mode)
            if mode == "usb":
                self.update_state()
            else:
                self.accept()
            return
        try:
            raw = self.path.text().strip()
            if not raw or not Path(raw).is_absolute() or raw.startswith(("//", "\\\\")):
                raise ValueError("Choose a local JPEG folder on this computer.")
            folder = Path(raw).resolve(strict=True)
            if not folder.is_dir() or folder.is_relative_to(self.host.root.resolve()):
                raise ValueError("Choose a folder outside the FocalCircuit archive.")
            target = self.sources.currentData() if mode == "remote" else None
            if mode == "remote":
                # Snapshot even Automatic so closing Remote never redirects later
                # commands to a new process that reused the same window handle.
                if target is None:
                    windows = sony.remote_windows()
                    if len(windows) != 1:
                        raise ValueError("Select one Remote window for this camera.")
                    target = windows[0][:2]
                else:
                    sony.remote_window(target)
            atomic(self.saved, str(folder).encode("utf8"))
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            self.message.setStyleSheet("color:#ffd594")
            self.message.setText(str(exc)[:220])
            return
        if self.host.remote_view:
            self.host.remote_view.close()
        self.cam.target = target
        self.host.lights.last_shot = 0
        self.host.ready.setText("Check camera")
        self.cam.start(str(folder), mode)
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
