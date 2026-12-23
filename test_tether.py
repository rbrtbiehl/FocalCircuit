"""End-to-end/offline USB beta checks. Physical camera access is never requested."""

import ftplib
import hashlib
import io
import os
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app import QApplication, Window
from camera_worker import previous_transfers, run_camera, store_file
from connections import CameraConnection
from setup_shoot import Setup
from test_station import jpeg
from usb_driver import Rejected, SonyUSB, select_device
from wireless import Credentials, private_ip, receiver


class DriverTests(unittest.TestCase):
    def test_body_selection(self):
        def info(pid, model, ip=""):
            return SimpleNamespace(
                ip_address=ip, usb_vid=0x054C, usb_pid=pid, product=model
            )

        for pid, model in [
            (0xA6A, "ILCE-7M2"),
            (0xC34, "ILCE-7M3"),
            (0x96F, "ILCE-7M3"),
            (0xCCC, "ILCE-7RM4"),
            (0xD9F, "ILCE-7RM4A"),
        ]:
            self.assertEqual(select_device([info(pid, model)])[1], model)
        a = info(0xD9F, "ILCE-7RM4A")
        for devices in (
            [],
            [a, a],
            [info(0, "")],
            [info(0xCCC, "ILCE-7M3")],
            [info(0xCCC, "", "192.168.1.2")],
        ):
            with self.assertRaises(RuntimeError):
                select_device(devices)

    def test_corruption_held_until_review(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            for i, data in enumerate((jpeg()[:-4], b"bad\xff\xd9", b"raw")):
                with self.assertRaises((OSError, ValueError)):
                    store_file(p, str(i), data)
            self.assertFalse(list(p.glob("*.jpg")))
            self.assertEqual(len(list(p.glob("*.part"))), 3)

    def test_preconnection_files_and_replays_held(self):
        with tempfile.TemporaryDirectory() as temp:
            stop = threading.Event()
            driver = Mock(model="ILCE-7M3")
            driver.open.return_value = "ILCE-7M3 / V2"
            driver.pending.side_effect = [1, 1, 0, 1]
            driver.download.return_value = ("DSC1.JPG", jpeg())
            link = Mock()
            link.poll.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Repeated file"):
                run_camera(link, stop, Path(temp), "test", driver)
            files = [
                c.args[0] for c in link.send.call_args_list if c.args[0][0] == "file"
            ]
            self.assertEqual(len(files), 2)
            self.assertTrue(all(e[-1] for e in files))
            self.assertIn(
                ("DSC1.JPG", hashlib.sha256(jpeg()).hexdigest()),
                previous_transfers(Path(temp), driver.model),
            )
            driver.shoot.assert_not_called()

    def test_late_request_cannot_fire_after_body_press(self):
        with tempfile.TemporaryDirectory() as temp:
            driver = Mock(model="ILCE-7M3")
            driver.open.return_value = "ILCE-7M3 / V2"
            driver.pending.side_effect = [0, 0, 1, 0]
            driver.download.return_value = ("DSC1.JPG", jpeg())
            link = Mock()
            stop = threading.Event()
            link.poll.side_effect = [False, True]
            link.recv.return_value = ("shoot", "id", time.monotonic() + 5, 0)
            link.send.side_effect = lambda e: stop.set() if e[0] == "rejected" else None
            run_camera(link, stop, Path(temp), "test", driver)
            driver.shoot.assert_not_called()
            self.assertEqual(link.send.call_args.args[0][:2], ("rejected", "id"))

    def test_missing_driver(self):
        with (
            patch.dict("sys.modules", awire=None),
            self.assertRaisesRegex(RuntimeError, "AlphaWire"),
        ):
            SonyUSB().open()


class WireTests(unittest.TestCase):
    def setUp(self):
        try:
            import awire as aw
        except ImportError:
            self.skipTest("awire must be installed for USB contract checks")
        self.aw = aw
        self.usb = SonyUSB()
        self.usb.wire = aw
        self.control = self.usb.control = Mock()
        self.control.refresh_properties.return_value = aw.AwResult(0)
        self.control.set_control_toggle.return_value = aw.AwResult(0)
        self.props = {}
        for name, value in {
            "FOCUS_MODE": aw.AwFocusMode.AF_S,
            "AUTO_FOCUS_STATUS": aw.AwAutoFocusStatus.AFS_LOCKED,
            "CAPTURE_MODE": aw.AwCaptureMode.NORMAL,
            "PENDING_FILES": 0,
            "ISO": 100,
        }.items():
            p = Mock()
            p.get_raw_value.return_value = value
            p.get_value_as_str.return_value = str(value)
            p.is_writable.return_value = name == "ISO"
            p.get_enums.return_value = [(100, "100"), (200, "200")]
            self.props[name] = p
        self.control.get_property_by_code.side_effect = lambda code: self.props.get(
            code.name
        )

    def shoot(self):
        self.usb.shoot(threading.Event(), time.monotonic() + 4)

    def test_one_shot_even_if_press_fails(self):
        half = self.aw.AwControlCode.SHUTTER_HALF_PRESS
        full = self.aw.AwControlCode.SHUTTER
        toggle = self.control.set_control_toggle
        expected = [
            call(half, True),
            call(full, True),
            call(full, False),
            call(half, False),
        ]
        self.shoot()
        self.assertEqual(toggle.call_args_list, expected)
        toggle.reset_mock()
        toggle.side_effect = [True, False, True, True]
        with self.assertRaises(RuntimeError):
            self.shoot()
        self.assertEqual(toggle.call_args_list, expected)

    def test_no_exposure_on_failed_focus_burst_or_pending(self):
        self.props[
            "AUTO_FOCUS_STATUS"
        ].get_raw_value.return_value = self.aw.AwAutoFocusStatus.AFS_FAILED
        with self.assertRaises(Rejected):
            self.shoot()
        toggle = self.control.set_control_toggle
        self.assertEqual(toggle.call_count, 2)
        self.assertEqual(
            toggle.call_args.args, (self.aw.AwControlCode.SHUTTER_HALF_PRESS, False)
        )
        self.props[
            "CAPTURE_MODE"
        ].get_raw_value.return_value = self.aw.AwCaptureMode.CONTINUOUS_HI
        with self.assertRaises(Rejected):
            self.shoot()
        with self.assertRaises(RuntimeError):
            self.usb.download()
        self.control.download_image.assert_not_called()
        self.props["PENDING_FILES"].get_raw_value.return_value = 0x8001
        self.assertEqual(self.usb.pending(), 1)
        self.props[
            "CAPTURE_MODE"
        ].get_raw_value.return_value = self.aw.AwCaptureMode.NORMAL
        with self.assertRaises(Rejected):
            self.shoot()
        self.assertEqual(toggle.call_count, 2)

    def test_allowed_settings_and_readback(self):
        iso = self.props["ISO"]
        with self.assertRaises(Rejected):
            self.usb.change("ISO", 999)
        with self.assertRaises(Rejected):
            self.usb.change("FOCUS_MODE", 100)
        iso.set_value.assert_not_called()
        with (
            patch("usb_driver.time.sleep"),
            self.assertRaisesRegex(Rejected, "unconfirmed"),
        ):
            self.usb.change("ISO", 200)
        iso.get_raw_value.return_value = 200
        self.usb.change("ISO", 200)
        self.assertEqual(iso.set_value.call_count, 2)


class OperatorTests(unittest.TestCase):
    def test_usb_selection_required_and_rescan_invalidates(self):
        h = self.h
        panel = CameraConnection(h)
        key = ("ILCE-7RM4A", "opaque")
        with patch.object(h.cam, "start") as start:
            panel.connect_camera()
            start.assert_not_called()
            panel.show_scan([("Windows only", None), ("Sony", key)], "test", "")
            self.assertFalse(panel.connect_button.isEnabled())
            self.assertFalse(bool(panel.bodies.item(0).flags() & Qt.ItemIsEnabled))
            panel.bodies.setCurrentRow(1)
            self.assertTrue(panel.connect_button.isEnabled())
            panel.show_scan([], "test", "")
            self.assertFalse(panel.connect_button.isEnabled())
            panel.show_scan([("Sony", key)], "test", "")
            panel.bodies.setCurrentRow(0)
            panel.connect_camera()
            start.assert_called_once_with(h.tether.inbox, "usb", selection=key)
            h.cam.progress.emit(h.cam.session, "Opening PC Remote session")
            self.assertIn("PC Remote", panel.steps.text())
        panel.reject()

    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Window(self.tmp.name)
        self.h.show()
        self.h.activateWindow()
        self.app.processEvents()

    def wait(self, condition):
        end = time.monotonic() + 10
        while time.monotonic() < end and not condition():
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertTrue(condition(), self.h.note.text())

    def tearDown(self):
        h = self.h
        h.cam.disconnect()
        if h.cam.thread:
            h.cam.thread.join(10)
        self.app.processEvents()
        h.close()
        h.station.db.close()
        self.tmp.cleanup()

    def test_usb_detection_failure_stays_open_with_report_and_bridge(self):
        h = self.h
        panel = CameraConnection(h)
        panel.show()
        with (
            patch.object(h.cam, "start"),
            patch("sony_windows.remote_windows", return_value=[]),
        ):
            panel.show_scan([("Sony", ("ILCE-7RM4", ""))], "", "")
            panel.bodies.setCurrentRow(0)
            panel.connect_camera()
            self.assertTrue(panel.isVisible())
            h.cam.usb_report = "Windows Sony USB devices: 054C:0CCC ILCE-7RM4 (libusbK)"
            h.cam.status.emit("Disconnected • Windows sees ILCE-7RM4")
            self.wait(lambda: panel.copy_usb.isVisible())
            self.assertIn("054C:0CCC", panel.usb_details.text())
            self.assertFalse(panel.connect_button.isEnabled())
            self.assertTrue(panel.scan_button.isEnabled())
            self.assertTrue(panel.use_bridge.isVisible())
            panel.use_bridge.click()
            self.assertEqual(panel.route.currentData(), "remote")
            self.assertTrue(panel.folder_panel.isVisible())
            self.assertFalse(panel.copy_usb.isVisible())
            self.assertFalse(h.cam.connected)
        panel.reject()

    def test_simulator_panel_and_reconnect(self):
        h = self.h
        with (
            patch("app.send_shortcut") as shortcut,
            patch("sony_windows.remote_windows") as windows,
            patch("remote_preview.WindowFrames") as mirror,
        ):
            panel = CameraConnection(h)
            self.assertEqual(panel.route.currentData(), "usb")
            panel.route.setCurrentIndex(panel.route.findData("sim"))
            panel.connect_camera()
            self.wait(lambda: h.cam.connected)
            h.live.click()
            self.wait(lambda: h.tether.frames >= 2)
            self.assertFalse(h.station.rows())
            h.tether.controls.apply("ISO", 1)
            self.wait(lambda: h.cam.settings["ISO"][0] == "200")
            h.trigger.setFocus()
            h.activateWindow()
            self.app.processEvents()
            QTest.keyClick(h, Qt.Key_F8)
            self.assertIsNotNone(h.trigger_pending)
            h.release()
            self.wait(lambda: h.send.isEnabled() and not h.cam.pending)
            self.assertFalse(h.tether.visible)
            self.assertIsNone(h.trigger_pending)
            self.assertEqual(len(h.station.rows()), 1)
            first = h.current
            self.assertTrue(first["options"]["test"] and first["options"]["demo"])
            raw = (h.root / first["id"] / "original.jpg").read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), first["digest"])
            for count in range(2, 6):
                h.tether.request(True)
                self.wait(
                    lambda: (
                        len(h.station.rows()) == count
                        and not h.tether.archiving
                        and not h.cam.pending
                    )
                )
            self.assertEqual(first["id"], h.current["id"])
            self.assertFalse(list(h.tether.inbox.glob("*.jpg")))
            self.assertLessEqual(len(h.station.previews), 3)
            panel.disconnect_camera()
            self.wait(lambda: not h.cam.running())
            panel.connect_camera()
            self.wait(lambda: h.cam.connected)
            self.assertEqual(h.cam.sequence, 0)
            self.assertEqual(len(h.station.rows()), 5)
            shortcut.assert_not_called()
            windows.assert_not_called()
            mirror.assert_not_called()

    def test_no_sony_when_watching_folder_and_slow_write(self):
        h = self.h
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("sony_windows.remote_windows") as windows,
            patch("app.send_shortcut") as send,
            patch("portrait.check", return_value=(1, [])),
        ):
            folder = Path(temp)
            (folder / "existing.jpg").write_bytes(jpeg())
            panel = CameraConnection(h)
            panel.route.setCurrentIndex(panel.route.findData("folder"))
            panel.path.setText(str(folder))
            panel.connect_camera()
            self.wait(lambda: h.cam.connected and not h.trigger.isEnabled())
            self.wait(lambda: "Listening for new JPEGs" in h.camera_status)
            h.release()
            h.show_remote()
            self.assertIsNone(h.remote_view)
            send.assert_not_called()
            windows.assert_not_called()
            p = folder / "DSC.JPG"
            p.write_bytes(jpeg()[:-2])
            QTest.qWait(350)
            self.assertFalse(h.station.rows())
            p.write_bytes(jpeg())
            self.wait(lambda: h.raw is not None)
            self.assertEqual(len(h.station.rows()), 1)
            self.assertEqual(
                (h.root / h.current["id"] / "original.jpg").read_bytes(), jpeg()
            )
            h.cam.disconnect()
            h.cam.thread.join(2)

    def test_setup_routing_and_old_session_guard(self):
        h = self.h
        h.wizard = Setup(h)
        h.wizard.o = h.preset.copy()
        h.wizard.arm()
        h.cam.session = "current"
        key = "ILCE-7M3_current_000001"
        h.tether.inbox.mkdir()
        data = jpeg()
        store_file(h.tether.inbox, key, data)
        event = ("file", key, "DSC1.JPG", (800, 600), None, "", data)
        h.tether.handle("earlier", event)
        self.assertTrue(h.wizard.armed)
        h.tether.handle("current", event)
        self.wait(lambda: not h.wizard.busy)
        self.assertEqual((h.wizard.folder / "original.jpg").read_bytes(), data)
        self.assertFalse(h.station.rows())
        self.assertFalse(list(h.tether.inbox.glob("*.jpg")))
        h.wizard.close()
        h.wizard = None

    def test_recovery_replays_only_once(self):
        h = self.h
        h.tether.inbox.mkdir()
        key = "ILCE-7M3_lost_000001"
        data = jpeg()
        with patch("portrait.check", return_value=(1, [])):
            for _ in range(2):
                store_file(h.tether.inbox, key, data)
                with patch(
                    "connections.QFileDialog.getOpenFileName",
                    return_value=(str(h.tether.inbox / (key + ".jpg")), ""),
                ):
                    CameraConnection(h).recover()
                self.wait(lambda: not h.tether.archiving and h.raw is not None)
            self.assertEqual(len(h.station.rows()), 1)
            self.assertTrue(h.current["options"]["local_recovery"])

    def test_request_not_cleared_by_unrelated_photo(self):
        h = self.h
        h.cam.connected = True
        h.tether.request()
        original = h.trigger_pending
        with patch.object(h, "run"):
            h.receive(jpeg(), "foreign")
        self.assertIs(h.trigger_pending, original)
        h.tether.handle(h.cam.session, ("rejected", "old", "late"))
        self.assertIs(h.trigger_pending, original)
        h.camera_change("Disconnected • driver failure")
        self.assertIsNone(h.trigger_pending)


class WirelessTests(unittest.TestCase):
    def test_private_addresses(self):
        self.assertEqual(private_ip("192.168.1.22"), "192.168.1.22")
        for address in ("127.0.0.1", "8.8.8.8", "::", "0.0.0.0", ""):
            with self.assertRaises(ValueError):
                private_ip(address)

    @unittest.skipUnless(
        os.environ.get("FC_LOOPBACK") == "1", "requires localhost socket permission"
    )
    def test_private_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            host = "127.0.0.1"
            events = []
            creds = Credentials(host)
            server = receiver(creds, host, Path(folder), "test", events.append, 0)
            port = server.socket.getsockname()[1]
            stop = threading.Event()

            def loop():
                while not stop.is_set():
                    server.ioloop.loop(timeout=0.05, blocking=False)

            t = threading.Thread(target=loop, daemon=True)
            t.start()
            try:
                ctx = ssl.create_default_context(cadata=creds.public.decode())
                with ftplib.FTP_TLS(context=ctx, timeout=4) as ftp:
                    ftp.connect(host, port)
                    with self.assertRaises(ftplib.error_perm):
                        ftp.login("camera", creds.password, secure=False)
                    ftp.login("camera", creds.password)
                    with self.assertRaises(ftplib.error_perm):
                        ftp.storbinary("STOR test.jpg", io.BytesIO(jpeg()))
                    ftp.prot_p()
                    for data in [jpeg(), jpeg(), jpeg()[:-20]]:
                        ftp.storbinary("STOR test.jpg", io.BytesIO(data))
                    with self.assertRaises(ftplib.error_perm):
                        ftp.retrbinary("RETR test.jpg", lambda x: None)
                    with self.assertRaises(ftplib.error_perm):
                        ftp.storbinary("STOR other.raw", io.BytesIO(b"file"))
                self.assertEqual([x[0] for x in events], ["file", "file", "warning"])
                self.assertEqual(events[0][-1], jpeg())
                self.assertFalse(events[0][-2])
                self.assertTrue(events[1][-2])
                self.assertEqual(len(list(Path(folder).glob("*.jpg"))), 2)
            finally:
                stop.set()
                t.join(2)
                server.close_all()
