"""AlphaWire adapter. Only the camera subprocess opens a device."""

import hashlib
import io
import re
import time
from pathlib import Path

from PIL import Image

FIELDS = {
    "ISO": "ISO",
    "F_NUMBER": "Aperture",
    "SHUTTER_SPEED": "Shutter",
    "WHITE_BALANCE": "White balance",
    "FOCUS_MODE": "Focus",
    "CAPTURE_MODE": "Drive",
    "IMAGE_SAVE_DESTINATION": "Save to",
    "IMAGE_FILE_FORMAT": "Format",
    "BATTERY_LEVEL": "Battery",
    "PC_SAVE_IMAGE": "PC transfer",
}
USB_MODELS = {
    0x0A6A: "ILCE-7M2",
    0x0C34: "ILCE-7M3",
    0x096F: "ILCE-7M3",
    0x0CCC: "ILCE-7RM4",
    0x0D9F: "ILCE-7RM4A",
}


class NotFound(RuntimeError):
    """No usable local camera yet. USB enumeration may still be settling."""


def reported_model(device):
    match = re.search(r"\bILCE-[A-Z0-9]+\b", (device.product or "").upper())
    return match.group() if match else ""


def generic_remote(device):
    return (device.product or "").strip().casefold() == "sony remote control camera"


def select_device(devices, windows=None):
    """Require a single supported USB body, corroborating incomplete WIA IDs."""
    attached = [USB_MODELS[pid] for pid, _ in windows or () if pid in USB_MODELS]
    candidates = []
    other = []
    for device in devices:
        if device.ip_address or device.usb_vid not in (0, 0x054C):
            continue
        name = reported_model(device)
        model = USB_MODELS.get(device.usb_pid)
        if device.usb_vid == 0x054C and model:
            if name and name != model:
                raise RuntimeError(
                    f"USB ID points to {model}, but the camera name differs. No camera opened."
                )
            candidates.append((device, model))
        elif (not device.usb_pid or model) and len(attached) == 1:
            # WIA can return a camera name without a parseable USB path.
            # Never infer a body from the Windows inventory alone.
            generic = generic_remote(device)
            if (name == attached[0] or generic) and (not model or model == attached[0]):
                candidates.append((device, attached[0]))
            elif name and name in USB_MODELS.values():
                raise RuntimeError(
                    "Windows and the camera name disagree. Reconnect only one Sony."
                )
        elif device.usb_vid == 0x054C and device.usb_pid:
            other.append(f"054C:{device.usb_pid:04X}")
    if len(candidates) > 1 or len(attached) > 1:
        raise RuntimeError(
            "Multiple Sony camera entries. Disconnect extra bodies and reconnect one camera."
        )
    if candidates:
        if attached and candidates[0][1] != attached[0]:
            raise RuntimeError(
                "Windows and the USB camera disagree. Unplug and reconnect one Sony."
            )
        return candidates[0]
    if attached:
        raise NotFound(
            f"Windows sees {attached[0]}, but Direct USB cannot access it. Copy the USB report or use the Imaging Edge bridge."
        )
    if other or windows:
        ids = other or [f"054C:{pid:04X}" for pid, _ in windows]
        raise NotFound(
            "Sony USB "
            + ", ".join(ids[:3])
            + " has no supported PC Remote match. Check PC Remote → On and connection method → USB."
        )
    raise NotFound(
        "No Sony USB camera found. Check PC Remote → On and connection method → USB. Reconnect the cable. Copy the USB report."
    )


def _inventory(devices, windows):
    """Rebuild selection keys from the current snapshot, never a list index."""
    attached = [USB_MODELS[p] for p, _ in windows or () if p in USB_MODELS]
    candidates = []
    rows = []
    for device in devices:
        if device.ip_address or device.usb_vid not in (0, 0x054C):
            continue
        pid = device.usb_pid
        if device.usb_vid != 0x054C and not (
            generic_remote(device) or reported_model(device) in USB_MODELS.values()
        ):
            continue
        # Full USB identities can be checked individually. Incomplete WIA
        # entries still require a single corroborating Windows device.
        known = USB_MODELS.get(pid) if device.usb_vid == 0x054C else None
        if known and attached and known not in attached:
            rows.append((known + " • Windows ID mismatch", None, None))
            continue
        try:
            _, model = select_device([device], None if known else windows)
        except RuntimeError:
            rows.append((f"Sony USB {pid:04X} • Unverified ID or mode", None, None))
            continue
        serial = (getattr(device, "serial", "") or "").strip()
        token = hashlib.sha256(serial.encode()).hexdigest() if serial else ""
        candidates.append(((model, token), device))
    for key, device in candidates:
        model, token = key
        same = [k for k, _ in candidates if k[0] == model]
        if same.count(key) > 1 or (
            max(len(same), attached.count(model)) > 1
            and (any(not k[1] for k in same) or attached.count(model) > len(same))
        ):
            rows.append((model + " • Ambiguous ID, attach one body", None, None))
            continue
        label = (
            model
            + "   •   USB"
            + ("   •   " + token[:8].upper() if token else "   •   Model only")
        )
        rows.append((label, key, device))
    for pid, service in windows or ():
        model = USB_MODELS.get(pid)
        if model and not any(k[0] == model for k, _ in candidates):
            rows.append((f"{model} • Windows only ({service})", None, None))
        elif not model and not any(
            d.usb_pid == pid and not d.ip_address for d in devices
        ):
            rows.append((f"Sony USB {pid:04X} • Unsupported or wrong mode", None, None))
    return rows


def camera_rows(devices, windows):
    return [(label, key) for label, key, _ in _inventory(devices, windows)]


def resolve_camera(devices, windows, selection):
    for _, key, device in _inventory(devices, windows):
        if key is not None and key == selection:
            return device, key[0]
    raise RuntimeError(
        "Selected camera missing, changed or ambiguous. Scan for cameras again."
    )


EDITABLE = {"ISO", "F_NUMBER", "SHUTTER_SPEED", "WHITE_BALANCE", "FOCUS_MODE"}


class Rejected(Exception):
    """The operator can correct this without reconnecting."""


def check(result):
    if not result:
        raise RuntimeError(f"USB operation failed ({result!r}). Check the camera.")


class SonyUSB:
    def __init__(self, report=None, selection=None):
        self.selection = selection
        self.devices = None
        self.report = report
        self.usb_library = None
        self.backends = set()
        self.issues = set()

    def _log(self, level, message):
        # Never store raw device strings, serials, network addresses or paths.
        for name in ("WIA", "libusbk"):
            if f"Checking backend '{name}'" in message:
                self.backends.add(name)
        for marker, reason in (
            ("Failed to create WIA Device Manager", "WIA unavailable"),
            ("Failed to initialize COM", "WIA initialization failed"),
            ("Failed to load libusbk.dll", "libusbK unavailable"),
            ("Failed to get proc address", "incompatible libusbK"),
            ("Failed to open device", "USB access failed"),
            ("Error getting", "USB descriptor error"),
            ("Failed to enumerate USB devices", "USB enumeration failed"),
        ):
            if marker in message:
                self.issues.add(reason)

    def _summary(self, windows, devices, source, attempt, stage=""):
        if not self.report:
            return
        pnp = (
            "unavailable"
            if windows is None
            else ", ".join(
                f"054C:{pid:04X} {USB_MODELS.get(pid, 'other')} ({service})"
                for pid, service in windows
            )
        )
        seen = []
        for item in devices:
            model = reported_model(item)
            if item.ip_address or not (
                item.usb_vid == 0x054C
                or model in USB_MODELS.values()
                or (not item.usb_vid and generic_remote(item))
            ):
                continue
            label = model if model in USB_MODELS.values() else "unidentified"
            if generic_remote(item):
                label = "Sony Remote Control Camera"
            seen.append(f"{item.usb_vid:04X}:{item.usb_pid:04X} {label}")
        self.report(
            "\n".join(
                (
                    f"Connection stage: {stage or 'USB discovery'}",
                    f"Windows Sony USB devices: {pnp or 'none'}",
                    f"Direct USB scan {attempt}: {', '.join(seen) or 'no matching camera'}",
                    f"Available interfaces: {', '.join(sorted(self.backends)) or 'none reported'}",
                    f"libusbK library: {source}",
                    f"Driver notes: {', '.join(sorted(self.issues)) or 'none'}",
                )
            )
        )

    def scan(self):
        return self.open(scan_only=True)

    def open(self, *, scan_only=False):
        try:
            import awire
        except ImportError as exc:
            raise RuntimeError("Cannot load AlphaWire. Run Setup.cmd again.") from exc
        import usb_windows

        self.wire = awire
        self.usb_library, source = usb_windows.preload()
        awire.log_set_func(self._log)
        awire.log_set_level(awire.AwLogLevel.INFO)
        self.devices = awire.AwDeviceList()
        if not self.devices.open():
            windows = usb_windows.present_sony()
            self._summary(windows, [], source, 0, "No USB interface")
            if scan_only and windows:
                return camera_rows([], windows)
            raise RuntimeError("No camera interface available. Copy the USB report.")
        # Windows can take a moment to expose a PTP interface after Remote
        # closes. Retry enumeration only, never a session, transfer or shutter.
        for attempt in range(1, 5):
            if not self.devices.refresh():
                windows = usb_windows.present_sony()
                self._summary(windows, [], source, attempt, "USB scan failed")
                if scan_only and windows:
                    return camera_rows([], windows)
                raise RuntimeError("Direct USB scan failed. Copy the USB report.")
            snapshot = list(self.devices)
            windows = usb_windows.present_sony()
            self._summary(windows, snapshot, source, attempt)
            if scan_only:
                rows = camera_rows(snapshot, windows)
                if any(key for _, key in rows) or attempt == 4:
                    return rows
                time.sleep(0.65)
                continue
            if self.selection is not None:
                info, model = resolve_camera(snapshot, windows, self.selection)
                self._summary(windows, snapshot, source, attempt, "Opening " + model)
                break
            try:
                info, model = select_device(snapshot, windows)
                break
            except NotFound:
                if attempt == 4:
                    raise
                time.sleep(0.65)
        awire.log_set_level(awire.AwLogLevel.WARNING)
        device, result = self.devices.open_device(info)
        if not result or device is None:
            self._summary(windows, snapshot, source, attempt, "Device open failed")
            raise RuntimeError(
                f"Detected {model} but Windows could not open it ({result!r}). Close tether apps and reconnect the USB cable."
            )
        self.model = model
        self._summary(windows, snapshot, source, attempt, "Opening PC Remote session")
        self.control = device.open_control()
        result = self.control.connect()
        if not result:
            self._summary(
                windows, snapshot, source, attempt, "PC Remote negotiation failed"
            )
            raise RuntimeError(
                f"Opened {model} but PC Remote negotiation failed ({result!r}). Reconnect in USB PC Remote mode."
            )
        self._summary(windows, snapshot, source, attempt, "Reading camera settings")
        self.control.wait_for_writable()
        result = self.control.refresh_properties()
        if not result:
            self._summary(
                windows, snapshot, source, attempt, "Camera settings read failed"
            )
            raise RuntimeError(
                f"Connected to {model} but could not read settings ({result!r})."
            )
        self._summary(windows, snapshot, source, attempt, "Camera settings read")
        return model + "   /   " + self.control.get_protocol_version().name

    def close(self):
        if self.devices is not None:
            self.devices.close()
            self.devices = None

    def prop(self, name):
        return self.control.get_property_by_code(self.wire.AwPropertyCode[name])

    def raw(self, name):
        prop = self.prop(name)
        return prop.get_raw_value() if prop is not None else None

    def settings(self):
        check(self.control.refresh_properties())
        values = {}
        for name in FIELDS:
            prop = self.prop(name)
            if prop is None:
                continue
            value = prop.get_raw_value()
            label = prop.get_value_as_str() or str(prop.get_value())
            choices = []
            if name in EDITABLE and prop.is_writable():
                for number, text in prop.get_enums():
                    if isinstance(number, int):
                        choices.append((int(number), text or str(number)))
            values[name] = (
                str(label),
                int(value) if isinstance(value, int) else None,
                choices,
            )
        return values

    def change(self, name, value):
        choices = self.settings().get(name, (None, None, []))[2]
        if name not in EDITABLE or value not in dict(choices):
            raise Rejected("Setting unavailable. Check camera mode and refresh.")
        check(self.prop(name).set_value(value))
        for _ in range(12):
            time.sleep(0.06)
            check(self.control.refresh_properties())
            if self.raw(name) == value:
                return
        raise Rejected("Change unconfirmed. Verify the setting on the camera.")

    def pending(self):
        check(self.control.refresh_properties())
        count = self.raw("PENDING_FILES")
        if count is None:
            raise RuntimeError("Camera does not report file transfers.")
        return count & 0x7FFF

    def download(self):
        # Recheck just before reading. On V2 AlphaWire waits for OBJECT_ADDED.
        if not self.pending():
            raise RuntimeError("File count changed. Check pending transfers.")
        image = self.control.download_image()
        if image is None:
            raise RuntimeError("Download unconfirmed. Check the card and camera inbox.")
        return image.filename, image.data

    def preview(self):
        data = self.control.get_live_view_image()
        return bytes(data) if data else None

    def shoot(self, stop, deadline):
        control, wire = self.control, self.wire
        check(control.refresh_properties())
        if self.raw("IMAGE_SAVE_DESTINATION") == 0x10:
            raise Rejected("Select PC or PC+Camera on the camera.")
        if self.raw("CAPTURE_MODE") != wire.AwCaptureMode.NORMAL:
            raise Rejected("Set Single Shooting. Drive must be readable.")
        if self.pending() or stop.is_set() or time.monotonic() >= deadline:
            raise Rejected("Camera busy. Check transfers before taking a photo.")
        half = wire.AwControlCode.SHUTTER_HALF_PRESS
        full = wire.AwControlCode.SHUTTER
        try:
            check(control.set_control_toggle(half, True))
            if self.raw("FOCUS_MODE") != wire.AwFocusMode.MANUAL:
                until = time.monotonic() + 2.5
                af = wire.AwAutoFocusStatus
                while time.monotonic() < until and not stop.wait(0.06):
                    check(control.refresh_properties())
                    state = self.raw("AUTO_FOCUS_STATUS")
                    if state in (af.AFS_LOCKED, af.AFC_FOCUSED):
                        break
                    if state in (af.AFS_FAILED, af.AFC_FAILED, None):
                        raise Rejected("Focus unconfirmed. Try the physical shutter.")
                else:
                    raise Rejected("Focus timed out or stopped. No full press.")
            if (
                time.monotonic() >= deadline
                or stop.is_set()
                or self.pending()
                or self.raw("CAPTURE_MODE") != wire.AwCaptureMode.NORMAL
                or stop.is_set()
                or time.monotonic() >= deadline
            ):
                raise Rejected("Shot canceled. Check the last transfer.")
            try:
                check(control.set_control_toggle(full, True))
                stop.wait(0.08)
            finally:
                check(control.set_control_toggle(full, False))
        finally:
            check(control.set_control_toggle(half, False))


class Simulator:
    """Runs the real IPC and transfer paths with the packaged station artwork."""

    model = "SIM"

    def __init__(self):
        self.files = []
        self.count = 0
        self.values = {
            "ISO": ["100", "200", "400", "800"],
            "F_NUMBER": ["f/2.8", "f/4", "f/5.6", "f/8"],
            "SHUTTER_SPEED": ["1/125", "1/160", "1/200", "1/250"],
            "WHITE_BALANCE": ["Auto", "Daylight", "Flash"],
            "FOCUS_MODE": ["AF-S", "MF"],
        }
        self.selected = dict.fromkeys(self.values, 0)

    def open(self):
        with Image.open(
            Path(__file__).parent / "docs/brand/event-station-hero.webp"
        ) as photo:
            self.base = photo.convert("RGB")
        return "Simulator   /   Local proof only"

    def close(self):
        self.base.close()

    def settings(self):
        result = {
            name: (
                choices[self.selected[name]],
                self.selected[name],
                list(enumerate(choices)),
            )
            for name, choices in self.values.items()
        }
        for name, value in zip(
            list(FIELDS)[5:], ("Single", "Local", "JPEG", "100%", "JPEG")
        ):
            result[name] = (value, None, [])
        return result

    def change(self, name, value):
        if value not in dict(self.settings()[name][2]):
            raise Rejected("Unknown simulated setting")
        self.selected[name] = value

    def render(self, text):
        from PIL import ImageDraw

        frame = self.base.copy()
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, frame.width, 52), fill="#162650")
        draw.text((18, 12), "SIMULATOR    /    " + text, fill="white", font_size=22)
        buf = io.BytesIO()
        frame.save(buf, "JPEG", quality=92)
        return buf.getvalue()

    def preview(self):
        return self.render(time.strftime("%H:%M:%S") + "   LIVE")

    def shoot(self, stop, deadline):
        if stop.is_set() or time.monotonic() >= deadline:
            raise Rejected("Canceled.")
        self.count += 1
        self.files.append(
            (
                f"SIM{self.count:04}.JPG",
                self.render(
                    f"Shot {self.count}    ISO {self.values['ISO'][self.selected['ISO']]}"
                ),
            )
        )

    def pending(self):
        return len(self.files)

    def download(self):
        return self.files.pop(0)
