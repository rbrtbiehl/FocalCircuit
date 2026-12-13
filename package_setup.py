"""Build a Windows setup archive from an explicit list of project files."""

import hashlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo

FILES = """
app.py assistance.py calibration.py calibration_ui.py camera.py connections.py
gallery.py imaging.py indicators.py model.py portrait.py printers.py recovery.py
remote_preview.py setup_shoot.py sony_windows.py station.py updates.py usb_driver.py usb_windows.py usb_panel.py camera_worker.py wireless.py
icon.svg logo.svg requirements.txt windows-preview.txt wireless-requirements.txt docs/brand/event-station-hero.webp GUIDE.md PREINSTALL.md
QUALIFICATION.md TESTER.md SOFTWARE-TERMS.md THIRD-PARTY.md Setup.cmd setup_runtime.py FocalCircuit.cmd
""".split()


def package():
    from updates import VERSION

    folder = "FocalCircuit-" + VERSION.replace("-beta.", "-Beta")
    output = Path("FocalCircuit-Windows-x64-Setup-" + VERSION + ".zip")
    with ZipFile(output, "w") as archive:
        for filename in FILES:
            # Use a fixed header and stored bytes so Linux and Windows produce
            # the same archive digest regardless of checkout time or zlib.
            info = ZipInfo(folder + "/" + filename)
            info.create_system = 0
            data = Path(filename).read_bytes()
            if filename.endswith((".py", ".md", ".txt", ".svg", ".cmd")):
                data = data.replace(b"\r\n", b"\n")
                if filename.endswith(".cmd"):
                    data = data.replace(b"\n", b"\r\n")
            archive.writestr(info, data)
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [folder + "/" + name for name in FILES]
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    Path("SHA256SUMS").write_bytes(f"{digest}  {output.name}\n".encode("ascii"))


if __name__ == "__main__":
    package()
