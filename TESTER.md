# FocalCircuit 0.6.1 Beta 4 • Direct USB trial

Use this build for an attended test on Windows x64. The Windows driver and physical cameras still need qualification. Close other versions before connecting. This beta uses its own shortcut and **Pictures\FocalCircuit-USB-Beta** for settings, orders and originals. It starts in **Test**, with no account or printer required.

[**Download FocalCircuit-Setup-0.6.1-beta.4-x64.exe for Windows x64**](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/FocalCircuit-Setup-0.6.1-beta.4-x64.exe) · [EXE checksum](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/FocalCircuit-Setup-0.6.1-beta.4-x64.exe.sha256) · [Manual setup ZIP](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/FocalCircuit-Windows-x64-Setup-0.6.1-beta.4.zip) · [Checksums](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/SHA256SUMS)

Read [the software terms](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/SOFTWARE-TERMS.md) and [third-party notices](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.4/THIRD-PARTY.md). For step-by-step help, see the [operator guide](https://github.com/rbrtbiehl/FocalCircuit/blob/v0.6.1-beta.4/GUIDE.md) and [hardware checklist](https://github.com/rbrtbiehl/FocalCircuit/blob/v0.6.1-beta.4/QUALIFICATION.md). [Beta 2](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.6.1-beta.2) remains available for rollback.

## Install

1. Close any running station. Back up the USB beta archive in Pictures\FocalCircuit-USB-Beta. Beta 3 and Beta 4 share that archive. The older Beta 2 archive is separate.
2. Check the unsigned **FocalCircuit-Setup-0.6.1-beta.4-x64.exe** against its **.sha256** file. In PowerShell run `Get-FileHash .\FocalCircuit-Setup-0.6.1-beta.4-x64.exe` in the download folder and compare the full hash. Stop if they differ.
3. Run the installer and review the terms and third-party notices. Click **Accept and install**.
4. Setup looks for standard 64-bit CPython 3.12, 3.13 or 3.14 with pip. If asked, click **Download Python 3.14 x64**, run the installer from [Python.org](https://www.python.org/downloads/release/python-31411/) and choose **Install Now**. Leave FocalCircuit setup open, then click **Check again**. The Python launcher and PATH changes are optional.
5. Stay online while setup installs the libraries, checks the Google model and tests a simulated photo and proof. **Retry** repeats the checks after a failure. For details use **Open setup folder** and read **setup.log**.
6. Use the **FocalCircuit 0.6.1 Beta 4** desktop shortcut for future launches. Keep Python installed.

For the manual package, verify the ZIP against SHA256SUMS. Extract the manual ZIP into a fresh writable folder. Read SOFTWARE-TERMS.md and THIRD-PARTY.md. Run **Setup.cmd**. If a prerequisite is missing, press **D** to open its download or help page, complete the installation, then press **R** to check again. After the self-test passes, open **FocalCircuit.cmd**. This version creates no shortcut.

## Try it without a camera

1. In **Camera**, choose **Simulator → Connect**. Wait for the simulator status.
2. Open **Live view**, change ISO, then click **Simulate body shutter**. A single marked sample should appear in Review. Click **Create test proofs**. Verify **Done** in Print queue.
3. With the station focused outside text fields, press **F8** once. Check for one more shot. Disconnect under **Camera**. Simulator controls demonstrate the workflow. The sample does not simulate optical changes.

## Test each Sony separately

1. Start with the a7R IV or IVA. Repeat for a7 III and a7 II. Close Imaging Edge, Viewer, Remote, other tether tools and photo importers. Connect a single powered body directly by USB data cable. Leave the stock Windows driver installed.
2. Use stills, **Single Shooting**, **JPEG Fine**, full size. On II and III select USB Connection → PC Remote. On IV or IVA use Network → PC Remote Function → USB. Where available choose PC+Camera, Original and JPEG Only transfer. Check that the card retains each photo. Avoid RAW transfers, bursts and guest photos during this trial.
3. Choose **Camera → Direct USB → Connect**. Check the reported model. Take ten different photos using the physical shutter alone. Check one unchanged original and one Review per shot, rotation, resolution and card copies. The active review stays selected while later photos queue. Check **Photos** for all entries.
4. Open **Live view** and check movement. Change a supported setting, confirm on the body and restore it. Click **Read settings** after changing a dial. Press **F8** once and wait for the JPEG. Repeat ten times separately. Do not mix the two shutters during a request. Test failed focus and sleep. Never repeat an uncertain exposure automatically.
5. Compare time from shutter to visible review with the previous workflow. Test ten rapid physical shots, reconnect, a cable interruption with non-sensitive images, restart and reused names. Record counts and the slowest delay in QUALIFICATION.md. Stop on a missing, repeated or misrouted photo.

## Recover or switch

Check **Photos** and the card first. The local **camera-inbox** contains the transfer log, partial downloads and unclaimed originals. After disconnecting, choose **Camera → Recover JPEG** and select one complete file for a local proof. Leave .part files alone. An identical source already in the archive is skipped. A retransmission with a new source can be a duplicate, so compare it before recovery. Import JPEG deliberately creates a new order. No software can guarantee recovery of data that never reached the computer.

For another tether utility choose **Watch a folder**. For the original bridge choose **Imaging Edge** and match its Remote window and destination. **Wireless** is an optional FTPS receiver for compatible bodies. See GUIDE.md for setup. Disconnect one source before starting another.

To go back, finish transfers and exit Beta 4. Open the previous shortcut. Beta 3 shares the USB beta archive. Beta 2 uses a separate archive. Avoid reusing a live event filename prefix across builds. Keep the beta archive until all test shots are reconciled.
