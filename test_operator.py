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
            send.assert_called_once_with("photo", int(h.winId()))
            self.assertFalse(h.trigger.isEnabled())
            with patch.object(h, "run"):
                h.receive(jpeg(), "USB")
            self.assertTrue(h.trigger.isEnabled())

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
            sony.send_shortcut("photo", 7)
            user.SendInput.assert_called_once()
            ui.SetForegroundWindow.assert_called_with(7)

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
