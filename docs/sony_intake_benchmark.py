"""Measure FocalCircuit's folder wait and local intake with synthetic JPEGs only.
Run with the project's Python environment from the repository root.
This does not start the UI, connect to a camera, print or upload anything.
"""

import io
import platform
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QCoreApplication, Qt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from camera import Camera
from station import Station


def report(label, seconds):
    values = [v * 1000 for v in seconds]
    print(
        f"{label} (n={len(values)}) min {min(values):.0f}, "
        f"median {statistics.median(values):.0f}, max {max(values):.0f} ms"
    )


def measure(root, size, count=12):
    buf = io.BytesIO()
    Image.effect_noise(size, 34).save(buf, "JPEG", quality=90)
    payload = buf.getvalue()
    print(f"{size[0]} x {size[1]}, {len(payload) / 1e6:.2f} MB simulated JPEG")
    watch(root, payload, count)
    measure_processing(root, payload, count)


def watch(root, payload, count):
    folder = root / "arrivals"
    folder.mkdir()
    tmp = root / "writing.part"
    cam = Camera()

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.002)

    ready = threading.Event()
    sent, received = {}, {}
    errors = []

    def on_status(message):
        if cam.connected:
            ready.set()
        elif not cam.stop.is_set():
            errors.append(message)

    def on_file(data, source):
        received_at = time.perf_counter()
        name = Path(source).name.split(".JPG", 1)[0]
        if name in received or data != payload:
            errors.append(f"Unexpected duplicate or changed bytes for {name}")
        received[name] = received_at

    cam.image.connect(on_file, Qt.DirectConnection)
    cam.status.connect(on_status, Qt.DirectConnection)
    cam.start(folder)
    try:
        if not ready.wait(4):
            raise RuntimeError(errors or "Watcher did not start")
        for i in range(count):
            name = f"photo-{i:02d}"
            tmp.write_bytes(payload)
            # Offset each arrival relative to the watcher's half-second poll.
            pump(0.12 if i == 0 else 0.62)
            tmp.replace(folder / (name + ".JPG"))
            sent[name] = time.perf_counter()
        pump(2.0)
    finally:
        cam.disconnect()
        cam.thread.join(5)
    if cam.thread.is_alive() or errors or sent.keys() != received.keys():
        raise RuntimeError((errors, sent.keys() ^ received.keys()))
    label = "Beta 3 folder"
    report(label + " to Camera.image", [received[k] - sent[k] for k in sent])


def measure_processing(root, payload, count):
    # Isolate serial archive and preview work from the polling experiment.
    station = Station(root / "archive")
    archive, preview = [], []
    try:
        for k in map(str, range(count)):
            start = time.perf_counter()
            job = station.ingest(payload, {"test": True}, k)
            saved = time.perf_counter()
            path = station.root / job["id"] / "original.jpg"
            station.review_preview(job["id"])
            archive.append(saved - start)
            preview.append(time.perf_counter() - saved)
            if path.read_bytes() != payload or station.ingest(
                payload, {"test": True}, k
            ):
                raise RuntimeError("Archive or deduplication mismatch")
        if len(station.rows()) != count:
            raise RuntimeError("Unexpected job count")
    finally:
        station.db.close()
    report("Station.ingest", archive)
    report("Reuse review preview", preview)


if __name__ == "__main__":
    app = QCoreApplication([])
    print(platform.system(), platform.machine(), platform.python_version())
    for dimensions in [(6000, 4000), (9504, 6336)]:
        with tempfile.TemporaryDirectory() as directory:
            measure(Path(directory), dimensions)
