import sys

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


def names():
    if sys.platform == "win32":
        import win32print as w

        return [
            p[2]
            for p in w.EnumPrinters(w.PRINTER_ENUM_LOCAL | w.PRINTER_ENUM_CONNECTIONS)
        ]
    import cups

    return list(cups.Connection().getPrinters())


def match(size, w, h, tolerance):
    return all(
        abs(a - b) < tolerance for a, b in zip(SIZES[size], sorted((w * 300, h * 300)))
    )


class Cups:
    def __init__(self):
        import cups

        self.c = cups.Connection()
        self.options = {}

    def counts(self, pool, size):
        jobs = self.c.getJobs(which_jobs="not-completed", my_jobs=False)
        found = {}
        for name in pool:
            try:
                a = self.c.getPrinterAttributes(
                    name,
                    requested_attributes=[
                        "printer-state",
                        "printer-state-reasons",
                        "printer-is-accepting-jobs",
                        "queued-job-count",
                        "media-col-database",
                    ],
                )
            except RuntimeError:
                continue
            if a.get("printer-state") not in (3, 4) or not a.get(
                "printer-is-accepting-jobs"
            ):
                continue
            if any(
                any(
                    reason.startswith(s)
                    for s in (
                        "offline",
                        "paused",
                        "media-empty",
                        "media-jam",
                        "door-open",
                        "toner-empty",
                        "connecting-to-device",
                        "output-area-full",
                    )
                )
                for reason in a.get("printer-state-reasons", [])
            ):
                continue
            records = a.get("media-col-database", [])
            if isinstance(records, dict):
                records = [records]
            for media in records:
                if not isinstance(media, dict):
                    continue
                dims = media.get("media-size", {})
                if all(
                    media.get("media-" + s + "-margin") == 0
                    for s in ("top", "left", "bottom", "right")
                ) and match(
                    size, dims["x-dimension"] / 2540, dims["y-dimension"] / 2540, 5
                ):
                    key = media.get("media-key") or media.get("media-size-name")
                    if not key:
                        continue
                    self.options[name] = {
                        "media": key,
                        "print-scaling": "fill",
                        "sides": "one-sided",
                    }
                    found[name] = max(
                        a.get("queued-job-count", 0),
                        sum(
                            j.get("job-printer-uri", "").endswith("/" + name)
                            for j in jobs.values()
                        ),
                    )
                    break
        return found

    def submit(self, name, path, n):
        return self.c.printFile(
            name,
            str(path),
            path.parent.name[:8] + path.stem,
            {**self.options[name], "copies": str(n)},
        )

    def state(self, name, job):
        return {9: "done", 7: "failed", 8: "failed"}.get(
            self.c.getJobAttributes(job)["job-state"], "pending"
        )


class Windows:
    def __init__(self):
        import win32print
        import win32ui

        self.w = win32print
        self.ui = win32ui

    def dc(self, name):
        dc = self.ui.CreateDC()
        dc.CreatePrinterDC(name)
        return dc

    def counts(self, pool, size):
        self.size = size
        found = {}
        for name in pool:
            try:
                h = self.w.OpenPrinter(name)
            except Exception:
                continue
            try:
                info = self.w.GetPrinter(h, 2)
                if (
                    info["Status"] & ~(0x400 | 0x200 | 0x4000 | 0x8000 | 0x10000)
                    or info["Attributes"] & 0x400
                ):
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
                finally:
                    dc.DeleteDC()
            finally:
                self.w.ClosePrinter(h)
        return found

    def submit(self, name, path, n):
        from PIL import ImageWin

        dc = self.dc(name)
        try:
            im = Image.open(path).convert("RGB")
            w, h = dc.GetDeviceCaps(8), dc.GetDeviceCaps(10)
            if (w > h) != (im.width > im.height):
                im = im.transpose(Image.Transpose.ROTATE_90)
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

            info = DocInfo(
                ct.sizeof(DocInfo), path.parent.name[:8] + path.stem, None, None, 0
            )
            gdi = ct.WinDLL("gdi32", use_last_error=True)
            handle = ct.c_void_p(dc.GetHandleOutput())
            job = gdi.StartDocW(handle, ct.byref(info))
            if job <= 0:
                raise ct.WinError(ct.get_last_error())
            for _ in range(n):
                if gdi.StartPage(handle) <= 0:
                    raise RuntimeError("Page start failed")
                dib.draw(dc.GetHandleOutput(), (0, 0, w, h))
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
    return Windows() if sys.platform == "win32" else Cups()
