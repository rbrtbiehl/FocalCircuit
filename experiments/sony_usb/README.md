# FocalCircuit USB camera trial

This is a separate engineering test for the [camera research](../../docs/sony-tethering-research.md). It does not update FocalCircuit or replace Setup.exe. It never prints or publishes. The Windows USB path has not been tested with a physical camera. Keep the event station and guest photos out of this trial.

![Camera panel in simulator mode](simulator.png)

## Run the simulator first

From the root of the research folder or source checkout, use the existing project Python environment if available. Run `python experiments/sony_usb/panel.py`. A standalone Windows test can use these PowerShell commands from the same root with Python 3.12 x64 installed. This creates a separate environment and downloads the listed libraries from PyPI.

```powershell
py -3.12 -m venv .trial
.\.trial\Scripts\python.exe -m pip install --only-binary=:all: PySide6-Essentials==6.12.1 "Pillow>=10.2,<13"
.\.trial\Scripts\python.exe experiments\sony_usb\panel.py
```

The simulator uses the included FocalCircuit sample still. Try **Simulate shot** or **F8**, then **Sample preview** and **Disconnect**. It has no device access and saves no photos. Exposure, focus and storage values are examples. The panel displays settings read-only in both modes.

## Optional USB test with a real camera

This path uses the [AlphaWire Python package](https://pypi.org/project/awire/0.1.2/) and an existing Windows camera driver. No Sony SDK, Imaging Edge window, driver installation or elevated privileges are built into the panel. AlphaWire's device discovery can issue a local network discovery request even though the panel selects USB devices only. Test offline on a spare machine. Leave the working driver in place if discovery fails. The default simulator does not load AlphaWire.

1. Use a test card with space and no irreplaceable images. Set the camera for USB PC Remote, still photos, full-size **JPEG only**, **Single Shooting** and PC+Camera if offered. Check backup on the actual card. Older cameras may have only a computer copy. Close other camera software. Attach just one of the bodies listed in the research.
2. In the isolated Windows trial environment run the commands below. The check script uses mock devices. The last command opens the real-camera panel, initially disconnected.

```powershell
.\.trial\Scripts\python.exe -m pip install --only-binary=:all: awire==0.1.2
.\.trial\Scripts\python.exe experiments\sony_usb\check_panel.py -v
.\.trial\Scripts\python.exe experiments\sony_usb\panel.py --usb
```

3. Click **Connect USB**. Confirm the reported model. The panel creates a fresh folder per connection under the Windows Pictures location in `FocalCircuit-USB-Trials`. Check whether that location is cloud-synced. Use non-sensitive test subjects. The panel reports a model inferred from a recognized Sony USB product ID. It cannot identify the photographer or certify a card copy.
4. Press the physical shutter once. Wait for one local JPEG, check its full dimensions and compare the card. Try **Live view** separately. With the body idle and after the previous download, try **Take one photo** or **F8** once. Do not press both shutters simultaneously. Check the card and trial folder before retrying a failed shot. Allow transfers to finish before disconnecting.
5. For a separate handoff test only, open the station in **Test** mode and have its **Camera** dialog watch the exact trial folder before taking a new picture. Keep Imaging Edge closed. Use the panel or physical shutter. FocalCircuit's existing F8 still targets Sony Remote. On reconnect select the new trial folder.

## What this trial establishes

- The same PySide6 panel can drive the simulator or call a USB library on a worker thread. The panel can read available camera settings, request a preview, poll for physical captures and request a single exposure. Missing properties or incompatible drivers can disable the workflow.
- The software shutter checks drive mode, uses reported focus state unless the lens is in manual focus, attempts to release both buttons even on errors and never automatically repeats a shutter request. Actual focus and camera behavior remain unverified.
- USB transfers are written as unique `.part` files, flushed, checked for a JPEG ending and decoded before rename. An unexpected or damaged file can remain as `.part`. Stop and inspect any such file. Live preview frames never enter the output folder.
- Limitations include unqualified USB timing, possible native driver stalls, no duplicate reconciliation across reconnects, no reliable attribution of simultaneous shutter events, no command to change exposure values and no automatic recovery. AlphaWire's release code cautions about older body timing. An isolated test process limits the impact on existing jobs. No production readiness is implied.

The normal release does not include this experiment. The source checkout also has a separate [folder benchmark](../../docs/sony_intake_benchmark.py) requiring the station modules. See the [full comparison](../../docs/sony-tethering-research.md) for results and the proposed integration sequence.
