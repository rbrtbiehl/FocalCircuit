# One camera window for FocalCircuit

**Beta 3 implementation.** This document records the Beta 2 investigation. For the current fork, use the [test checklist](../TESTER.md). Direct USB, simulator, folder-only, wireless FTPS and the Imaging Edge fallback are now in Camera. Repeating [the folder benchmark](sony_intake_benchmark.py) with 12 arrivals per size on Linux yielded medians of 88 ms and 109 ms from completed rename to intake, ranges 82–92 and 95–110 ms. Preview cache retrieval took 0–2 ms at the median. The older results below refer to the previous polling implementation. No camera or Windows timing is implied.

**Decision brief · December 12, 2026 · Windows x64 · 0.6.1 Beta 2**

**Yes, we can control these cameras without Imaging Edge Desktop.** The most useful first feature is automatic delivery of one original JPEG for every press of the camera's own shutter. We can add that without changing the review, printing, WordPress or QR logic. Add F8 and live view once we can prove physical captures survive a disconnect.

My recommendation is to make **Camera** an integrated panel in FocalCircuit. Give it two choices, **Direct USB** and **Watch a folder**. Keep the current Sony bridge available as an explicit fallback. Only one program should own the camera at a time. For a new driver, start with the actual a7R IV variant in use and test the two older bodies separately. There is no reason yet to buy a new camera.

**Evidence so far.** I verified the folder path in an offscreen application test, timed local file intake and inspected a Windows-compatible USB library. I built a [separate research panel](../experiments/sony_usb/README.md) with a simulator and an opt-in AlphaWire backend. No physical Sony camera or Windows driver was tested. The installed application and release process are unchanged.

## 1. The simplest fix for the next rehearsal

1. In **Remote → Tools → Settings → Preview**, clear **Display preview in Viewer** and **Display preview with the selected program**. Close Viewer and Edit. Minimize the Imaging Edge Home launcher. Sony documents the [Viewer preference](https://support.d-imaging.sony.co.jp/app/imagingedge/en/faqs/) and [external program preference](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/6_1_external_app.php) separately. The [resident setting](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/1_1_features.php) concerns the launcher icon.
2. For the current Sony bridge, keep one **Remote** window restored behind maximized FocalCircuit. Enable **Keep on top**. Use the physical shutter to avoid focus changes. Do not hide Remote with a script. The F8 bridge brings that window forward, and the mirrored live view needs it restored. See [operator guide](../GUIDE.md#camera-connection-and-test).
3. Start with one USB data cable directly into the computer and an empty, unsynced local folder outside the archive. Set Single Shooting and full-size JPEG Fine. Use the Type-C data port on bodies that offer it. Test three different subjects and repeat after reconnecting. Keep the comparison in **Test** mode.

This removes the extra image viewers. Remote still runs. A frozen preview, slow transfer and an absent camera are separate problems.

## 2. Removing Sony's desktop apps today

FocalCircuit can already accept files from another source. In [connections.py](../connections.py), **Automatic** can connect a local folder with zero Remote windows. [camera.py](../camera.py) reads new or changed JPEGs in that directory only. The source can be another tether tool, a local receiver or a deliberate copy. The current control labels still refer to Sony.

**Verified locally.** With Remote discovery reporting no window, I used the actual Qt connection dialog and a temporary folder. A pre-existing JPEG stayed out of review. A partial JPEG waited for its final bytes. Three completed JPEGs produced three separate, byte-identical archived originals in Review. The test stubbed portrait screening, made no HTTP requests and invoked no Sony shortcuts. It did not exercise a camera or Windows.

### Fastest USB trial

1. Finish transfers and disconnect in FocalCircuit. Quit Imaging Edge and competing camera programs. Choose a single replacement below.
2. Set the body to USB PC Remote and JPEG Fine. Give the replacement a fresh download folder such as `Pictures\TetherTrial\BodyA`. Disable nested folders and metadata rewriting. Have the replacement save unique filenames. Confirm whether the card retains a second copy.
3. In FocalCircuit choose **Test → Camera**, leave **Automatic** selected, choose the exact folder and connect. Wait for listening. Keep the replacement in the background and use the camera shutter. In setup, arm a capture and press the physical shutter instead of Test shutter.
4. Verify exactly one matching original per press. **FocalCircuit's current F8, Shutter, Show Remote and Live view still target Imaging Edge.** Avoid those controls in this trial and keep Remote closed. Frame on the camera or in the replacement. A green folder light is evidence of a recent JPEG only.
5. To revert, let files finish, disconnect the watcher, quit the alternative, start Remote and reconnect its original folder. Check for missing files before manually importing any. Manual imports deliberately create new captures.

| Replacement | Why try it | Limitation to check |
|---|---|---|
| **Lightroom Classic** if already licensed | [Adobe's tether list](https://helpx.adobe.com/lightroom-classic/desktop/kb/tethered-camera-support.html) includes both a7R IV variants from 13.3 and the a7 II and III from 16.0. Use a single session folder, Disable Auto Advance and Ctrl+T to hide the tether bar. [Adobe workflow](https://helpx.adobe.com/lightroom-classic/desktop/import-photos/import-photos-tethered-camera.html) | Watch the actual session folder. Confirm original JPEG arrival and that Lightroom stays behind review. Older releases have different support. |
| **Smart Shooter 6** if no tether app is already available | [30-day trial](https://tethertools.com/tethering-software/smart-shooter-6/), [Windows 10 x64 or later](https://smartshooter.com/v6/windows.html). Its [list](https://smartshooter.com/v6/supported_cameras.html) names II, III and R IV. [Release notes](https://smartshooter.com/v6/release_notes.html) describe minimizing to the tray. Set the Session download folder and a [sequence-based name](https://smartshooter.com/v6/name_policy.html). | RM4A is not separately listed. Verify it before buying. Use in-camera JPEG and **Both** if available. [Sony-specific notes](https://smartshooter.com/v6/camera_notes.html) exclude its JPEG storage mode and some older bodies are disk-only. [Disk is the default](https://smartshooter.com/v6/photo_download.html). |
| **Capture One** if already licensed | [Model table](https://support.captureone.com/hc/en-us/articles/360002718118-Supported-Camera-Models-and-RAW-Files-by-Capture-One) lists tethering on all four IDs, with live view on III and both R IV versions. The R IV variants also support [wireless tethering](https://support.captureone.com/hc/en-us/articles/5473534946461-Sony-wireless-tethering-setup-guide). | The table marks a7 II live view unavailable. Verify delivery of untouched JPEGs in the Capture folder. RAW compatibility alone cannot establish that. |

Smart Shooter also offers an intermediate development route. Its separately purchased [external API](https://smartshooter.com/v6/external_api.html) uses ZeroMQ and JSON. The [v6 reference](https://github.com/kuvacode/smartshooter-api/blob/v6/external_api.rst) includes shutter requests, photo events and live-view JPEG data. A local client could replace focus stealing and screen capture, with Smart Shooter still installed. Confirm licensing, offline startup and tray behavior before investing. Folder intake alone needs no API add-on.

## 3. Camera-by-camera decision

| Body | Sony Camera Remote SDK | Sony Camera Remote Command | Camera pushes images over Wi-Fi | USB setup and backup |
|---|---|---|---|---|
| a7 II · ILCE-7M2 | Unlisted | Listed | No automatic FTP documented | [Setup → USB Connection → PC Remote](https://helpguide.sony.net/ilc/1450/v1/en/contents/TP0000226675.html). Treat a card backup as unverified. |
| a7 III · ILCE-7M3 | Unlisted | Listed | Automatic FTP added in [firmware 4.00](https://www.sony.com/electronics/support/e-mount-body-ilce-7-series/ilce-7m3m/software/00257843) | [USB PC Remote](https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001667702.html), [PC+Camera](https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001661953.html) and [JPEG Only transfer](https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001661944.html) if shooting RAW+JPEG. |
| a7R IV · ILCE-7RM4 | Listed | Listed | Yes | [Network → PC Remote Function](https://helpguide.sony.net/ilc/1930/v1/en/contents/TP0002728092.html), USB, PC+Camera, Original size. JPEG Only for RAW+JPEG. |
| a7R IVA · ILCE-7RM4A | Listed | Listed | Yes | [RM4A menu](https://helpguide.sony.net/ilc/2060/v1/en/contents/TP0002728092.html) has the same relevant options. Test this revision independently. |

Sources are Sony's [SDK compatibility list](https://support.d-imaging.sony.co.jp/app/sdk/en/), [Command compatibility list](https://support.d-imaging.sony.co.jp/app/cameraremotecommand/en/index.html) and the model chapters of the [FTP guide](https://helpguide.sony.net/di/ftp/v1/en/print.pdf). [Imaging Edge's own matrix](https://support.d-imaging.sony.co.jp/app/imagingedge/en/devices/) shows USB shooting and live view on all four. Only the R IV pair here has Imaging Edge Wi-Fi remote shooting. That table does not establish feature parity for another driver. Confirm the model from the body label, installed firmware and Windows build before testing. A writable card is essential for PC+Camera.

### No Sony app and no USB cable

For a photographer using the camera shutter, the a7 III with suitable firmware and both R IV variants can send JPEGs over a private wireless network to a local **FTPS** receiver. The receiver can run in the background. It requires no public web host. This is an alternative to the current USB procedure. It supplies neither a shutter command nor live view.

1. Use a private access point and a dedicated station account with access only to its incoming folder. Configure explicit FTP over TLS, a trusted certificate, passive ports limited to the camera network and no public forwarding. [FileZilla Server](https://filezillapro.com/docs/server/advanced-options/setting-up-ftp-listeners-and-connection-security/) can restrict the listening address. A future embedded receiver could use [pyftpdlib's separate completed and interrupted transfer callbacks](https://pyftpdlib.readthedocs.io/en/latest/api.html).
2. In [Sony's server settings](https://helpguide.sony.net/di/ftp/v1/en/contents/TP1000558790.html), enable Secure Protocol, reject certificate errors, use Standard directory hierarchy and prevent overwrite. Prioritize a private staging folder. Move only validated, completed JPEGs into a flat watched directory. A folder watched directly during upload needs interruption tests.
3. Enable [automatic transfer while shooting](https://helpguide.sony.net/di/ftp/v1/en/contents/TP0002043783.html) and [JPEG Only](https://helpguide.sony.net/di/ftp/v1/en/contents/TP0002043786.html) for RAW+JPEG. Compare [FTP Power Save](https://helpguide.sony.net/di/ftp/v1/en/contents/TP0002043787.html) off versus on after an idle interval.
4. Disconnect and restore Wi-Fi. Sony can send delayed photos after reconnection, sometimes under suffixed filenames. Reconcile those with the last completed order before opening the next session. Keep the camera upload account and originals separate from WordPress. The station still needs its usual internet path for public QR delivery.

I would keep USB as the primary event route. Compare the slowest transfers and recovery at the venue before adopting wireless.

## 4. Building our own USB control panel

There are two distinct Sony developer products. Both are listed as free of charge and both call for current camera firmware. Their public pages list version 2.02.00 dated June 10, 2026. Neither requires us to mirror Remote's desktop window. No application was submitted and no Sony developer agreement was accepted during this investigation.

### Most direct official route for the a7R IV and IVA

[Camera Remote SDK](https://support.d-imaging.sony.co.jp/app/sdk/en/) includes compiled libraries, documentation and samples for settings, shutter, transfer and live view. Sony lists Windows 11 on Intel or AMD. Windows 10 and Windows on ARM are outside that published Windows target. [US SDK request](https://pro.sony/ue_US/digital-imaging/camera-remote-sdk-contact-us).

Use the Windows sample first. Prove USB discovery, a physical release without any app command, one software exposure and receipt of the full JPEG. Compare transfer with live view running and stopped. Distinguish an exposure notification from the moment that the complete file exists. Sony's December 2021 SDK notes specifically mention the **A** revision for still capture completion. Check the API table for the original RM4 separately. Absence from that update does not prove a feature is unavailable.

If the tests pass, run a small background process that owns Sony's native library. Use a local pipe for control and events, bounded preview frames and a private directory for completed files. This keeps a native driver failure isolated from open orders. [Alpha Camera REST API](https://github.com/crsdk/alpha-sdk-api) is an example of wrapping the SDK. It still needs the Sony package and inherits its model limits. An HTTP server is optional.

### Official route covering all four IDs

[Camera Remote Command](https://support.d-imaging.sony.co.jp/app/cameraremotecommand/en/index.html) provides a Picture Transfer Protocol (PTP) command reference and examples. Sony's extensions add camera-specific controls. Its FAQ restricts downloads to **corporate customers**. [US Command request](https://pro.sony/ue_US/digital-imaging/camera-remote-command-download). Access and exact interface support remain unconfirmed. Before building this route, inspect the supplied README and per-camera command table for USB, settings, focus, file-ready status, physical shutter handling, live view and card retention.

Sony warns that some models may lose Camera Control PTP 2 commands from 2027. The public notice does not identify these four as affected. Record the negotiated protocol and avoid designing around one fixed generation. Windows [WIA vendor commands](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/vendor-extended-commands) provide a possible USB transport. They do not implement the Sony session or capture logic by themselves.

**Distribution check.** The [US SDK agreement](https://support.d-imaging.sony.co.jp/app/sdk/licenseagreement/en-US.html) describes distributing an incorporated binary library. The [US Command agreement](https://support.d-imaging.sony.co.jp/app/cameraremotecommand/licenseagreement/en-US.html) addresses incorporated examples. Before shipping, confirm the exact files, notices and helper packaging allowed by the downloaded terms. Keep the vendor archives and documentation out of the public source tree.

### Independent implementations worth testing

| Option | Evidence and practical decision |
|---|---|
| **AlphaWire / awire** | The [MIT project](https://github.com/watsonmw/alphawire) supports WIA and libusbK on Windows and offers Python bindings. [PyPI 0.1.2](https://pypi.org/project/awire/0.1.2/) has a Windows x64 wheel compatible with Python 3.12. I checked its published hash and inspected both the Windows package and [source distribution](https://pypi.org/project/awire/#files). The library exposes controls, pending-file counts, downloads and live frames. It also warns about timing on older bodies and reading empty buffers. This makes it a practical **prototype**, with no claim of production reliability. Test the stock Windows driver first. |
| **libgphoto2** | The [PTP driver](https://github.com/gphoto/libgphoto2/blob/master/camlibs/ptp2/library.c) lists capture and preview for these bodies. I confirmed those flags locally with python-gphoto2 2.6.4 and its bundled libgphoto2 2.5.34. The earlier staged version of camera.py also has an experimental Linux USB loop. It is absent from the working Windows app. The [Python wheels](https://pypi.org/project/gphoto2/) target Linux and macOS. Use a Linux bench or small dedicated USB host to compare physical [tethered capture](https://gphoto.github.io/doc/manual/ref-gphoto2-cli.html) and preview if needed. Never assume a download leaves a card copy. |
| **Native Windows alternatives** | [SonyAlphaUSB](https://github.com/pixeltris/SonyAlphaUSB) demonstrates WIA and shutter control on a7 III. Its author reports testing only that model. [SonyCamera](https://github.com/dougforpres/SonyCamera) is a GPL-3.0 Windows DLL aimed at astronomy. Check licensing and access to unmodified JPEGs before considering distribution. Neither established across-body readiness. |
| **Other transports** | [sony-camera-ptp](https://docs.rs/crate/sony-camera-ptp/0.2.0) describes Linux/macOS tests including a7 III. [WSL USB forwarding](https://learn.microsoft.com/en-us/windows/wsl/connect-usb) adds a separate service and device attachment. [Windows libusb](https://github.com/libusb/libusb/wiki/Windows) may require a different driver. Keep driver changes off event machines while the current tether fallback is needed. |

**Lower-priority workarounds.** A dedicated HDMI capture device can supply framing when a tether library lacks live preview. It cannot deliver the camera's original JPEG. Hardware remotes trigger a shot but still need a transfer path. A card reader and **Import JPEG** remain a recovery option. USB mass storage and MTP expose stored files and do not by themselves implement Sony PC Remote. Sony's [older Smart Remote Control app](https://www.sony.com/electronics/support/e-mount-body-ilce-7-series/articles/00020723) is no longer downloadable. [digiCamControl's Sony list](https://digicamcontrol.com/cameras) describes Wi-Fi. I would avoid using either as the foundation for new Windows USB work.

## 5. Where the delay is coming from

[Camera.watch](../camera.py) polls at 500 ms and waits for two matching size and modification-time observations before reading a JPEG and checking its final marker. An already-complete file typically waits 0.5–1 second plus read and scheduling time. Slow writes, a large directory, antivirus and scheduling can add more. The 800 ms autofocus hold in [sony_windows.py](../sony_windows.py) is a separate maximum key hold for software shooting. It is not a fixed transfer delay and never applies to the physical shutter.

I timed the real watcher with 12 synthetic files per size and interval on Linux x86-64, Python 3.12.3. Each arrived by atomic rename into a small local directory. The experiment shortened only the test instance's wait. Archive and preview stages were measured separately, 12 times each.

| Test JPEG | Complete file → signal, current median (range) | 100 ms polling experiment | Median saving | Archive and thumbnail | Second preview decode |
|---|---:|---:|---:|---:|---:|
| 6000 × 4000 · 14.15 MB | 700 ms (510–890) | 149 ms (105–191) | 551 ms | 123 ms | 96 ms |
| 9504 × 6336 · 35.51 MB | 770 ms (545–1021) | 165 ms (119–206) | 605 ms | 290 ms | 242 ms |

All 48 file arrivals matched their input bytes and counts. The separate ingest test preserved originals and rejected repeated source IDs. [Run the updated benchmark](sony_intake_benchmark.py) with `python docs/sony_intake_benchmark.py` in the project environment. It uses temporary files. These timings exclude the camera, USB cable, Sony software, Windows, screen painting and portrait screening. They demonstrate avoidable local latency. They cannot predict actual shutter-to-review speed.

**What to optimize first**

1. React to a driver's completed-download event or a finalized file rename immediately. For arbitrary folders use [Qt directory notifications](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QFileSystemWatcher.html) to wake the watcher, short settling checks for files in progress and a periodic rescan. Qt can combine notifications. Retain completeness checks and test slowly growing files. Reserve faster polling for active transfers so a large folder does not consume resources all day.
2. [Station.ingest](../station.py) decodes a small JPEG for a thumbnail. [The review window](../app.py) reloads the same original. Reuse one bounded preview for the active capture, preserving the untouched JPEG for print and web rendering. The second-decode column estimates the local work available to remove.
3. Keep full resolution as the baseline. When shooting RAW+JPEG on compatible bodies, transfer JPEG alone. On the [RM4](https://helpguide.sony.net/ilc/1930/v1/en/contents/TP0002726375.html) and [RM4A](https://helpguide.sony.net/ilc/2060/v1/en/contents/TP0002726375.html), an optional speed trial is full-frame 3:2 **M 26M JPEG** (6240 × 4160), PC Save Image Size **Original**, with L RAW retained on the card if configured. That exceeds 1500 × 2100 print and 4096-long-edge web needs before heavy cropping. It changes the resolution of the station archive. Avoid the 2M transfer option for finals.

## 6. Integration and acceptance tests

**One panel.** Show source, actual model, session state, last complete original, queue depth, storage destination and errors. Include a preview toggle and one-shot Shutter/F8. Display ISO, aperture, shutter, white balance, focus and drive from the body. Enable adjustments only after reading valid choices and verifying the new value. Keep a folder-only mode free of Sony window searches, keyboard shortcuts and preview mirroring.

**One copy of each capture.** Serialize USB operations. Prioritize file transfer over live frames. Store unmodified bytes durably before acknowledging intake. Keep preview frames out of review. Journal a stable capture identity with body, session and camera object or sequence where reliable. A reused buffer handle, timestamp, filename or digest alone is insufficient. On a repeated notification reuse the same source ID. Hold uncertain reconnects for reconciliation. Never resend a shutter after a timeout or automatically delete the card image.

**Reuse the station.** Route validated bytes through [Window.receive](../app.py) to preserve the armed [setup shot](../setup_shoot.py) and regular [Station.ingest](../station.py) routes. Today any incoming JPEG clears the shutter wait. Correlate software requests separately from physical presses before combining them. Preserve the test, print-only and approved Live gates. Camera interruption must leave existing reviews, queued prints and QR work intact.

**Installer.** [Setup.cs](../Setup.cs) extracts a versioned ZIP and runs [Setup.cmd](../Setup.cmd) to create a Python 3.12 x64 environment. [package_setup.py](../package_setup.py) uses an explicit file list. The [EXE workflow](../.github/workflows/setup-exe.yml) downloads a tagged ZIP and checks a pinned hash. Future integration needs a new versioned archive, corresponding installer version and verified hash, dependency and notice updates, clean-machine tests and rollback. A Python edit alone will not refresh the current EXE. Neither the prototype nor its optional camera library is included in Beta 2.

### Hardware test order

1. Record exact model, firmware, Windows edition, driver, USB port, cable, card, camera format and transfer size. Run the same non-sensitive scenes with the current bridge and the alternative. Start offline without a printer or live account.
2. With all Sony desktop apps closed for the direct trial, test ten physical presses before testing F8. Check the file count, dimensions, orientation, card backup and original bytes where a card JPEG is available. Repeat ten software releases individually and ten closely spaced physical shots while review stays open. Repeat with preview enabled.
3. Record time at shutter, transfer complete, review visible and ready for approval. A phone video of camera and screen helps time physical presses. Compare median and slowest shot, focus steals and missing or duplicate files. For a longer trial, compare the 95th percentile over 100 shots.
4. Exercise failed focus, camera sleep, a full or absent card, USB removal during transfer, a process restart, a repeated filename and a different body after reconnect. Stop if a shot is ambiguous. Check media and the local spool before another exposure. Never use guest images to debug these tests.
5. Only after the isolated camera checks pass, repeat [station qualification](../QUALIFICATION.md) with output enabled in stages. Require one unchanged original and one review per intended exposure, zero unintended exposures or foreground switches, correct setup-shot separation and no mismatched print or QR. Keep the working fallback until each model passes individually.
