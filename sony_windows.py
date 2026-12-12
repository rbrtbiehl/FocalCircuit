"""Windows bridge for the installed Imaging Edge Remote application.

Only the user-selected shutter or live-view shortcut may be sent. No general
keyboard commands, no desktop recording and no automatic shutter retries.
"""

import ctypes as ct
import time
from ctypes import wintypes as wt
from pathlib import PureWindowsPath


def is_remote(executable):
    path = PureWindowsPath(executable.casefold())
    return (
        path.name == "remote.exe"
        and "sony" in path.parts
        and any(s.replace(" ", "").startswith("imagingedge") for s in path.parts)
    )


def remote_window():
    import pywintypes
    import win32api
    import win32gui
    import win32process

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    matches = []

    def inspect(hwnd, _):
        try:
            if (
                not win32gui.IsWindowVisible(hwnd)
                or not win32gui.IsWindowEnabled(hwnd)
                or not win32gui.GetWindowText(hwnd)
                or win32gui.GetWindow(hwnd, 4)
            ):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            handle = win32api.OpenProcess(0x1000, False, pid)
            try:
                length = wt.DWORD(4096)
                buf = ct.create_unicode_buffer(length.value)
                if kernel.QueryFullProcessImageNameW(
                    wt.HANDLE(int(handle)), 0, buf, ct.byref(length)
                ) and is_remote(buf.value):
                    matches.append(hwnd)
            finally:
                handle.Close()
        except pywintypes.error:
            return

    win32gui.EnumWindows(inspect, None)
    if len(matches) != 1:
        raise ValueError(
            "Open one Sony Imaging Edge Remote camera window and close its settings dialogs."
        )
    return matches[0]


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


def send_shortcut(command, owner):
    """Activate the verified Remote window, send once, then return to the operator."""
    import win32api
    import win32gui

    inputs = shortcut_inputs(command)
    target = remote_window()
    user = ct.WinDLL("user32", use_last_error=True)
    if not owner or win32gui.GetForegroundWindow() != owner:
        raise RuntimeError("Keep FocalCircuit active and try the shortcut again.")
    # A custom hotkey may still have Control or Shift pressed.
    modifiers = (0x10, 0x11, 0x12, 0x5B, 0x5C)
    for _ in range(25):
        if not any(win32api.GetAsyncKeyState(k) & 0x8000 for k in modifiers):
            break
        time.sleep(0.02)
    else:
        raise RuntimeError("Release modifier keys before using the Sony shortcut.")
    if win32gui.GetForegroundWindow() != owner:
        raise RuntimeError("Focus changed. No command sent.")
    try:
        if win32gui.IsIconic(target):
            win32gui.ShowWindow(target, 9)
        win32gui.SetForegroundWindow(target)
        time.sleep(0.08)
        if remote_window() != target or win32gui.GetForegroundWindow() != target:
            raise RuntimeError(
                "Cannot activate Sony Remote. Use the camera shutter or Remote directly."
            )
        if user.SendInput(len(inputs), inputs, ct.sizeof(_Input)) != len(inputs):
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


class _Properties(ct.Structure):
    _fields_ = [
        ("flags", wt.DWORD),
        ("dest", wt.RECT),
        ("source", wt.RECT),
        ("opacity", wt.BYTE),
        ("visible", wt.BOOL),
        ("client", wt.BOOL),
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

    def __init__(self, destination):
        import win32gui

        self.source = remote_window()
        self.gui = win32gui
        self.api = ct.WinDLL("dwmapi")
        self.handle = wt.HANDLE()
        if (
            self.api.DwmRegisterThumbnail(
                wt.HWND(destination), wt.HWND(self.source), ct.byref(self.handle)
            )
            != 0
        ):
            raise RuntimeError(
                "Windows preview unavailable. Open Live View in Sony Remote with Ctrl+L."
            )

    def update(self, rect, scale):
        if not self.gui.IsWindow(self.source) or self.gui.IsIconic(self.source):
            raise RuntimeError(
                "Keep Sony Remote open and restored, then reopen Live view."
            )
        _, _, sw, sh = self.gui.GetClientRect(self.source)
        props = _Properties()
        props.flags = 1 | 8 | 16
        props.dest = wt.RECT(*fit_rect(*rect, sw, sh, scale))
        props.visible = props.client = 1
        if self.api.DwmUpdateThumbnailProperties(self.handle, ct.byref(props)) != 0:
            raise RuntimeError("Cannot mirror Remote. Use Ctrl+L in Sony Remote.")

    def close(self):
        if self.handle.value:
            self.api.DwmUnregisterThumbnail(self.handle)
            self.handle = wt.HANDLE()
