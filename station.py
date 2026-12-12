import hashlib
import io
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image

import imaging
import printers


def atomic(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def upload(path, opts, password):
    site = opts["site"].rstrip("/")
    if urlsplit(site).scheme != "https" or not password or not opts["user"]:
        raise ValueError("Check WordPress settings")
    name = path.parent.name + ".jpg"
    r = requests.post(
        site + "/wp-json/wp/v2/media",
        data=path.read_bytes(),
        auth=(opts["user"], password),
        headers={
            "Content-Type": "image/jpeg",
            "Content-Disposition": f'attachment; filename="{name}"',
        },
        timeout=(5, 35),
        allow_redirects=False,
    )
    if r.status_code != 201:
        raise RuntimeError("WordPress returned HTTP " + str(r.status_code))
    record = r.json()
    return record["id"], record["source_url"]


def verify(path, url):
    if urlsplit(url).scheme != "https" or urlsplit(url).username:
        raise ValueError("Unsafe download URL")
    res = requests.get(url, timeout=(5, 20), allow_redirects=False)
    if res.status_code != 200:
        raise RuntimeError("Public download unavailable")
    ref = Image.open(path).convert("RGB").resize((32, 32))
    test = imaging.load(io.BytesIO(res.content), True).resize((32, 32))
    if sum(abs(a - b) for a, b in zip(ref.tobytes(), test.tobytes())) / 3072 > 6:
        raise ValueError("Image mismatch")


class Station:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.dispatch = threading.Lock()
        self.db = sqlite3.connect(self.root / "jobs.sqlite", check_same_thread=False)
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        self.db.execute(
            "create table if not exists jobs(id text primary key, source text unique, data text)"
        )
        self.last = ""

    def save(self, j, stage):
        j["stage"] = stage
        with self.lock, self.db:
            self.db.execute(
                "update jobs set data=? where id=?", (json.dumps(j), j["id"])
            )

    def rows(self):
        with self.lock:
            return [
                json.loads(x[0])
                for x in self.db.execute("select data from jobs order by rowid desc")
            ]

    def ingest(self, raw, options, source=None):
        digest = hashlib.sha256(raw).hexdigest()
        with self.lock:
            if (
                source
                and self.db.execute(
                    "select 1 from jobs where source=?", (source,)
                ).fetchone()
            ):
                return
            code = uuid.uuid4().hex
            folder = self.root / code
            folder.mkdir()
            atomic(folder / "original.jpg", raw)
            imaging.load(io.BytesIO(raw), True)
            job = dict(id=code, stage="Review", options=options, digest=digest)
            with self.db:
                self.db.execute(
                    "insert into jobs values(?,?,?)", (code, source, json.dumps(job))
                )
            return job

    def process(self, j, password="", driver=None, wait=120):
        o = j["options"]
        folder = self.root / j["id"]
        photo = folder / "photo.jpg"
        qr = folder / "qr.png"
        if j["stage"] == "Render":
            im = imaging.load(folder / "original.jpg")
            graphic = (
                Image.open(self.root / o["overlay"]).convert("RGBA")
                if o.get("overlay")
                else None
            )
            buf = io.BytesIO()
            imaging.render(imaging.crop(im, o), o, graphic).save(
                buf, "JPEG", quality=96, subsampling=0, dpi=(300, 300)
            )
            atomic(photo, buf.getvalue())
            self.save(j, "Publish")
        if j["stage"] == "Publish":
            if o["test"]:
                j["url"] = photo.as_uri()
            else:
                if not password:
                    raise ValueError("Enter WordPress application password")
                self.save(j, "Check upload")
                j["media"], j["url"] = upload(photo, o, password)
            self.save(j, "Verify")
        if j["stage"] == "Verify":
            if not o["test"]:
                verify(photo, j["url"])
            imaging.sheet(j["url"], o["size"], j["id"]).save(qr, dpi=(300, 300))
            self.save(j, "Photo")
        driver = driver or printers.backend(o["test"])
        for kind, path, n, after in [
            ("Photo", photo, j["copies"], "QR"),
            ("QR", qr, 1, "Done"),
        ]:
            if j["stage"] == kind:
                with self.dispatch:
                    counts = driver.counts(o["pool"], o["size"])
                    name = (
                        printers.choose(counts, self.last)
                        if kind == "Photo"
                        else j["printer"]
                    )
                    if name not in counts:
                        raise RuntimeError("Assigned printer unavailable")
                    j["printer"] = name
                    self.save(j, "Check " + kind)
                    j[kind] = driver.submit(name, path, n)
                    if kind == "Photo":
                        self.last = name
                    self.save(j, "Waiting " + kind)
            if j["stage"] == "Waiting " + kind:
                end = time.monotonic() + wait
                while True:
                    state = driver.state(j["printer"], j[kind])
                    if state == "done":
                        break
                    if state == "failed" or time.monotonic() >= end:
                        raise RuntimeError("Check physical output")
                    time.sleep(0.6)
                self.save(j, after)
