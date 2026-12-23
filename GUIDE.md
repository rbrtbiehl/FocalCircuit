# FocalCircuit operator guide

## Start here

**FocalCircuit 0.6.1 • Beta 7 for Windows x64.** Open **Setup tips** on the main toolbar for the Windows checklist. Click a camera or printer light for its connection settings. **Updates** checks for a new Windows release.

FocalCircuit is a test build for attended event photography. Press **F1** anywhere to open this guide. Search by keyword, select a topic and press Enter to find the next occurrence. Hover over a control for a short explanation.

**First rehearsal.** Start in Test. Click New test shot. Change exposure, choose two copies and click Create test proofs. Open Print queue and select the completed row. Open its folder and check for two simulated photo prints and one QR proof. Test QR links point to files on this computer. They cannot deliver photos to guest phones.

**Without WordPress.** In Shoot setup choose **Print only** for physical photos. Choose **Test** for local proof files. Both work without signing in. The app starts in Test on every launch. Keep color on Fixed or Local Auto if you also want to avoid sending previews to an AI service.

**First live setup.** Select Live to publish. Keep one test subject available and use the actual USB cable, cameras, printers, paper, WordPress account and venue lighting. Obtain permission to publish the test image. Proceed only when the correct photo opens on a signed-out phone.

**At each shutter press.** Check the eyes, crop, color and overlay. Set the photo count and approve once. Print only ends after the photo copies. Live also queues the public JPEG and waits for a verified link before printing one matching QR page. A delayed QR may arrive after other photos. Use Pickup to identify the correct order.

## Requirements

- Use a Windows x64 computer with Windows printer drivers for physical output. Imaging Edge is optional. Test the complete workflow on your specific Windows version. An automated build does not certify a physical station.
- For an initial field trial, plan for a recent four-core CPU, 16 GB RAM, an SSD, a 1280 × 800 or larger display and continuous power. These are planning targets. Measure actual throughput before taking paid orders.
- Reserve space for originals, printed and web versions, QR files, test proofs, calibration images and backups. Measure a ten-photo sample and multiply its average by the expected count, then leave extra space. Setup blocks below 1 GiB free. That threshold alone does not ensure sufficient space for the event.
- Use one USB-tethered Sony body, a data-capable cable, stable power and JPEG capture. Target bodies are a7 II (ILCE-7M2), a7 III (ILCE-7M3) and a7R IV (ILCE-7RM4 or RM4A). A supported USB control entry alone does not confirm physical shutter transfer or live preview. Test each firmware and body. Additional bodies require a successful Sony Remote transfer test.
- Use one or two physical printers for Print only, or two for Live. Give each Windows queue a distinct name. Target models are Canon PIXMA G1220 and G1230. Have matching ink, stock, spare sheets and a working Windows driver for each printer. Print a system test sheet before launching the station.
- Live delivery requires a reachable HTTPS WordPress site, an uploader account and a WordPress application password. An OpenAI API key is optional. Local Auto and portrait checks work without a cloud key.
- The Windows installer needs a working internet connection to PyPI, files.pythonhosted.org and storage.googleapis.com. Allow several GB for installation and reserve extra space for photos. Windows N/KN may need the Media Feature Pack.

## Windows setup checklist

Use Windows x64 with internet access for setup. The installer checks for standard 64-bit Python 3.12, 3.13 or 3.14. If prompted, click **Download Python 3.14 x64**, run the Python.org installer with pip, then return to setup and click **Check again**. Leave Python installed. See [the installation checklist](TESTER.md) for checksum verification, terms and the manual ZIP option.

1. **Start safely.** The station opens in Test. For a paper-free rehearsal click New test shot, then Create test proofs. Check Print queue for Done. Choose **Print only** for physical photos without a website. Use **Live** only when the WordPress account and public photo hosting are ready.
2. **Choose a source.** Use Camera → Simulator to rehearse without equipment. For Direct USB, quit Imaging Edge and all tether apps. Connect one powered body in USB PC Remote mode. Set stills, JPEG Fine, full size and Single Shooting.
3. **Connect.** Choose Camera → Direct USB → Scan for cameras → select a body → Connect. Wait for the body name. Try the camera shutter, then Live view and F8 separately. Finish or skip each review before Shoot setup.

4. **Identify each printer.** Install the Canon driver for each printer. Click Printers or a printer light. Check the port and driver under the list. Use System printers to name queues Booth A and Booth B. On Windows 10 look in Settings → Devices → Printers & scanners. Test one device at a time to match each label to its physical tray.
5. **Load matching stock.** Use 4x6 by default or 5x7 for the whole shoot. Check Photo Paper Plus Glossy II, color, Standard, borderless, one copy and single-sided printing in Printing preferences for each queue. Select the pool, then Check media and queues. The software cannot see paper or ink.
6. **Rehearse the shoot.** Open Shoot setup. Enter the shoot name and confirm the filename prefix. Choose the output mode. For real printing, approve a fresh shot and logo placement, select the queues, print and inspect the targets, then match colors if needed. For Live, scan the test QR on a signed-out phone. Confirm Ready for shoot only after checking the actual results.

F1 opens help for the current task. Camera settings, paper and print settings, the setup wizard, portrait holds and queue recovery each have a section. For a managed PC, use your administrator’s approved deployment process.

Official resources include [Sony USB connection instructions](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/4_1_connection.php), [Canon G1220 support](https://www.usa.canon.com/support/p/megatank-pixma-g1220) and [Canon G1230 support](https://www.usa.canon.com/support/p/pixma-g1230).

## Camera connection and test

This beta stores settings and photos separately under **Pictures/FocalCircuit-USB-Beta**. Start in Test. The camera light and **Camera** button open the same panel. Wait for transfers, disconnect the current source, then switch. A listening folder or FTPS server confirms only that the receiver is open.

**Direct USB.** Close Imaging Edge and any other import utility. Connect one supported target in stills mode and choose Single Shooting, full-size JPEG Fine. On [a7 II](https://helpguide.sony.net/ilc/1450/v1/en/contents/TP0000226675.html) and [a7 III](https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001667702.html) use USB Connection → PC Remote. On [a7R IV](https://helpguide.sony.net/ilc/1930/v1/en/contents/TP0002728092.html) or [IVA](https://helpguide.sony.net/ilc/2060/v1/en/contents/TP0002728092.html) choose Network → PC Remote Function and USB. Select PC+Camera, Original and JPEG Only for RAW+JPEG where available. Verify card backup. AlphaWire discovery can send local network discovery traffic. Only a single recognized USB body is opened. No driver is replaced.

On an a7R IV or IVA, turn **Ctrl w/ Smartphone** off and check both **PC Remote → On** and **PC Remote Cnct Method → USB**. Sony Remote can also use Wi-Fi. Direct USB requires a USB connection.

1. Close Imaging Edge Remote and other tether apps. On the a7R IV or IVA choose Network → PC Remote Function, enable PC Remote and choose USB. Connect with a USB data cable.
2. Open **Camera → Direct USB**. The camera list scans automatically. Click **Scan for cameras** to refresh after plugging in a body. Scanning does not start a remote shooting session.
3. Select a row and click **Connect**, or double-click the row. Watch the panel check the selection, open USB, start PC Remote and read settings. Wait for **Camera ready**. Take one physical test shot and confirm the full JPEG arrives before trying Live view or F8.
4. **Windows only** means Windows recognizes the device but the camera interface is unavailable. Disabled rows cannot be opened. Use **Copy USB report** with the displayed error. Keep your current driver installed.

Only one session runs at a time. An eight-character identifier helps distinguish bodies when a serial is available. It is derived locally and the USB report omits it. For **Model only**, the camera does not provide a serial. A replacement of the same model cannot be distinguished. Connect one body at a time if uncertain. After swapping cameras, scan again. Disconnect before switching sources.

**If Windows and FocalCircuit disagree.** Leave the working Sony driver installed. The Camera panel stays open after a failed USB scan. **Copy USB report** copies a local summary without serial numbers, network addresses or filenames. If Windows sees the body but Direct USB cannot open it, let all transfers finish, unplug and reconnect once. If needed, open Sony Remote, click **Use Imaging Edge bridge**, select the matching Remote window and JPEG folder, and connect. The bridge requires Remote to stay open. No driver change is needed to use the bridge.

Click **Connect** and wait for the model and protocol. Test a physical press first. **Live view** shows in-camera frames and controls in the station. **Back to review** exits without taking a picture. The first JPEG also returns to review. Earlier open orders stay selected. **Photos** shows new reviews. Preview frames do not enter the queue. The preview counter measures frames received. Check actual movement.

Adjust ISO, aperture, shutter speed, white balance and focus only when the camera supplies writable choices. Selection applies immediately. Check the readback and use **Read settings** to refresh after adjusting a dial. Other entries are informational. Disabled values may depend on the lens, shooting mode or driver. Use the body for settings the panel cannot change.

**Shutter** or **F8** requests one single exposure. The USB driver checks focus unless set to manual. Avoid pressing both shutters at once. The driver cannot prove which shutter produced the next JPEG. Uncertain transfers can be held. There is no automatic retrigger. On a timeout, compare the card, Review and camera-inbox before reconnecting. Use **Camera → Recover JPEG** while disconnected to inspect unclaimed files as local proofs. Keep partial files for investigation. Check TESTER.md before hardware testing.

**Simulator** uses the installed sample artwork and the same worker process, transfer path and Review. Use the body simulation button or F8. It makes local proofs. Disconnect before Shoot setup.

**Watch a folder** listens for new complete JPEGs in one flat local directory. Choose a fresh folder outside the archive. Set the other tether program or receiver to use unique filenames. The camera shutter is the only trigger for this source. The station does not search for Remote or use keyboard shortcuts here.

## Wireless transfer

Use a private camera network and dedicated test equipment. Automatic FTP is a candidate for a7 III with firmware 4.00 or newer and a7R IV or IVA. Use USB for a7 II. This trial implements explicit FTPS uploads only. There is no software shutter or live view over this route.

1. Select **Camera → Wireless**. Enter the private IPv4 addresses of this station and one camera. Reserve both addresses. **Save cacert.pem** to the card root and import the public certificate using the camera menu. Importing a root can replace a trusted certificate. Check your existing configuration first. Never install this trial certificate in Windows.
2. Set the camera to the station address, port 2121, user **camera** and the session password shown under **Show / hide**. Use Secure Protocol, reject certificate errors, passive mode, Standard hierarchy, binary JPEG only and automatic transfer. Leave the remote directory at root. Use a fresh session password and certificate after restarting the app or changing station IP. The certificate expires after seven days.
3. Click **Connect** to listen. Only the selected camera should have network access to TCP 2121 and passive TCP 50100–50109. Do not forward ports. The station does not change firewall rules. A connection or credential error is a reason to check configuration or use USB. Leave certificate checks enabled. A camera that cannot negotiate this configuration requires another route.
4. Check a full-size physical shot and card copy. File limit is 96 MiB. Reconcile delayed photos after reconnecting. A camera transfer status cannot confirm Review. Use **Disconnect** to stop the receiver. See [Sony server settings](https://helpguide.sony.net/di/ftp/v1/en/contents/TP1000558790.html), [certificate import](https://helpguide.sony.net/di/ftp/v1/en/print.pdf) and [automatic transfer](https://helpguide.sony.net/di/ftp/v1/en/contents/TP0002043783.html).

## Imaging Edge fallback

**Connect the bridge.** Disconnect Direct USB. In Sony Remote, connect the camera and confirm that you see its shooting controls. Choose an empty local folder in [Image Save Settings](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/4_3_panels.php). Set the camera to send full-size JPEGs to the computer. Close settings and leave the shooting window restored. In FocalCircuit choose **Camera → Imaging Edge → Refresh**. Check the correct camera with **Show Remote**. Choose the same folder under **JPEG destination** and click **Connect**. Wait for listening before taking a new shot. The station remembers the folder locally. A window selection lasts only for this connection.

**Remote is open but missing from the list.** Maximize the shooting window on the same Windows desktop and click **Refresh**. Run both programs normally. Click **Copy Remote report** to copy counts of Remote processes, recognized windows and window checks. The report excludes window titles, paths, process IDs, photos and camera serial numbers. Paste it with the displayed message when requesting help. The report stays on the clipboard until you share or replace it. Leave the USB driver in place.

**Continue without window controls.** Click **Use folder only** to switch to **Watch a folder**. The folder you entered stays in place. Check that it matches Remote’s destination, then click **Connect**. Wait for listening, press the camera shutter once and check for a new file and one new Review entry. This route needs no Remote window detection and provides no F8 or Live view. If the JPEG never reaches the folder, check the Sony save and transfer settings first.

**Multiple cameras.** Work with one selected camera at a time. If several Remote windows are open, select one explicitly. Use Show Remote to check the body and save path. Give each body its own folder. The station cannot determine which camera produced a file in a shared directory. If the selected window disappears, choose Camera, wait for all transfers, Disconnect, then Refresh and select the correct window and folder again. Automatic requires a single visible Remote window for controls.

**JPEG intake.** Connect to a dedicated local directory outside the archive. The chooser lists folders only. Only new or changed .JPG and .JPEG files enter the queue. Use **Watch a folder** if the camera window cannot be found. Use Import JPEG to recover earlier files after checking for duplicates.

**Keep Viewer closed.** In Imaging Edge **Remote**, go to **Tools → Settings → Preview**. Clear **Display preview in Viewer** and **Display preview with the selected program** if checked. Close Viewer, leave Remote running and take a new picture. [Sony's FAQ](https://support.d-imaging.sony.co.jp/app/imagingedge/en/faqs/) covers the Viewer option.

**Keep FocalCircuit in front on Windows.** Maximize the station. Turn on **Keep on top** beside **Hotkey** or at the bottom of **Live view**. Both switches share a setting that is saved on this computer. Leave Remote running behind FocalCircuit. This keeps the station above ordinary windows without closing or minimizing Sony software. Test three physical shutter presses. Confirm three JPEGs and no Viewer pop-ups.

Use **Show Remote** for an intentional switch. The pin pauses for that action, opening files and printer settings. It resumes when you return. To work in another app, uncheck **Keep on top**. Disable it to inspect any hidden Sony or printer error dialogs if capture or printing stalls. The pin does not block system prompts or other topmost windows. Software shutter and feed shortcuts still give Remote keyboard focus briefly. The physical shutter does not need that shortcut.

**JPEG only.** Choose JPEG Fine at full resolution on the camera. ARW files are ignored. If the folder receives an ARW alone, the station warns you. The station cannot change the camera's file format through a folder connection. If you keep RAW on the card, use full-size JPEG-only transfer where the body offers it. See the [a7R IV PC Remote options](https://helpguide.sony.net/ilc/1930/v1/en/contents/TP0002728092.html).

**Windows live view.** Leave the selected Sony Imaging Edge Remote window open and restored. Close settings dialogs. Confirm the picture moves there. Press **Ctrl+L** in Remote only if the picture is hidden. In FocalCircuit click **Live view**. No WordPress, printer or folder setup is required to see this window.

- **Automatic** first tries **Window capture**. The frame counter shows updates from the Remote window, including its controls. Move a hand in front of the lens to confirm the camera feed itself is moving. Only the Remote window is mirrored. Preview frames stay in memory and never enter the output queue.
- **Windows thumbnail** is an alternative that uses the Windows desktop compositor. Automatic switches to this method on a capture error or after five seconds without a new frame. Check motion visually because thumbnails have no frame count.
- If the picture is black or frozen, choose the other method. **Show Remote** brings Sony to the front. Close any dialogs and make sure live view is on. Return to FocalCircuit and click **Reconnect**. **Toggle Sony feed** sends Ctrl+L once and can turn off a working feed. If both methods fail, use Remote for framing and report the message, Windows build and Sony version.
- Choose **Camera** for capture and review. A new JPEG closes the preview and enters the review queue. Judge color, print crop and overlay on the captured JPEG. **Back to review** closes the preview without taking a picture.

**Shutter and Hotkey.** The camera’s own shutter is the normal trigger. The large Shutter button and F8 also request an exposure. Choose Hotkey, press your preferred key combination and save. Use a function key to avoid interfering with text entry. The shortcut works in the station and Windows Live view outside editing fields, menus and modal dialogs. It ignores auto-repeat. It does not approve or print a job.

**Sony autofocus hold on Windows.** Before testing, set the camera's [Drive Mode](https://helpguide.sony.net/ilc/1930/v1/en/contents/TP0002711838.html) to **Single Shooting**. Continuous drive may produce several pictures from one hold. Keep the camera in still-photo mode. In Remote check that holding the top-row **1** produces one JPEG. Back in FocalCircuit, choose **Hotkey → Sony autofocus hold** or **Shutter settings** in the camera step. Start at 800 ms. Click **Save shortcut**, then tap F8 or click Shutter once. There is no need to hold F8.

If the lens is still focusing when the key is released, try 1200 ms and repeat with a clearly lit subject. Use the shortest reliable hold. The control accepts 0 (Quick tap) through 3000 ms and saves the choice for the next session. This sets the maximum time the app holds **1** in Remote. It cannot sense focus lock and does not change shutter speed, physical shutter operation or autofocus settings. The hold ends early if a JPEG arrives, Remote loses focus or you disconnect the station. The timeout allows 12 seconds plus the hold duration for a JPEG. There is no automatic retry. Check the camera and destination folder before retrying.

Press the top-row **1** in Remote first. If it fails, check still-photo mode, autofocus and the physical shutter. If it works, select **Camera** and try **Shutter** or **F8**. Remote briefly takes focus for the [Sony shortcut](https://support.d-imaging.sony.co.jp/app/imagingedge/en/instruction/6_3_keyboard_shortcuts.php). Run both apps normally, keep Remote out of text fields and close dialogs. The bridge sends once, with no automatic retry. Check whether a photo was actually taken before pressing again. Both the mirror and the shutter bridge require testing with your installed Remote version.

**Camera → Disconnect** ends capture intake and clears the selected window. Let active transfers finish, then reconnect and test again. If an image appears twice, stop the second import and compare the original and archive. Never run two intake paths for the same camera. Manual Import JPEG creates a new capture intentionally.

## WordPress setup and privacy

1. Create a dedicated WordPress user with media upload rights. Generate an application password under that user's profile. Store it in a trusted password manager and revoke it when the station is retired. Do not use the main site password.
2. Enter the canonical HTTPS WordPress root, including the subdirectory when applicable. For example, use `https://photos.example.org`. Do not append wp-admin, wp-json, a gallery slug, a query or a fragment. Enter the uploader login and application password. The station keeps passwords and AI keys in memory for this session.
3. Verify that authenticated REST requests work through the host and any proxy. Setup checks the current user. The live test uploads to the media endpoint, then fetches the original without credentials. The upload is a public media file. The QR points directly to that file. No gallery, access token, login or automatic expiration is added.
4. The photo filename, HTTPS host and file bytes must match. A normal WordPress scaled derivative is acceptable when WordPress supplies the original name. Disable original-file recompression, URL rewriting, media offloading to a different domain and redirects for this path. Recheck anonymously from a phone.
5. Predictable filenames may be guessed. Confirm informed permission for public distribution before enabling Live. Do not use this public flow where private delivery is required. Keep site retention and local backups under event policy. Deleting the media breaks existing QR codes. Remove test uploads manually when appropriate.

See [WordPress application passwords](https://developer.wordpress.org/rest-api/using-the-rest-api/authentication/) and [media endpoint](https://developer.wordpress.org/rest-api/reference/media/).

## Shoot setup wizard

**1 · Shoot and output.** Finish or skip the current review before opening Shoot setup. Enter a shoot name and check the filename prefix. Winter Gala becomes winter-gala-0001.jpg. Use different prefixes on different computers. Choose 4x6 or 5x7 and confirm the paper type.

- **Test** → **Save test setup** checks free space and saves your settings immediately. No camera or printer required. Import a JPEG or use Camera for new shots. Proof filenames include -proof.
- **Print only** → **Continue to camera** checks disk space and goes to the USB test. No login, site check, upload, or QR sheet. Orders finish after printing and stay out of the upload queue. Existing Live orders wait for Live mode with the original account.
- **Live** → **Check station and sign in** checks disk space and authenticates WordPress. Only this mode publishes.

**Quick paper test without a camera.** In the main window choose **Output → Print only**, click **Discover printers**, select the matching queues, check the media and click **Apply output settings**. Click **Import JPEG** and review the photo. **Print photos** uses real paper. New test shot always produces local proof files. Manual setup skips the readiness checks.

**2 · Camera.** Open Camera to confirm the Remote window and JPEG folder. Wait for listening and press the physical shutter or click Test shutter. Review the preview. Use the actual event lighting. The wizard arms automatically on this step. To retake, click Arm capture.

**Shoot logo.** Click Load PNG on the test photo page. Drag over the photo, choose a width and set the opacity. Show logo toggles the graphic without erasing the settings. Check both print edges before approval. The wizard uses the current logo on the targets and test upload, then stores it when live setup succeeds. During the shoot use Develop → Show logo for a single shot. To change subsequent shots as well, click Save as capture preset. Rearm to replace a bad test before approval. The wizard uses a separate test filename, so it does not consume the guest counter.

**3 · Printers.** The list loads automatically. Click Discover printers to refresh. Select one or two printers for Print only, or two for Live. Confirm the trays and driver preferences. Print one test target per printer. Each contains the same photo and reference patches. Check border coverage, banding and clipping.

**4 · Match.** With two printers compare the sheets. Open color matching if needed. Retest the proposed correction, then save it. Confirm the physical checks. **Start print-only shoot** verifies the camera, disk and printers and completes setup. In Live, the next action uploads a public test image and prints one QR sheet on A.

**5 · Scan (Live only).** Use a phone signed out of WordPress, ideally on cellular data. Scan the printed QR and compare the opened image and filename to the station. Confirm only after success. Final checks repeat authentication, download, disk, camera intake and queue eligibility. Ready for shoot applies to this configuration and depends on truthful operator checks. Repeat setup after changing stock, printers or camera.

Closing the wizard does not undo submitted prints or delete uploaded media. Check the test folder and site before repeating a failed submission. The wizard prepares live output. Manual Output settings are also available for restoring a previous session. They do not certify physical readiness.

## Paper and print settings

Click **Printers** or a printer status light to open Output and discover installed queues. A light focuses that queue and preserves the selected pool. Click list rows to select or deselect them. Check the current port and driver below the list. Two queues pointing to the same numbered USB port are blocked. Verify physical identities manually for network ports and shared printers.

**Change a connection.** Click the status light of the printer being replaced. Choose **Replace queue…**, pick an unselected Windows queue and verify the port. Check media and click **Apply output settings**. Existing queued orders keep their assignments. Use Printer recovery to redirect waiting work. Changing a physical port or driver is a Windows setting under System printers. Repeat Shoot setup and check color before resuming.

**Driver setup.** **System printers** opens the system settings if a printer is missing. Select the first queue and click **Printing preferences** to open its driver. Set borderless, the selected size, glossy stock and Standard quality. Save and repeat for each queue. Select the printers you want active. Run **Check media and queues**, correct any size, margin or connection warnings, and click **Apply output settings**. For physical prints choose **Print only** or **Live**. Test stays local. The same driver controls are available on the wizard printer page.

**Default** is 4 by 6 inches with Canon Photo Paper Plus Glossy II. The other size is 5 by 7 inches. Set the same size and type in both printer drivers and on both physical machines. Keep them fixed for the entire live shoot. The station cannot sense the paper in the tray. Use a different named queue for replacement hardware and recalibrate.

Photos request Standard color quality at 300 ppi, 1200 × 1800 or 1500 × 2100 pixels, with landscape dimensions swapped. Borderless drivers can enlarge the image and trim edges. Keep essential text, faces and logos safely inside the frame. Measure the real overscan on both devices.

The QR uses a separate, compact one-bit page with the exact JPEG filename below the code. The job requests monochrome Draft and can use ordinary margins on the same stock. The driver may override quality or consume color inks. Check actual scan speed and print quality. Leave the quiet zone around the QR clear.

**Discover printers** refreshes the system list. Select only interchangeable queues. **Check media and queues** shows eligible names and current job counts. The photo scheduler chooses the lowest count and rotates ties. The QR goes to the same queue as its photo. A busy or offline printer may delay pickup. A spooler job can represent several copies.

## Color matching

Match a candidate printer B to an uncorrected reference A. Use the same paper, quality and lighting. First check nozzles, ink levels, alignment and drying. Do not use a software profile to hide clogged nozzles or banding.

1. Print both targets. Put A on the left and B on the right under even, diffuse light. Photograph both prints together, flat and straight-on, with locked exposure and white balance. Avoid reflections. Keep the four crosses on each chart visible. Use a separate phone or a non-tethered file for this measurement to avoid adding the chart to the guest queue.
2. Load the pair JPEG. Click A's top left, top right, bottom right and bottom left crosses, then B's in the same order. Reset marks if any are misplaced.
3. Inspect the extracted panels. The software compares median channel measurements over 24 patches and limits each RGB gain to a 12 percent change. The difference is a simple channel error, not a calibrated Delta E measurement.
4. Optional AI review sends the selected chart panels to OpenAI using the session key. Retake if glare or exposure makes the result unreliable. Test correction before saving. Save B correction applies to that printer, size and paper only. Clear match removes it. Existing web files and QR pages do not receive printer color corrections.
5. Repeat for each additional printer against the same reference. Recalibrate after replacing ink, changing driver settings or changing paper. For critical color work use a measured printer profile and controlled viewing light.

## Develop and overlays

- **Fixed profile** repeats your saved look. **Local Auto** adds an offline estimate for each frame. **AI Suggest** proposes changes to review in AI color. **AI Auto** applies valid deltas if they arrive before confirmation. Save as capture preset explicitly updates future photos. Existing captures retain their intake settings.
- **Hold for original** compares the cropped original and edit. The histogram shows luminance from dark on the left to bright on the right. Hard peaks at the ends can indicate lost detail. Check both faces and bright backgrounds.
- **Crop position** moves the framing along the excess dimension. The print fills the paper. Exposure is measured in hundredths of a stop. Warmth shifts blue/red, Tint adjusts green/magenta, Shadows and Highlights shape tonal ranges, Contrast increases separation, Vibrance favors muted colors, Saturation changes all colors and Sharpen enhances edges. Clipped JPEG details may be unrecoverable.
- **Auto tone** estimates a fresh local correction. **Reset color** restores neutral adjustments. Neither removes the overlay. Inspect every change before approving.
- **Load PNG** copies one transparent graphic of up to 25 megapixels into the archive. Drag on the canvas to position it. Adjust width and opacity. Clear removes it from the current edit. Save the preset to reuse or remove it for future captures. Test both orientations after setup.
- Web exports preserve the print crop and graphic with a maximum 4096-pixel long edge. Smaller images are not enlarged for the web. Keep the original for later editing.

## AI and portrait holds

Portrait screening runs locally on the cropped image before the overlay. It checks facial landmarks and eye scores for possible blinking, off-camera gaze and insufficient eye detail. A flagged result, no detected face or model failure holds the photo for inspection. Check the approximate position shown, then retake and Skip the old shot or choose Approve flagged portrait after manual inspection. A clear result does not guarantee all faces were found. Groups, reflections, sunglasses, profiles and small eyes can mislead the detector.

For cloud adjustments enter an OpenAI session key and a compatible vision model in AI color. Selecting AI Suggest or AI Auto sends a resized preview without the graphic. Faces may be visible. Confirm permission and budget first. API charges can apply. Forget key clears the field. Pending requests may already have left the station.

If the provider times out, returns invalid values or the edit changes, the existing photo remains usable. Confirmation freezes the current values. Change to Fixed profile or Local Auto for fully local corrections. Cloud advice never controls printers, quantities or delivery links.

## Queue, pickup and reprints

**Pause output** holds new output while captures and reviews continue. It cannot retract a system print job or a request already sent. Resume output releases held jobs. After restarting, use the queue's Resume / reconcile action.

**Photos** shows how many captures need review. It opens the same history as **Print queue**. Search by shoot, filename, capture ID, job ID, stage or printer. Filter to review, in progress, completed, skipped or reprints. Select a row to see the edited print image when available or the original otherwise. **Review photo** opens a pending capture for edits. Finish your current edits before switching. **Open capture** opens its archive folder. Setup targets and files that were already in the Sony folder when you connected do not appear as new orders.

**Queue states.** Review is waiting for an operator. Render prepares files. Photo and QR are eligible to submit. Waiting means the spooler has a job. Check means the result needs reconciliation. Publish is queued for WordPress. Verify checks the returned public file. Done indicates the recorded output sequence has finished. Inspect actual paper.

**Pickup** shows uncollected orders in photo submission order. Match the exact filename printed under the QR with the displayed photo, copy count, printer and timestamp. Do not pair sheets by proximity. The photo itself is borderless and carries no added order number. Mark collected only after handing over the complete set.

**Reprint** works on a completed order. Verify the displayed name, select 1 to 99 photos and confirm. Print-only orders always reprint just the photos. Live orders reuse the saved photo and QR and send one QR page after the requested copies. No second upload occurs. The original link must still be active. Check older links if media might have expired. Reprints require matching stock. Missing or modified assets block reprinting.

## Offline and recovery

**Internet outage.** Keep reviewing and printing. The app persists upload work and retries connection failures. When connectivity returns, inspect Publish and Verify. After restart enter the original site credentials again and apply Live. Do not switch a pending capture to another site.

**Check upload.** Search WordPress Media by exact filename. If present, paste its original HTTPS file URL in Resume / reconcile. If it is definitely absent, enter ABSENT to submit again. A renamed file, different host or mismatched bytes blocks QR output. Never substitute another guest's link.

**Printer jam or missing job.** Pause output. Inspect both the operating system queue and the actual sheets. If the entire batch came out, confirm completion. Otherwise cancel any remaining system job before entering the remaining quantity. Never reprint a whole batch merely because its spool record disappeared. A failed QR action can be reconciled separately.

**Camera stops.** Check power, USB data cable, computer sleep, tether destination, card state and other camera applications. Reconnect and take one test. Confirm the last file was archived before retrying. For folder transfer errors, recover a missing JPEG using Import JPEG after checking for duplicates.

**Disk or restart.** Stop shooting when storage is low. Close the application after jobs settle and back up the complete Pictures/FocalCircuit-USB-Beta folder. Preserve jobs.sqlite and its companion files. Each capture has a unique directory. Its original.jpg is the unchanged source. Named photo, web and QR files are distinct. Never edit them in place. Inspect pending work after reopening. Do not run two stations against one archive.

## Developer installation and verification

Use 64-bit Python 3.12 with the launcher. Run these commands from a local Windows checkout.

Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt zxing-cpp pyinstaller
python -m pip install --no-deps --only-binary=:all: -r windows-preview.txt
python model.py
python -m unittest -v
python app.py --self-test
python app.py --demo
python build.py
```

The model downloader checks the pinned digest. Run the packaged executable with --self-test for an offline launch check. The automated suite uses controlled inputs. Physical cameras, printer drivers, drying time, QR scanning, network performance, cloud corrections and the WordPress deployment must be checked separately using the qualification record. Never commit credentials, guest photographs or event archives.

## Status lights

Read the strip below the main controls. Green means the latest check succeeded. Amber means a check is pending, a printer is out of service, or the camera folder has no recent transfer. Red means check the connection, credentials, driver or disk. Gray means a service is not configured. Hover for detail.

The camera light turns green for a JPEG received in the last 30 seconds from the selected source. Folder monitoring alone cannot verify a physical cable. Printer indicators show configured queue availability and job count for the current paper size. A green queue does not confirm the actual paper, ink or nozzle condition. The WordPress light checks authenticated access about every 30 seconds while live. It does not upload images to test connectivity. Use Shoot setup to confirm actual publishing. The storage indicator warns below 10 GiB and turns red below 1 GiB.

## Printer recovery

Use **Printer recovery** from the main view or Print queue. Choose the problem to see recommended steps. Select the affected printer and click **Take out of service**. That printer is excluded from new scheduling even after a restart. In Test mode the recovery menu affects virtual queues. Restore the live configuration to work with physical queues.

- **One order.** Select the order and a destination, then Route selected. The override applies at the next unsent stage. For a job already in the system spooler, check the printer and reconcile first.
- **All waiting.** Choose the healthy printer and Route all waiting. This resets individual overrides and changes the default for subsequent submissions in the current pool. Ready, unsent stages in the current shoot can retry. Paused jobs stay held. Reconnect the original pool to finish older orders. Choose Automatic and Route all waiting to return to balancing.
- **Already submitted.** The app does not remove system jobs. Pause or cancel the old job in the operating system and verify actual sheets. In Reconcile select Yes only if all required sheets arrived. Select No after canceling the old job and enter the remaining number. Use the new destination for those sheets. A delayed QR can be routed separately. Match by public filename at pickup.
- **Bad sheet on a completed job.** Select Replace photos only for a specified quantity or Replace QR only for one QR. These reuse verified files without another upload. Print-only orders have no QR replacement.
- **Cleaning and return.** Open maintenance opens Windows printer settings. Run the nozzle check and cleaning through Canon's utility or the printer controls. Follow the exact model's instructions. No automatic cleaning command is sent. Check the paper, print a physical test and confirm no old jobs remain. Click Check and restore, confirm the result and return routing to Automatic when appropriate. Rematch color after maintenance.

If all queues are unavailable, wait for a healthy printer and retry the unsubmitted stage. Do not delete the job or create another capture to fix a print fault.

## Updates and rollback

Finish jobs, disconnect the camera, close the app and back up Pictures\FocalCircuit-USB-Beta. Use the named FocalCircuit installer from GitHub Releases and verify the matching checksum. Follow [the installer steps](TESTER.md). Keep the old folder for rollback. Betas 3 through 7 use the same USB beta archive. Run only one station at a time.
