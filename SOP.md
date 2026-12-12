> Historical design brief. See README.md for the implemented workflow, including offline printing, printer matching and web verification.

# Sony event photo station

**Development SOP · Draft 1 · Windows and Linux**

Build a desktop app that turns one Sony shutter press into a locally archived original, an edited photo on WordPress, the requested number of photo prints and **one separate QR sheet per photo**. The only routine prompt asks for the copy count. AI color advice is optional.

This repository contains the specification. Hardware compatibility and physical output remain to be tested.

## 1. Prove the equipment works first

The developer records results for each target computer in [the qualification log](QUALIFICATION.md). Use test images and a staging site.

1. Check the exact camera, firmware, OS and CPU against the [Sony Camera Remote SDK](https://support.d-imaging.sony.co.jp/app/sdk/en/). Review [Sony's terms](https://support.d-imaging.sony.co.jp/app/sdk/licenseagreement_d/en-US.html) before packaging. Keep vendor downloads outside Git.
2. Set the camera to its documented USB remote mode and JPEG capture. Close competing tethering apps. Run the SDK sample and confirm connection, settings readback, remote shutter and full-resolution transfer. **Press the physical shutter as well.** Verify that each press produces a downloadable file while tethered. If physical release fails, record that combination as unsupported until resolved.
3. Install two equivalent photo queues. Check paper, orientation, margins, color profile and driver settings. Submit a test job to each, observe queue counts and compare actual sheets. Test a separate QR page on the same stock or a dedicated printer.
4. Upload a sample edited JPEG to WordPress and scan its QR from a signed-out phone on cellular data. Confirm the image belongs to this capture. Remove the test upload.

## 2. Build in this order

Proposed stack: C++ with Qt 6, CMake and SQLite. Keep device calls, image processing, AI requests, uploads and print monitoring off the interface thread. Use one coordinator per station.

| Milestone | Deliverable | Exit check |
|---|---|---|
| 1 | Simulated camera, persistent job list, local folders and copy prompt | Restart halfway through two captures and retain both identities |
| 2 | Sony USB adapter, connect/reconnect, remote shutter and supported ISO, aperture and shutter speed controls | Physical and software triggers each save one original. Disable unsupported controls |
| 3 | Color presets, overlay editor, print preview and export | Printed reference matches approved crop and overlay |
| 4 | WordPress upload, link verification and QR rendering | Two captures resolve to their own edited files |
| 5 | Native printer adapters, scheduling and recovery | Complete the print tests below on both systems |
| 6 | Optional AI advice and bounded automatic corrections | Pass privacy, timeout and color tests with AI enabled and disabled |
| 7 | Windows installer and Linux package for qualified targets | Clean install, reboot and repeat end-to-end tests |

Create GitHub issues from these milestones. Run simulated tests on Windows and Linux for every pull request. Keep physical device tests as a separate release check. Use synthetic fixtures in CI.

## 3. Configure an event

The operator opens **Event → New**, selects a writable local folder, sets the photo dimensions, crop, color preset and copy limit, then saves a named profile. Check free space and run a sample before opening the station.

- **Camera** shows connection, model, destination and a test shutter. Default to JPEG only. If RAW+JPEG is supported later, pair the files under one capture and process the JPEG once.
- **Color** provides exposure, temperature, tint, contrast and saturation with reset, before/after and save preset. Start neutral. Use a single color-management path per printer to avoid applying the output profile twice.
- **Overlays → Add local PNG** opens a file picker. Copy the transparent graphic into the event assets folder. Drag to position on the final cropped canvas, resize with locked proportions, adjust opacity, hide or remove. Store position and size as fractions of the output canvas and save the layer order. Preview portrait and landscape separately. Warn about clipping and missing files.
- **Printers** lists installed queues. Select only equivalent printers for the photo pool. Configure each queue's stock and printable area. Select a dedicated QR queue or use the photo's assigned printer. Print a calibration sheet.
- **Sharing** selects the WordPress site, delivery method and retention period. Test credentials and guest access. Confirm permission to publish event photos. If sharing is disabled, clearly indicate that QR delivery is disabled too.
- **AI Color** defaults to Off. Configure as described below. Confirm the event permits sending previews to the selected provider separately from permission to publish.

## 4. Process every shutter press

1. **Capture immediately.** Create a unique capture ID and record the camera object identity. Deduplicate repeated transfer notifications. Write to a temporary file in the destination folder, verify decoding, rename atomically and record a checksum. Preserve the original unchanged. Never delete the camera copy automatically.
2. **Prepare the edit.** Snapshot the event settings and asset versions for this capture. Normalize orientation, crop, convert to the working color space and apply the preset. Start eligible AI advice. Composite overlays after all photo corrections so the logo keeps its colors.
3. **Ask “How many copies?”** Show the thumbnail, short ID, quantity controls and a prominent confirmation button. Default to one, allow 1 through the event limit and offer Skip with no upload or printing. Keep capturing while prompts are pending. Bind each answer to its displayed ID. In AI review mode include the suggestion controls here.
4. **Freeze the result.** Save the approved adjustments, quantity and full-resolution edited master. Export an sRGB JPEG with embedded profile and remove GPS and other unnecessary metadata. Use this same composition for web and print. Store originals, edits and QR sheets separately under the event and capture ID.
5. **Publish and verify.** Upload only the final edited JPEG. Generate the QR from the confirmed delivery URL. Save the QR page locally. With a reserved stable link it can be generated earlier, but release it only after verification.
6. **Print photos.** Automatically assign the least busy eligible queue at submission time. Submit the confirmed quantity once. Track all associated spooler IDs.
7. **Print one QR page.** Wait until all photo copies for this capture report successful completion. Submit a separate single-copy job with its own settings. Never inherit the photo quantity. Include a short matching ID on the QR sheet and display it beside the printer name and thumbnail for pickup.
8. **Close the job** when both outputs have succeeded. Show pending, failed and uncertain states separately. Allow deliberate Photo only or QR only reprints with an audit entry.

## 5. Implement AI Color

Under **Settings → AI Color**, provide provider, model, masked API key, Test connection, Remove key, mode, adjustment limits, timeout and event spending cap. Store secrets in Windows Credential Manager or a Linux Secret Service keyring. If secure storage is unavailable, use memory for the session only. Never place keys in event profiles, logs or Git.

| Mode | Operator experience |
|---|---|
| Off | Use the local preset. Make no AI requests |
| Suggest | Show the proposed changes and before/after preview beside the copy count. Apply, edit or ignore them. Confirming without acceptance keeps the preset |
| Auto | Apply valid suggestions inside the configured limits and show the resulting preview. Allow reset before confirmation |

1. Use a vision-capable API through a provider adapter. Send one downscaled, metadata-free, preset-corrected preview before overlay placement. Proposed maximum long edge is 1024 pixels. Send no filenames, location or customer identifiers. Disclose that faces may still be visible.
2. Request numeric changes relative to the preset. Ask for natural skin tones, preserved highlights and correction of unintended color casts. Preserve deliberate lighting. Return zeros if unsure. Use a strict response format such as

   ```json
   {"exposure_ev":0.2,"temperature_delta_k":150,"tint":0,"contrast":3,"saturation":-2}
   ```

3. Start with limits of ±0.5 EV, ±500 K and ±10 points each for tint, contrast and saturation on local ±100 sliders. Validate finite numbers, exact keys, capture revision and limits. Reject the whole proposal on failure. The local renderer applies the same slider operations used for manual edits. AI cannot change pixels directly, overlays, copy count, URLs or printers.
4. While the copy prompt is open, show progress. Use a proposed two-second deadline. On confirmation, timeout, missing key, quota exhaustion, network failure or invalid response, keep the current approved edit and discard late responses. Never revise an already confirmed job. Log status, elapsed time and applied values without image data or secrets.
5. Compare test prints under daylight, tungsten, flash and colored lighting. Approve automatic mode only after checking varied skin tones, neutral grays, highlight detail and consistency across consecutive shots.

## 6. Connect WordPress and generate QR pages

Use a dedicated account with minimum upload rights and a revocable [WordPress Application Password over HTTPS](https://developer.wordpress.org/rest-api/using-the-rest-api/authentication/). Store it like the AI key. Verify TLS and restrict upload destinations to the configured site.

- For public events use [POST /wp-json/wp/v2/media](https://developer.wordpress.org/rest-api/reference/media/) with JPEG data, content type and a unique filename. Save the returned media ID and source_url. Direct media links can be shared by anyone who obtains them.
- For restricted events use protected storage and a WordPress download endpoint that checks an expiring random token. Protect the underlying file too. A QR code alone provides no access control. Test expiry and direct-file denial.
- Fetch the link without administrator cookies. Verify a successful image response and match it to the expected asset, accounting for any configured WordPress resizing. For landing pages test the actual download as well. Never encode credentials or local paths.
- Render a black-on-white QR with a clear border of at least four modules, no logo and no crop. Print “Scan to download your photo” and the short ID outside the border. Verify on two phones at actual print size.
- At event close reconcile outstanding jobs and apply the approved local and website retention schedule. Verify removal of expired public files and cached copies where applicable.

## 7. Schedule and recover print jobs

Read Windows queue counts from [PRINTER_INFO_2.cJobs](https://learn.microsoft.com/en-us/windows/win32/printdocs/printer-info-2). On Linux query CUPS for unfinished jobs per destination and cross-check against [lpstat](https://www.cups.org/doc/man-lpstat.html). Count jobs from all users where permitted. Treat inaccessible counts as unknown.

1. Exclude unselected, incompatible, paused, offline, faulted, nonaccepting or unknown queues. If none qualify, hold the job and alert the operator.
2. Under one scheduling lock refresh counts and add locally reserved submissions still invisible to the spooler. Select the smallest total. Rotate ties. Reserve immediately and remove the reservation once the spooler accounts for it or submission definitively fails.
3. Keep copies together on one printer. Prefer one job with quantity N. If the driver ignores quantity, submit N individually tracked single-copy jobs instead. Never use both methods together.
4. Track completion through native spooler events or IPP job states. Queue disappearance alone is inconclusive. Spooler completion can precede paper delivery. If physical order is mandatory, qualify device-level confirmation or require operator acknowledgment before releasing the QR sheet.

Persist each stage in SQLite before and after external actions. Record capture ID, revision, file paths, checksums, quantity, upload ID, protected link reference, assigned queues, spooler IDs, attempts and timestamps. Use unique action records per capture, revision and output. On restart reconcile unfinished actions before resuming.

| Failure | Recovery |
|---|---|
| USB loss or disk full | Pause intake, preserve partial data, reconnect or free space and verify transfer before editing |
| Website unavailable | Keep the local edit and quantity. Retry confirmed transient failures with increasing delays. Default to holding both outputs. Offer an explicit photo-only override with QR pending |
| Upload result unknown | Reconcile by capture ID with the server before retrying. Use a custom idempotent endpoint for unattended retries or require review if ambiguous |
| Jam, partial output or crash during submission | Hold the QR. Check spooler and actual sheets. Confirm remaining quantity before rerouting. Never blindly repeat the batch |
| QR printer failure | Resume only the QR action after reconciling its previous job. Preserve the original link |

## 8. Release criteria

Complete [the qualification log](QUALIFICATION.md) for every supported configuration. Block release for lost originals, incorrect links, duplicate output, exposure of secrets or failed recovery. Record unresolved driver limitations in release notes.
