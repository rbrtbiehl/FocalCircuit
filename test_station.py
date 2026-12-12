import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import io
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import zxingcpp
from PIL import Image

import imaging
import printers
from app import DEFAULT, QApplication, Window
from station import PRINT_ONLY, PUBLISH, TEST, Station, output_mode


def jpeg(size=(800, 600), color="red"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG", exif=b"Exif\0\0")
    return buf.getvalue()


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.st = Station(self.tmp.name)
        self.driver = printers.Proof()

    def tearDown(self):
        self.st.db.close()
        self.tmp.cleanup()

    def job(self, opts=DEFAULT, n=3):
        j = self.st.ingest(jpeg(), opts.copy())
        j["copies"] = n
        self.st.save(j, "Render")
        return j

    def test_sizes_and_qr(self):
        for size in imaging.SIZES:
            d = printers.Proof()
            j = self.job(dict(DEFAULT, size=size))
            self.st.process(j, driver=d)
            self.assertEqual(j["stage"], "Done")
            self.assertEqual(len(d.files), 4)
            self.assertEqual((d.files[0].parent / "original.jpg").read_bytes(), jpeg())
            for p in d.files[:3]:
                with Image.open(p) as im:
                    self.assertEqual(im.size, imaging.SIZES[size][::-1])
            with Image.open(d.files[-1]) as im:
                self.assertEqual(im.size, imaging.SIZES[size])
                self.assertEqual(zxingcpp.read_barcode(im).text, j["url"])
            self.st.process(j, driver=d)
            self.assertEqual(len(d.files), 4)

    def test_crop_and_overlay(self):
        im = Image.new("RGB", (800, 1200), "red")
        layer = Image.new("RGBA", (10, 10), (0, 255, 0, 255))
        out = imaging.render(
            imaging.crop(im, DEFAULT), dict(DEFAULT, x=1, y=1, exposure=-100), layer
        )
        self.assertEqual(out.getpixel((1199, 1799)), (0, 255, 0))
        self.assertEqual(out.getpixel((0, 0)), (128, 0, 0))

    def test_dedupe_and_burst(self):
        for i in range(10):
            self.assertTrue(self.st.ingest(jpeg(), DEFAULT, str(i)))
            self.assertIsNone(self.st.ingest(jpeg(), DEFAULT, str(i)))
        self.assertEqual(len(self.st.rows()), 10)

    def test_queue(self):
        self.assertEqual(printers.choose({"A": 3, "B": 1}), "B")
        self.assertEqual(printers.choose({"A": 1, "B": 1}, "A"), "B")
        with self.assertRaises(RuntimeError):
            printers.choose({})

    def test_failure_blocks_qr(self):
        j = self.job()
        self.driver.state = lambda *args: "failed"
        with self.assertRaises(RuntimeError):
            self.st.process(j, driver=self.driver)
        self.assertEqual(len(self.driver.files), 3)
        self.assertEqual(self.st.rows()[0]["stage"], "Waiting Photo")
        self.driver.state = lambda *args: "done"
        self.st.process(self.st.rows()[0], driver=self.driver)
        self.assertEqual(len(self.driver.files), 4)

    def test_unknown_submission(self):
        j = self.job()
        self.driver.submit = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            self.st.process(j, driver=self.driver)
        self.st.process(self.st.rows()[0], driver=self.driver)
        self.driver.submit.assert_called_once()

    def test_wordpress(self):
        j = self.job(
            dict(
                DEFAULT,
                test=False,
                pool=["PIXMA A", "PIXMA B"],
                user="test",
                site="https://example.org",
            )
        )
        with (
            patch("station.requests.post") as post,
            patch("station.requests.get") as get,
        ):
            post.return_value.status_code = 201
            url = "https://example.org/" + j["id"] + ".jpg"
            post.return_value.json.return_value = dict(id=8, source_url=url)
            get.return_value.status_code = 200
            get.return_value.content = jpeg(color="blue")
            with self.assertRaises(ValueError):
                self.st.process(j, "secret", self.driver)
            self.assertEqual(len(self.driver.files), 3)
            get.return_value.content = post.call_args.kwargs["data"]
            self.st.process(j, "secret", self.driver)
            post.assert_called_once()
            self.assertNotIn("secret", str(self.st.rows()))
            with Image.open(self.driver.files[-1]) as qr:
                self.assertEqual(zxingcpp.read_barcode(qr).text, url)

    def test_ai_bounds(self):
        for bad in (
            {},
            dict(imaging.NEUTRAL, tint=True),
            dict(imaging.NEUTRAL, contrast=11),
            dict(imaging.NEUTRAL, url="x"),
        ):
            with self.assertRaises(ValueError):
                imaging.validate(bad)
        self.assertEqual(imaging.validate(imaging.LIMITS), imaging.LIMITS)

    def test_cups(self):
        driver = printers.Cups.__new__(printers.Cups)
        driver.c = Mock()
        media = {
            "media-size": {"x-dimension": 10160, "y-dimension": 15240},
            "media-key": "4x6.Borderless",
        }
        for side in ("left", "right", "top", "bottom"):
            media["media-" + side + "-margin"] = 0
        driver.options = {}
        driver.c.getJobs.return_value = {}
        driver.c.getPrinterAttributes.return_value = {
            "printer-state": 3,
            "printer-is-accepting-jobs": True,
            "media-col-database": [media],
        }
        self.assertEqual(driver.counts(["A"], "4x6"), {"A": 0})
        self.assertFalse(driver.counts(["A"], "5x7"))
        media["media-left-margin"] = 50
        self.assertFalse(driver.counts(["A"], "4x6"))

    def test_ui(self):
        app = QApplication.instance() or QApplication([])
        win = Window(self.tmp.name)
        win.show()

        def wait(fn):
            end = time.monotonic() + 12
            while not fn() and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.01)
            self.assertTrue(fn(), win.note.text())

        win.preset["test"] = False
        win.demo()
        wait(lambda: win.send.isEnabled())
        self.assertTrue(win.opts["test"])
        win.size.setCurrentText("5x7")
        win.tone()
        win.copies.setValue(2)
        win.send.click()
        wait(lambda: not win.active)
        self.assertEqual(win.station.rows()[0]["stage"], "Done")
        win.close()
        win.station.db.close()


class Extended(unittest.TestCase):
    def test_print_only_restart_reprint_and_recovery(self):
        from recovery import Recovery

        app = QApplication.instance() or QApplication([])
        with (
            tempfile.TemporaryDirectory() as root,
            patch("requests.sessions.Session.request") as request,
            patch("imaging.sheet") as qr,
        ):
            s = Station(root)
            options = dict(
                DEFAULT,
                test=False,
                print_only=True,
                pool=["PIXMA A", "PIXMA B"],
                prefix="local",
            )
            j = s.ingest(jpeg(), options)
            j["copies"] = 3
            s.save(j, "Render")
            d = printers.Proof()
            s.process(j, driver=d, defer=True)
            self.assertEqual(j["stage"], "Done")
            self.assertNotIn("url", j)
            self.assertEqual(len(d.files), 3)
            self.assertEqual(s.next_stage(j, "Photo"), "Done")
            s.db.close()
            h = Window(root)
            self.assertEqual(output_mode(h.preset), TEST)
            h.preset.update(options)
            s = h.station
            original = s.rows()[0]
            dialog = Recovery(h, original)
            self.assertFalse(dialog.qr_button.isEnabled())
            dialog.close()
            with self.assertRaisesRegex(ValueError, "no QR"):
                s.reprint(original, 1, replacement="QR")
            for count, kind in [(2, None), (1, "Photo")]:
                repeat = s.reprint(original, count, replacement=kind)
                self.assertEqual(repeat["filename"], "local-0001")
                s.process(repeat, "unused", driver=d)
                self.assertEqual(repeat["stage"], "Done")
            self.assertEqual(len(d.files), 6)
            self.assertFalse(list(Path(root).rglob("*-QR.png")))
            with self.assertRaisesRegex(ValueError, "cannot enter delivery"):
                s.process(dict(original, stage="Publish"), "unused", driver=d)
            request.assert_not_called()
            qr.assert_not_called()
            h.close()
            s.db.close()
            app.processEvents()

    def test_no_wordpress_wizard(self):
        from PySide6.QtWidgets import QMessageBox

        from setup_shoot import Setup

        app = QApplication.instance() or QApplication([])
        for count in (0, 1, 2):
            with (
                self.subTest(printers=count),
                tempfile.TemporaryDirectory() as root,
                patch("requests.sessions.Session.request") as request,
                patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
            ):
                h = Window(root)
                h.cam.thread = Mock()
                h.cam.thread.is_alive.return_value = True
                w = h.wizard = Setup(h)
                w.show()
                w.shoot.setText("Local Test")
                w.prefix.setText("local-test")
                self.assertEqual(w.output.currentIndex(), PRINT_ONLY)
                self.assertTrue(w.wordpress.isHidden())
                d = printers.Proof()
                d.counts = lambda names, size: {n: 0 for n in names}

                def wait(w=w, h=h):
                    deadline = time.monotonic() + 10
                    while (
                        w.busy or h.lights.busy or h.active
                    ) and time.monotonic() < deadline:
                        app.processEvents()
                        time.sleep(0.01)
                    self.assertFalse(
                        w.busy or h.lights.busy or h.active, w.message.text()
                    )

                with patch("printers.backend", return_value=d):
                    if not count:
                        w.output.setCurrentIndex(TEST)
                    w.start.click()
                    wait()
                    if count:
                        self.assertTrue(w.armed)
                        h.receive(jpeg(), "usb")
                        wait()
                        w.approve.click()
                        wait()
                        w.queues.addItems(["PIXMA A", "PIXMA B"][:count])
                        w.queues.selectAll()
                        w.loaded.setChecked(True)
                        w.targets()
                        wait()
                        self.assertEqual(len(d.files), count)
                        self.assertEqual(w.match_button.isHidden(), count == 1)
                        self.assertIn("4 / 4", w.title.text())
                        w.paper.setChecked(True)
                        w.continue_button.click()
                        wait()
                        self.assertIn(
                            "Ready for shoot", h.ready.text(), w.message.text()
                        )
                        self.assertEqual(h.send.text(), "Print photos")
                        self.assertIn("off", h.lights.fields["wp"].text())
                        self.assertEqual(output_mode(h.preset), PRINT_ONLY)
                        self.assertFalse((w.folder / "delivery.json").exists())
                    else:
                        self.assertEqual(output_mode(h.preset), TEST)
                        self.assertFalse(d.files)
                    self.assertEqual(w.result(), w.DialogCode.Accepted)
                    self.assertEqual(h.preset["prefix"], "local-test")
                    request.assert_not_called()
                    h.wizard = None
                    h.close()
                    h.station.db.close()

    def test_print_only_output_pauses_old_public_delivery(self):
        app = QApplication.instance() or QApplication([])
        with (
            tempfile.TemporaryDirectory() as root,
            patch("printers.backend", return_value=printers.Proof()),
            patch("requests.sessions.Session.request") as request,
        ):
            h = Window(root)
            h.pool.addItem("PIXMA A")
            h.output.setCurrentIndex(PRINT_ONLY)
            self.assertFalse(h.configure())
            h.pool.selectAll()
            h.password.setText("old")
            self.assertTrue(h.configure())
            self.assertFalse(h.password.text())
            j = h.station.ingest(jpeg(), dict(DEFAULT, test=False, pool=["PIXMA A"]))
            j["copies"] = 1
            h.station.save(j, "Publish")
            h.password.setText("stale")
            with patch.object(h, "run") as task:
                h.drain()
                h.launch(j)
                task.assert_not_called()
            self.assertEqual(h.station.rows()[0]["stage"], "Publish")
            local = h.station.ingest(jpeg(), h.preset.copy())
            h.preset.update(print_only=False, site="https://example.org")
            with patch.object(h, "run"):
                h.review(local)
            self.assertEqual(output_mode(h.opts), PRINT_ONLY)
            self.assertEqual(h.opts["site"], "")
            request.assert_not_called()
            h.close()
            h.station.db.close()
            app.processEvents()

    def test_portrait_engine(self):
        import portrait

        self.assertEqual(portrait.check(Image.new("RGB", (500, 500)))[0], 0)
        self.assertTrue(portrait.issues({"eyeBlinkLeft": 0.95}))
        self.assertTrue(portrait.issues({"eyeLookInLeft": 0.7, "eyeLookOutRight": 0.6}))
        self.assertFalse(portrait.issues({"eyeBlinkRight": 0.1}))

    def test_matching(self):
        import calibration as c

        for size in imaging.SIZES:
            a = c.target(size, Image.new("RGB", (100, 100)), "A")
            b = c.correct(a, {"gains": [0.93, 1, 1.06]})
            photo = Image.new("RGB", (2 * a.width, a.height))
            photo.paste(a)
            photo.paste(b, (a.width, 0))
            _, profile = c.compare(
                photo, c.corners(a) + [(x + a.width, y) for x, y in c.corners(b)]
            )
            self.assertGreater(profile["gains"][0], 1.05)
            self.assertLess(profile["gains"][2], 0.96)
            with self.assertRaises(ValueError):
                c.sample(Image.new("RGB", a.size), c.corners(a))

    def test_web_dimensions(self):
        self.assertEqual(
            imaging.crop(Image.new("RGB", (4500, 3000)), DEFAULT, web=True).size,
            (4096, 2731),
        )
        self.assertEqual(
            imaging.crop(Image.new("RGB", (600, 900)), DEFAULT, web=True).size,
            (600, 900),
        )

    def test_bad_urls(self):
        from station import verify

        for url in (
            "https://wrong.org/id.jpg",
            "https://example.org/wrong.jpg",
            "http://example.org/id.jpg",
        ):
            with self.assertRaises(ValueError):
                verify(Path("id.jpg"), url, "https://example.org")

    def test_offline(self):
        import requests

        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            driver = printers.Proof()
            j = s.ingest(
                jpeg(),
                dict(
                    DEFAULT,
                    test=False,
                    pool=["PIXMA A", "PIXMA B"],
                    site="https://example.org",
                    user="operator",
                ),
            )
            j["copies"] = 1
            s.save(j, "Render")
            with patch(
                "station.requests.post", side_effect=requests.ConnectTimeout
            ) as post:
                s.process(j, "password", driver, defer=True)
                post.assert_not_called()
                self.assertEqual(len(driver.files), 1)
                with self.assertRaises(requests.ConnectTimeout):
                    s.process(j, "password", driver)
            s.db.close()
            s = Station(folder)
            j = s.rows()[0]
            self.assertEqual(j["stage"], "Publish")
            with (
                patch("station.requests.post") as post,
                patch("station.requests.get") as get,
            ):
                post.return_value.status_code = 201
                url = "https://example.org/" + j["id"] + ".jpg"
                post.return_value.json.return_value = {"source_url": url, "id": 5}
                get.return_value.status_code = 200
                get.return_value.content = (
                    s.root / j["id"] / (j["id"] + ".jpg")
                ).read_bytes()
                s.process(j, "password", driver)
                self.assertEqual(len(driver.files), 2)
                with Image.open(driver.files[-1]) as qr:
                    self.assertEqual(zxingcpp.read_barcode(qr).text, url)
            s.db.close()

    def test_reprint(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            original = s.ingest(jpeg(), DEFAULT)
            original["copies"] = 1
            s.save(original, "Render")
            s.process(original)
            repeat = s.reprint(original, 4)
            driver = printers.Proof()
            with patch("station.upload") as upload:
                s.process(repeat, driver=driver)
                upload.assert_not_called()
            self.assertEqual(repeat["stage"], "Done")
            self.assertEqual(len(driver.files), 5)
            with Image.open(driver.files[-1]) as qr:
                self.assertEqual(zxingcpp.read_barcode(qr).text, original["url"])
            self.assertNotEqual(repeat["id"], original["id"])
            self.assertEqual(repeat["capture"], original["id"])
            (s.root / original["id"] / (original["id"] + "-QR.png")).write_bytes(
                b"invalid"
            )
            with self.assertRaises(ValueError):
                s.reprint(original, 1)
            s.db.close()

    def test_wizard(self):
        from PySide6.QtWidgets import QMessageBox

        from setup_shoot import Setup

        with tempfile.TemporaryDirectory() as folder:
            app = QApplication.instance() or QApplication([])
            h = Window(folder)
            h.cam.thread = Mock()
            h.cam.thread.is_alive.return_value = True
            w = Setup(h)
            h.wizard = w
            w.show()

            def wait():
                deadline = time.monotonic() + 10
                while w.busy and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                self.assertFalse(w.busy, w.message.text())

            d = printers.Proof()
            with (
                patch("setup_shoot.check_site"),
                patch("indicators.check_site"),
                patch("setup_shoot.printers.backend", return_value=d),
                patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
                patch(
                    "setup_shoot.upload",
                    return_value=(23, "https://example.org/" + w.code + ".jpg"),
                ),
                patch("setup_shoot.verify"),
            ):
                w.shoot.setText("Winter Gala")
                w.output.setCurrentIndex(PUBLISH)
                w.prefix.setText("winter-gala")
                w.site.setText("https://example.org")
                w.user.setText("operator")
                w.password.setText("test-only")
                w.login()
                wait()
                w.arm()
                h.receive(jpeg(), "camera")
                wait()
                self.assertTrue(w.approve.isEnabled(), w.message.text())
                logo = Path(folder) / "proof-logo.png"
                Image.new("RGBA", (100, 50), (0, 255, 0, 255)).save(logo)
                with patch.object(h, "choose_logo", return_value=logo.name):
                    w.add_logo()
                w.opacity.setValue(41)
                w.drag(-0.2, -0.1)
                position = w.o["x"]
                w.visible_logo.setChecked(False)
                self.assertFalse(w.o["logo_on"])
                w.visible_logo.setChecked(True)
                self.assertEqual(w.o["x"], position)
                w.approve.click()
                wait()
                w.queues.addItems(["PIXMA A", "PIXMA B"])
                w.queues.selectAll()
                self.assertEqual(w.size.currentText(), "4x6")
                self.assertEqual(w.stock.currentText(), imaging.DEFAULT_PAPER)
                w.targets()
                self.assertFalse(w.busy)
                w.loaded.setChecked(True)
                w.targets()
                wait()
                self.assertEqual(len(d.files), 2, w.message.text())
                w.publish()
                self.assertFalse(w.busy)
                w.paper.setChecked(True)
                w.publish()
                wait()
                self.assertEqual(len(d.files), 3, w.message.text())
                w.finish()
                self.assertNotIn("Ready for shoot", h.ready.text())
                w.scanned.setChecked(True)
                w.finish()
                wait()
                self.assertIn("Ready for shoot", h.ready.text(), w.message.text())
                self.assertEqual(len(h.preset["pool"]), 2)
                self.assertFalse(h.size.isEnabled())
                self.assertEqual(h.preset["opacity"], 41)
                self.assertEqual(h.preset["overlay"], logo.name)
                self.assertNotIn("test-only", h.settings.read_text())
            h.close()
            h.station.db.close()

    def test_pause(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            j = s.ingest(jpeg(), DEFAULT)
            j["copies"] = 1
            s.save(j, "Render")
            s.paused = True
            d = printers.Proof()
            with self.assertRaises(RuntimeError):
                s.process(j, driver=d)
            self.assertEqual(j["stage"], "Held")
            self.assertFalse(d.files)
            s.paused = False
            s.save(j, j.pop("resume"))
            s.process(j, driver=d)
            self.assertEqual(len(d.files), 2)
            s.db.close()

    def test_mono_qr_only(self):
        driver = printers.Cups.__new__(printers.Cups)
        driver.c = Mock()
        driver.options = {"A": {"media": "4x6.Borderless"}}
        driver.submit("A", Path("shot-QR.png"), 1)
        self.assertEqual(
            driver.c.printFile.call_args.args[-1]["print-color-mode"], "monochrome"
        )
        driver.submit("A", Path("shot-photo.jpg"), 2)
        self.assertNotIn("print-color-mode", driver.c.printFile.call_args.args[-1])
        self.assertEqual(driver.c.printFile.call_args.args[-1]["print-quality"], "4")
        for size in imaging.SIZES:
            page = imaging.sheet("https://example.org/image.jpg", size, "123")
            self.assertEqual(page.mode, "1")
            self.assertEqual(
                zxingcpp.read_barcode(page.convert("L")).text,
                "https://example.org/image.jpg",
            )

    def test_named_pair(self):
        from station import prefix

        self.assertEqual(prefix("   Wintér / Gala &  "), "winter-gala")
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            options = dict(
                DEFAULT,
                prefix="Winter Gala",
                test=False,
                pool=["PIXMA A", "PIXMA B"],
                site="https://photos.example.org",
                user="u",
            )
            a = s.ingest(jpeg(), options)
            self.assertEqual(a["filename"], "winter-gala-0001")
            s.db.close()
            s = Station(folder)
            b = s.ingest(jpeg(), options)
            self.assertEqual(b["filename"], "winter-gala-0002")
            for j in (b, a):
                j["copies"] = 1
                s.save(j, "Render")
                driver = printers.Proof()
                url = options["site"] + "/" + j["filename"] + ".jpg"
                with (
                    patch("station.requests.post") as post,
                    patch("station.requests.get") as get,
                ):
                    post.return_value.status_code = 201
                    post.return_value.json.return_value = {"id": 1, "source_url": url}
                    get.side_effect = lambda *args, **kw: Mock(
                        status_code=200, content=post.call_args.kwargs["data"]
                    )
                    s.process(j, "secret", driver)
                    self.assertIn(
                        j["filename"] + ".jpg",
                        post.call_args.kwargs["headers"]["Content-Disposition"],
                    )
                    self.assertTrue(
                        (s.root / j["id"] / (j["filename"] + "-QR.png")).exists()
                    )
                    with Image.open(driver.files[1]) as page:
                        self.assertEqual(page.mode, "1")
                        self.assertEqual(zxingcpp.read_barcode(page).text, url)
                        self.assertEqual(
                            page.crop((0, 1050, page.width, page.height)).getextrema(),
                            (255, 255),
                        )
                    reprint = s.reprint(j, 2)
                    s.process(reprint, driver=driver)
                    post.assert_called_once()
                    self.assertEqual(reprint["filename"], j["filename"])
            s.db.close()

    def test_help_and_shutter(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        from assistance import Help

        with tempfile.TemporaryDirectory() as folder:
            app = QApplication.instance() or QApplication([])
            h = Window(folder)
            h.show()
            h.activateWindow()
            h.trigger.setFocus()
            app.processEvents()
            self.assertEqual(h.shutter_shortcut.key().toString(), "F8")
            h.cam.connected = True
            h.set_key("F9")
            QTest.keyClick(h, Qt.Key_F9)
            app.processEvents()
            self.assertEqual(h.cam.commands.get_nowait(), "capture")
            h.release()
            self.assertTrue(h.cam.commands.empty())
            with self.assertRaises(ValueError):
                h.set_key("F1")
            help_view = Help(h, "Camera connection")
            self.assertIn("USB", help_view.text.toPlainText())
            help_view.find.setText("monochrome")
            self.assertGreater(help_view.menu.count(), 0)
            help_view.close()
            h.close()
            h.station.db.close()
            h = Window(folder)
            self.assertEqual(h.shutter_shortcut.key().toString(), "F9")
            h.close()
            h.station.db.close()

    def test_camera_notifications(self):
        from camera import Camera

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "DSC0001.JPG"
            p.write_bytes(jpeg())
            c = Camera()
            shots = []
            c.image.connect(lambda raw, key: shots.append(raw))
            c.start(folder)
            try:
                end = time.monotonic() + 4
                while not c.connected and time.monotonic() < end:
                    time.sleep(0.02)
                self.assertTrue(c.connected)
                (Path(folder) / "DSC0002.JPG").write_bytes(jpeg(color="green"))
                end = time.monotonic() + 5
                while not shots and time.monotonic() < end:
                    app.processEvents()
                    time.sleep(0.02)
                self.assertEqual(shots, [jpeg(color="green")])
            finally:
                c.stop.set()
                c.thread.join(3)

    def test_fake_sony(self):
        import sys

        from camera import Camera

        camera = Camera()
        received = []
        camera.image.connect(lambda raw, key: received.append(raw))
        camera.commands.put("capture")
        adapter = Mock()
        body = adapter.Camera.return_value
        body.get_port_info.return_value.get_path.return_value = "usb:001,002"
        body.get_config.return_value.get_child_by_name.return_value.get_readonly.return_value = True
        path = Mock()
        path.name = "photo.JPG"
        body.capture.return_value = path
        adapter.GP_EVENT_FILE_ADDED = 3

        def physical(*args):
            camera.stop.set()
            return 3, path

        body.wait_for_event.side_effect = physical
        body.file_get.return_value.get_data_and_size.side_effect = [
            jpeg(),
            jpeg(color="blue"),
        ]
        with patch.dict(sys.modules, {"gphoto2": adapter}):
            camera.usb()
        self.assertEqual(received, [jpeg(), jpeg(color="blue")])
        body.exit.assert_called_once()

    def test_print_only_correction(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            key = imaging.stock_key("4x6", imaging.DEFAULT_PAPER)
            opts = dict(DEFAULT, profiles={"PIXMA A": {key: {"gains": [0.9, 1, 1]}}})
            j = s.ingest(jpeg(), opts)
            j["copies"] = 1
            s.save(j, "Render")
            d = printers.Proof()
            s.process(j, driver=d)
            with (
                Image.open(d.files[0]) as printed,
                Image.open(s.root / j["id"] / (j["id"] + ".jpg")) as web,
            ):
                self.assertLess(
                    printed.getpixel((10, 10))[0], web.getpixel((10, 10))[0] - 15
                )
            self.assertNotEqual(key, imaging.stock_key("4x6", "matte"))
            s.db.close()

    def test_ppd_borderless(self):
        ppd = '''*ImageableArea Photo4x6/4 by 6: "5 5 283 427"
*PaperDimension Photo4x6: "288 432"
*ImageableArea Photo4x6.Full/Borderless: "0 0 288 432"
*PaperDimension Photo4x6.Full: "288 432"
*PaperDimension Five: "360 504"
*ImageableArea Five: "4 4 356 500"'''
        self.assertEqual(printers.ppd_media(ppd, "4x6"), ("Photo4x6.Full", "Photo4x6"))
        self.assertEqual(printers.ppd_media(ppd, "5x7"), (None, "Five"))

    def test_ai_service_response(self):
        import json

        with patch("imaging.requests.post") as post:
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": json.dumps(imaging.NEUTRAL)}}]
            }
            self.assertEqual(
                imaging.advise(Image.new("RGB", (1200, 900)), "session", "model"),
                imaging.NEUTRAL,
            )
            self.assertNotIn("session", str(post.call_args.kwargs["json"]))
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": '{"exposure":999}'}}]
            }
            with self.assertRaises(ValueError):
                imaging.advise(Image.new("RGB", (100, 100)), "session", "model")

    def test_recovery_routes_and_repairs(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            a = s.ingest(jpeg(), DEFAULT)
            a["copies"] = 3
            s.save(a, "Render")
            s.maintenance("PIXMA A", "Cleaning")
            s.db.close()
            s = Station(folder)
            self.assertEqual(s.route(a), ["PIXMA B"])
            with self.assertRaises(ValueError):
                s.redirect(a["id"], "PIXMA A")
            s.process(a)
            self.assertEqual(a["printer"], "PIXMA B")
            s.maintenance("PIXMA A", None)
            s.redirect("*", "PIXMA A", test=True)
            j = s.reprint(a, 2, replacement="Photo")
            self.assertEqual(s.route(j), ["PIXMA A"])
            s.redirect(j["id"], "PIXMA B")
            d = printers.Proof()
            with patch("station.upload") as upload:
                s.process(j, driver=d)
                self.assertEqual(j["printer"], "PIXMA B")
                self.assertEqual(j["stage"], "Done")
                self.assertEqual(len(d.files), 2)
                qr = s.reprint(a, 1, replacement="QR")
                s.process(qr, driver=d)
                self.assertEqual(qr["qr_printer"], "PIXMA A")
                self.assertEqual(len(d.files), 3)
                upload.assert_not_called()
            s.redirect("*", None, test=True)
            self.assertEqual(len(s.route(qr)), 2)
            s.db.close()

    def test_status_panel_and_recovery_menu(self):
        from recovery import Recovery

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            h = Window(folder)
            h.show()
            h.cam.connected = True
            h.lights.refresh()
            self.assertIn("USB", h.lights.fields["cam"].text())
            self.assertIn("inactive", h.lights.fields["wp"].text())
            dialog = Recovery(h)
            dialog.isolate()
            self.assertIn("PIXMA A", h.station.service())
            h.preset["pool"] = ["PIXMA A", "PIXMA B"]
            with patch("indicators.printers.backend", return_value=printers.Proof()):
                h.lights.refresh()
                end = time.monotonic() + 3
                while h.lights.busy and time.monotonic() < end:
                    app.processEvents()
                    time.sleep(0.01)
                self.assertIn("service", h.lights.fields["queue-0"].text())
                self.assertIn("0 jobs", h.lights.fields["queue-1"].text())
            dialog.close()
            h.close()
            h.station.db.close()

    def test_ambiguous_job_does_not_move(self):
        with tempfile.TemporaryDirectory() as folder:
            s = Station(folder)
            j = s.ingest(jpeg(), DEFAULT)
            j["copies"] = 2
            s.save(j, "Render")
            d = printers.Proof()
            d.state = lambda *args: "failed"
            with self.assertRaises(RuntimeError):
                s.process(j, driver=d)
            self.assertEqual(j["stage"], "Waiting Photo")
            s.maintenance(j["printer"], "Paper jam")
            s.redirect(j["id"], "PIXMA B")
            with self.assertRaises(RuntimeError):
                s.process(j, driver=d)
            self.assertEqual(len(d.files), 2)
            s.db.close()
