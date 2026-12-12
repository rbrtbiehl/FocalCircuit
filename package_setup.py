"""Build a Windows setup archive from an explicit list of project files."""
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

FILES = """
app.py assistance.py calibration.py calibration_ui.py camera.py connections.py
gallery.py imaging.py indicators.py model.py portrait.py printers.py recovery.py
remote_preview.py setup_shoot.py sony_windows.py station.py updates.py
icon.svg logo.svg requirements.txt windows-preview.txt GUIDE.md PREINSTALL.md
QUALIFICATION.md TESTER.md SOFTWARE-TERMS.md THIRD-PARTY.md Setup.cmd FocalCircuit.cmd
""".split()


def package():
    from updates import VERSION

    folder = "FocalCircuit-" + VERSION.replace("-beta.", "-Beta")
    output = Path("FocalCircuit-Windows-x64-Setup-" + VERSION + ".zip")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for filename in FILES:
            archive.write(filename, folder + "/" + filename)
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [folder + "/" + name for name in FILES]
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    Path("SHA256SUMS").write_bytes(f"{digest}  {output.name}\n".encode("ascii"))


if __name__ == "__main__":
    package()
