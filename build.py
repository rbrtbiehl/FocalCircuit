"""Build a portable station directory using the current platform's Python."""

import os
import sys

os.environ["MPLBACKEND"] = "Agg"

from PyInstaller.__main__ import run

args = [
    "--noconfirm",
    "--windowed",
    "--name=FocalCircuit",
    "--add-data=logo.svg:.",
    "--add-data=GUIDE.md:.",
    "--add-data=icon.svg:.",
    "--exclude-module=PyQt5",
    "--exclude-module=PyQt6",
    "--collect-binaries=mediapipe",
    "--add-data=models:models",
    "--exclude-module=sounddevice",
    "--exclude-module=scipy",
    "--exclude-module=IPython",
    "--exclude-module=tkinter",
]
if sys.platform == "win32":
    args += ["--copy-metadata=windows-capture"]
if sys.platform == "linux":
    from pathlib import Path

    import gphoto2

    args += ["--collect-all=gphoto2"]
    for directory in ("camlibs", "iolibs"):
        location = Path(gphoto2.__file__).parent / "libgphoto2" / directory
        args.append(f"--add-binary={location}/*.so:gphoto2/libgphoto2/{directory}")
run(args + ["app.py"])
