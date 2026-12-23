"""A single active capture route. Keep native camera calls out of the Qt process."""

import multiprocessing
import queue
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QFileSystemWatcher, QObject, Qt, Signal

from camera_worker import session


class Camera(QObject):
    image = Signal(bytes, str)
    status = Signal(str)
    warning = Signal(str)
    usb = Signal(str, object)
    progress = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.thread = self.folder = self.target = self.watchdog = None
        self.connected = False
        self.mode = "usb"
        self.credentials = None
        self.peer = ""
        self.model = self.last = self.session = ""
        self.usb_report = ""
        self.settings = {}
        self.pending = self.sequence = 0
        self.changing = False
        self.commands = queue.SimpleQueue()

    @property
    def direct(self):
        return self.mode in ("usb", "sim")

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def disconnect(self):
        self.stop.set()
        self.wake.set()
        self.target = None
        if self.watchdog:
            self.watchdog.deleteLater()
            self.watchdog = None

    def start(self, folder, mode="folder", *, selection=None):
        if self.running():
            return
        self.selection = selection
        self.mode = mode
        if mode == "usb":
            self.usb_report = ""
        self.folder = folder
        self.stop.clear()
        self.wake.clear()
        self.model = self.last = ""
        self.settings = {}
        self.pending = self.sequence = 0
        self.changing = False
        self.session = uuid.uuid4().hex
        self.commands = queue.SimpleQueue()
        if self.direct:
            self.target = None
            target = self.supervise
        elif mode == "ftps":
            from wireless import listen

            self.target = None

            def target(directory):
                listen(self, directory)
        else:
            if QCoreApplication.instance():
                self.watchdog = QFileSystemWatcher([str(folder)], self)
                self.watchdog.directoryChanged.connect(
                    lambda _: self.wake.set(), Qt.DirectConnection
                )
            target = self.watch
        self.thread = threading.Thread(
            target=self.run, args=(target, Path(folder)), daemon=True
        )
        self.thread.start()

    def command(self, *args):
        if (
            self.direct
            and (self.connected or args[0] == "received")
            and not self.stop.is_set()
        ):
            self.commands.put(args)
            return True
        return False

    def run(self, target, folder):
        message = "Disconnected"
        try:
            target(folder)
        except Exception as exc:
            message += " • " + (str(exc) or type(exc).__name__)[:240]
        finally:
            self.connected = False
            self.status.emit(message)

    def supervise(self, folder):
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe()
        cancel = context.Event()
        process = context.Process(
            target=session,
            args=(
                child,
                cancel,
                str(folder),
                self.session,
                self.mode == "sim",
                self.selection,
            ),
            daemon=True,
        )
        process.start()
        child.close()
        deadline = time.monotonic() + 30
        try:
            while True:
                if self.stop.is_set() and not cancel.is_set():
                    cancel.set()
                    deadline = time.monotonic() + 8
                if time.monotonic() > deadline:
                    raise RuntimeError(
                        "Camera worker stopped responding. Check the card and camera inbox."
                    )
                if parent.poll(0.02):
                    event = parent.recv()
                    if not cancel.is_set():
                        deadline = time.monotonic() + 25
                    if event[0] == "usb-report":
                        self.usb_report = event[1]
                        self.progress.emit(
                            self.session,
                            event[1].splitlines()[0].removeprefix("Connection stage: "),
                        )
                        continue
                    if event[0] == "error":
                        raise RuntimeError(event[1])
                    if event[0] == "file":
                        # Leave the durable file for recovery if the UI goes away.
                        data = (folder / (event[1] + ".jpg")).read_bytes()
                        event = (*event, data)
                    if event[0] != "heartbeat":
                        self.usb.emit(self.session, event)
                elif not process.is_alive():
                    break
                if not cancel.is_set():
                    while not self.commands.empty():
                        parent.send(self.commands.get_nowait())
        except (OSError, EOFError):
            if not self.stop.is_set():
                raise RuntimeError(
                    "Lost camera process. Check camera-inbox and card before reconnecting."
                )
        finally:
            cancel.set()
            parent.close()
            process.join(1)
            if process.is_alive():
                process.terminate()
                process.join(2)
        if not self.stop.is_set():
            raise RuntimeError("Camera process exited. Check camera-inbox and card.")

    def watch(self, folder):
        formats = (".jpg", ".jpeg", ".arw")

        def signature(path):
            st = path.stat()
            return st.st_mtime_ns, st.st_size

        seen, stable, raw_pending = {}, {}, {}
        for path in folder.iterdir():
            if path.suffix.lower() in formats and path.is_file():
                try:
                    seen[path] = signature(path)
                except FileNotFoundError:
                    pass
        self.connected = True
        self.status.emit("Listening for new JPEGs • " + folder.name)
        while not self.stop.is_set():
            # Directory events can coalesce or be absent. Always rescan, even on idle.
            self.wake.wait(0.08 if stable else 0.5)
            self.wake.clear()
            if self.stop.is_set():
                break
            paths = {
                p
                for p in folder.iterdir()
                if p.suffix.lower() in formats and p.is_file()
            }
            stems = {p.stem.casefold() for p in paths if p.suffix.lower() != ".arw"}
            for table in (seen, stable):
                for missing in table.keys() - paths:
                    del table[missing]
            for path in sorted(paths):
                try:
                    sig = signature(path)
                    if seen.get(path) == sig:
                        continue
                    if path.suffix.lower() == ".arw":
                        seen[path] = sig
                        raw_pending[path.stem.casefold()] = time.monotonic()
                        continue
                    previous, since = stable.get(path, (None, 0))
                    if previous != sig:
                        stable[path] = (sig, time.monotonic())
                        continue
                    if time.monotonic() - since < 0.07:
                        continue
                    raw = path.read_bytes()
                    if signature(path) != sig or len(raw) != sig[1]:
                        continue
                    if not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9"):
                        if time.monotonic() - since > 4:
                            self.warning.emit("Incomplete JPEG • Check " + path.name)
                            seen[path] = sig
                            del stable[path]
                        continue
                    self.image.emit(raw, str(path) + str(sig))
                    seen[path] = sig
                    del stable[path]
                except OSError:
                    continue
            for stem, started in list(raw_pending.items()):
                if stem in stems:
                    del raw_pending[stem]
                elif time.monotonic() - started >= 2:
                    del raw_pending[stem]
                    self.warning.emit(
                        "ARW without JPEG • Set camera quality to JPEG Fine and send full-size JPEGs to this folder."
                    )
