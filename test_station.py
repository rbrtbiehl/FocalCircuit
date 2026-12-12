import os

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
from station import Station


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
        j = self.job(dict(DEFAULT, test=False, user="test", site="https://example.org"))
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
            self.assertFalse(self.driver.files)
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
