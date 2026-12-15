import ctypes as ct
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import printers
import sony_windows as sony
from app import QApplication, Window
from camera import Camera
from connections import CameraConnection
from gallery import Gallery
from test_station import jpeg


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Window(self.tmp.name)
        self.h.cam.mode = "remote"
        self.h.show()
        self.app.processEvents()

    def tearDown(self):
        self.h.close()
        self.h.station.db.close()
        self.app.processEvents()
        self.tmp.cleanup()

    def wait(self, condition):
        deadline = time.monotonic() + 10
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition(), self.h.note.text())

    def test_archive_preview_selection_and_filters(self):
        h = self.h
        st = h.station
        options = dict(h.preset, prefix="gala")
        a = st.ingest(jpeg(), options)
        b = st.ingest(jpeg(color="blue"), options)
        c = st.ingest(jpeg(color="green"), options)
        st.save(b, "Skipped")
        c["copies"] = 1
        st.save(c, "Render")
        d = printers.Proof()
        st.process(c, driver=d)
        st.process(st.reprint(c, 1), driver=d)
        h.refresh()
        self.assertIn("1 to review", h.photo_list.text())
        g = Gallery(h, c["id"])
        g.show()
        self.wait(lambda: g.preview.photo is not None)
        self.assertEqual(g.selection()["id"], c["id"])
        self.assertIn("Edited", g.caption.text())
        self.assertTrue(g.repeat.isEnabled())
        for n, expected in enumerate((4, 1, 0, 2, 1, 1)):
            g.status.setCurrentIndex(n)
            self.assertEqual(g.jobs.count(), expected)
        g.status.setCurrentIndex(0)
        g.search.setText(b["filename"])
        self.wait(lambda: g.preview.photo is not None)
        self.assertIn("Original", g.caption.text())
        self.assertEqual(g.jobs.count(), 1)
        self.assertFalse(g.repeat.isEnabled())
        self.assertFalse(g.review.isEnabled())
        self.assertEqual(len(d.files), 4)
        g.search.setText(a["filename"])
        self.assertTrue(g.review.isEnabled())
        g.close()
        self.assertIsNone(h.current)

    def test_printer_light_and_preferences(self):
        h = self.h
        with (
            patch(
                "printers.connections",
                return_value={
                    "Canon A": ("USB001", "Canon"),
                    "Canon B": ("USB002", "Canon"),
                },
            ),
            patch("printers.open_preferences") as open_settings,
        ):
            h.lights.fields["queue-empty"].click()
            self.wait(lambda: h.pool.count() == 2)
            self.assertEqual(h.tabs.currentIndex(), 2)
            h.pool.setCurrentRow(0)
            h.preferences(h.pool)
            open_settings.assert_called_once_with("Canon A")
            h.preferences()
            open_settings.assert_called_with(None)
            h.pool.selectAll()
            with patch("printers.backend", return_value=printers.Proof()):
                h.preset["pool"] = ["Canon A", "Canon B"]
                h.lights.refresh()
                self.wait(lambda: not h.lights.busy)
                h.lights.fields["queue-1"].click()
                self.wait(lambda: h.pool.currentRow() == 1)
                self.assertEqual(len(h.pool.selectedItems()), 2)
                self.assertIn("USB002", h.pool.detail.text())

    def test_camera_light_and_button_open_same_panel(self):
        h = self.h
        with patch("app.CameraConnection") as panel:
            h.camera.click()
            h.lights.fields["cam"].click()
            self.assertEqual(panel.call_count, 2)
            self.assertEqual(panel.return_value.exec.call_count, 2)
            panel.assert_called_with(h)

    def test_bridge_unavailable_copy_report_and_keep_folder_for_new_shots(self):
        h = self.h
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("sony_windows.remote_windows", side_effect=ValueError("Remote busy")),
            patch("sony_windows.remote_report", return_value="Remote.exe count 1"),
            patch("app.send_shortcut") as send,
            patch("portrait.check", return_value=(1, [])),
        ):
            folder = Path(temp)
            (folder / "earlier.jpg").write_bytes(jpeg())
            panel = CameraConnection(h)
            panel.show()
            self.app.processEvents()
            self.assertIn("busy", panel.source_info.text())
            self.assertFalse(panel.show_button.isEnabled())
            panel.copy_remote.click()
            self.assertIn("Remote.exe count 1", self.app.clipboard().text())
            panel.path.setText(temp)
            panel.connect_camera()
            self.assertFalse(h.cam.running())
            self.assertIn("busy", panel.message.text())
            panel.use_folder.click()
            self.assertEqual(panel.route.currentData(), "folder")
            self.assertEqual(panel.path.text(), temp)
            panel.connect_camera()
            try:
                self.wait(lambda: h.cam.connected and not h.trigger.isEnabled())
                h.release()
                send.assert_not_called()
                self.assertIsNone(h.cam.target)
                (folder / "new.jpg").write_bytes(jpeg(color="blue"))
                self.wait(lambda: h.raw is not None)
                self.assertEqual(len(h.station.rows()), 1)
                original = h.root / h.current["id"] / "original.jpg"
                self.assertEqual(original.read_bytes(), jpeg(color="blue"))
            finally:
                h.cam.disconnect()
                if h.cam.thread:
                    h.cam.thread.join(3)

    def test_bridge_auto_pins_one_current_process_and_blocks_lost_selection(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch(
                "sony_windows.remote_windows", return_value=[(12, 33, "Remote")]
            ) as find,
            patch.object(self.h.cam, "start") as start,
        ):
            panel = CameraConnection(self.h)
            panel.path.setText(temp)
            self.assertTrue(panel.show_button.isEnabled())
            find.side_effect = ValueError("Remote unavailable")
            panel.refresh()
            self.assertIn("unavailable", panel.source_info.text())
            find.side_effect = None
            find.return_value = [(12, 77, "Remote")]
            panel.refresh()
            self.assertEqual(panel.sources.currentData(), (12, 33))
            panel.connect_camera()
            start.assert_not_called()
            panel.sources.setCurrentIndex(0)
            panel.connect_camera()
            start.assert_called_once()
            self.assertEqual(self.h.cam.target, (12, 77))

    def test_camera_route_disconnect_switch_and_restore_last_folder(self):
        h = self.h
        with (
            tempfile.TemporaryDirectory() as one,
            tempfile.TemporaryDirectory() as two,
            patch(
                "sony_windows.remote_windows",
                return_value=[(11, 33, "Sony A"), (22, 44, "Sony B")],
            ),
            patch("sony_windows.show_sony") as show,
            patch("remote_preview.WindowFrames") as frames,
            patch("app.send_shortcut") as send,
        ):
            frames.return_value.poll.return_value = None
            panel = CameraConnection(h)
            panel.path.setText(str(h.root))
            panel.connect_button.click()
            self.assertIn("archive", panel.message.text())
            self.assertFalse(h.cam.connected)
            panel.path.setText(one)
            panel.connect_button.click()
            self.assertIn("Select one", panel.message.text())
            panel.sources.setCurrentIndex(2)
            panel.show_source()
            show.assert_called_once_with((22, 44))
            panel.connect_button.click()
            self.wait(lambda: h.cam.connected)
            try:
                self.assertEqual(h.cam.target, (22, 44))
                h.live.click()
                frames.assert_called_with((22, 44))
                h.release()
                self.wait(lambda: send.called)
                self.assertEqual(send.call_args.kwargs["selection"], (22, 44))
                other = CameraConnection(h)
                self.assertFalse(other.connect_button.isEnabled())
                other.disconnect_button.click()
                self.assertFalse(h.cam.stop.is_set())
                self.wait(lambda: not h.sony_busy)
                h.end_trigger()
                other.disconnect_button.click()
                self.wait(
                    lambda: (
                        not h.cam.thread.is_alive() and other.connect_button.isEnabled()
                    )
                )
                self.assertIsNone(h.remote_view)
                other.path.setText(two)
                other.sources.setCurrentIndex(1)
                other.connect_button.click()
                self.wait(lambda: h.cam.connected)
                self.assertEqual(h.cam.target, (11, 33))
                self.assertEqual(Path(h.cam.folder), Path(two).resolve())
                self.assertEqual(other.saved.read_text(), str(Path(two).resolve()))
            finally:
                h.cam.stop.set()
                h.cam.thread.join(3)
                self.app.processEvents()
            h.cam.folder = None
            again = CameraConnection(h)
            self.assertEqual(again.path.text(), str(Path(two).resolve()))
            self.assertFalse(h.cam.connected)

    def test_replace_queue_preserves_other_printer_and_queued_work(self):
        h = self.h
        devices = {
            name: (f"USB00{i}", "Canon") for i, name in enumerate(("A", "B", "C"), 1)
        }
        h.preset["pool"] = ["A", "B"]
        h.pool.populate(devices, h.preset["pool"], "B")
        queued = h.station.ingest(jpeg(), dict(h.preset, test=False, print_only=True))
        h.station.save(queued, "Render")
        choice = h.pool.item(2).toolTip()
        with patch("connections.QInputDialog.getItem", return_value=(choice, True)):
            h.pool.replace_current()
        self.assertEqual({i.text() for i in h.pool.selectedItems()}, {"A", "C"})
        self.assertEqual(h.preset["pool"], ["A", "B"])
        with patch.object(h.lights, "refresh"):
            self.assertTrue(h.configure())
        self.assertEqual(set(h.preset["pool"]), {"A", "C"})
        self.assertEqual(h.station.rows()[0]["options"]["pool"], ["A", "B"])

    def test_duplicate_usb_port_is_rejected(self):
        h = self.h
        h.pool.populate(
            {"A": ("USB001", "Canon"), "Copy": ("usb001", "Canon")}, ["A", "Copy"]
        )
        self.assertFalse(h.configure())
        self.assertIn("USB001", h.note.text())
        self.assertFalse(h.preset["pool"])

    def test_verified_target_must_match_window_and_process(self):
        with patch(
            "sony_windows.remote_windows",
            return_value=[(1, 33, "Camera 1"), (2, 44, "Camera 2")],
        ):
            with self.assertRaisesRegex(ValueError, "Select one"):
                sony.remote_window()
            self.assertEqual(sony.remote_window((2, 44)), 2)
            with self.assertRaisesRegex(ValueError, "closed or changed"):
                sony.remote_window((2, 55))

    def test_windows_queue_info(self):
        spooler = Mock(PRINTER_ENUM_LOCAL=2, PRINTER_ENUM_CONNECTIONS=4)
        spooler.EnumPrinters.return_value = [
            {
                "pPrinterName": "Canon",
                "pPortName": "USB003",
                "pDriverName": "Canon driver",
            }
        ]
        with patch.dict(sys.modules, {"win32print": spooler}):
            self.assertEqual(
                printers.connections(), {"Canon": ("USB003", "Canon driver")}
            )
        spooler.EnumPrinters.assert_called_once_with(6, None, 2)

    def test_windows_live_button_opens_preview_with_or_without_a_folder(self):
        h = self.h
        self.assertIn("0.6.1 • Beta 6.1", h.windowTitle())
        with (
            patch("remote_preview.WindowFrames") as frames,
            patch("remote_preview.Mirror") as mirror,
            patch("app.sys.platform", "win32"),
            patch.object(h, "run"),
        ):
            for folder in (None, self.tmp.name):
                h.cam.folder = folder
                h.cam.connected = bool(folder)
                frames.return_value.poll.return_value = (
                    bytes([7, 2, 90, 0]) * 6,
                    3,
                    2,
                    4,
                )
                h.live.click()
                d = h.remote_view
                self.assertTrue(d.isVisible())
                self.assertIn("frame 4", d.status.text())
                self.assertEqual(
                    d.view.photo.toImage().pixelColor(0, 0).getRgb(), (90, 2, 7, 255)
                )
                h.live.click()
                self.assertIs(d, h.remote_view)
                self.assertFalse(h.station.rows())
                d.close()
            self.assertEqual(frames.call_count, 2)
            self.assertEqual(frames.return_value.close.call_count, 2)
            mirror.assert_not_called()

    def test_preview_reconnect_after_remote_missing(self):
        from PySide6.QtWidgets import QPushButton

        h = self.h
        with (
            patch("remote_preview.WindowFrames") as frames,
            patch("remote_preview.Mirror") as mirror,
            patch("remote_preview.show_sony") as show,
        ):
            frames.side_effect = ValueError("Remote not found")
            h.show_remote()
            d = h.remote_view
            self.assertIn("Remote not found", d.message.text())
            self.assertIsNone(d.backend)
            self.assertFalse(d.clock.isActive())
            buttons = {b.text(): b for b in d.findChildren(QPushButton)}
            buttons["Show Remote"].click()
            show.assert_called_once_with(None)
            frames.side_effect = None
            frames.return_value.poll.return_value = None
            buttons["Reconnect"].click()
            self.assertTrue(d.clock.isActive())
            self.assertIs(d.backend, frames.return_value)
            h.set_key("F9", save=False)
            self.assertEqual(d.shortcut.key(), h.shutter_shortcut.key())
            self.assertFalse(d.shortcut.autoRepeat())
            mirror.assert_not_called()
            buttons["Back to review"].click()
            self.assertIsNone(h.remote_view)
            frames.return_value.close.assert_called_once()

    def test_preview_fallback_switch_and_stop_on_new_capture(self):
        h = self.h
        with (
            patch("remote_preview.WindowFrames") as frames,
            patch("remote_preview.Mirror") as mirror,
            patch.object(h, "run"),
        ):
            frames.return_value.poll.side_effect = RuntimeError("No frames")
            h.show_remote()
            d = h.remote_view
            frames.return_value.close.assert_called_once()
            self.assertIn("No frames", d.message.text())
            mirror.return_value.update.assert_called()
            d.methods.setCurrentIndex(1)
            mirror.return_value.close.assert_called_once()
            self.assertIsNone(d.backend)
            self.assertIn("No frames", d.message.text())
            d.methods.setCurrentIndex(2)
            self.assertEqual(h.preview_method, 2)
            self.assertIs(d.backend, mirror.return_value)
            h.receive(jpeg(), "capture1")
            self.assertIsNone(h.remote_view)
            self.assertEqual(mirror.return_value.close.call_count, 2)

    def test_keep_on_top_survives_capture_and_restarts(self):
        h = self.h
        with (
            patch("app.pin_station") as pin,
            patch("remote_preview.WindowFrames") as frames,
            patch.object(h, "run"),
        ):
            frames.return_value.poll.return_value = None
            h.show_remote()
            d = h.remote_view
            self.assertFalse(d.keep_on_top.isChecked())
            d.keep_on_top.click()
            pin.assert_called_once_with(int(h.winId()), True)
            self.assertTrue(h.keep_on_top.isChecked())
            self.assertTrue(h.preset["keep_on_top"])
            h.receive(jpeg(), "physical-1")
            self.assertIsNone(h.remote_view)
            self.assertTrue(h.keep_on_top.isChecked())
            pin.assert_called_once()
            h.close()
            h.station.db.close()
            with patch("app.sys.platform", "win32"):
                self.h = Window(self.tmp.name)
                self.h.show()
            self.assertTrue(self.h.keep_on_top.isChecked())
            pin.assert_called_with(int(self.h.winId()), True)
            self.h.keep_on_top.click()
            pin.assert_called_with(int(self.h.winId()), False)
            self.assertFalse(self.h.preset["keep_on_top"])

    def test_show_remote_temporarily_releases_pin_and_recovers(self):
        from PySide6.QtCore import Qt

        h = self.h
        with (
            patch("app.pin_station") as pin,
            patch("remote_preview.WindowFrames") as frames,
            patch("remote_preview.show_sony") as show,
            patch(
                "app.QApplication.applicationState", return_value=Qt.ApplicationInactive
            ) as state,
        ):
            frames.return_value.poll.return_value = None
            h.keep_on_top.click()
            h.show_remote()
            self.assertTrue(h.remote_view.keep_on_top.isChecked())
            h.remote_view.bring_forward()
            show.assert_called_once()
            self.assertTrue(h.pin_suspended)
            h.resume_pin()
            pin.assert_called_with(int(h.winId()), False)
            state.return_value = Qt.ApplicationActive
            h.resume_pin()
            self.assertFalse(h.pin_suspended)
            pin.assert_called_with(int(h.winId()), True)
            self.assertFalse(h.pin_return.isActive())
            h.keep_on_top.click()
            self.assertFalse(h.remote_view.keep_on_top.isChecked())
            pin.reset_mock()
            h.remote_view.bring_forward()
            pin.assert_not_called()
            h.remote_view.close()

    def test_pin_failure_keeps_station_usable(self):
        h = self.h
        with patch("app.pin_station", side_effect=OSError("Window unavailable")):
            h.keep_on_top.click()
            self.assertFalse(h.keep_on_top.isChecked())
            self.assertIn("Window unavailable", h.note.text())
            self.assertFalse(h.preset.get("keep_on_top"))

    def test_one_trigger_until_acknowledgment(self):
        h = self.h
        h.cam.connected = True
        h.cam.folder = self.tmp.name
        with patch("app.send_shortcut") as send, patch("app.sys.platform", "win32"):
            h.release()
            h.release()
            self.wait(lambda: send.called)
            send.assert_called_once()
            self.assertEqual(send.call_args.args, ("photo", int(h.winId())))
            self.assertEqual(send.call_args.kwargs["hold_ms"], 800)
            cancelled = send.call_args.kwargs["cancelled"]
            self.assertFalse(cancelled())
            self.assertFalse(h.trigger.isEnabled())
            with patch.object(h, "run"):
                h.receive(jpeg(), "USB")
            self.assertTrue(cancelled())
            self.wait(h.trigger.isEnabled)

    def test_shutter_settings_persist(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QPushButton, QSpinBox

        values = []

        def change():
            dlg = self.app.activeModalWidget()
            try:
                spin = dlg.findChild(QSpinBox, "sonyHold")
                values.append((spin.value(), spin.maximum()))
                spin.setValue(1250)
                next(
                    b
                    for b in dlg.findChildren(QPushButton)
                    if b.text() == "Save shortcut"
                ).click()
            finally:
                if dlg.isVisible():
                    dlg.reject()

        with patch("app.sys.platform", "win32"):
            QTimer.singleShot(30, change)
            self.h.key_dialog()
        self.assertEqual(values, [(800, 3000)])
        self.assertEqual(self.h.hold_ms, 1250)
        self.h.close()
        self.h.station.db.close()
        self.h = Window(self.tmp.name)
        self.assertEqual(self.h.hold_ms, 1250)

    def test_raw_only_warns_and_raw_plus_jpeg_imports_once(self):
        folder = Path(self.tmp.name)
        cam = Camera()
        warnings = []
        shots = []
        cam.warning.connect(warnings.append)
        cam.image.connect(lambda data, key: shots.append(data))
        cam.start(folder)
        try:
            self.wait(lambda: cam.connected)
            (folder / "DSC1.ARW").write_bytes(b"raw")
            (folder / "DSC2.ARW").write_bytes(b"raw")
            (folder / "DSC2.JPG").write_bytes(jpeg())
            self.wait(lambda: len(warnings) == len(shots) == 1)
            self.assertIn("JPEG Fine", warnings[0])
            self.assertEqual(shots, [jpeg()])
        finally:
            cam.stop.set()
            cam.thread.join(3)


@unittest.skipUnless(sys.platform == "win32", "Requires native Windows windows")
class WindowsPreviewTests(unittest.TestCase):
    """Only create and inspect this test's synthetic windows, never the desktop."""

    def setUp(self):
        import win32api
        import win32con
        import win32gui

        self.gui = win32gui

        def create(title, x, style=6):
            hwnd = win32gui.CreateWindowEx(
                0,
                "STATIC",
                title,
                win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE | style,
                x,
                20,
                300,
                200,
                0,
                0,
                win32api.GetModuleHandle(None),
                None,
            )
            self.addCleanup(win32gui.DestroyWindow, hwnd)
            win32gui.UpdateWindow(hwnd)
            return hwnd

        self.create_window = create
        self.source = create("FocalCircuit synthetic source", 5)
        self.dest = create("FocalCircuit synthetic destination", 320)

    def test_native_window_selection(self):
        # Exercise the real Windows process and owner queries on our own HWND.
        with (
            patch.object(
                self.gui,
                "EnumWindows",
                side_effect=lambda fn, arg: fn(self.source, arg),
            ),
            patch.object(
                sony,
                "is_remote",
                side_effect=lambda path: Path(path).samefile(sys.executable),
            ),
        ):
            self.assertEqual(sony.remote_window(), self.source)
            self.gui.EnableWindow(self.source, False)
            with self.assertRaisesRegex(ValueError, "busy"):
                sony.remote_window()

    def test_native_blank_caption_and_dialog_style_discovery(self):
        # Exercise EnumWindows traversal, path lookup, style checks and the
        # process snapshot. Only the test window reaches the inspector.
        enum_windows = self.gui.EnumWindows

        def synthetic_only(visit, arg):
            def include(hwnd, data):
                if hwnd == self.source:
                    visit(hwnd, data)
                return True

            return enum_windows(include, arg)

        # The preview fixtures use SS_WHITERECT, which can ignore WM_SETTEXT.
        # Give each text window its real initial caption and check the fixture.
        self.source = self.create_window("", 5, style=0)
        self.assertEqual(self.gui.GetWindowText(self.source), "")
        with (
            patch.object(self.gui, "EnumWindows", side_effect=synthetic_only),
            patch.object(
                sony,
                "is_remote",
                side_effect=lambda path: Path(path).samefile(sys.executable),
            ),
        ):
            self.assertIsInstance(sony._remote_count(), int)
            self.assertEqual(sony.remote_window(), self.source)
            self.assertIn("blank caption = 1", sony.remote_report())
            with patch.object(self.gui, "GetClassName", return_value="#32770"):
                self.source = self.create_window("Remote - ILCE-7RM4A", 5, style=0)
                self.assertEqual(
                    self.gui.GetWindowText(self.source), "Remote - ILCE-7RM4A"
                )
                self.assertEqual(sony.remote_window(), self.source)
                self.source = self.create_window("Settings", 5, style=0)
                self.assertEqual(self.gui.GetWindowText(self.source), "Settings")
                self.assertIn("prompt = 1", sony.remote_report())
                with self.assertRaises(ValueError):
                    sony.remote_window()

    def test_native_print_queue_enumeration(self):
        self.assertIsInstance(printers.connections(), dict)

    def test_native_pin_during_preview_preserves_focus_and_source(self):
        import win32con

        def pinned(hwnd):
            return bool(
                self.gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
                & win32con.WS_EX_TOPMOST
            )

        source_rect = self.gui.GetWindowRect(self.source)
        dest_rect = self.gui.GetWindowRect(self.dest)
        focus = self.gui.GetForegroundWindow()
        try:
            sony.pin_station(self.dest, True)
            self.assertTrue(pinned(self.dest))
            self.assertFalse(pinned(self.source))
            self.assertEqual(self.gui.GetForegroundWindow(), focus)
            self.assertEqual(self.gui.GetWindowRect(self.dest), dest_rect)
            self.assertEqual(self.gui.GetWindowRect(self.source), source_rect)
            self.assertTrue(self.gui.IsWindowVisible(self.source))
            self.assertFalse(self.gui.IsIconic(self.source))
        finally:
            sony.pin_station(self.dest, False)
        self.assertFalse(pinned(self.dest))

    def test_native_dwm_registration_and_update(self):
        with patch.object(sony, "remote_window", return_value=self.source):
            try:
                mirror = sony.Mirror(self.dest)
            except RuntimeError as exc:
                if "80263001" in str(exc):
                    self.skipTest(
                        "Desktop composition is disabled for this Windows session"
                    )
                raise
            try:
                mirror.update((0, 0, 240, 120), 1)
                self.assertTrue(mirror.handle.value)
            finally:
                mirror.close()
            self.assertFalse(mirror.handle.value)

    def test_native_window_frame(self):
        # A service session may have no interactive desktop or capture device.
        # Never use monitor capture to work around a missing display.
        with patch.object(sony, "remote_window", return_value=self.source):
            stream = sony.WindowFrames()
            try:
                while True:
                    self.gui.PumpWaitingMessages()
                    self.gui.InvalidateRect(self.source, None, True)
                    self.gui.UpdateWindow(self.source)
                    try:
                        result = stream.poll()
                    except RuntimeError as exc:
                        if (
                            not self.gui.GetForegroundWindow()
                            or "Window capture unavailable" in str(exc)
                        ):
                            self.skipTest(
                                f"Native capture unavailable in this Windows session: {exc}"
                            )
                        raise
                    if result is not None:
                        raw, w, h, count = result
                        self.assertGreater(count, 0)
                        self.assertGreater(min(w, h), 0)
                        self.assertEqual(len(raw), 4 * w * h)
                        # SS_WHITERECT paints the source white.
                        center = 4 * ((h // 2) * w + w // 2)
                        self.assertEqual(
                            raw[center : center + 3], bytes([255, 255, 255])
                        )
                        break
                    time.sleep(0.04)
            finally:
                stream.close()
                stream.worker.join(3)
            self.assertFalse(stream.worker.is_alive())


class BridgeTests(unittest.TestCase):
    def test_remote_only_and_shortcuts(self):
        self.assertTrue(
            sony.is_remote(r"C:\Program Files\Sony\Imaging Edge\Remote.exe")
        )
        self.assertTrue(
            sony.is_remote(
                r"C:\Program Files\Sony Corporation\Imaging Edge Desktop\Remote\Remote.exe"
            )
        )
        self.assertFalse(
            sony.is_remote(r"C:\Program Files\Sony\Imaging Edge\Viewer.exe")
        )
        self.assertFalse(sony.is_remote(r"C:\Remote.exe"))
        self.assertEqual(
            [k.data.key.vk for k in sony.shortcut_inputs("photo")], [49, 49]
        )
        self.assertEqual(
            [k.data.key.flags for k in sony.shortcut_inputs("live")], [0, 0, 2, 2]
        )
        self.assertEqual(
            sony.fit_rect(0, 0, 600, 600, 1200, 800, 1.5), (0, 150, 900, 750)
        )
        self.assertEqual(ct.sizeof(sony._Properties), 45)
        self.assertEqual(sony._Properties.visible.offset, 37)
        self.assertEqual(sony._Properties.client.offset, 41)
        if sys.platform == "win32":
            self.assertEqual(ct.sizeof(sony._Input), 40)
            import win32api
            import win32gui
            import win32process

            self.assertTrue(
                all(
                    [
                        win32api.GetSystemDirectory(),
                        win32gui.IsWindowEnabled,
                        win32process.GetWindowThreadProcessId,
                    ]
                )
            )

    def test_capture_uses_only_verified_window_and_keeps_one_owned_frame(self):
        import numpy as np

        ready = threading.Event()
        ui, lib, control = Mock(), Mock(), Mock()
        ui.IsIconic.return_value = False
        control.is_finished.return_value = False
        capture = lib.WindowsCapture.return_value
        capture.start_free_threaded.side_effect = lambda: ready.set() or control
        with (
            patch.dict(sys.modules, {"win32gui": ui, "windows_capture": lib}),
            patch.object(sony, "remote_window", return_value=12345),
        ):
            source = sony.WindowFrames()
            try:
                self.assertTrue(ready.wait(2))
                lib.WindowsCapture.assert_called_once_with(
                    window_hwnd=12345, cursor_capture=None
                )
                self.assertIsNone(source.poll())
                data = np.zeros((2, 4, 4), dtype=np.uint8)
                frame = Mock(frame_buffer=data[:, :3, :])
                capture.frame_handler(frame, None)
                source.last -= 1
                data.fill(42)
                capture.frame_handler(frame, None)
                data.fill(0)
                self.assertEqual(source.poll(), (bytes([42]) * 24, 3, 2, 2))
                self.assertIsNone(source.poll())
                source.last -= 6
                with self.assertRaisesRegex(RuntimeError, "five seconds"):
                    source.poll()
                capture.closed_handler()
                with self.assertRaisesRegex(RuntimeError, "Windows stopped"):
                    source.poll()
            finally:
                source.close()
                source.worker.join(2)
            self.assertFalse(source.worker.is_alive())
            control.stop.assert_called_once()

    def test_preview_never_falls_back_to_desktop(self):
        ui, lib = Mock(), Mock()
        ui.IsIconic.return_value = False
        with (
            patch.dict(sys.modules, {"win32gui": ui, "windows_capture": lib}),
            patch.object(sony, "remote_window", side_effect=[0, 12345, 99999]),
        ):
            with self.assertRaises(RuntimeError):
                sony.WindowFrames()
            source = sony.WindowFrames()
            source.worker.join(2)
            source.close()
            with self.assertRaisesRegex(RuntimeError, "changed windows"):
                source.poll()
            lib.WindowsCapture.assert_not_called()

    def test_ambiguous_focus_no_shortcut_or_retry(self):
        ui, api, user = Mock(), Mock(), Mock()
        ui.IsIconic.return_value = False
        api.GetAsyncKeyState.return_value = 0
        user.SendInput.return_value = 2
        with (
            patch.dict(sys.modules, {"win32gui": ui, "win32api": api}),
            patch.object(sony, "remote_window", return_value=8),
            patch.object(ct, "WinDLL", return_value=user, create=True),
        ):
            ui.GetForegroundWindow.side_effect = [7, 7, 5, 5]
            with self.assertRaises(RuntimeError):
                sony.send_shortcut("photo", 7)
            user.SendInput.assert_not_called()
            ui.GetForegroundWindow.side_effect = [7, 7, 8, 8]
            sony.send_shortcut("photo", 7, hold_ms=0)
            user.SendInput.assert_called_once()
            ui.SetForegroundWindow.assert_called_with(7)

    def test_timed_shutter_down_once_and_release(self):
        calls = []
        user = Mock()
        now = [0.0]

        def send(n, pointer, size):
            key = ct.cast(pointer, ct.POINTER(sony._Input)).contents.data.key
            calls.append((key.vk, key.flags, n, now[0]))
            return 1

        user.SendInput.side_effect = send

        def sleep(seconds):
            now[0] += seconds

        with (
            patch.object(sony.time, "monotonic", side_effect=lambda: now[0]),
            patch.object(sony.time, "sleep", side_effect=sleep),
        ):
            sony._hold_photo(
                user, sony.shortcut_inputs("photo"), 800, lambda: True, lambda: False
            )
        self.assertEqual(calls, [(49, 0, 1, 0.0), (49, 2, 1, 0.8)])

    def test_release_on_focus_loss_error_and_cancellation(self):
        for lost, stopped in [(True, False), (False, True), (False, False)]:
            user = Mock()
            user.SendInput.return_value = 1
            inputs = sony.shortcut_inputs("photo")
            check = Mock(return_value=not lost)
            if lost or stopped:
                sony._hold_photo(user, inputs, 3000, check, lambda: stopped)
            else:
                check.side_effect = OSError("Closed window")
                with self.assertRaises(OSError):
                    sony._hold_photo(user, inputs, 3000, check, lambda: False)
            self.assertEqual(
                [
                    ct.cast(c.args[1], ct.POINTER(sony._Input)).contents.data.key.flags
                    for c in user.SendInput.call_args_list
                ],
                [0, 2],
            )
        with patch.object(sony, "_send") as inner:
            sony.send_shortcut("photo", 7, cancelled=lambda: True)
            inner.assert_not_called()
            for duration in (-1, 3001, 1.1):
                with self.assertRaises(ValueError):
                    sony.send_shortcut("photo", 7, hold_ms=duration)

    def test_live_view_unchanged_during_autofocus_update(self):
        ui, api, user = Mock(), Mock(), Mock()
        ui.IsIconic.return_value = False
        api.GetAsyncKeyState.return_value = 0
        ui.GetForegroundWindow.side_effect = [7, 7, 8, 8]
        user.SendInput.return_value = 4
        with (
            patch.dict(sys.modules, {"win32gui": ui, "win32api": api}),
            patch.object(sony, "remote_window", return_value=8),
            patch.object(ct, "WinDLL", return_value=user, create=True),
        ):
            sony.send_shortcut("live", 7)
        user.SendInput.assert_called_once()
        self.assertEqual(user.SendInput.call_args.args[0], 4)

    def test_photo_receipt_cancels_hold_and_blocks_second_press(self):
        ui, api, user = Mock(), Mock(), Mock()
        ui.IsIconic.return_value = False
        api.GetAsyncKeyState.return_value = 0
        current = [7]
        ui.GetForegroundWindow.side_effect = lambda: current[0]
        ui.SetForegroundWindow.side_effect = lambda window: current.__setitem__(
            0, window
        )
        keys = []

        def send(count, ptr, size):
            keys.append(ct.cast(ptr, ct.POINTER(sony._Input)).contents.data.key.flags)
            if len(keys) == 1:
                with self.assertRaisesRegex(RuntimeError, "current Sony command"):
                    sony.send_shortcut("photo", 7)
            return 1

        user.SendInput.side_effect = send
        with (
            patch.dict(sys.modules, {"win32gui": ui, "win32api": api}),
            patch.object(sony, "remote_window", return_value=8),
            patch.object(ct, "WinDLL", return_value=user, create=True),
            patch.object(sony.time, "sleep") as sleep,
        ):
            sony.send_shortcut("photo", 7, hold_ms=3000, cancelled=lambda: bool(keys))
            self.assertEqual(keys, [0, 2])
            self.assertEqual(current[0], 7)
            self.assertEqual(sleep.call_count, 2)

    def test_printer_checks_report_specific_reason(self):
        d = printers.Windows.__new__(printers.Windows)
        d.w = Mock()
        d.w.GetPrinter.return_value = {"Status": 0, "Attributes": 0, "cJobs": 2}
        d.dc = Mock()

        def caps(name, *args):
            dc = Mock()
            pw = 1200 if name != "Letter" else 2550
            dc.GetDeviceCaps.side_effect = [
                300,
                300,
                pw,
                1800,
                int(name == "Borders"),
                0,
                pw,
                1800,
            ]
            return dc

        d.dc.side_effect = caps
        with patch("printers.backend", return_value=d):
            note = printers.check_queues(["Canon", "Letter", "Borders"], "4x6")
            self.assertIn("Ready for 4x6", note)
            self.assertIn("8.50", note)
            self.assertIn("Margins", note)
            self.assertEqual(d.w.ClosePrinter.call_count, 3)
