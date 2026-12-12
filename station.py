import hashlib
import io
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image

import calibration
import imaging
import printers

TEST, PRINT_ONLY, PUBLISH = range(3)
OUTPUT_LABELS = [
    "Test • local proofs only",
    "Print only • no WordPress or QR",
    "Live • public WordPress + print",
]


def output_mode(options):
    # Older live jobs have no print_only field and retain their original delivery.
    if options["test"]:
        return TEST
    return PRINT_ONLY if options.get("print_only") else PUBLISH


def prefix(text):
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub("[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:32].rstrip("-")


def basename(job):
    return job.get("filename") or job.get("capture") or job["id"]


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
    name = path.name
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
    return record["id"], original_url(record, name)


def original_url(record, name):
    url = record["source_url"]
    if record.get("media_details", {}).get("original_image") == name:
        return url.rsplit("/", 1)[0] + "/" + name
    return url


def verify(path, url, site):
    loc = urlsplit(url)
    expected = urlsplit(site)
    if (
        loc.scheme != "https"
        or loc.netloc.lower() != expected.netloc.lower()
        or loc.username is not None
        or loc.path.split("/")[-1] != path.name
        or loc.fragment
        or loc.query
    ):
        raise ValueError("WordPress domain or filename mismatch")
    res = requests.get(url, timeout=(5, 20), allow_redirects=False)
    if res.status_code != 200:
        raise RuntimeError("Public download unavailable")
    if res.content != path.read_bytes():
        raise ValueError("Image mismatch. Disable WordPress recompression.")


def reconcile(job, password):
    opts = job["options"]
    site = opts["site"].rstrip("/")
    r = requests.get(
        site + "/wp-json/wp/v2/media",
        params={"slug": basename(job)},
        auth=(opts["user"], password),
        timeout=(5, 15),
        allow_redirects=False,
    )
    if r.status_code != 200:
        raise RuntimeError("Cannot reconcile WordPress upload")
    matches = [item for item in r.json() if item.get("slug") == basename(job)]
    if len(matches) == 1:
        return matches[0]["id"], original_url(matches[0], basename(job) + ".jpg")
    raise RuntimeError("Check WordPress for the capture ID before retrying")


class Station:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.paused = False
        self.dispatch = threading.Lock()
        self.db = sqlite3.connect(self.root / "jobs.sqlite", check_same_thread=False)
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        self.db.execute(
            "create table if not exists jobs(id text primary key, source text unique, data text)"
        )
        self.db.execute(
            "create table if not exists counters(prefix text primary key, value integer not null)"
        )
        self.db.execute(
            "create table if not exists service(name text primary key, reason text not null)"
        )
        self.db.execute(
            "create table if not exists routes(job text primary key, destination text not null)"
        )
        self.db.execute(
            "create table if not exists actions(at integer, operation text, subject text, detail text)"
        )
        self.last = ""
        self.previews = {}

    def service(self):
        with self.lock:
            return dict(self.db.execute("select name,reason from service"))

    def maintenance(self, name, reason):
        with self.lock, self.db:
            if reason:
                self.db.execute(
                    "insert or replace into service values(?,?)", (name, reason)
                )
            else:
                self.db.execute("delete from service where name=?", (name,))
            self.db.execute(
                "insert into actions values(?,?,?,?)",
                (time.time_ns(), "service", name, reason or "restored"),
            )

    def destination(self, job):
        with self.lock:
            row = self.db.execute(
                "select destination from routes where job=?", (job,)
            ).fetchone()
        return row[0] if row else "Automatic"

    def redirect(self, job, destination, test=False):
        with self.lock, self.db:
            if job == "*":
                job = "*test" if test else "*"
                for stored in self.rows():
                    if stored["options"]["test"] == test:
                        self.db.execute(
                            "delete from routes where job=?", (stored["id"],)
                        )
            if destination:
                if destination in self.service():
                    raise ValueError("Destination is out of service")
                self.db.execute(
                    "insert or replace into routes values(?,?)", (job, destination)
                )
            else:
                self.db.execute("delete from routes where job=?", (job,))
            self.db.execute(
                "insert into actions values(?,?,?,?)",
                (time.time_ns(), "redirect", job, destination or "automatic"),
            )

    def route(self, j):
        with self.lock:
            pool = (
                ["PIXMA A", "PIXMA B"] if j["options"]["test"] else j["options"]["pool"]
            )
            blocked = self.service()
            group = "*test" if j["options"]["test"] else "*"
            routes = dict(
                self.db.execute(
                    "select job,destination from routes where job in (?,?)",
                    (j["id"], group),
                )
            )
            chosen = routes.get(j["id"]) or routes.get(group)
            if chosen and chosen not in pool:
                if j["id"] in routes:
                    raise RuntimeError(
                        "Destination outside this capture's printer pool"
                    )
                chosen = None
            if chosen and chosen not in blocked:
                return [chosen]
            return [name for name in pool if name not in blocked]

    @staticmethod
    def next_stage(j, kind):
        if (
            kind == "QR"
            or j.get("replacement") == "Photo"
            or output_mode(j["options"]) == PRINT_ONLY
        ):
            return "Done"
        return "QR" if "capture" in j else "Publish"

    def next_name(self, text, suffix=""):
        key = prefix(text) + suffix
        with self.lock:
            row = self.db.execute(
                "select value from counters where prefix=?", (key,)
            ).fetchone()
        return f"{key}-{(row[0] if row else 0) + 1:04d}"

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

    def review_preview(self, code):
        with self.lock:
            preview = self.previews.pop(code, None)
        return (
            preview
            if preview is not None
            else imaging.load(self.root / code / "original.jpg", True)
        )

    def ingest(self, raw, options, source=None):
        digest = hashlib.sha256(raw).hexdigest()
        with self.lock:
            if source:
                existing = self.db.execute(
                    "select data from jobs where source=?", (source,)
                ).fetchone()
                if existing:
                    if source.startswith("usb:"):
                        old = json.loads(existing[0])
                        archived = self.root / old["id"] / "original.jpg"
                        if hashlib.sha256(archived.read_bytes()).hexdigest() != digest:
                            raise ValueError(
                                "Previously archived bytes differ. Retain the inbox file for comparison."
                            )
                    return
            code = uuid.uuid4().hex
            folder = self.root / code
            folder.mkdir()
            atomic(folder / "original.jpg", raw)
            preview = imaging.load(io.BytesIO(raw), True)
            thumb = preview.copy()
            thumb.thumbnail((144, 100))
            thumb.save(folder / "thumb.jpg")
            job = dict(
                id=code,
                stage="Review",
                options=options,
                digest=digest,
                received=time.time(),
            )
            with self.db:
                key = prefix(options.get("prefix", ""))
                if key and not options.get("demo"):
                    if options.get("test"):
                        key += "-proof"
                    self.db.execute(
                        "insert into counters values(?,1) on conflict(prefix) do update set value=value+1",
                        (key,),
                    )
                    number = self.db.execute(
                        "select value from counters where prefix=?", (key,)
                    ).fetchone()[0]
                    job["filename"] = f"{key}-{number:04d}"
                self.db.execute(
                    "insert into jobs values(?,?,?)", (code, source, json.dumps(job))
                )
            if len(self.previews) >= 3:
                del self.previews[next(iter(self.previews))]
            self.previews[code] = preview
            return job

    def reprint(self, original, n, pool=None, profiles=None, replacement=None):
        local = output_mode(original["options"]) == PRINT_ONLY
        if local and replacement == "QR":
            raise ValueError("Print-only orders have no QR sheet.")
        if replacement not in (None, "Photo", "QR"):
            raise ValueError("Unknown replacement")
        if replacement == "QR":
            n = 1
        if original["stage"] != "Done" or type(n) is not int or not 1 <= n <= 99:
            raise ValueError("Select a completed capture and 1–99 copies")
        capture = original.get("capture", original["id"])
        options = dict(original["options"])
        if pool is not None:
            options["pool"] = pool
        if profiles is not None:
            options["profiles"] = profiles
        keys = ("hash", "web_hash") if local else ("url", "hash", "web_hash", "qr_hash")
        job = {k: original[k] for k in keys}
        job.update(
            id=uuid.uuid4().hex,
            capture=capture,
            filename=basename(original),
            stage="QR" if replacement == "QR" else "Photo",
            replacement=replacement,
            printer=original.get("printer"),
            copies=n,
            options=options,
        )
        self.check_pair(job)
        if replacement:
            job["picked"] = time.time()
        with self.lock, self.db:
            self.db.execute(
                "insert into jobs values(?,?,?)", (job["id"], None, json.dumps(job))
            )
        return job

    def check_pair(self, j):
        code = j.get("capture", j["id"])
        assets = [
            ("-photo.jpg", "hash"),
            (".jpg", "web_hash"),
        ]
        if output_mode(j["options"]) != PRINT_ONLY:
            assets.append(("-QR.png", "qr_hash"))
        for suffix, key in assets:
            if (
                hashlib.sha256(
                    (self.root / code / (basename(j) + suffix)).read_bytes()
                ).hexdigest()
                != j[key]
            ):
                raise ValueError("Capture assets changed. Reprint held.")

    def process(self, j, password="", driver=None, wait=120, defer=False):
        o = j["options"]
        local = output_mode(o) == PRINT_ONLY
        if local and j["stage"] not in ("Render", "Photo", "Waiting Photo", "Done"):
            raise ValueError("Print-only order cannot enter delivery.")
        code = j.get("capture", j["id"])
        if "capture" in j:
            self.check_pair(j)
        folder = self.root / code
        code = basename(j)
        photo = folder / (code + "-photo.jpg")
        web = folder / (code + ".jpg")
        qr = folder / (code + "-QR.png")
        if j["stage"] == "Render":
            if (
                hashlib.sha256((folder / "original.jpg").read_bytes()).hexdigest()
                != j["digest"]
            ):
                raise ValueError("Original changed")
            if not j.get("portrait", {"approved": True})["approved"]:
                raise ValueError("Portrait requires review")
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
            j["hash"] = hashlib.sha256(buf.getvalue()).hexdigest()
            buf = io.BytesIO()
            imaging.render(imaging.crop(im, o, web=True), o, graphic).save(
                buf, "JPEG", quality=92, subsampling=0
            )
            atomic(web, buf.getvalue())
            j["web_hash"] = hashlib.sha256(buf.getvalue()).hexdigest()
            self.save(j, "Photo")
        if hashlib.sha256(photo.read_bytes()).hexdigest() != j["hash"]:
            raise ValueError("Edited file changed")
        if j["stage"] in ("Photo", "Waiting Photo"):
            self.print_job(j, driver, photo, "Photo", wait)
            if local or (defer and not o["test"] and "capture" not in j):
                return
        if local:
            return
        if hashlib.sha256(web.read_bytes()).hexdigest() != j["web_hash"]:
            raise ValueError("Web export changed")
        if j["stage"] == "Publish":
            if o["test"]:
                j["url"] = web.as_uri()
            else:
                if not password:
                    raise ValueError("Enter WordPress application password")
                self.save(j, "Check upload")
                try:
                    j["media"], j["url"] = upload(web, o, password)
                except (requests.ConnectTimeout, requests.ConnectionError) as exc:
                    # Retry only failures known to precede a connection.
                    if (
                        isinstance(exc, requests.ConnectTimeout)
                        or "Failed to establish a new connection" in str(exc)
                        or "Failed to resolve" in str(exc)
                    ):
                        self.save(j, "Publish")
                    raise
            self.save(j, "Verify")
        elif j["stage"] == "Check upload":
            if not password:
                raise ValueError("Enter WordPress application password")
            j["media"], j["url"] = reconcile(j, password)
            self.save(j, "Verify")
        if j["stage"] == "Verify":
            if not o["test"]:
                verify(web, j["url"], o["site"])
            page = imaging.sheet(j["url"], o["size"], code)
            page.save(qr, dpi=(300, 300))
            j["qr_hash"] = hashlib.sha256(qr.read_bytes()).hexdigest()
            self.save(j, "QR")
        if j["stage"] in ("QR", "Waiting QR"):
            if hashlib.sha256(qr.read_bytes()).hexdigest() != j["qr_hash"]:
                raise ValueError("QR file changed")
            self.print_job(j, driver, qr, "QR", wait)

    def print_job(self, j, driver, path, kind, wait):
        o = j["options"]
        driver = driver or printers.backend(o["test"])
        if j["stage"] == kind:
            with self.dispatch:
                if self.paused:
                    j["resume"] = kind
                    self.save(j, "Held")
                    raise RuntimeError("Output paused")
                pool = self.route(j)
                if not pool:
                    raise RuntimeError(
                        "All printers are out of service • open Printer recovery"
                    )
                counts = {
                    k: v for k, v in driver.counts(pool, o["size"]).items() if k in pool
                }
                if not counts:
                    raise RuntimeError(
                        "No eligible printer. Check paper, queue and connection."
                    )
                if self.paused or self.route(j) != pool:
                    raise RuntimeError(
                        "Routing changed. Retry after checking destination."
                    )
                if kind == "Photo":
                    name = printers.choose(counts, self.last)
                    j["printer"] = name
                    profile = (
                        o.get("profiles", {})
                        .get(name, {})
                        .get(
                            imaging.stock_key(
                                o["size"], o.get("paper", imaging.DEFAULT_PAPER)
                            )
                        )
                    )
                    if profile:
                        corrected = calibration.correct(
                            Image.open(path).convert("RGB"), profile
                        )
                        path = path.with_name(
                            basename(j) + "-" + j["id"][:8] + "-print.png"
                        )
                        corrected.save(path, dpi=(300, 300))
                else:
                    name = j.get("printer")
                    if name not in counts:
                        name = printers.choose(counts, self.last)
                    j["qr_printer"] = name
                if self.paused or name not in self.route(j):
                    raise RuntimeError(
                        "Printer paused. Check the queue before resuming."
                    )
                j[kind + "Submitted"] = time.time_ns()
                self.save(j, "Check " + kind)
                j[kind] = driver.submit(
                    name, path, j["copies"] if kind == "Photo" else 1
                )
                if kind == "Photo":
                    self.last = name
                self.save(j, "Waiting " + kind)
        end = time.monotonic() + wait
        while True:
            device = (
                j.get("qr_printer", j.get("printer")) if kind == "QR" else j["printer"]
            )
            if device in self.service():
                raise RuntimeError(
                    "Printer taken offline. Reconcile the existing spool job first."
                )
            state = driver.state(device, j[kind])
            if state == "done":
                break
            if state == "failed" or time.monotonic() >= end:
                raise RuntimeError("Check physical output")
            time.sleep(0.6)
        self.save(j, self.next_stage(j, kind))
