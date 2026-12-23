import hashlib
import io
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import updates


def package(version="0.6.1-beta.8", extra=None):
    archive = io.BytesIO()
    r = updates.Release(version, "", 0)
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(r.folder + "/FocalCircuit.exe", b"synthetic")
        z.writestr(r.folder + "/_internal/GUIDE.md", b"help")
        if extra:
            # ZipInfo normally rewrites backslashes when generating a ZIP on
            # Windows. Keep the exact raw name we want to exercise on read.
            info = zipfile.ZipInfo()
            info.filename = r.folder + "/" + extra
            z.writestr(info, b"unexpected")
    data = archive.getvalue()
    return updates.Release(version, hashlib.sha256(data).hexdigest(), len(data)), data


def entry(version):
    r, _ = package(version)
    return dict(
        tag_name="v" + version,
        prerelease="beta" in version,
        assets=[dict(digest="sha256:" + r.digest, size=r.size, name=r.filename)],
    )


def reply(data, redirect=False):
    response = Mock(
        status_code=200, is_redirect=bool(redirect), headers={"Location": redirect}
    )
    response.iter_content.return_value = [data[:5], data[5:]]
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    return response


class UpdateTests(unittest.TestCase):
    def test_beta_patch_is_between_whole_betas(self):
        patch_version = "0.6.1-beta.6.1"
        release = entry(patch_version)
        release["assets"][0]["name"] = (
            f"FocalCircuit-Windows-x64-Setup-{patch_version}.zip"
        )
        self.assertEqual(
            updates.select_release([release], "0.6.1-beta.6"), patch_version
        )
        self.assertIsNone(updates.select_release([release], "0.6.1-beta.7"))
        self.assertIsNone(updates.version_key("0.6.1.1"))

    def test_order_newer_betas_and_stable(self):
        old = entry("0.1.0-alpha.6")
        self.assertIsNone(
            updates.select_release(
                [old, entry(updates.VERSION), dict(entry("2.0.0"), draft=True)]
            )
        )
        versions = [entry(v) for v in ("0.6.1-beta.9", "0.6.1-beta.10", "0.6.1-beta.2")]
        self.assertEqual(updates.select_release(versions).version, "0.6.1-beta.10")
        self.assertEqual(
            updates.select_release(versions + [entry("0.6.1")]).version, "0.6.1"
        )
        self.assertEqual(
            updates.select_release([entry("0.6.2-beta.1"), entry("0.6.1")]).version,
            "0.6.2-beta.1",
        )
        for key in ("name", "digest", "size"):
            bad = entry("0.6.2")
            bad["assets"][0].pop(key)
            with self.assertRaises(ValueError):
                updates.select_release([bad])

    def test_setup_package_uses_manual_upgrade(self):
        release = entry("0.6.1-beta.8")
        release["assets"][0]["name"] = "FocalCircuit-Windows-x64-Setup-0.6.1-beta.8.zip"
        self.assertEqual(updates.select_release([release]), "0.6.1-beta.8")

    def test_verified_upgrade_leaves_current_install_alone(self):
        r, data = package()
        with (
            tempfile.TemporaryDirectory() as temp,
            patch(
                "updates.requests.get",
                side_effect=[
                    reply(b"", "https://release-assets.githubusercontent.com/file"),
                    reply(data),
                ],
            ) as get,
        ):
            base = Path(temp)
            old = base / "FocalCircuit.exe"
            old.write_bytes(b"unchanged")
            exe = updates.install(r, threading.Event(), base)
            self.assertEqual(exe.read_bytes(), b"synthetic")
            self.assertEqual(old.read_bytes(), b"unchanged")
            self.assertEqual(get.call_args_list[0].args[0], r.url)
            self.assertEqual(exe, base / r.folder / "FocalCircuit.exe")
            self.assertTrue((exe.parent / "_internal" / "GUIDE.md").exists())

    def test_failure_cleans_staging(self):
        r, data = package()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cancel = threading.Event()
            for response in (
                reply(data[:-1]),
                reply(data + b"!"),
                reply(b"?" + data[1:]),
                reply(b"", "https://untrusted.example/file"),
            ):
                with (
                    patch("updates.requests.get", return_value=response),
                    self.assertRaises(ValueError),
                ):
                    updates.install(r, cancel, root)
                self.assertFalse(list(root.iterdir()))
            cancel.set()
            with (
                patch("updates.requests.get", return_value=reply(data)),
                self.assertRaises(InterruptedError),
            ):
                updates.install(r, cancel, root)
            self.assertFalse(list(root.iterdir()))

    def test_reject_unsafe_windows_paths_and_duplicates(self):
        for extra in (
            "../escape.txt",
            "D:/elsewhere",
            "nul.txt",
            "foo\\bar",
            "FocalCircuit.EXE",
            "foo.exe:stream",
        ):
            r, data = package(extra=extra)
            with (
                self.subTest(extra=extra),
                tempfile.TemporaryDirectory() as temp,
                patch("updates.requests.get", return_value=reply(data)),
                self.assertRaises(ValueError),
            ):
                updates.install(r, threading.Event(), Path(temp))

    def test_restart_only_while_idle(self):
        h = Mock(
            active=set(),
            current=None,
            wizard=None,
            remote_view=None,
            trigger_pending=None,
            sony_busy=False,
        )
        h.cam.connected = False
        h.cam.thread = None
        h.station.rows.return_value = []
        path = Path("new folder") / "FocalCircuit.exe"
        with patch("updates.subprocess.Popen") as start:
            for name in (
                "active",
                "current",
                "wizard",
                "trigger_pending",
                "sony_busy",
                "remote_view",
            ):
                with patch.object(h, name, True), self.assertRaises(RuntimeError):
                    updates.restart(h, path)
            with (
                patch.object(h.cam, "connected", True),
                self.assertRaises(RuntimeError),
            ):
                updates.restart(h, path)
            h.station.rows.return_value = [{"stage": "Upload"}]
            with self.assertRaises(RuntimeError):
                updates.restart(h, path)
            start.assert_not_called()
            h.station.rows.return_value = [{"stage": "Done"}]
            updates.restart(h, path)
            self.assertEqual(start.call_args.args[0], [str(path), "--after-update"])
            self.assertEqual(
                start.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1"
            )

    def test_real_dialog_through_mock_release_and_restart(self):
        import os
        import time

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QPushButton

        from app import QApplication, Window

        app = QApplication.instance() or QApplication([])
        release, data = package()
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.dict(os.environ, {"LOCALAPPDATA": temp}),
            patch("updates.check", return_value=release),
            patch("updates.requests.get", return_value=reply(data)),
            patch("updates.subprocess.Popen") as launch,
        ):
            h = Window(temp)
            h.show()
            app.processEvents()
            trace = []
            deadline = time.monotonic() + 10
            timer = QTimer(h)

            def step():
                dialog = app.activeModalWidget()
                if not dialog:
                    return
                if len(trace) >= 3 or time.monotonic() > deadline:
                    QDialog.done(dialog, 0)
                    return
                if dialog.busy:
                    return
                trace.append(dialog.action.text())
                dialog.shortcut.setChecked(False)
                dialog.action.click()

            timer.timeout.connect(step)
            timer.start(50)
            try:
                next(
                    b for b in h.findChildren(QPushButton) if b.text() == "Updates"
                ).click()
                self.assertEqual(
                    trace, ["Check for updates", "Download and install", "Restart now"]
                )
                launch.assert_called_once()
                exe = Path(launch.call_args.args[0][0])
                self.assertEqual(exe.read_bytes(), b"synthetic")
                self.assertFalse(h.isVisible())
            finally:
                timer.stop()
                h.close()
                h.station.db.close()
