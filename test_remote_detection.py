"""Remote discovery and privacy checks without customer camera hardware."""

import unittest
from unittest.mock import patch

import sony_windows as sony


class RemoteDetectionTests(unittest.TestCase):
    def test_custom_frame_and_main_dialog(self):
        for title, dialog, owner in (
            ("", False, False),
            ("", True, False),
            ("Remote - ILCE-7RM4A", True, False),
            ("ILCE-7RM4 - Remote", False, True),
        ):
            with self.subTest(title=title, dialog=dialog, owner=owner):
                self.assertEqual(
                    sony.window_kind(title, dialog=dialog, owned=owner, frame=True),
                    "ready",
                )
        self.assertEqual(sony.window_kind("Remote"), "ready")

    def test_settings_picker_and_auxiliary_windows_are_never_targets(self):
        for title, flags in (
            ("Remote", {"enabled": False}),
            ("Remote", {"tool": True, "frame": True}),
            ("Remote", {"owned": True}),
            ("Remote", {"dialog": True}),
            ("Settings", {"dialog": True, "frame": True}),
            ("Camera Selection - Remote", {"frame": True}),
            ("Select a camera", {"frame": True}),
            ("", {"frame": False}),
            ("Remote settings - ILCE-7RM4", {"frame": True, "owned": True}),
        ):
            with self.subTest(title=title):
                self.assertNotEqual(sony.window_kind(title, **flags), "ready")

    def test_reports_are_specific_without_desktop_details(self):
        scan = sony.RemoteScan()
        scan.counts["other Imaging Edge app"] += 1
        self.assertIn("Viewer", scan.problem(0))
        self.assertIn("Remote.exe", scan.problem(1))
        scan.counts["hidden"] += 1
        self.assertIn("Restore", scan.problem(1))
        scan.counts["dialog"] += 1
        self.assertIn("camera", scan.problem(1))
        scan.counts["disabled"] += 1
        self.assertIn("busy", scan.problem(1))
        scan.matches.append((4311, 78901, r"C:\Users\PRIVATE\secret123"))
        report = scan.report(1)
        for private in ("4311", "78901", "PRIVATE", "secret123", "Users"):
            self.assertNotIn(private, report)
        self.assertIn("dialog", report)
        self.assertIn("disabled", report)

    def test_report_failure_does_not_return_exception_or_path(self):
        with patch.object(sony, "_scan_remote", side_effect=OSError(r"C:\PRIVATE")):
            report = sony.remote_report()
        self.assertNotIn("PRIVATE", report)
        self.assertIn("unavailable", report)

    def test_executable_must_belong_to_sony_imaging_edge(self):
        for path in (
            r"C:\Sony\Imaging Edge\Remote.exe",
            r"C:\Program Files\SONY Imaging Edge Desktop\Remote\REMOTE.EXE",
        ):
            self.assertTrue(sony.is_remote(path))
        for path in (
            r"C:\Viewer\Remote.exe",
            r"C:\Sony\Other\Remote.exe",
            r"C:\Sony\Imaging Edge\Viewer.exe",
            r"C:\Not Sony Imaging Edge\Remote.exe",
            r"C:\Sony\Imaging Edge\Edit.exe",
        ):
            self.assertFalse(sony.is_remote(path))
