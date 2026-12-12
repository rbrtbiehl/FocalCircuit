"""Windows bridge for the installed Imaging Edge Remote application.

Only the user-selected shutter or live-view shortcut may be sent. No general
keyboard commands, no desktop recording and no automatic shutter retries.
"""

import ctypes as ct
import threading
import time
from ctypes import wintypes as wt
from pathlib import PureWindowsPath

DEFAULT_HOLD_MS = 800
MAX_HOLD_MS = 3000
_sending = threading.Lock()


def is_remote(executable):
    path = PureWindowsPath(executable.casefold())
    return (
        path.name == "remote.exe"
        and any(part in ("sony", "sony corporation") for part in path.parts)
        and any(s.replace(" ", "").startswith("imagingedge") for s in path.parts)
    )


def remote_windows():
    """Return verified Remote windows with their current process IDs and titles."""
    import pywintypes
    import win32api
    import win32gui
    import win32process

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    user = ct.WinDLL("user32")
    user.GetWindow.restype = wt.HWND
    matches = []
    other_remote = False
    blocked = False

    def inspect(hwnd, _):
        nonlocal other_remote, blocked
        try:
            if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            handle = win32api.OpenProcess(0x1000, False, pid)
            try:
                length = wt.DWORD(4096)
                buf = ct.create_unicode_buffer(length.value)
                if not kernel.QueryFullProcessImageNameW(
                    wt.HANDLE(int(handle)), 0, buf, ct.byref(length)
                ):
                    return
                if not is_remote(buf.value):
                    if PureWindowsPath(buf.value).name.casefold() == "remote.exe":
                        other_remote = True
                    return
            finally:
                handle.Close()
            if not win32gui.IsWindowEnabled(hwnd):
                blocked = True
                return
            if win32gui.GetClassName(hwnd) == "#32770":
                return
            # Some Remote builds use a hidden owner for the main window.
            # Keep the main client, ignoring floating tools and dialogs.
            owner = user.GetWindow(
                wt.HWND(hwnd), 4
            )  # GW_OWNER can legitimately return NULL.
            if owner and win32gui.IsWindowVisible(owner):
                return
            matches.append((hwnd, pid, win32gui.GetWindowText(hwnd)))
        except pywintypes.error:
            return

    win32gui.EnumWindows(inspect, None)
    if not matches:
        if blocked:
            raise ValueError(
                "Sony Remote is busy. Close its settings or camera selection dialog and retry."
            )
        if other_remote:
            raise ValueError(
                "Remote.exe found outside the recognized Sony Imaging Edge folder. Check the installation path."
            )
        raise ValueError(
            "Sony Remote window not detected. Connect the camera in Remote, restore the window and run both apps normally."
        )
    return matches


def remote_window(target=None):
    matches = remote_windows()
    if target is not None:
        for hwnd, pid, _ in matches:
            if (hwnd, pid) == target:
                return hwnd
        raise ValueError(
            "The selected Sony Remote window closed or changed. Choose Camera and reconnect."
        )
    if len(matches) > 1:
        raise ValueError(
            f"Found {len(matches)} Sony Remote windows. Select one in Camera or leave only one open."
        )
    return matches[0][0]


def show_sony(target=None):
    """Explicit operator fallback. Leave the current feed state alone."""
    import win32gui

    hwnd = remote_window(target)
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, 9)
    win32gui.SetForegroundWindow(hwnd)


def pin_station(hwnd, enabled):
    """Change only our station's z-order. Keep its HWND and keyboard focus intact."""
    import win32con
    import win32gui

    if not hwnd:
        raise ValueError("The station window is not open.")
    win32gui.SetWindowPos(
        hwnd,
        win32con.HWND_TOPMOST if enabled else win32con.HWND_NOTOPMOST,
        0,
        0,
        0,
        0,
        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
    )


class _Key(ct.Structure):
    _fields_ = [
        ("vk", wt.WORD),
        ("scan", wt.WORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("extra", ct.c_size_t),
    ]


class _Mouse(ct.Structure):
    _fields_ = [
        ("x", wt.LONG),
        ("y", wt.LONG),
        ("data", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("extra", ct.c_size_t),
    ]


class _InputData(ct.Union):
    _fields_ = [("key", _Key), ("mouse", _Mouse)]


class _Input(ct.Structure):
    _fields_ = [("kind", wt.DWORD), ("data", _InputData)]


def shortcut_inputs(command):
    keys = {"photo": [0x31], "live": [0x11, 0x4C]}[command]
    result = (_Input * (2 * len(keys)))()
    for index, key in enumerate(keys + list(reversed(keys))):
        result[index].kind = 1
        result[index].data.key = _Key(key, 0, 0 if index < len(keys) else 2, 0, 0)
    return result


def _hold_photo(user, inputs, hold_ms, focused, cancelled):
    """One down and one up. Even a lost window must not leave 1 held."""
    if user.SendInput(1, ct.byref(inputs[0]), ct.sizeof(_Input)) != 1:
        raise RuntimeError("Windows declined the shutter key. Check Remote.")
    try:
        end = time.monotonic() + hold_ms / 1000
        while not cancelled():
            remaining = end - time.monotonic()
            if remaining <= 0 or not focused():
                break
            time.sleep(min(0.025, remaining))
    finally:
        if user.SendInput(1, ct.byref(inputs[1]), ct.sizeof(_Input)) != 1:
            raise RuntimeError(
                "Windows could not release 1. Check the keyboard and camera state before continuing."
            )


def send_shortcut(
    command, owner, *, hold_ms=DEFAULT_HOLD_MS, cancelled=lambda: False, selection=None
):
    """Reject overlapping commands instead of queuing a second exposure."""
    if type(hold_ms) is not int or not 0 <= hold_ms <= MAX_HOLD_MS:
        raise ValueError("Shutter hold must be between 0 and 3000 ms.")
    if not _sending.acquire(blocking=False):
        raise RuntimeError("Wait for the current Sony command to finish.")
    try:
        if not cancelled():
            _send(command, owner, hold_ms, cancelled, selection)
    finally:
        _sending.release()


def _send(command, owner, hold_ms, cancelled, selection):
    import win32api
    import win32gui

    inputs = shortcut_inputs(command)
    target = remote_window(selection)
    user = ct.WinDLL("user32", use_last_error=True)
    if not owner or win32gui.GetForegroundWindow() != owner:
        raise RuntimeError("Keep FocalCircuit active and try the shortcut again.")
    # A custom hotkey may still have Control or Shift pressed.
    modifiers = (0x10, 0x11, 0x12, 0x5B, 0x5C, 0x31)
    for _ in range(25):
        if not any(win32api.GetAsyncKeyState(k) & 0x8000 for k in modifiers):
            break
        time.sleep(0.02)
    else:
        raise RuntimeError(
            "Release 1 and modifier keys before using the Sony shortcut."
        )
    if cancelled():
        return
    if win32gui.GetForegroundWindow() != owner:
        raise RuntimeError("Focus changed. No command sent.")
    try:
        if win32gui.IsIconic(target):
            win32gui.ShowWindow(target, 9)
        win32gui.SetForegroundWindow(target)
        time.sleep(0.08)
        if (
            remote_window(selection) != target
            or win32gui.GetForegroundWindow() != target
        ):
            raise RuntimeError(
                "Cannot activate Sony Remote. Use the camera shutter or Remote directly."
            )
        if cancelled():
            return
        if command == "photo" and hold_ms:
            _hold_photo(
                user,
                inputs,
                hold_ms,
                lambda: win32gui.GetForegroundWindow() == target,
                cancelled,
            )
        elif user.SendInput(len(inputs), inputs, ct.sizeof(_Input)) != len(inputs):
            raise RuntimeError(
                "Windows did not accept the Sony shortcut. Check Remote before retrying."
            )
        time.sleep(0.14)
    finally:
        if win32gui.GetForegroundWindow() == target and win32gui.IsWindow(owner):
            try:
                win32gui.SetForegroundWindow(owner)
            except Exception:
                # A completed shortcut must not be treated as a failed exposure
                # merely because Windows refused to hand focus back.
                pass


class _Rect(ct.Structure):
    _fields_ = [(field, ct.c_int32) for field in ("left", "top", "right", "bottom")]


class _Properties(ct.Structure):
    # dwmapi.h includes pshpack1.h. BOOLs must start at bytes 37 and 41.
    _pack_ = 1
    _fields_ = [
        ("flags", ct.c_uint32),
        ("dest", _Rect),
        ("source", _Rect),
        ("opacity", ct.c_uint8),
        ("visible", ct.c_int32),
        ("client", ct.c_int32),
    ]


def fit_rect(left, top, width, height, source_w, source_h, scale):
    if min(width, height, source_w, source_h) <= 0:
        raise ValueError("Restore Sony Remote and enable live view with Ctrl+L.")
    ratio = min(width / source_w, height / source_h)
    w, h = source_w * ratio, source_h * ratio
    x, y = left + (width - w) / 2, top + (height - h) / 2
    return tuple(round(v * scale) for v in (x, y, x + w, y + h))


class Mirror:
    """A DWM thumbnail displays just Remote's window in the local dialog."""

    def __init__(self, destination, selection=None):
        import win32gui

        self.source = remote_window(selection)
        self.gui = win32gui
        self.api = ct.WinDLL("dwmapi")
        self.handle = wt.HANDLE()
        result = self.api.DwmRegisterThumbnail(
            wt.HWND(destination), wt.HWND(self.source), ct.byref(self.handle)
        )
        if result != 0 or not self.handle.value:
            raise RuntimeError(
                f"Windows thumbnail registration failed (0x{result & 0xFFFFFFFF:08X})."
            )

    def update(self, rect, scale):
        if not self.gui.IsWindow(self.source) or self.gui.IsIconic(self.source):
            raise RuntimeError(
                "Keep Sony Remote open and restored, then reopen Live view."
            )
        _, _, sw, sh = self.gui.GetClientRect(self.source)
        props = _Properties()
        props.flags = 1 | 4 | 8 | 16
        props.dest = _Rect(*fit_rect(*rect, sw, sh, scale))
        props.opacity = 255
        props.visible = props.client = 1
        result = self.api.DwmUpdateThumbnailProperties(self.handle, ct.byref(props))
        if result != 0:
            raise RuntimeError(
                f"Windows thumbnail update failed (0x{result & 0xFFFFFFFF:08X})."
            )

    def close(self):
        if self.handle.value:
            self.api.DwmUnregisterThumbnail(self.handle)
            self.handle = wt.HANDLE()


class WindowFrames:
    """Read only the verified Remote HWND. Keep at most one live BGRA frame."""

    def __init__(self, selection=None):
        import win32gui

        self.selection = selection
        self.source = remote_window(selection)
        if not self.source or win32gui.IsIconic(self.source):
            raise RuntimeError("Restore Sony Remote and leave its window open.")
        self.gui = win32gui
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.latest = None
        self.error = ""
        self.last = time.monotonic()
        self.count = 0
        self.worker = threading.Thread(
            target=self._run, daemon=True, name="SonyPreview"
        )
        self.worker.start()

    def _run(self):
        control = None
        try:
            from windows_capture import WindowsCapture

            if self.stop.is_set():
                return
            if not self.source or remote_window(self.selection) != self.source:
                raise RuntimeError(
                    "Sony Remote changed windows. Reconnect the preview."
                )
            # An omitted HWND would default to a monitor. Never allow that path.
            capture = WindowsCapture(window_hwnd=self.source, cursor_capture=None)
            capture.frame_handler = self._frame
            capture.closed_handler = self._closed
            if self.stop.is_set():
                return
            control = capture.start_free_threaded()
            while not self.stop.wait(0.12):
                if control.is_finished():
                    self._closed()
                    break
        except Exception as exc:
            self.error = "Window capture unavailable • " + str(exc)[:180]
        finally:
            if control is not None:
                try:
                    control.stop()
                except Exception:
                    # Windows may already have destroyed the source.
                    pass

    def _closed(self):
        if not self.stop.is_set():
            self.error = "Windows stopped the Sony preview. Check Remote and reconnect."

    def _frame(self, frame, _control):
        now = time.monotonic()
        if self.stop.is_set() or (self.count and now - self.last < 1 / 18):
            return
        try:
            pixels = frame.frame_buffer
            height, width, channels = pixels.shape
            if channels != 4 or not width or not height:
                return
            if max(height, width) > 1440:
                import cv2

                ratio = 1440 / max(height, width)
                width, height = (
                    max(1, round(width * ratio)),
                    max(1, round(height * ratio)),
                )
                pixels = cv2.resize(pixels, (width, height))
            # Copy before the native callback returns, including padded rows.
            raw = pixels.tobytes()
            with self.lock:
                if self.stop.is_set():
                    return
                self.count += 1
                self.last = now
                self.latest = (raw, width, height, self.count)
        except Exception as exc:
            self.error = "Cannot read the Sony preview frame • " + str(exc)[:140]

    def poll(self):
        if self.error:
            raise RuntimeError(self.error)
        if not self.gui.IsWindow(self.source) or self.gui.IsIconic(self.source):
            raise RuntimeError("Restore Sony Remote, then reconnect the preview.")
        with self.lock:
            if time.monotonic() - self.last > 5:
                raise RuntimeError(
                    "No new Windows frames for five seconds. Confirm the live picture is moving in Remote."
                )
            value, self.latest = self.latest, None
            return value

    def close(self):
        self.stop.set()
        with self.lock:
            self.latest = None
