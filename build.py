"""Build a portable station directory using the current platform's Python."""

import sys

from PyInstaller.__main__ import run

args = [
    "--noconfirm",
    "--windowed",
    "--name=FocalCircuit",
    "--add-data=logo.svg:.",
    "--add-data=icon.svg:.",
    "--exclude-module=PyQt5",
    "--exclude-module=PyQt6",
    "--exclude-module=matplotlib",
    "--exclude-module=numpy",
    "--exclude-module=scipy",
    "--exclude-module=IPython",
    "--exclude-module=tkinter",
]
if sys.platform == "linux":
    args += ["--collect-all=gphoto2"]
run(args + ["app.py"])
