# FocalCircuit

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo.svg">
  <img src="docs/brand/logo-light.svg" alt="FocalCircuit" width="310">
</picture>

**Capture. Print. Deliver.** Camera control, on-site printing, and QR delivery for event photographers.

**Direct USB trial · Windows x64 · 0.6.1 Beta 7**

[**Download FocalCircuit-Setup-0.6.1-beta.7-x64.exe for Windows x64**](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.7/FocalCircuit-Setup-0.6.1-beta.7-x64.exe) · [EXE checksum](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.7/FocalCircuit-Setup-0.6.1-beta.7-x64.exe.sha256) · [Manual setup ZIP](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.7/FocalCircuit-Windows-x64-Setup-0.6.1-beta.7.zip) · [Checksums](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.7/SHA256SUMS)

[Beta 7 prerelease](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.6.1-beta.7) · [Software terms](SOFTWARE-TERMS.md) · [Third-party notices](THIRD-PARTY.md)

The installer checks for Python and guides you through installing it if needed. Try Camera → Simulator before connecting equipment. See [the test checklist](TESTER.md) and [the operator guide](GUIDE.md). The existing [Beta 2 release](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.6.1-beta.2) is a rollback option.

**Beta 7** scans when you open Camera → Direct USB. Choose a detected body and click Connect or double-click the row. Use **Scan for cameras** to refresh. See the [camera selection instructions](TESTER.md).

If Imaging Edge sees your camera but Direct USB fails, use **Copy USB report** in the Camera window. The report shows what Windows and the camera software each found. Keep your installed driver. **Use Imaging Edge bridge** switches to the fallback settings. See [the camera checklist](TESTER.md).

If Sony Remote shows live video but the bridge cannot find it, maximize the shooting window and click **Refresh**. **Copy Remote report** copies diagnostic counts without photos or file paths. To keep shooting, choose **Use folder only** and match Remote’s JPEG destination. Click **Connect**, wait for listening and take a new photo with the camera. F8 and Live view require a working bridge or Direct USB.

![Live controls with the built-in simulator](docs/screenshots/usb-simulator.png)

Setup requires internet access for dependencies and the portrait model. Older portable builds and Linux downloads have been retired. See [software terms](SOFTWARE-TERMS.md) and [third-party components](THIRD-PARTY.md). Installation and use at paid events are permitted. Redistribution and branding rights are reserved subject to the terms.

![Tethered camera, laptop, and event photo printer](docs/brand/event-station-hero.webp)

[Brand board (PDF)](docs/brand/brand-board.pdf) · [Complete brand kit (ZIP)](docs/brand/focalcircuit-brand-kit.zip)

## Program screenshots

These screenshots show the actual Beta 1 interface with a sample photo and local test proofs.

[![Photo review in FocalCircuit with crop, color, overlay and print controls](docs/screenshots/photo-review.webp)](docs/screenshots/photo-review.webp)

| Shoot setup | Print queue |
| --- | --- |
| [![Shoot and output settings](docs/screenshots/shoot-setup.webp)](docs/screenshots/shoot-setup.webp) | [![Completed test proof and edited print preview](docs/screenshots/print-queue.webp)](docs/screenshots/print-queue.webp) |

[![Capture with a tethered camera, print on site, and deliver by QR](docs/brand/capture-print-deliver-dark.png)](GUIDE.md)

## Install and operate

### Start on Windows

1. Close any running station. Back up the USB beta archive in Pictures\FocalCircuit-USB-Beta. Betas 3 through 7 share that archive. The older Beta 2 archive is separate.
2. Check the unsigned **FocalCircuit-Setup-0.6.1-beta.7-x64.exe** against its **.sha256** file. In PowerShell run `Get-FileHash .\FocalCircuit-Setup-0.6.1-beta.7-x64.exe` in the download folder and compare the full hash. Stop if they differ.
3. Run the installer and review the terms and third-party notices. Click **Accept and install**.
4. Setup looks for standard 64-bit CPython 3.12, 3.13 or 3.14 with pip. If asked, click **Download Python 3.14 x64**, run the installer from [Python.org](https://www.python.org/downloads/release/python-31411/) and choose **Install Now**. Leave FocalCircuit setup open, then click **Check again**. The Python launcher and PATH changes are optional.
5. Stay online while setup installs the libraries, checks the Google model and tests a simulated photo and proof. **Retry** repeats the checks after a failure. For details use **Open setup folder** and read **setup.log**.
6. Use the **FocalCircuit 0.6.1 Beta 7** desktop shortcut for future launches. Keep Python installed.

Running the installer again creates a new per-user installation and redirects the Beta 7 shortcut.

### Manual ZIP installation and first test

1. Download the setup ZIP and compare its SHA-256 with SHA256SUMS using the [preflight guide](PREINSTALL.md).
2. Close previous versions and back up Pictures\FocalCircuit-USB-Beta.
3. Extract the manual ZIP into a fresh writable folder. Read SOFTWARE-TERMS.md and THIRD-PARTY.md. Run **Setup.cmd**. If a prerequisite is missing, press **D** to open its download or help page, complete the installation, then press **R** to check again. After the self-test passes, open **FocalCircuit.cmd**.
4. In **TEST • Files only**, click **New test shot**, then **Create test proofs**. Look for **Done** in **Print queue**. This first test uses no paper or WordPress account.
5. For Direct USB, quit Imaging Edge and competing programs, connect one body in PC Remote mode and choose **Camera → Direct USB**. Try a physical shot first. Check **Live view**, available settings and F8. **Simulator** allows offline rehearsal. **Watch a folder** and **Wireless** are physical-shutter alternatives.

**Setup tips** opens the Windows checklist. **F1** opens searchable help. To switch printers, click the status light, check the port and driver, choose **Replace queue…**, then check media and apply output settings. Existing work stays assigned until you reroute it in Printer recovery.

### Updating FocalCircuit

Finish jobs, disconnect the camera, close the app and back up Pictures\FocalCircuit-USB-Beta. Use the named FocalCircuit installer from GitHub Releases and verify the matching checksum. Follow [the installer steps](TESTER.md). Keep the old folder for rollback. Betas 3 through 7 use the same USB beta archive. Run only one station at a time.

### Optional Imaging Edge fallback, printers and photos

- **Keep the station visible.** In Sony Remote open **Tools → Settings → Preview** and clear **Display preview in Viewer**. Also clear **Display preview with the selected program**. Close Viewer once. Keep Remote open and restored. Maximize FocalCircuit and enable **Keep on top** beside **Hotkey** or in **Live view**. It stays enabled across restarts. **Show Remote** temporarily releases it. Set the camera to full-size JPEG Fine. A new ARW without a matching JPEG triggers a warning.
- **Shutter and autofocus.** Set **Drive Mode → Single Shooting** before using the software shutter. Confirm that holding **1** takes one picture in Remote. Choose **Camera**. On Windows a single click on Shutter or a tap of F8 holds the Sony key for up to 800 ms. Adjust **Hotkey → Sony autofocus hold** and save. It is a timer and cannot confirm focus lock. The physical shutter works independently.
- **Live view.** In Remote, **Ctrl+L** toggles the camera feed. Once the picture moves, leave it on and click **Live view** in FocalCircuit. **Automatic** mirrors the Remote window with a frame count and switches to a Windows thumbnail if capture fails. If blank, try the other method or click **Show Remote**, check the picture and **Reconnect**. A new JPEG closes the preview and enters review. Both Windows controls are experimental and require the Sony app. See [Sony's shortcuts](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/6_3_keyboard_shortcuts.php).
- **Printers.** Click **Printers** or a printer status light. Select a queue, open **Printing preferences**, set borderless photo stock and save. Repeat for each printer, select the pool, check media and apply the output mode.
- **Photos.** Click **Photos** or **Print queue** for a searchable list and large preview. Select a pending image and click **Review photo** to work on it. Browsing past jobs does not send a print.

### Set up without WordPress

Close the previous build and extract this release into a new folder. Finish or skip open reviews before starting **Shoot setup**.

- **Test** → **Save test setup** saves your shoot name, filename prefix and paper settings. Import a JPEG or use the camera to make local proof files. No equipment or account is required to save the setup.
- **Print only** → **Continue to camera** tests USB and one or two printers. Approve the test photo, print one target per printer, inspect the sheets and click **Start print-only shoot**. Choose **Print photos** on subsequent shots. Reprints also skip WordPress and QR sheets.
- **Live** adds public WordPress uploads and QR sheets. Only this mode asks for an account.

For a quick paper test without a camera, choose **Output → Print only**, discover and select one or more printers, check the media, then **Apply output settings** and **Import JPEG**. The generated test pattern always stays in file-proof mode.

[Complete offline operator guide](GUIDE.md) · [Hardware qualification](QUALIFICATION.md) · Press F1 for help.

**Test mode is the startup default.** No physical camera, borderless printer pair, real WordPress site or paid AI endpoint has been qualified yet. See [qualification record](QUALIFICATION.md). The [original development proposal](SOP.md) is historical. This guide describes current behavior.

## Run a test

1. Click **New test shot** or **Import JPEG**. Review the full bleed crop. Drag a local transparent PNG on the photo and adjust its width and opacity. Hold **Hold for original** to compare.
2. Choose a copy count. **Create test proofs** writes files under Pictures/FocalCircuit-USB-Beta. Proof QR codes point to local files and will not open on guest phones.
3. Open **Print queue** to search by ID, status or printer. Select a completed capture and choose **Reprint photos + QR**. Enter the number of photo copies. A reprint reuses the checked files and creates one QR sheet. A separate job ID distinguishes the reprint. The original capture ID stays fixed.
4. **Skip** leaves the original intact. A flagged portrait requires explicit approval. Check all faces yourself. Eye scores are estimates, with reduced coverage for small faces, glasses, angled heads or groups. The software cannot detect every blink or determine where a person is looking with certainty.

## Set up an event

Choose **Shoot setup** and enter a name. A public prefix such as `winter-gala` produces `winter-gala-0001.jpg` and `winter-gala-0001-QR.png`. The station allocates a counter when it archives a capture, so skipped photos leave gaps. It remembers the next number locally. Separate stations should use distinct prefixes. Setup tests have a separate suffix. WordPress renames or mismatched bytes hold QR output for review.

Shoot setup defaults to 4x6 Canon Photo Paper Plus Glossy II. The only other size is 5x7. Confirm the paper type in both driver presets because the app cannot sense the stock. Size and paper type stay fixed throughout live operation. Printer matches are keyed by queue, size and stock. Photos request borderless Standard quality. QR sheets request monochrome Draft on the same size stock, using ordinary margins where available. Only the roughly two-inch code and exact filename carry ink. Actual quality, print speed and ink use depend on the driver and stock.

- **Camera in bridge mode.** Select the USB body in Sony Imaging Edge Remote. Click Camera or its status light to pair one Remote window with its own local JPEG destination. Use Show Remote to confirm. Only new or changed .JPG and .JPEG files enter review. Verify physical shutter and live preview with each body.
- **Paper.** Set equivalent system queues to photo stock, simplex, one copy, Standard quality and borderless. Match the actual media to the selected 4x6 or 5x7 size. The app outputs 1200 × 1800 or 1500 × 2100 pixels at 300 ppi, swapping dimensions for landscape. Allow for physical overscan around logos. In Output discover and select queues, then check eligibility. The Windows driver must expose edge-to-edge dimensions. A printer with no suitable driver data is excluded. Validate both sizes with physical test sheets.
- **Color.** Set a look in Develop and save the capture preset. Fixed profile repeats it. Local Auto estimates corrections offline from each image. AI Suggest and AI Auto send a resized preview to OpenAI when you enter a session key under AI color. Obtain consent before enabling cloud features. Adjustments never update the baseline unless you save again. Confirming before AI returns locks the displayed edit. AI responses arriving late or outside limits are ignored.
- **Match printers.** In Output choose Match printers. Print one target each on reference A and candidate B. Use a representative review photo. Photograph both sheets in a single frame under even light with locked white balance and exposure. Load that JPEG and click each chart's four crosses clockwise starting at top left, A first. Optional AI review sends only the selected chart panels using the session key. Inspect the suggested relative RGB gains and test the correction before saving. Matching is approximate. Use a fresh uncorrected reference and recalibrate after changing stock, ink or driver settings. The match affects only B's photo output for that queue and paper size.
- **Live delivery.** Set the HTTPS WordPress site root, dedicated media uploader username and application password. Select Live and apply output settings. Photos are uploaded as public media. Disable recompression or redirects on the original uploads. The web JPEG has a maximum long edge of 4096 pixels with no upscaling. WordPress may create a scaled derivative. FocalCircuit looks for the original file and requires the configured HTTPS host, exact filename and byte equality before releasing the QR. Anyone with a public URL can access the photo. Manage permission, file retention and removal on the site and computer.
- **Connectivity.** Photo jobs proceed independently of the network. When the spooler confirms completion, the station queues the upload. On reconnect the background worker retries known connection failures and checks uncertain uploads by media slug. After restart reapply Live with the original account and password. If an upload result remains uncertain, verify the capture ID in WordPress before using Resume / reconcile. Never choose ABSENT without checking. Delayed QR sheets can arrive out of sequence. Match the JPEG filename printed under the QR with the thumbnail, printer and submission time in Pickup. Borderless photos carry no visible ID.
- **Recovery.** If a queue fails or the spooler loses its records, inspect physical output and cancel leftover system jobs before entering a remaining quantity. Resume / reconcile handles each stage separately. Spooler completion does not guarantee paper exit. Do not delete or rename the capture folders. Back up the archive and jobs database with the app closed.

## Build from source

Use Python 3.12 in a virtual environment. Use a Windows x64 machine. Then run

```sh
python -m pip install -r requirements.txt zxing-cpp pyinstaller
python -m pip install --no-deps --only-binary=:all: -r windows-preview.txt
python -m pip install --no-deps -r wireless-requirements.txt
python model.py
python -m unittest -v
python app.py --self-test
python app.py --demo
python package_setup.py
```

The model downloader verifies the Google Face Landmarker checksum. The setup archive contains project files only. Session keys are memory-only. Do not commit captures, secrets, vendor downloads or deployment configuration. Review third-party licenses before redistributing modified packages.

## Before doors open

In **Live**, the five setup pages check disk and WordPress login, connect and arm a fresh camera test, submit targets to two different queues, collect the operator's color and edge-coverage decision, and verify a public test file and printed QR. Check the physical release even when using Sony Remote. Use an empty watch folder. Keep the test image free of sensitive information. Live readiness requires the operator to scan the actual sheet on a phone. The software cannot observe the physical scan or paper exit. Re-run after changing printers or paper.

**Pause output** holds new submissions while captures and reviews continue. Already dispatched system jobs and network calls can finish. Resume output releases held jobs. After a restart, use Resume / reconcile for held jobs. **Pickup** lists uncollected jobs by photo submission time with their thumbnail, printer, capture ID and QR status. Search by the printed JPEG filename and mark collected after handing over the complete set. Use the queue for reprints.

## Printer recovery and status

The main status strip reports recent camera folder activity, individual printer availability, authenticated WordPress access and disk space. Printer recovery can remove a queue from service, redirect one or all waiting orders, isolate uncertain submissions, replace only damaged sheets and guide the operator through maintenance. A QR follows its photo printer when available. A reroute can send it to another healthy queue. Match by the printed filename. See [Printer recovery](GUIDE.md#printer-recovery).
