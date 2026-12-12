# FocalCircuit 0.6.1 Beta 3 • Direct USB trial

Use this build for an attended test on Windows x64. The Windows driver and physical cameras still need qualification. Close other versions before connecting. This beta uses its own shortcut and **Pictures\FocalCircuit-USB-Beta** for settings, orders and originals. It starts in **Test**, with no account or printer required.

[**Download Setup.exe for Windows x64**](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/Setup.exe) · [EXE checksum](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/Setup.exe.sha256) · [Manual setup ZIP](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/FocalCircuit-Windows-x64-Setup-0.6.1-beta.3.zip) · [Checksums](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/SHA256SUMS)

Read [the software terms](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/SOFTWARE-TERMS.md) and [third-party notices](https://github.com/rbrtbiehl/FocalCircuit/releases/download/v0.6.1-beta.3/THIRD-PARTY.md). For step-by-step help, see the [operator guide](https://github.com/rbrtbiehl/FocalCircuit/blob/v0.6.1-beta.3/GUIDE.md) and [hardware checklist](https://github.com/rbrtbiehl/FocalCircuit/blob/v0.6.1-beta.3/QUALIFICATION.md). [Beta 2](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.6.1-beta.2) remains available for rollback.

## Install

Install **Python 3.12 x64** with the Windows launcher. Compare PowerShell `Get-FileHash .\Setup.exe` with Setup.exe.sha256 before running the installer. Stop if they differ. Launch the unsigned **Setup.exe**, review the terms and continue. Setup downloads dependencies and the portrait model, then tests a simulated exposure and a proof. Allow it to finish. Open **FocalCircuit 0.6.1 Beta 3** on the desktop.

For the manual package, verify the ZIP against SHA256SUMS, extract it fully into a fresh writable directory, review SOFTWARE-TERMS.md and THIRD-PARTY.md, run **Setup.cmd**, then **FocalCircuit.cmd**. The ZIP runs the same station. It does not make a desktop shortcut.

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

To go back, finish transfers and exit Beta 3. Open the previous shortcut. Its archive and settings are separate. Avoid reusing a live event filename prefix across builds. Keep the beta archive until all test shots are reconciled.
