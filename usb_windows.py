"""Read-only USB inventory and optional libusbK loading in the camera process."""

import ctypes as ct
import re
import sys
from pathlib import Path


def sony_ids(instances, service):
    # Keep physical devices only. Composite interfaces have an extra &MI_nn.
    # Never return the device instance tail, which often contains a serial.
    found = []
    for item in instances:
        match = re.match(r"USB\\VID_054C&PID_([0-9A-F]{4})\\", item, re.IGNORECASE)
        if match:
            found.append((int(match[1], 16), service(item)))
    return found


def _driver(instance):
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, "SYSTEM\\CurrentControlSet\\Enum\\" + instance
        ) as key:
            name = winreg.QueryValueEx(key, "Service")[0]
            for known in (
                "libusbK",
                "WinUSB",
                "WUDFWpdMtp",
                "WUDFRd",
                "usbscan",
                "usbccgp",
                "USBSTOR",
                "libusb0",
                "WpdUsb",
            ):
                if name.casefold() == known.casefold():
                    return known
            return "other"
    except (OSError, AttributeError):
        return "unknown"


def present_sony():
    """Return present physical USB IDs and driver families, or None on query failure."""
    if sys.platform != "win32":
        return None
    try:
        cfg = ct.WinDLL("cfgmgr32.dll", winmode=0x800)
        # CM_GETIDLIST_FILTER_ENUMERATOR | CM_GETIDLIST_FILTER_PRESENT
        flags = 0x0001 | 0x0100
        for _ in range(2):
            size = ct.c_ulong()
            if cfg.CM_Get_Device_ID_List_SizeW(ct.byref(size), "USB", flags):
                break
            if not 1 <= size.value <= 4_000_000:
                break
            buf = ct.create_unicode_buffer(size.value)
            if cfg.CM_Get_Device_ID_ListW("USB", buf, size, flags) == 0:
                return sony_ids(buf[:].split("\0"), _driver)
    except (OSError, AttributeError):
        pass
    return None


def library_paths(system, programs):
    # Never look in the working directory, PATH, Downloads or the user profile.
    dll = "libusbK.dll"
    if (system / dll).is_file():
        yield system / dll, "Windows"
    if programs:
        for company in ("Sony", "Sony Corporation"):
            for suite in ("Imaging Edge", "Imaging Edge Desktop"):
                base = programs / company / suite
                for relative in (
                    "Driver/amd64",
                    "Driver/x64",
                    "Remote/Driver/amd64",
                    "",
                ):
                    path = base / relative / dll
                    if path.is_file() and path.resolve().is_relative_to(
                        programs.resolve()
                    ):
                        yield path, "Sony driver"
    store = system / "DriverStore" / "FileRepository"
    for path in store.glob("srcameradriver.inf_amd64_*/amd64/libusbK.dll"):
        if path.is_file() and path.resolve().is_relative_to(store.resolve()):
            yield path, "Windows DriverStore"


def preload():
    """Let AlphaWire reuse an installed x64 library. Do not install or switch drivers."""
    if sys.platform != "win32":
        return None, "Windows only"
    try:
        kernel = ct.WinDLL("kernel32", winmode=0x800)
        # AlphaWire calls LoadLibraryA with a bare DLL name. Limit lookups in
        # this dedicated worker to System32 and explicitly added DLL folders.
        if not kernel.SetDefaultDllDirectories(0x800 | 0x400):
            return None, "Windows search unavailable"
        buf = ct.create_unicode_buffer(32768)
        if not 0 < kernel.GetSystemDirectoryW(buf, len(buf)) < len(buf):
            return None, "Windows folder unavailable"
        system = Path(buf.value)
        shell = ct.WinDLL("shell32", winmode=0x800)
        programs = None
        if shell.SHGetFolderPathW(None, 0x26, None, 0, buf) == 0:
            programs = Path(buf.value)
        state = "not found"
        for path, source in library_paths(system, programs):
            try:
                # LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32
                return ct.WinDLL(str(path), winmode=0x100 | 0x800), source
            except OSError:
                state = "load failed"
        return None, state
    except (OSError, AttributeError):
        return None, "Windows search unavailable"
