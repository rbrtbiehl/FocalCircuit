"""Isolated AlphaWire experiment. Only the USB worker opens a device."""

import os
import re
import time
import uuid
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


def save_original(folder: Path, data: bytes) -> Path:
    """Preserve even unexpected payloads, only publish decoded JPEGs."""
    staging = folder / (uuid.uuid4().hex + ".part")
    with staging.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    if not data.endswith(b"\xff\xd9"):
        raise ValueError(
            "Incomplete or non-JPEG transfer retained as .part. Check format."
        )
    with Image.open(staging, formats=["JPEG"]) as photo:
        photo.load()
    final = staging.with_suffix(".jpg")
    staging.rename(final)
    return final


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
            raise RuntimeError(
                "Cannot load AlphaWire. Check the optional USB trial dependencies in README.md."
            ) from exc

        self.wire = awire
        self.devices = awire.AwDeviceList()
        check(self.devices.open())
        check(self.devices.refresh())
        # USB discovery is synchronous. Do not poll AlphaWire's network results.
        info, model = select_device(self.devices)
        device, result = self.devices.open_device(info)
        check(result)
        self.control = device.open_control()
        check(self.control.connect())
        self.control.wait_for_writable()
        check(self.control.refresh_properties())
        if self.pending():
            raise RuntimeError(
                "Camera already has queued files. Reconcile before testing."
            )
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
            if prop is not None:
                values[name] = prop.get_value_as_str() or str(prop.get_value())
        return values

    def pending(self):
        check(self.control.refresh_properties())
        count = self.raw("PENDING_FILES")
        if count is None:
            raise RuntimeError("Camera does not report file transfers.")
        return count & 0x7FFF

    def poll(self):
        # AlphaWire warns against reading an empty buffer on older cameras.
        # Use the library's download workflow, including its V2 readiness wait.
        if not self.pending():
            return None
        image = self.control.download_image()
        if image is None:
            raise RuntimeError("Unconfirmed download. Check camera and trial folder.")
        return image.data

    def preview(self):
        data = self.control.get_live_view_image()
        return bytes(data) if data else None

    def shoot(self, stop):
        control, wire = self.control, self.wire
        check(control.refresh_properties())
        if self.raw("CAPTURE_MODE") != wire.AwCaptureMode.NORMAL:
            raise RuntimeError("Set Single Shooting. Drive must be readable.")
        if self.pending() or stop.is_set():
            raise RuntimeError("Camera busy. Check transfers before taking a photo.")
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
                        raise RuntimeError(
                            "Focus unconfirmed. Try the physical shutter."
                        )
                else:
                    raise RuntimeError("Focus timed out or stopped. No full press.")
            if (
                stop.is_set()
                or self.pending()
                or self.raw("CAPTURE_MODE") != wire.AwCaptureMode.NORMAL
            ):
                raise RuntimeError("Shot canceled. Check the last transfer.")
            try:
                check(control.set_control_toggle(full, True))
                stop.wait(0.08)
            finally:
                check(control.set_control_toggle(full, False))
        finally:
            check(control.set_control_toggle(half, False))
