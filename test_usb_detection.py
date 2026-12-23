"""Simulated discovery, with no USB access or changes to Windows drivers."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import usb_driver


def camera(pid=0x0CCC, name="ILCE-7RM4", vid=0x054C, ip=""):
    return SimpleNamespace(
        product=name,
        manufacturer="Sony",
        usb_vid=vid,
        usb_pid=pid,
        ip_address=ip,
        serial="SERIAL-PRIVATE",
    )


class CameraDiscovery(unittest.TestCase):
    def test_missing_wia_ids_need_matching_windows_usb_camera(self):
        for pid, name in ((0xCCC, "ILCE-7RM4"), (0xD9F, "ILCE-7RM4A")):
            body = camera(0, "Sony " + name, 0)
            self.assertEqual(
                usb_driver.select_device([body], [(pid, "WPD")]), (body, name)
            )
            for inventory in ([], None, [(0xC34, "WPD")], [(pid, "WPD")] * 2):
                with self.assertRaises(RuntimeError):
                    usb_driver.select_device([body], inventory)

    def test_scanner_and_unrelated_sony_do_not_hide_camera(self):
        body = camera()
        found = [camera(1, "Scanner", 0x04A9), camera(0x1234, "Headphones"), body]
        self.assertEqual(usb_driver.select_device(found), (body, "ILCE-7RM4"))

    def test_unknown_id_or_conflicting_models_never_grant_control(self):
        for items in (
            [camera(0x1234)],
            [camera(vid=0x1200)],
            [camera(ip="192.0.2.9")],
            [camera(0, "ILCE-7RM4A", 0)],
            [camera(0, "Sony camera", 0)],
            [camera(), camera()],
            [camera(), camera(0xD9F, "ILCE-7RM4A")],
            [camera(name="ILCE-7RM4A")],
        ):
            with self.subTest(devices=items), self.assertRaises(RuntimeError):
                usb_driver.select_device(items, [(0xCCC, "WPD")])

    def test_useful_reasons(self):
        for devices, expected in (
            ([], "No Sony"),
            ([camera(0x1234)], "1234"),
            ([camera(), camera()], "Multiple"),
        ):
            with (
                self.subTest(expected=expected),
                self.assertRaisesRegex(RuntimeError, expected),
            ):
                usb_driver.select_device(devices)

    @patch("usb_windows.preload", return_value=(None, "unavailable"))
    @patch("usb_windows.present_sony", return_value=[])
    def test_usb_worker_retries_discovery_only(self, inventory, loader):
        body = camera()
        device_list = Mock()
        devices = iter([[], [body]])
        device_list.__iter__ = lambda self: iter(next(devices))
        device = Mock()
        device.open_control.return_value.get_protocol_version.return_value.name = "V2"
        device_list.open_device.return_value = device, True
        aw = Mock()
        aw.AwDeviceList.return_value = device_list
        with patch.dict(sys.modules, awire=aw), patch("time.sleep"):
            usb = usb_driver.SonyUSB()
            try:
                self.assertIn("ILCE-7RM4", usb.open())
                device_list.open_device.assert_called_once_with(body)
                device.open_control.return_value.set_control_toggle.assert_not_called()
            finally:
                usb.close()

    @patch("usb_windows.preload", return_value=(None, "unavailable"))
    @patch("usb_windows.present_sony", return_value=[])
    def test_busy_usb_session_never_auto_reopens(self, inventory, loader):
        device_list = Mock()
        device_list.__iter__ = lambda self: iter([camera()])
        device_list.open_device.return_value = None, False
        aw = Mock()
        aw.AwDeviceList.return_value = device_list
        with (
            patch.dict(sys.modules, awire=aw),
            self.assertRaisesRegex(RuntimeError, "ILCE-7RM4"),
        ):
            usb_driver.SonyUSB().open()
        self.assertEqual(device_list.open_device.call_count, 1)


class WindowsDetection(unittest.TestCase):
    def test_inventory_strips_serial_numbers_and_keeps_identical_bodies(self):
        import usb_windows

        ids = [
            r"USB\VID_054C&PID_0CCC\SECRET1",
            r"usb\vid_054c&pid_0ccc\secret2",
            r"USB\VID_054C&PID_0CCC&MI_00\SECRET3",
            r"USB\VID_9999&PID_0CCC\SECRET4",
        ]
        self.assertEqual(
            usb_windows.sony_ids(ids, lambda name: "libusbK"),
            [(0xCCC, "libusbK"), (0xCCC, "libusbK")],
        )

    def test_find_installed_usb_library_without_cwd_or_path_lookup(self):
        import usb_windows

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            system, programs = root / "Windows" / "System32", root / "Program Files"
            system.mkdir(parents=True)
            (root / "libusbK.dll").touch()
            path = (
                programs / "Sony" / "Imaging Edge" / "Driver" / "amd64" / "libusbK.dll"
            )
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertEqual(
                list(usb_windows.library_paths(system, programs)),
                [(path, "Sony driver")],
            )

            # Windows can supply an 8.3 alias for an ancestor. Exercise the
            # same canonical-vs-original comparison on other platforms too.
            aliased = system / ".." / ".." / "Program Files"
            self.assertEqual(
                [
                    (file.resolve(), source)
                    for file, source in usb_windows.library_paths(system, aliased)
                ],
                [(path.resolve(), "Sony driver")],
            )

    def test_windows_reports_visible_body_when_adapter_is_empty(self):
        aw = Mock()
        aw.AwDeviceList.return_value.__iter__ = lambda self: iter([])
        reports = []
        with (
            patch.dict(sys.modules, awire=aw),
            patch("time.sleep"),
            patch("usb_windows.present_sony", return_value=[(0xCCC, "libusbK")]),
            patch("usb_windows.preload", return_value=(None, "unavailable")),
        ):
            usb = usb_driver.SonyUSB(reports.append)
            try:
                with self.assertRaisesRegex(RuntimeError, "Windows sees ILCE-7RM4"):
                    usb.open()
            finally:
                usb.close()
        self.assertIn("054C:0CCC", reports[-1])
        self.assertIn("libusbK", reports[-1])
        self.assertNotIn("SECRET", reports[-1])
        aw.AwDeviceList.return_value.open_device.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows configuration manager")
    def test_present_only_usb_scan_on_windows(self):
        import usb_windows

        self.assertIsInstance(usb_windows.present_sony(), list)

    def test_worker_sends_sanitized_report_before_error(self):
        import threading

        import camera_worker

        aw = Mock()
        body = camera(0, "Sony ILCE-7RM4 SERIAL-PRIVATE", 0)
        remote = camera(ip="192.0.2.3")
        devices = aw.AwDeviceList.return_value
        devices.__iter__ = lambda self: iter([body, remote])
        devices.open_device.return_value = None, False
        events = []
        pipe = Mock()
        pipe.send.side_effect = events.append
        with (
            patch.dict(sys.modules, awire=aw),
            tempfile.TemporaryDirectory() as folder,
            patch("usb_windows.present_sony", return_value=[(0xCCC, "WUDFWpdMtp")]),
            patch("usb_windows.preload", return_value=(None, "not found")),
        ):
            camera_worker.session(pipe, threading.Event(), folder, "test", False)
        self.assertEqual(
            [event[0] for event in events], ["usb-report", "usb-report", "error"]
        )
        self.assertIn("ILCE-7RM4", events[0][1])
        self.assertNotIn("SERIAL-PRIVATE", str(events))
        self.assertNotIn("192.0.2.3", str(events))
        devices.open_device.assert_called_once_with(body)
        devices.close.assert_called_once()


class ConnectionDiagnostics(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.devices = self.api.AwDeviceList.return_value
        self.devices.__iter__ = lambda _: iter(
            [camera(0, "Sony Remote Control Camera", 0)]
        )
        self.control = Mock()
        device = Mock()
        device.open_control.return_value = self.control
        self.devices.open_device.return_value = device, True
        self.enterContext(patch.dict(sys.modules, awire=self.api))
        self.enterContext(patch("usb_windows.preload", return_value=(None, "test")))
        self.enterContext(
            patch("usb_windows.present_sony", return_value=[(0xCCC, "WPD")])
        )
        self.reports = []
        self.backend = usb_driver.SonyUSB(self.reports.append)
        self.addCleanup(self.backend.close)

    def test_generic_camera_is_visible_in_scan_even_if_handshake_fails(self):
        self.control.connect.return_value = False
        with self.assertRaisesRegex(RuntimeError, "negotiation"):
            self.backend.open()
        self.assertNotIn("no matching camera", self.reports[-1])
        self.assertIn("PC Remote negotiation failed", self.reports[-1])
        self.control.connect.assert_called_once()

    def test_failed_scan_still_reports_windows_inventory(self):
        self.devices.refresh.return_value = False
        with self.assertRaises(RuntimeError):
            self.backend.open()
        self.assertTrue(self.reports)
        self.assertIn("ILCE-7RM4", self.reports[-1])
        self.assertIn("scan failed", self.reports[-1])
        self.devices.open_device.assert_not_called()

    def test_property_failure_distinct_from_discovery(self):
        self.control.refresh_properties.return_value = False
        with self.assertRaisesRegex(RuntimeError, "settings"):
            self.backend.open()
        self.assertIn("settings", self.reports[-1])


class ScanSelection(unittest.TestCase):
    def setUp(self):
        self.a = camera()
        self.b = camera(0xD9F, "ILCE-7RM4A")
        self.b.serial = "PRIVATE-B"
        self.inventory = [(0xCCC, "WPD"), (0xD9F, "WPD")]

    def test_reordered_devices_and_replacement(self):
        rows = usb_driver.camera_rows([self.a, self.b], self.inventory)
        self.assertEqual(len(rows), 2)
        self.assertNotIn("PRIVATE", str(rows))
        key = rows[1][1]
        self.assertEqual(
            usb_driver.resolve_camera([self.b, self.a], self.inventory, key)[0], self.b
        )
        self.b.serial = "changed"
        with self.assertRaises(RuntimeError):
            usb_driver.resolve_camera([self.a, self.b], self.inventory, key)

    def test_windows_only_and_ambiguous_devices_blocked(self):
        rows = usb_driver.camera_rows([], self.inventory)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(key is None for _, key in rows))
        self.assertIn("ILCE-7RM4", rows[0][0])
        rows = usb_driver.camera_rows([self.a, self.a], [(0xCCC, "WPD")] * 2)
        self.assertTrue(rows and all(key is None for _, key in rows))
        self.assertIsNone(
            usb_driver.camera_rows([camera(name="ILCE-7M3")], self.inventory)[0][1]
        )

    def test_scan_never_opens_camera(self):
        api = Mock()
        listing = api.AwDeviceList.return_value
        listing.__iter__ = lambda _: iter([self.a, self.b])
        with (
            patch.dict(sys.modules, awire=api),
            patch("usb_windows.preload", return_value=(None, "test")),
            patch("usb_windows.present_sony", return_value=self.inventory),
        ):
            driver = usb_driver.SonyUSB()
            rows = driver.scan()
            listing.open_device.assert_not_called()
            driver.close()
            listing.open_device.return_value = Mock(), True
            listing.open_device.return_value[
                0
            ].open_control.return_value.get_protocol_version.return_value.name = "V2"
            driver = usb_driver.SonyUSB(selection=rows[1][1])
            driver.open()
            listing.open_device.assert_called_once_with(self.b)
            driver.close()

    def test_failed_transport_scan_keeps_windows_rows_unselectable(self):
        api = Mock()
        api.AwDeviceList.return_value.refresh.return_value = False
        with (
            patch.dict(sys.modules, awire=api),
            patch("usb_windows.preload", return_value=(None, "test")),
            patch("usb_windows.present_sony", return_value=self.inventory),
        ):
            driver = usb_driver.SonyUSB()
            try:
                rows = driver.scan()
            finally:
                driver.close()
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(key is None for _, key in rows))
