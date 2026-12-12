"""Build a portable station directory using the current platform's Python."""

import os
import sys

if sys.platform != "win32":
    raise SystemExit("Build FocalCircuit on 64-bit Windows using Python 3.12.")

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
args += [
    "--add-data=docs/brand/event-station-hero.webp:docs/brand",
    "--collect-all=awire",
    "--hidden-import=_cffi_backend",
]
args += ["--copy-metadata=windows-capture"]
run(args + ["app.py"])
