"""Receive new, complete JPEGs saved locally by Sony Imaging Edge Remote."""

import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal


class Camera(QObject):
    image = Signal(bytes, str)
    status = Signal(str)
    warning = Signal(str)

    def __init__(self):
        super().__init__()
        self.stop = threading.Event()
        self.thread = None
        self.folder = None
        self.target = None
        self.connected = False

    def start(self, folder):
        if self.thread and self.thread.is_alive():
            return
        self.folder = folder
        self.stop.clear()
        self.thread = threading.Thread(target=self.run, args=(folder,), daemon=True)
        self.thread.start()

    def run(self, folder):
        try:
            self.watch(Path(folder))
        except Exception as ex:
            self.status.emit("Disconnected • " + str(ex)[:130])
        else:
            self.status.emit("Disconnected")
        finally:
            self.connected = False

    def watch(self, folder):
        seen = {}
        raw_pending = {}
        formats = (".jpg", ".jpeg", ".arw")
        for path in folder.iterdir():
            if path.suffix.lower() in formats:
                stat = path.stat()
                seen[path] = (stat.st_mtime_ns, stat.st_size)
        stable = {}
        self.connected = True
        self.status.emit("USB folder • " + folder.name)
        while not self.stop.wait(0.5):
            paths = sorted(folder.iterdir())
            jpeg_stems = {
                p.stem.casefold()
                for p in paths
                if p.suffix.lower() in (".jpg", ".jpeg")
            }
            for path in paths:
                if path.suffix.lower() not in formats:
                    continue
                try:
                    st = path.stat()
                    signature = (st.st_mtime_ns, st.st_size)
                    if seen.get(path) == signature:
                        continue
                    if path.suffix.lower() == ".arw":
                        seen[path] = signature
                        raw_pending[path.stem.casefold()] = time.monotonic()
                        continue
                    if stable.get(path) == signature:
                        raw = path.read_bytes()
                        if not raw.endswith(b"\xff\xd9"):
                            continue
                        self.image.emit(raw, str(path) + str(signature))
                        seen[path] = signature
                    stable[path] = signature
                except OSError:
                    continue

            for stem, started in list(raw_pending.items()):
                if stem in jpeg_stems:
                    del raw_pending[stem]
                elif time.monotonic() - started >= 2:
                    del raw_pending[stem]
                    self.warning.emit(
                        "ARW without JPEG • Set camera quality to JPEG Fine and send full-size JPEGs to this folder."
                    )
