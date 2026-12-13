"""Windows bridge for the installed Imaging Edge Remote application.

Only the user-selected shutter or live-view shortcut may be sent. No general
keyboard commands, no desktop recording and no automatic shutter retries.
"""

import ctypes as ct
import re
import sys
import threading
import time
from collections import Counter
from ctypes import wintypes as wt
from pathlib import PureWindowsPath

DEFAULT_HOLD_MS = 800
MAX_HOLD_MS = 3000
_sending = threading.Lock()


def _imaging_edge_path(path):
    folders = [part.replace(" ", "") for part in path.parts[:-1]]
    vendor = any(part in ("sony", "sonycorporation") for part in folders)
    return (vendor and any(part.startswith("imagingedge") for part in folders)) or any(
        part in ("sonyimagingedge", "sonyimagingedgedesktop") for part in folders
    )


def is_remote(executable):
    path = PureWindowsPath(executable.casefold())
    return path.name == "remote.exe" and _imaging_edge_path(path)


def window_kind(
    title, *, enabled=True, tool=False, owned=False, dialog=False, frame=False
):
    """Called only for visible windows of a recognized Sony executable."""
    if not enabled:
        return "disabled"
    if tool:
        return "tool"
    caption = title.strip().casefold()
    if re.search(
        r"\b(settings?|preferences|options|about|properties|connection list|"
        r"camera selection|device selection|select (?:a |the )?(?:camera|device)|"
        r"warning|error|confirmation|please wait)\b",
        caption,
    ):
        return "prompt"
    # Custom chrome can omit the native caption. Require main-window
    # style evidence before accepting an untitled or dialog-style window.
    camera = bool(re.search(r"\b(?:ilce|ilme|dsc)-[a-z0-9]+\b", caption))
    main = caption in (
        "",
        "remote",
        "imaging edge remote",
        "imaging edge desktop remote",
    )
    if owned and not (frame and camera):
        return "owned"
    if dialog and not (frame and (main or camera)):
        return "dialog"
    if not caption and not frame:
        return "untitled helper"
    return "ready"


class RemoteScan:
    def __init__(self):
        self.matches = []
        self.counts = Counter()

    def problem(self, processes):
        c = self.counts
        if c["disabled"]:
            return "Sony Remote is busy. Close settings or the camera picker, then Refresh."
        if any(c[k] for k in ("dialog", "prompt", "tool", "owned", "untitled helper")):
            return (
                "Sony Remote is running. No shooting window identified. Close dialogs, "
                "maximize the camera view and Refresh. If still missing, copy the Remote report."
            )
        if c["hidden"]:
            return "Sony Remote is hidden. Restore its shooting window and Refresh."
        if c["other path"]:
            return "Remote.exe is outside the recognized Sony Imaging Edge folders. Copy the Remote report or use folder only."
        if processes:
            return "Windows sees Remote.exe but its window could not be verified. Run both apps normally in the same Windows session and Refresh."
        if c["other Imaging Edge app"]:
            return "Imaging Edge is open. Launch Remote, connect the camera and Refresh. Viewer and Edit cannot control it."
        return "No Sony Remote shooting window found. Open Remote on this desktop and Refresh, or use folder only."

    def report(self, processes):
        # Deliberately omit captions, executable paths, IDs and the JPEG destination.
        count = "unknown" if processes is None else processes
        lines = [
            f"Remote.exe processes (all paths) = {count}",
            f"Recognized shooting windows = {len(self.matches)}",
        ]
        lines.extend(
            f"{key} = {value}" for key, value in sorted(self.counts.items()) if value
        )
        return "\n".join(lines)


def _remote_count():
    """Count Remote.exe even when opening a process for its path was denied."""
    if sys.platform != "win32":
        return None

    class Entry(ct.Structure):
        _fields_ = [
            ("size", wt.DWORD),
            ("usage", wt.DWORD),
            ("pid", wt.DWORD),
            ("heap", ct.c_size_t),
            ("module", wt.DWORD),
            ("threads", wt.DWORD),
            ("parent", wt.DWORD),
            ("priority", wt.LONG),
            ("flags", wt.DWORD),
            ("exe", wt.WCHAR * 260),
        ]

    kernel = ct.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, wt.HANDLE(-1).value):
        return None
    handle = wt.HANDLE(snapshot)
    try:
        item = Entry()
        item.size = ct.sizeof(item)
        if not kernel.Process32FirstW(handle, ct.byref(item)):
            return None
        count = 0
        while True:
            count += item.exe.casefold() == "remote.exe"
            if not kernel.Process32NextW(handle, ct.byref(item)):
                return count
    finally:
        kernel.CloseHandle(handle)


def _scan_remote():
    import pywintypes
    import win32api
    import win32con
    import win32gui
    import win32process

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    user = ct.WinDLL("user32")
    user.GetWindow.restype = wt.HWND
    user.GetMenu.restype = wt.HANDLE
    scan = RemoteScan()
    # Cache process lookups only for this enumeration. Every command rechecks
    # the selected PID and HWND before using the window.
    paths = {}

    def executable(pid):
        try:
            handle = win32api.OpenProcess(0x1000, False, pid)
        except pywintypes.error:
            return ""
        try:
            length = wt.DWORD(32768)
            buf = ct.create_unicode_buffer(length.value)
            if not kernel.QueryFullProcessImageNameW(
                wt.HANDLE(int(handle)), 0, buf, ct.byref(length)
            ):
                return ""
            path = buf.value
            if "~" in path and PureWindowsPath(path).name.casefold() == "remote.exe":
                try:
                    path = win32api.GetLongPathName(path)
                except (AttributeError, pywintypes.error):
                    return buf.value
            return path
        finally:
            handle.Close()

    def inspect(hwnd, _):
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid not in paths:
                paths[pid] = executable(pid)
            path = paths[pid]
            if not path:
                return
            if not is_remote(path):
                other = PureWindowsPath(path.casefold())
                if other.name == "remote.exe":
                    scan.counts["other path"] += 1
                elif _imaging_edge_path(other) and win32gui.IsWindowVisible(hwnd):
                    scan.counts["other Imaging Edge app"] += 1
                return
            if not win32gui.IsWindowVisible(hwnd):
                scan.counts["hidden"] += 1
                return
            title = win32gui.GetWindowText(hwnd)
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            extended = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            owner = user.GetWindow(wt.HWND(hwnd), win32con.GW_OWNER)
            owned = bool(owner and win32gui.IsWindowVisible(owner))
            # Some custom frames only expose the maximized state. The native
            # menu bar is another signal on a resizable Win32 main window.
            frame = bool(
                style & win32con.WS_MAXIMIZE
                or (
                    style & win32con.WS_THICKFRAME
                    and (style & win32con.WS_MAXIMIZEBOX or user.GetMenu(wt.HWND(hwnd)))
                )
            )
            dialog = win32gui.GetClassName(hwnd) == "#32770"
            if owned and (
                not win32gui.IsWindowEnabled(owner)
                or win32process.GetWindowThreadProcessId(owner)[1] != pid
            ):
                scan.counts["owned"] += 1
                return
            kind = window_kind(
                title,
                enabled=bool(win32gui.IsWindowEnabled(hwnd)),
                tool=bool(extended & (win32con.WS_EX_TOOLWINDOW | 0x08000000)),
                owned=owned,
                dialog=dialog,
                frame=frame,
            )
            for flag, present in (
                ("blank caption", not title.strip()),
                ("main frame", frame),
                ("dialog class", dialog),
                ("visible owner", owned),
            ):
                if present:
                    scan.counts[flag] += 1
            if kind == "ready":
                scan.matches.append(
                    (hwnd, pid, title.strip() or "Sony Remote • untitled")
                )
            else:
                scan.counts[kind] += 1
        except pywintypes.error:
            # Windows may close any enumerated HWND or decline a path query.
            return

    try:
        win32gui.EnumWindows(inspect, None)
    except pywintypes.error as exc:
        raise OSError(
            "Windows could not list camera windows. Refresh or use folder only."
        ) from exc
    return scan


def remote_report():
    """Collect a fresh local summary. Never copy system exception text."""
    try:
        return _scan_remote().report(_remote_count())
    except (ImportError, OSError, RuntimeError, AttributeError):
        return "Windows Remote scan unavailable. Check the Windows installation."


def remote_windows():
    """Return verified Remote windows with their current process IDs and titles."""
    if sys.platform != "win32":
        raise ValueError(
            "Imaging Edge controls require Windows. Use folder only for JPEGs."
        )
    scan = _scan_remote()
    if not scan.matches:
        raise ValueError(scan.problem(_remote_count()))
    return scan.matches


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
