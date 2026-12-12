import hashlib
import queue
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal


class Camera(QObject):
    image = Signal(bytes, str)
    frame = Signal(bytes)
    status = Signal(str)
    controls = Signal(dict)

    def __init__(self):
        super().__init__()
        self.live = False
        self.stop = threading.Event()
        self.commands = queue.Queue()
        self.thread = None
        self.folder = None
        self.connected = False

    def start(self, folder=None):
        if self.thread and self.thread.is_alive():
            return
        self.folder = folder
        self.stop.clear()
        self.commands = queue.Queue()
        self.thread = threading.Thread(target=self.run, args=(folder,), daemon=True)
        self.thread.start()

    def run(self, folder):
        try:
            if folder:
                self.watch(Path(folder))
            else:
                self.usb()
        except Exception as ex:
            self.status.emit("Disconnected • " + str(ex)[:130])
        else:
            self.status.emit("Disconnected")
        finally:
            self.connected = False
            self.controls.emit({})

    def watch(self, folder):
        seen = {}
        for path in folder.iterdir():
            if path.suffix.lower() in (".jpg", ".jpeg"):
                stat = path.stat()
                seen[path] = (stat.st_mtime_ns, stat.st_size)
        stable = {}
        self.connected = True
        self.status.emit("USB folder • " + folder.name)
        while not self.stop.wait(0.5):
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() not in (".jpg", ".jpeg"):
                    continue
                try:
                    st = path.stat()
                    signature = (st.st_mtime_ns, st.st_size)
                    if seen.get(path) == signature:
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

    def usb(self):
        import gphoto2 as gp

        cam = gp.Camera()
        cam.init()
        try:
            if not cam.get_port_info().get_path().startswith("usb:"):
                raise RuntimeError("Connect the camera using USB")
            self.connected = True
            self.status.emit(cam.get_abilities().model)
            config = cam.get_config()
            choices = {}
            for key in (
                "iso",
                "shutterspeed",
                "f-number",
                "aperture",
                "whitebalance",
                "exposurecompensation",
                "focusmode",
                "meteringmode",
            ):
                try:
                    control = config.get_child_by_name(key)
                    if not control.get_readonly() and control.count_choices() > 0:
                        choices[key] = (
                            control.get_value(),
                            list(control.get_choices()),
                        )
                except gp.GPhoto2Error:
                    pass
            self.controls.emit(choices)
            last = 0
            while not self.stop.is_set():
                try:
                    command = self.commands.get_nowait()
                except queue.Empty:
                    command = None
                if command == "capture":
                    obj = cam.capture(gp.GP_CAPTURE_IMAGE)
                elif command:
                    key, value = command
                    config = cam.get_config()
                    config.get_child_by_name(key).set_value(value)
                    try:
                        cam.set_config(config)
                    except gp.GPhoto2Error:
                        self.status.emit("USB active • camera rejected " + key)
                    continue
                else:
                    event, obj = cam.wait_for_event(100)
                    if event != gp.GP_EVENT_FILE_ADDED:
                        if self.live and time.monotonic() - last > 0.22:
                            try:
                                self.frame.emit(
                                    bytes(cam.capture_preview().get_data_and_size())
                                )
                            except gp.GPhoto2Error:
                                self.live = False
                                self.status.emit("Live view unavailable • USB active")
                            last = time.monotonic()
                        continue
                if obj.name.lower().endswith((".jpg", ".jpeg")):
                    file = cam.file_get(obj.folder, obj.name, gp.GP_FILE_TYPE_NORMAL)
                    raw = bytes(file.get_data_and_size())
                    self.image.emit(raw, "usb:" + hashlib.sha256(raw).hexdigest())
        finally:
            cam.exit()


def sony_remote_photo():
    """Send Sony's Photo shortcut to one verified Imaging Edge Remote window only."""
    import ctypes as ct
    from ctypes import wintypes as wt

    import win32api
    import win32gui
    import win32process

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    matches = []

    def inspect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
            return
        if win32gui.GetWindow(hwnd, 4):
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        try:
            handle = win32api.OpenProcess(0x1000, False, pid)
        except Exception:
            return
        try:
            length = wt.DWORD(2048)
            buf = ct.create_unicode_buffer(length.value)
            if kernel.QueryFullProcessImageNameW(
                wt.HANDLE(int(handle)), 0, buf, ct.byref(length)
            ):
                path = Path(buf.value.lower())
                if (
                    path.name == "remote.exe"
                    and "sony" in path.parts
                    and "imaging edge" in str(path)
                ):
                    matches.append(hwnd)
        finally:
            handle.Close()

    win32gui.EnumWindows(inspect, None)
    if len(matches) != 1:
        raise ValueError(
            "Open one Sony Imaging Edge Remote window or use the camera shutter."
        )
    target = matches[0]
    win32gui.PostMessage(target, 0x100, ord("1"), 0x20001)
    win32gui.PostMessage(target, 0x101, ord("1"), 0xC0020001)
