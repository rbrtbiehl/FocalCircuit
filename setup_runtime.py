"""Probe a Windows Python in isolated mode, without any third-party modules."""

import sys
import sysconfig
from pathlib import Path


def compatible(version, platform, free_threaded):
    return (
        version in ((3, 12), (3, 13), (3, 14))
        and platform == "win-amd64"
        and not free_threaded
    )


def check_libraries(load, diagnose=False):
    # OpenCV links against Media Foundation, absent on some Windows N PCs.
    try:
        for name in ("mfplat.dll", "mf.dll", "mfreadwrite.dll"):
            load(name)
    except OSError as exc:
        print("Windows Media Foundation could not load", name, exc)
        return 11
    # Some wheels ship private runtime DLLs. Only suggest the system runtime
    # if the actual app test failed and these libraries cannot be loaded.
    if diagnose:
        try:
            for name in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
                load(name)
        except OSError as exc:
            print("Microsoft Visual C++ runtime could not load", name, exc)
            return 12
    return 0


def main():
    if (
        sys.implementation.name != "cpython"
        or sys.version_info.releaselevel != "final"
        or not compatible(
            sys.version_info[:2],
            sysconfig.get_platform(),
            sysconfig.get_config_var("Py_GIL_DISABLED"),
        )
        or not Path(sys.executable).with_name("pythonw.exe").is_file()
    ):
        return 10
    import ctypes
    import ensurepip
    import ssl
    import venv

    print("Using Python", sys.version.split()[0], "with pip", ensurepip.version())
    if not (ssl.OPENSSL_VERSION and venv.EnvBuilder):
        return 10
    return check_libraries(ctypes.WinDLL, "--diagnose" in sys.argv)


if __name__ == "__main__":
    sys.exit(main())
