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
if sys.platform == "linux":
    args += ["--collect-all=gphoto2"]
run(args + ["app.py"])
