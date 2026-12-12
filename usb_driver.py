"""AlphaWire adapter. Only the camera subprocess opens a device."""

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


def select_device(devices):
    local = [d for d in devices if not d.ip_address and d.usb_vid == 0x054C]
    if len(local) != 1 or local[0].usb_pid not in USB_MODELS:
        raise RuntimeError(
            "Need one recognized Sony in USB PC Remote mode. Check cable, driver and other tether apps."
        )
    info = local[0]
    model = USB_MODELS[info.usb_pid]
    reported = re.search(r"ILCE-[A-Z0-9]+", info.product.upper())
    if reported and reported.group() != model:
        raise RuntimeError("Camera name and USB ID disagree. Check the connected body.")
    return info, model


EDITABLE = {"ISO", "F_NUMBER", "SHUTTER_SPEED", "WHITE_BALANCE", "FOCUS_MODE"}


class Rejected(Exception):
    """The operator can correct this without reconnecting."""


def check(result):
    if not result:
        raise RuntimeError(f"USB operation failed ({result!r}). Check the camera.")


class SonyUSB:
    def __init__(self):
        self.devices = None

    def open(self):
        try:
            import awire
        except ImportError as exc:
            raise RuntimeError("Cannot load AlphaWire. Run Setup.cmd again.") from exc

        self.wire = awire
        awire.log_set_func(lambda *_: None)
        self.devices = awire.AwDeviceList()
        check(self.devices.open())
        check(self.devices.refresh())
        # USB discovery is synchronous. Do not poll AlphaWire's network results.
        info, model = select_device(self.devices)
        device, result = self.devices.open_device(info)
        check(result)
        self.model = model
        self.control = device.open_control()
        check(self.control.connect())
        self.control.wait_for_writable()
        check(self.control.refresh_properties())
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
