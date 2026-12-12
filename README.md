# FocalCircuit

Windows and Linux desktop photo station · tester build 0.1.0-alpha.6

**[Download for Windows x64 (.zip)](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.1.0-alpha.6/FocalCircuit-Windows-x64-Alpha6.zip)** · [Linux x64 (.tar.gz)](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.1.0-alpha.6/FocalCircuit-Linux-x64.tar.gz) · [Release files and checksums](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.1.0-alpha.6)

Sign in to GitHub with access to this private project. If you use the release page, expand **Assets**. The green **Code → Download ZIP** button downloads source code only.

### Start on Windows

1. Download **FocalCircuit-Windows-x64-Alpha6.zip** above. This portable test build is unsigned. See the [Windows preflight and checksum guide](PREINSTALL.md) for verification.
2. Close older FocalCircuit windows. Right-click the ZIP, select **Extract All…** and choose a fresh folder.
3. Open **FocalCircuit-Alpha6** and double-click **FocalCircuit.exe** there. Check that the title bar says **Alpha 6**. Older shortcuts still open the earlier build. Keep the adjacent `_internal` folder alongside the app. No installer or Python setup is required.
4. In **TEST • Files only**, click **New test shot**, then **Create test proofs**. Look for **Done** in **Print queue**. This first test uses no paper or WordPress account.
5. For a USB test, leave Sony Imaging Edge Remote running. Choose **Sony USB folder** in FocalCircuit, select Remote’s JPEG destination, then press the camera shutter. Look for the new image in the preview.

### Sony Remote, printers and photos

- **Keep the station visible.** In Sony Remote open **Tools → Settings → Preview** and clear **Display preview in Viewer**. Also clear **Display preview with the selected program**. Close Viewer once. Keep Remote open and restored. Maximize FocalCircuit and enable **Keep on top** beside **Hotkey** or in **Live view**. It stays enabled across restarts. **Show Remote** temporarily releases it. Set the camera to full-size JPEG Fine. A new ARW without a matching JPEG triggers a warning.
- **Shutter and autofocus.** Set **Drive Mode → Single Shooting** before using the software shutter. Confirm that holding **1** takes one picture in Remote. Choose **Sony USB folder**. On Windows a single click on Shutter or a tap of F8 holds the Sony key for up to 800 ms. Adjust **Hotkey → Sony autofocus hold** and save. It is a timer and cannot confirm focus lock. The physical shutter works independently.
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

On Linux, extract the release tar.gz and open the FocalCircuit directory. If needed, restore executable permission with `chmod +x FocalCircuit` and run `./FocalCircuit`. Keep the adjacent `_internal` folder intact.

1. Click **New test shot** or **Import JPEG**. Review the full bleed crop. Drag a local transparent PNG on the photo and adjust its width and opacity. Hold **Hold for original** to compare.
2. Choose a copy count. **Create test proofs** writes files under Pictures/FocalCircuit. Proof QR codes point to local files and will not open on guest phones.
3. Open **Print queue** to search by ID, status or printer. Select a completed capture and choose **Reprint photos + QR**. Enter the number of photo copies. A reprint reuses the checked files and creates one QR sheet. A separate job ID distinguishes the reprint. The original capture ID stays fixed.
4. **Skip** leaves the original intact. A flagged portrait requires explicit approval. Check all faces yourself. Eye scores are estimates, with reduced coverage for small faces, glasses, angled heads or groups. The software cannot detect every blink or determine where a person is looking with certainty.

## Set up an event

Choose **Shoot setup** and enter a name. A public prefix such as `winter-gala` produces `winter-gala-0001.jpg` and `winter-gala-0001-QR.png`. The station allocates a counter when it archives a capture, so skipped photos leave gaps. It remembers the next number locally. Separate stations should use distinct prefixes. Setup tests have a separate suffix. WordPress renames or mismatched bytes hold QR output for review.

Shoot setup defaults to 4x6 Canon Photo Paper Plus Glossy II. The only other size is 5x7. Confirm the paper type in both driver presets because the app cannot sense the stock. Size and paper type stay fixed throughout live operation. Printer matches are keyed by queue, size and stock. Photos request borderless Standard quality. QR sheets request monochrome Draft on the same size stock, using ordinary margins where available. Only the roughly two-inch code and exact filename carry ink. Actual quality, print speed and ink use depend on the driver and stock.

- **Camera.** Use JPEG and a dedicated tether folder. On Linux set Sony USB PC Remote mode and press USB. Try Shutter, supported exposure controls and Live view. A preview is available between reviews only when the camera supports it. Physical release and transfer while connected must be verified per body. On Windows run Sony Imaging Edge Desktop Remote for USB control and live view, then use Sony USB folder on its JPEG destination. This also works with other tether software. Only new or changed JPEGs in that folder are imported. Avoid watching the archive. Only one tether application may own the camera.
- **Paper.** Set equivalent system queues to photo stock, simplex, one copy, Standard quality and borderless. Match the actual media to the selected 4x6 or 5x7 size. The app outputs 1200 × 1800 or 1500 × 2100 pixels at 300 ppi, swapping dimensions for landscape. Allow for physical overscan around logos. In Output discover and select queues, then check eligibility. The Windows driver must expose edge-to-edge dimensions. The Linux queue must report zero-margin media through IPP or a matching PPD imageable area. A printer with no suitable driver data is excluded. Validate both sizes with physical test sheets.
- **Color.** Set a look in Develop and save the capture preset. Fixed profile repeats it. Local Auto estimates corrections offline from each image. AI Suggest and AI Auto send a resized preview to OpenAI when you enter a session key under AI color. Obtain consent before enabling cloud features. Adjustments never update the baseline unless you save again. Confirming before AI returns locks the displayed edit. AI responses arriving late or outside limits are ignored.
- **Match printers.** In Output choose Match printers. Print one target each on reference A and candidate B. Use a representative review photo. Photograph both sheets in a single frame under even light with locked white balance and exposure. Load that JPEG and click each chart's four crosses clockwise starting at top left, A first. Optional AI review sends only the selected chart panels using the session key. Inspect the suggested relative RGB gains and test the correction before saving. Matching is approximate. Use a fresh uncorrected reference and recalibrate after changing stock, ink or driver settings. The match affects only B's photo output for that queue and paper size.
- **Live delivery.** Set the HTTPS WordPress site root, dedicated media uploader username and application password. Select Live and apply output settings. Photos are uploaded as public media. Disable recompression or redirects on the original uploads. The web JPEG has a maximum long edge of 4096 pixels with no upscaling. WordPress may create a scaled derivative. FocalCircuit looks for the original file and requires the configured HTTPS host, exact filename and byte equality before releasing the QR. Anyone with a public URL can access the photo. Manage permission, file retention and removal on the site and computer.
- **Connectivity.** Photo jobs proceed independently of the network. When the spooler confirms completion, the station queues the upload. On reconnect the background worker retries known connection failures and checks uncertain uploads by media slug. After restart reapply Live with the original account and password. If an upload result remains uncertain, verify the capture ID in WordPress before using Resume / reconcile. Never choose ABSENT without checking. Delayed QR sheets can arrive out of sequence. Match the JPEG filename printed under the QR with the thumbnail, printer and submission time in Pickup. Borderless photos carry no visible ID.
- **Recovery.** If a queue fails or the spooler loses its records, inspect physical output and cancel leftover system jobs before entering a remaining quantity. Resume / reconcile handles each stage separately. Spooler completion does not guarantee paper exit. Do not delete or rename the capture folders. Back up the archive and jobs database with the app closed.

## Build from source

Use Python 3.12 in a virtual environment. On Ubuntu install libcups2-dev and the Qt runtime dependencies listed in .github/workflows/build.yml. Then run

```sh
python -m pip install -r requirements.txt zxing-cpp pyinstaller
python -m pip install --no-deps --only-binary=:all: -r windows-preview.txt
python model.py
python -m unittest -v
python app.py --self-test
python app.py --demo
python build.py
```

The model downloader verifies the Google Face Landmarker checksum. The portable build includes that model. Session keys are memory-only. Do not commit captures, secrets, vendor downloads or deployment configuration. Keep distribution internal pending dependency and model license review.

## Before doors open

In **Live**, the five setup pages check disk and WordPress login, connect and arm a fresh camera test, submit targets to two different queues, collect the operator's color and edge-coverage decision, and verify a public test file and printed QR. Check the physical release even when using Sony Remote. Use an empty watch folder. Keep the test image free of sensitive information. Live readiness requires the operator to scan the actual sheet on a phone. The software cannot observe the physical scan or paper exit. Re-run after changing printers or paper.

**Pause output** holds new submissions while captures and reviews continue. Already dispatched system jobs and network calls can finish. Resume output releases held jobs. After a restart, use Resume / reconcile for held jobs. **Pickup** lists uncollected jobs by photo submission time with their thumbnail, printer, capture ID and QR status. Search by the printed JPEG filename and mark collected after handing over the complete set. Use the queue for reprints.

## Printer recovery and status

The main status strip reports direct camera or recent folder activity, individual printer availability, authenticated WordPress access and disk space. Printer recovery can remove a queue from service, redirect one or all waiting orders, isolate uncertain submissions, replace only damaged sheets and guide the operator through maintenance. A QR follows its photo printer when available. A reroute can send it to another healthy queue. Match by the printed filename. See [Printer recovery](GUIDE.md#printer-recovery).

## Tester package

Use the private GitHub prerelease, verify SHA256SUMS and extract the complete package. On Windows launch FocalCircuit.exe from the extracted FocalCircuit-Alpha6 directory. On Linux start FocalCircuit inside the extracted directory. Read GUIDE.md before physical testing. Use QUALIFICATION.md to record results. Packages are unsigned. No credentials or event files are included.
