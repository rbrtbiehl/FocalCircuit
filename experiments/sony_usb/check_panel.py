"""Offline checks. No camera enumeration, photos, network or printers required."""

import io
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from panel import Panel, QApplication, Session
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tether import SonyUSB, save_original, select_device


def jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (900, 600), "navy").save(buffer, format="JPEG")
    return buffer.getvalue()


def device(pid=0x0D9F, name="ILCE-7RM4A", ip=""):
    return SimpleNamespace(usb_vid=0x054C, usb_pid=pid, product=name, ip_address=ip)


class Intake(unittest.TestCase):
    def test_missing_usb_package_cannot_create_a_capture(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("sys.modules", awire=None),
        ):
            folder = Path(tmp) / "trial"
            worker = Session(SonyUSB(), folder)
            errors = []
            worker.failed.connect(errors.append)
            worker.run()
            self.assertIn("AlphaWire", errors[0])
            self.assertFalse(folder.exists())

    def test_only_an_unambiguous_local_device(self):
        self.assertEqual(select_device([device()])[1], "ILCE-7RM4A")
        for devices in (
            [],
            [device(), device()],
            [device(1)],
            [device(ip="example")],
            [device(0x0C34, "ILCE-7M2")],
        ):
            with self.assertRaises(RuntimeError):
                select_device(devices)

    def test_incomplete_and_corrupt_files_never_become_jpegs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for data in (jpeg()[:-2], b"invalid\xff\xd9"):
                with self.assertRaises((ValueError, OSError)):
                    save_original(folder, data)
            self.assertFalse(list(folder.glob("*.jpg")))
            self.assertEqual(len(list(folder.glob("*.part"))), 2)
            self.assertEqual(save_original(folder, jpeg()).read_bytes(), jpeg())

    def test_simulator_f8_and_reconnect(self):
        app = QApplication.instance() or QApplication([])

        def wait_for(condition):
            limit = time.monotonic() + 4
            while not condition() and time.monotonic() < limit:
                app.processEvents()
                time.sleep(0.01)
            self.assertTrue(condition())

        with patch("panel.SonyUSB") as usb:
            panel = Panel()
            panel.show()
            try:
                wait_for(lambda: panel.pix is not None)
                QTest.keyClick(panel, Qt.Key_F8)
                self.assertFalse(panel.capture.isEnabled())
                panel.shoot()
                wait_for(lambda: panel.count == 1 and panel.capture.isEnabled())
                self.assertFalse(panel.live.isChecked())
                panel.link.click()
                wait_for(lambda: panel.session is None)
                panel.link.click()
                wait_for(lambda: panel.pix is not None)
                self.assertEqual(panel.count, 1)
                usb.assert_not_called()
            finally:
                panel.close()


class USBContract(unittest.TestCase):
    def setUp(self):
        try:
            import awire
        except ImportError:
            self.skipTest("Install optional awire to exercise its real enums.")
        self.wire = awire
        self.usb = SonyUSB()
        self.usb.wire = awire
        self.control = self.usb.control = Mock()
        self.control.refresh_properties.return_value = awire.AwResult(0)
        self.control.set_control_toggle.return_value = awire.AwResult(0)
        self.props = {
            "PENDING_FILES": 0,
            "FOCUS_MODE": awire.AwFocusMode.AF_S,
            "AUTO_FOCUS_STATUS": awire.AwAutoFocusStatus.AFS_LOCKED,
            "CAPTURE_MODE": awire.AwCaptureMode.NORMAL,
        }

        def get_prop(key):
            if key.name in self.props:
                p = Mock()
                p.get_raw_value.return_value = self.props[key.name]
                p.get_value_as_str.return_value = str(self.props[key.name])
                return p

        self.control.get_property_by_code.side_effect = get_prop
        self.half = awire.AwControlCode.SHUTTER_HALF_PRESS
        self.full = awire.AwControlCode.SHUTTER

    def test_release_once_and_always_reset_both_buttons(self):
        self.usb.shoot(threading.Event())
        expected = [
            call(self.half, True),
            call(self.full, True),
            call(self.full, False),
            call(self.half, False),
        ]
        button = self.control.set_control_toggle
        self.assertEqual(button.call_args_list, expected)
        button.reset_mock()
        button.side_effect = [True, False, True, True]
        with self.assertRaises(RuntimeError):
            self.usb.shoot(threading.Event())
        self.assertEqual(button.call_args_list, expected)

    def test_failed_focus_and_continuous_drive(self):
        self.props["AUTO_FOCUS_STATUS"] = self.wire.AwAutoFocusStatus.AFS_FAILED
        with self.assertRaises(RuntimeError):
            self.usb.shoot(threading.Event())
        button = self.control.set_control_toggle
        self.assertEqual(
            button.call_args_list, [call(self.half, True), call(self.half, False)]
        )
        button.reset_mock()
        self.props["CAPTURE_MODE"] = self.wire.AwCaptureMode.CONTINUOUS_HI
        with self.assertRaises(RuntimeError):
            self.usb.shoot(threading.Event())
        button.assert_not_called()

    def test_no_blind_buffer_reads_or_retries(self):
        self.assertIsNone(self.usb.poll())
        self.control.download_image.assert_not_called()
        self.props["PENDING_FILES"] = 0x8001
        self.control.download_image.return_value = None
        with self.assertRaises(RuntimeError):
            self.usb.poll()
        self.control.download_image.assert_called_once()
        self.control.set_control_toggle.assert_not_called()

    def test_simulated_physical_shutter_to_folder(self):
        app = QApplication.instance() or QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(self.wire, "AwDeviceList") as factory,
        ):
            devices = factory.return_value
            devices.__iter__.return_value = [device()]
            selected = Mock()
            devices.open_device.return_value = (selected, self.wire.AwResult(0))
            selected.open_control.return_value = self.control
            self.control.get_protocol_version.return_value = (
                self.wire.AwSonyProtocolVersion.V3
            )
            self.control.download_image.return_value = self.wire.AwCapturedFile(
                "DSC.JPG", jpeg()
            )
            folder = Path(tmp) / "trial"
            worker = Session(self.usb, folder)
            errors = []
            worker.failed.connect(errors.append)

            def on_ready(*args):
                self.props["PENDING_FILES"] = 0x8001

            worker.ready.connect(on_ready)
            worker.photo.connect(lambda *_: worker.stop.set())
            worker.start()
            until = time.monotonic() + 4
            while worker.isRunning() and time.monotonic() < until:
                app.processEvents()
                time.sleep(0.01)
            worker.stop.set()
            self.assertTrue(worker.wait(2000))
            app.processEvents()
            self.assertEqual(errors, [])
            self.assertEqual([p.read_bytes() for p in folder.glob("*.jpg")], [jpeg()])
            self.control.set_control_toggle.assert_not_called()
            devices.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
