# FocalCircuit 0.1.0-alpha.5

**Windows live preview trial.** Close any older FocalCircuit window. Extract the entire Windows ZIP to a new folder. Start `FocalCircuit-Alpha5\FocalCircuit.exe` directly and confirm **Alpha 5** in the title bar. If you see the old direct USB warning on Windows, check which copy you launched.

1. In Sony Imaging Edge **Remote**, leave one camera window open and restored. Once the picture is moving, leave **Ctrl+L** alone.
2. In FocalCircuit select **Sony USB folder** and choose Remote’s JPEG destination. Click **Live view**. Move a hand in front of the lens and check for motion. No WordPress setup is needed.
3. **Automatic** tries window capture first and switches to a Windows thumbnail if frames stop. For a blank image, select the other method. **Show Remote** lets you check the source. Return and try **Reconnect**. Record the method and any error text.
4. Take one picture using the camera shutter. Check that the preview closes and exactly one new photo enters review. Live preview frames stay in memory. Color adjustments and logos appear on the captured photo.

**Windows autofocus trial.** Set the camera to **Single Shooting** before testing. FocalCircuit now holds the Sony Remote photo key for up to 800 ms per software trigger. Change **Hotkey → Sony autofocus hold** and click **Save shortcut**. Single-click Shutter or tap F8 once. Confirm exactly one sharp JPEG arrives. The hold is timed and cannot detect focus lock. Continuous shooting can produce multiple exposures. The physical shutter is unchanged.

In Sony Remote disable **Tools → Settings → Preview → Display preview in Viewer**. Select full-size JPEG Fine on the camera. Verify the camera shutter, holding **1** and toggling live view with **Ctrl+L** inside Remote first. Leave Remote open and restored. FocalCircuit mirrors the Remote window and uses its keyboard shortcuts. Report missing or duplicate exposures before continuing.

**WordPress is optional.** In **Shoot setup**, use **Print only** for one or two physical printers, **Test** for files only or **Live** for WordPress and QR delivery. Print-only orders and reprints never enter the upload queue. Use Fixed or Local Auto to keep AI processing offline.

Private, attended hardware trial for Windows x64 and Linux x64. Start in **Test** and press **F1** for help. On Linux extract the complete package and launch FocalCircuit inside its directory. Linux builds target Ubuntu 24.04 and similar desktops.

This prerelease includes USB capture, shoot setup, overlay placement, color correction and matching, portrait holds, queue recovery, offline upload retry, WordPress delivery, compact monochrome QR sheets and pickup. Use the included qualification checklist before any event.

**Known constraints**  
Windows requires Sony Imaging Edge Remote over USB. Its software shutter bridge is experimental. Linux requires a driver reporting borderless sizes. The two target Canon printers and Sony bodies still need physical qualification. Cloud AI requires an optional session key. Live WordPress images are public and use predictable filenames. Cleaning runs through the printer or Canon utility. Physical completion and the phone scan require operator confirmation. These builds are unsigned.
