"""Manual, verified, side-by-side Windows releases from the project repository."""

import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.parse import urljoin, urlsplit

import requests

VERSION = "0.6.1-beta.6.1"
REPO = "rbrtbiehl/FocalCircuit"
RELEASES = "https://github.com/" + REPO + "/releases"
API = "https://api.github.com/repos/" + REPO + "/releases?per_page=100"
MAX_DOWNLOAD = 1024**3
MAX_EXPANDED = 3 * 1024**3


def version_key(version):
    match = re.fullmatch(
        r"(\d{1,5})\.(\d{1,5})\.(\d{1,5})(?:-beta\.(\d{1,5})(?:\.(\d{1,5}))?)?", version
    )
    if not match:
        return None
    major, minor, patch, beta, revision = match.groups()
    return (
        int(major),
        int(minor),
        int(patch),
        beta is None,
        int(beta or 0),
        int(revision or 0),
    )


def display(version):
    return version.replace("-beta.", " • Beta ")


@dataclass(frozen=True)
class Release:
    version: str
    digest: str
    size: int

    @property
    def folder(self):
        return "FocalCircuit-" + self.version.replace("-beta.", "-Beta")

    @property
    def filename(self):
        return (
            self.folder.replace("FocalCircuit-", "FocalCircuit-Windows-x64-") + ".zip"
        )

    @property
    def url(self):
        return f"{RELEASES}/download/v{self.version}/{self.filename}"


def select_release(releases, current=VERSION):
    # GitHub's /latest omits beta releases. Ignore drafts, old alphas and downgrades.
    if not isinstance(releases, list):
        raise ValueError("Unexpected GitHub release list.")
    newest = version_key(current)
    result = None
    for entry in releases:
        tag = entry.get("tag_name", "")
        if entry.get("draft") or not tag.startswith("v"):
            continue
        version = tag[1:]
        key = version_key(version)
        if not key or key <= newest or (entry.get("prerelease") and key[3]):
            continue
        if any(
            a.get("name") == f"FocalCircuit-Windows-x64-Setup-{version}.zip"
            for a in entry.get("assets", [])
        ):
            newest = key
            result = version
            continue
        assets = [
            a
            for a in entry.get("assets", [])
            if a.get("name") == Release(version, "", 0).filename
        ]
        if len(assets) != 1:
            raise ValueError(
                "New release has no matching Windows package. Check Releases or retry later."
            )
        asset = assets[0]
        digest = asset.get("digest") or ""
        size = asset.get("size", 0)
        if (
            not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
            or not isinstance(size, int)
            or not 0 < size <= MAX_DOWNLOAD
        ):
            raise ValueError(
                "The Windows package has no usable GitHub checksum or size."
            )
        result = Release(version, digest[7:], size)
        newest = key
    return result


def check():
    with requests.get(API, timeout=(6, 18), allow_redirects=False) as response:
        if response.status_code != 200:
            raise RuntimeError(
                f"GitHub returned {response.status_code}. Check the network or open Releases in your browser."
            )
        return select_release(response.json())


def fetch(release, path, cancelled):
    url = release.url
    for _ in range(5):
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc not in {
            "github.com",
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        }:
            raise ValueError("Unrecognized GitHub download location.")
        with requests.get(
            url, stream=True, timeout=(10, 30), allow_redirects=False
        ) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                raise RuntimeError(f"GitHub download failed ({response.status_code}).")
            sha = hashlib.sha256()
            size = 0
            with path.open("xb") as out:
                for chunk in response.iter_content(512 * 1024):
                    if cancelled.is_set():
                        raise InterruptedError("Update cancelled.")
                    size += len(chunk)
                    if size > release.size:
                        raise ValueError("Download larger than expected.")
                    sha.update(chunk)
                    out.write(chunk)
            if size != release.size or sha.hexdigest() != release.digest:
                raise ValueError(
                    "Download incomplete or checksum mismatch. Update discarded."
                )
            return
    raise ValueError("Too many GitHub redirects.")


def unpack(archive, release, stage, cancelled):
    seen = set()
    total = 0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if cancelled.is_set():
                raise InterruptedError("Update cancelled.")
            name = info.filename
            if info.orig_filename != name:
                raise ValueError("Windows normalized an unexpected archive name.")
            parts = name.split("/")
            if name in ("GUIDE.md", "PREINSTALL.md", "QUALIFICATION.md", "TESTER.md"):
                continue
            if (
                parts[0] != release.folder
                or len(parts) < 2
                or any(
                    not part
                    or part.endswith((" ", "."))
                    or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
                    or PureWindowsPath(part).is_reserved()
                    for part in parts
                )
                or stat.S_ISLNK(info.external_attr >> 16)
                or name.casefold() in seen
            ):
                raise ValueError("Unexpected update archive path.")
            seen.add(name.casefold())
            total += info.file_size
            if total > MAX_EXPANDED or len(seen) > 25000:
                raise ValueError("Update archive exceeds the installation limit.")
            target = stage.joinpath(*parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest, 512 * 1024)
    if (
        not (stage / "FocalCircuit.exe").is_file()
        or not (stage / "_internal" / "GUIDE.md").is_file()
    ):
        raise ValueError("Incomplete FocalCircuit package.")


def install(release, cancelled, root=None):
    if not version_key(release.version) or version_key(release.version) <= version_key(
        VERSION
    ):
        raise ValueError("Only newer FocalCircuit releases can be installed.")
    root = root or Path(os.environ["LOCALAPPDATA"]) / "FocalCircuit" / "Versions"
    root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(root).free < release.size + MAX_EXPANDED:
        raise ValueError(
            "Free at least 4 GiB on the Windows profile drive before updating."
        )
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        path = Path(scratch) / release.filename
        fetch(release, path, cancelled)
        stage = Path(scratch) / "app"
        unpack(path, release, stage, cancelled)
        if cancelled.is_set():
            raise InterruptedError("Update cancelled.")
        destination = root / release.folder
        # Never replace a previous or partially used installation.
        if destination.exists():
            destination = root / (release.folder + "-" + Path(scratch).name)
        stage.rename(destination)
        return destination / "FocalCircuit.exe"


def blocked(host):
    if (
        host.cam.connected
        or (host.cam.thread and host.cam.thread.is_alive())
        or host.remote_view
        or host.trigger_pending
        or host.sony_busy
    ):
        return "Close Live view and disconnect under Camera after all transfers finish."
    if (
        host.active
        or host.current
        or host.wizard
        or any(j["stage"] not in ("Done", "Skipped") for j in host.station.rows())
    ):
        return "Finish reviews and pending print or upload jobs before updating."
    return ""


def restart(host, exe):
    if reason := blocked(host):
        raise RuntimeError(reason)
    subprocess.Popen(
        [str(exe), "--after-update"],
        cwd=str(exe.parent),
        env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
    )


def open_updates(host):
    from PySide6.QtCore import QFile, QStandardPaths, Qt, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout

    from app import button, label, row

    class Updates(QDialog):
        def __init__(self):
            super().__init__(host)
            self.setWindowTitle("FocalCircuit   /   Updates")
            self.resize(550, 265)
            self.stop = threading.Event()
            self.busy = False
            self.release = None
            self.exe = None
            box = QVBoxLayout(self)
            box.addWidget(label("Windows   /   " + display(VERSION), "heading"))
            info = label(
                "Check GitHub for newer betas and stable builds. Open Releases for the FocalCircuit installer and matching checksum. Back up your USB beta archive and close the station before installing."
            )
            info.setWordWrap(True)
            box.addWidget(info)
            self.message = label(
                "Checks are manual. No images or station settings are sent."
            )
            self.message.setWordWrap(True)
            self.message.setTextFormat(Qt.PlainText)
            self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
            box.addWidget(self.message, 1)
            self.shortcut = QCheckBox("Create a desktop shortcut for the new version")
            self.shortcut.setChecked(True)
            self.shortcut.hide()
            box.addWidget(self.shortcut)
            self.action = button("Check for updates", self.run, True)
            self.back = button("Close", self.reject)
            self.web = button(
                "Releases",
                lambda: host.open_external(QDesktopServices.openUrl, QUrl(RELEASES)),
            )
            row(box, self.web, self.back, self.action)

        def reject(self):
            if self.busy:
                self.stop.set()
                self.message.setText("Cancelling…")
            else:
                super().reject()

        def finish_request(self):
            self.busy = False
            self.action.setEnabled(True)
            self.back.setText("Close")

        def failed(self, exc):
            self.finish_request()
            if isinstance(exc, requests.RequestException):
                self.message.setText(
                    "GitHub could not be reached. Check the network and try again."
                )
            else:
                self.message.setText(str(exc)[:220])

        def run(self):
            if self.release and (reason := blocked(host)):
                self.message.setText(reason)
                return
            if self.exe:
                try:
                    restart(host, self.exe)
                except Exception as exc:
                    self.failed(exc)
                    return
                self.accept()
                host.close()
                return
            self.stop.clear()
            self.busy = True
            self.action.setEnabled(False)
            self.back.setText("Cancel")
            if self.release:
                self.message.setText("Downloading, checking SHA-256 and installing…")
                host.run(
                    lambda: install(self.release, self.stop),
                    self.installed,
                    self.failed,
                )
            else:
                self.message.setText("Checking GitHub releases…")
                host.run(check, self.checked, self.failed)

        def checked(self, release):
            self.finish_request()
            if self.stop.is_set():
                self.reject()
                return
            if isinstance(release, str):
                self.message.setText(
                    f"{display(release)} available. Open Releases for the FocalCircuit installer and checksum."
                )
                return
            self.release = release
            if not release:
                self.message.setText("You have the latest published Windows build.")
                return
            self.shortcut.show()
            self.message.setText(
                f"{display(release.version)} available • {release.size / 1024**2:.0f} MiB. This portable build is unsigned. Install only between shoots."
            )
            self.action.setText("Download and install")

        def installed(self, exe):
            self.finish_request()
            self.exe = exe
            self.action.setText("Restart now")
            self.shortcut.hide()
            text = "Installed and verified • " + str(exe)
            if self.shortcut.isChecked():
                link = Path(
                    QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
                ) / (self.release.folder + ".lnk")
                if not link.exists() and QFile.link(str(exe), str(link)):
                    text += "\nUse the new desktop shortcut next time."
                else:
                    text += "\nShortcut unavailable. Open the new executable directly."
            self.message.setText(text)
            self.web.setText("Open folder")
            self.web.clicked.disconnect()
            self.web.clicked.connect(
                lambda: host.open_external(
                    QDesktopServices.openUrl, QUrl.fromLocalFile(str(exe.parent))
                )
            )

    dialog = Updates()
    dialog.exec()
    dialog.deleteLater()
