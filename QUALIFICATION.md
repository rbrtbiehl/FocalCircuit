# Station qualification record

Copy for each tested configuration. Use synthetic or consented images. Record build, date, tester, OS and CPU, camera and firmware, Sony Remote version, printer models and drivers, stock, profile, WordPress configuration and AI model. Exclude secrets and live download links.

| Test | Expected result | Actual / evidence |
|---|---|---|
| Physical and remote shutter, repeated notification | One unchanged local original per exposure | Pending |
| Ten rapid captures with prompts open | All thumbnails, quantities and links remain paired | Pending |
| Move PNG, restart, remove source file | Saved placement and transparent edges survive on both orientations | Pending |
| AI off, suggest, auto, malformed response, late reply | No request when off, only accepted or bounded adjustments, confirmed edit never changes | Pending |
| Queues A=3 and B=1, then tied, then B offline | B first, rotating ties, A when B offline | Pending |
| Three copies of A, one of B, skip C | Four photos, two separate QR sheets, two uploads, three originals | Pending |
| Scan both sheets on two signed-out phones | Correct edited image for each, matching crop and overlay | Pending |
| Unplug USB, fill disk, disconnect internet | Visible hold, verified recovery, no lost original or dead QR | Pending |
| Restart during upload, photo submission and QR submission | Ambiguous actions held for reconciliation, no duplicate output | Pending |
| Jam after first of three copies | Resume remaining two after review, one QR after completion | Pending |
| Restricted event, expired link and direct file | Access denied after expiry and no public original | Pending |
| Clean install and reboot | Complete workflow on each target OS without development tools | Pending |

For each body, follow TESTER.md. Record model and firmware, negotiated USB protocol, driver, physical and F8 counts, failures, resolution, card copies, actual preview motion, verified settings, delay to review and reconnect results. Record wireless results separately. Test that the old shortcut and archive are intact. Do not rely on a simulated exposure for qualification.

Record actual sheet order, outstanding defects, operator approval and release decision.

## Tester release gate · 0.6.1-beta.7

This is an attended engineering trial. Do not run it at a paid event until all relevant rows above pass with actual equipment. Automated coverage includes simulation, fault injection, QR decoding, file checks, a model startup check and UI actions. None of the physical rows above have been signed off.

| Area | Software evidence | Field verification still required |
|---|---|---|
| USB and shutter | Simulated physical and programmatic events, new JPEG detection, F8 remapping and repeat suppression | a7 II, a7R IV and optional a7 III, reconnect, settings, Sony Remote bridge, live preview |
| Setup, preview and logo | Wizard test with simulated services, drag, visibility, opacity, locked size and credentials | Both orientations, actual alignment, test print color and final sign-off |
| Color | Local rendering, AI limits and synthetic patch comparison | OpenAI account, mixed lighting, compare both dry prints, recheck matching after restart |
| Portrait hold | Model loads locally, no-face hold and synthetic blink/gaze scores | Volunteers with open and closed eyes, glasses, groups, profiles and retakes |
| Printing | Simulated rotation, separate monochrome QR, pending and ambiguous results, reprints and pause | G1220 and G1230, verify drivers expose true borderless mode, Standard vs Draft speed, one and multiple copies, jam recovery |
| Delivery | Mocked API, exact domain and bytes, persistent counter, out-of-order completion, offline recovery | Real WordPress credentials, cellular scan, offline interval and later upload, actual pickup process |

On each Windows station, use a consenting test subject and a staging site. Try both 4x6 and 5x7 in separate sessions. Record ten consecutive physical releases, ten mixed-quantity orders, one interrupted upload, one reprint, pause and resume, and a restart. Count paper output and match every filename. Measure time from shutter to preview, approval to first sheet and last photo to scannable QR. Stop testing if a link exposes the wrong file or if an ambiguous job prints twice.

For bug reports include OS, version, printer queue, media, camera body and firmware, steps, expected and actual outcome, and the last visible stage. Redact guest images, names, URLs, IDs and credentials.

### Failure drills

- Compare the Direct USB report with Device Manager on the a7R IV and IVA. Try once with the camera disconnected, then in USB PC Remote mode. Confirm an unrelated Sony device does not block a single supported body. With two supported cameras present, verify no camera opens. Try the Imaging Edge bridge after a failed connection and verify a new JPEG in Review.

- Open Setup tips and follow the Windows checklist. Open Camera from both the toolbar and the light. Verify the chosen Remote window matches the JPEG folder. Switch only after all transfers finish. Confirm a stale selection never fires another camera.
- Check queue name, port and driver in Output. Replace one queue, apply and confirm previously queued work remains assigned. Check that aliases of a numbered USB port cannot be used as two printers.
- Try the named EXE without Python. Check the download link, install Python, click Check again in the same window and verify the shortcut. Try cancellation and retry after a network interruption. Confirm a working Python without the launcher is found. Verify the manual setup ZIP and test Setup.cmd, FocalCircuit.cmd and rollback.


- On the a7R IV use Single Shooting and JPEG Fine. Verify that the 800 ms software hold focuses and transfers exactly one image each for the setup shutter, F8, main shutter and mirror shutter. Try 1200 ms, restart, and check the saved setting. Check Quick tap with pre-focus. Check that losing Remote focus ends the hold and never retries. Inspect the folder before attempting another exposure.

- With Remote showing the a7R IV or IVA shooting controls, click Refresh and verify Show Remote activates the correct window. Test maximized and restored. Open Sony Settings and verify shortcuts stop. Close it and refresh. Verify Copy Remote report omits the title, paths, IDs and photos. Try Use folder only with an existing JPEG. Confirm only a new photo enters Review, the folder stays selected and F8 and Live view are disabled.
- In Sony Remote disable Viewer previews. Verify the physical shutter, top-row 1 in Remote, and Shutter and F8 in FocalCircuit separately. Expect exactly one JPEG each. Confirm one ARW-only transfer warns and RAW plus JPEG imports once. Check focus after the transfer.
- Maximize FocalCircuit, disable both Sony program previews and enable Keep on top. Take three physical shots and one software shot. Confirm no Viewer or Remote window covers review, four distinct files arrive and the Live view checkbox agrees with the main one. Restart and confirm the setting. Try Show Remote, open printer settings, switch back and check that the pin resumes each time. Uncheck it and confirm normal window switching.
- On Windows check for 0.6.1 • Beta 7 in the title. Test the Imaging Edge fallback with a matching Remote window and folder. Move a hand in front of the lens. Record the frame count and confirm motion visually in Window capture, then try Windows thumbnail. Toggle the Sony feed, resize and check the crop. Minimize and close Remote to test error messages. Restore one Remote window and click Reconnect. Take one shot, check return to JPEG review, then disconnect. No shortcut should run against another application.
- Click both printer lights. Check that both selections remain after refresh. Open each driver's preferences, change paper and check the reported size and margins. Restore the correct stock before testing.
- Search Photos by name and filter queued, skipped, completed and reprinted jobs. Confirm the selected preview always matches and browsing never prints.

- Save a Test setup with no login, camera or printer. Confirm the name persists after restart.
- Disconnect the internet. Complete Print only with one printer, then with two. Check that three copies and a two-copy reprint yield five photos, zero QR sheets and no upload entries. Exclude the setup targets from the count. Confirm no local orders upload after returning to Live.

- Pause new output, approve one order, confirm no physical submission, then resume once.
- Verify each status light with a disconnected device or unreachable site. Record recovery times.
- Remove one printer from service. Redirect one order, then all waiting orders. Confirm old system submissions remain under operator control. Record every physical sheet.
- Simulate a spoiled print with a completed order. Replace only the affected photo, then only the QR. Confirm no new upload. Restore the printer after a verified clean sheet and return to Automatic.
- In a test shoot set a custom hotkey, trigger it once and hold it. Count actual exposures. Repeat with the physical camera shutter. Check the saved PNG placement and opacity, hide it for one capture and restore it.

### USB selection checks

Test automatic and manual scans, two distinct cameras, a missing camera after selection, duplicate models without identifiers, and a blocked interface. Verify no shutter or control session starts during scanning. Confirm one JPEG from the selected body and no action on the other. Test route changes while scanning and reconnect after sleep. Record actual results before using at an event.
