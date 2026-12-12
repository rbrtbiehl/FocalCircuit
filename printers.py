from pathlib import Path

from PIL import Image

from imaging import SIZES


def choose(counts, last=""):
    if not counts:
        raise RuntimeError(
            "No eligible borderless queue. Check media and printer status."
        )
    names = sorted(counts)
    cut = names.index(last) + 1 if last in names else 0
    return min(names[cut:] + names[:cut], key=counts.get)


def connections():
    """Read Windows queue names and their configured ports off the UI thread."""
    import win32print as w

    flags = w.PRINTER_ENUM_LOCAL | w.PRINTER_ENUM_CONNECTIONS
    devices = w.EnumPrinters(flags, None, 2)
    return {
        d["pPrinterName"]: (d.get("pPortName") or "", d.get("pDriverName") or "")
        for d in devices
        if d.get("pPrinterName")
    }


def open_preferences(name=None):
    """Open the local driver's own settings. Never change media implicitly."""
    import os
    import subprocess

    if not name:
        os.startfile("ms-settings:printers")
        return
    import win32api

    system = Path(win32api.GetSystemDirectory())
    subprocess.Popen(
        [
            str(system / "rundll32.exe"),
            "printui.dll,PrintUIEntry",
            "/e",
            "/n",
            name,
        ],
        cwd=str(system),
    )


def check_queues(pool, size):
    driver = backend(False)
    available = driver.counts(pool, size)
    notes = getattr(driver, "issues", {})
    return "\n".join(
        name
        + " • "
        + (
            f"Ready for {size} • {available[name]} jobs"
            if name in available
            else notes.get(name, f"Check connection and {size} borderless settings.")
        )
        for name in pool
    )


def match(size, w, h, tolerance):
    return all(
        abs(a - b) < tolerance for a, b in zip(SIZES[size], sorted((w * 300, h * 300)))
    )


class Windows:
    def __init__(self):
        import win32print
        import win32ui

        self.w = win32print
        self.ui = win32ui

    def dc(self, name, mono=False):
        import win32con
        import win32gui

        h = self.w.OpenPrinter(name)
        try:
            # Level 9 reflects this user's Printing preferences.
            try:
                mode = self.w.GetPrinter(h, 9)["pDevMode"]
            except (OSError, KeyError, ValueError):
                mode = None
            if mode is None:
                mode = self.w.GetPrinter(h, 2)["pDevMode"]
            if mode is not None:
                mode.Fields |= (
                    win32con.DM_PRINTQUALITY | win32con.DM_COPIES | win32con.DM_COLOR
                )
                mode.PrintQuality = -1 if mono else -3
                mode.Color = 1 if mono else 2
                mode.Copies = 1
                handle = win32gui.CreateDC("WINSPOOL", name, mode)
                return self.ui.CreateDCFromHandle(handle)
        finally:
            self.w.ClosePrinter(h)
        dc = self.ui.CreateDC()
        dc.CreatePrinterDC(name)
        return dc

    def counts(self, pool, size):
        self.size = size
        found = {}
        self.issues = {}
        for name in pool:
            try:
                h = self.w.OpenPrinter(name)
            except Exception as e:
                self.issues[name] = "Cannot open printer • " + str(e)[:100]
                continue
            try:
                info = self.w.GetPrinter(h, 2)
                if (
                    info["Status"] & ~(0x400 | 0x200 | 0x4000 | 0x8000 | 0x10000)
                    or info["Attributes"] & 0x400
                ):
                    self.issues[name] = (
                        "Check Windows queue, paper, pause or offline status."
                    )
                    continue
                dc = self.dc(name)
                try:
                    x, y, w, hgt, ox, oy, pw, ph = [
                        dc.GetDeviceCaps(i) for i in (88, 90, 8, 10, 112, 113, 110, 111)
                    ]
                    if (
                        ox <= 0
                        and oy <= 0
                        and w >= pw
                        and hgt >= ph
                        and match(size, pw / x, ph / y, 8)
                    ):
                        found[name] = info["cJobs"]
                    elif not match(size, pw / x, ph / y, 8):
                        self.issues[name] = (
                            f"Driver reports {pw / x:.2f} × {ph / y:.2f} in. Select {size} in Printing preferences."
                        )
                    else:
                        self.issues[name] = (
                            f"Margins detected. Enable {size} borderless in Printing preferences."
                        )
                finally:
                    dc.DeleteDC()
            except Exception as e:
                self.issues[name] = "Driver check failed • " + str(e)[:110]
            finally:
                self.w.ClosePrinter(h)
        return found

    def submit(self, name, path, n):
        from PIL import ImageWin

        dc = self.dc(name, path.stem.endswith("-QR"))
        try:
            x, y, w, h, ox, oy, pw, ph = [
                dc.GetDeviceCaps(i) for i in (88, 90, 8, 10, 112, 113, 110, 111)
            ]
            mono = path.stem.endswith("-QR")
            if (not mono and (ox > 0 or oy > 0 or w < pw or h < ph)) or not match(
                self.size, pw / x, ph / y, 8
            ):
                raise RuntimeError(
                    "Driver changed borderless dimensions. Check the queue."
                )
            im = Image.open(path).convert("RGB")
            w, h = dc.GetDeviceCaps(8), dc.GetDeviceCaps(10)
            if (w > h) != (im.width > im.height):
                im = im.transpose(Image.Transpose.ROTATE_90)
            rect = (0, 0, w, h)
            if mono:
                scale = min(w / pw, h / ph)
                dx, dy = round(pw * scale), round(ph * scale)
                left = (w - dx) // 2
                rect = (left, 0, left + dx, dy)
            dib = ImageWin.Dib(im)
            # PyCDC.StartDoc may discard the native spool ID. Use GDI directly.
            import ctypes as ct

            class DocInfo(ct.Structure):
                _fields_ = [
                    ("cbSize", ct.c_int),
                    ("name", ct.c_wchar_p),
                    ("output", ct.c_wchar_p),
                    ("datatype", ct.c_wchar_p),
                    ("flags", ct.c_uint),
                ]

            info = DocInfo(ct.sizeof(DocInfo), path.stem, None, None, 0)
            gdi = ct.WinDLL("gdi32", use_last_error=True)
            handle = ct.c_void_p(dc.GetHandleOutput())
            job = gdi.StartDocW(handle, ct.byref(info))
            if job <= 0:
                raise ct.WinError(ct.get_last_error())
            for _ in range(n):
                if gdi.StartPage(handle) <= 0:
                    raise RuntimeError("Page start failed")
                dib.draw(dc.GetHandleOutput(), rect)
                if gdi.EndPage(handle) <= 0:
                    raise RuntimeError("Page end failed")
            if gdi.EndDoc(handle) <= 0:
                raise RuntimeError("Print submission failed")
            return job
        finally:
            dc.DeleteDC()

    def state(self, name, job):
        h = self.w.OpenPrinter(name)
        try:
            s = self.w.GetJob(h, job, 1)["Status"]
            if s & (2 | 4 | 32 | 256):
                return "failed"
            return "done" if s & (128 | 4096) else "pending"
        finally:
            self.w.ClosePrinter(h)


class Proof:
    def __init__(self):
        self.files = []

    def counts(self, pool, size):
        return {"PIXMA A": 0, "PIXMA B": 0}

    def submit(self, name, path, n):
        for i in range(n):
            dest = path.with_name(f"{name}-{path.stem}-{i + 1}.png")
            Image.open(path).save(dest, dpi=(300, 300))
            self.files.append(dest)
        return len(self.files)

    def state(self, name, job):
        return "done"


def backend(test):
    if test:
        return Proof()
    return Windows()
