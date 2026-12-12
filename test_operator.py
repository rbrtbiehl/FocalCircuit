import ctypes as ct
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import printers
import sony_windows as sony
from app import QApplication, Window
from camera import Camera
from gallery import Gallery
from test_station import jpeg


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Window(self.tmp.name)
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
            patch("printers.names", return_value=["Canon A", "Canon B"]),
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

    def test_mirror_stops_when_shot_arrives(self):
        h = self.h
        with patch("app.Mirror") as mirror, patch.object(h, "run"):
            h.show_remote()
            self.assertIsNotNone(h.remote_view)
            mirror.return_value.update.assert_called()
            h.receive(jpeg(), "capture1")
            self.assertIsNone(h.remote_view)
            mirror.return_value.close.assert_called_once()
        with patch("app.Mirror", side_effect=ValueError("Remote not found")):
            h.show_remote()
            self.assertIsNone(h.remote_view)
            self.assertIn("Ctrl+L", h.note.text())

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


class BridgeTests(unittest.TestCase):
    def test_remote_only_and_shortcuts(self):
        self.assertTrue(
            sony.is_remote(r"C:\Program Files\Sony\Imaging Edge\Remote.exe")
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
        if sys.platform == "win32":
            self.assertEqual(ct.sizeof(sony._Input), 40)
            self.assertEqual(ct.sizeof(sony._Properties), 48)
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
