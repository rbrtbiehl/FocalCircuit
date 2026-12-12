# Before you run FocalCircuit on Windows

For the [portable Alpha 5 trial](https://github.com/rbrtbiehl/FocalCircuit/releases/tag/v0.1.0-alpha.5). Start with the camera. The Windows build watches the folder where Sony Remote saves JPEGs. [Sony's current requirements](https://support.d-imaging.sony.co.jp/app/imagingedge/en/) list Windows 11 on Intel or AMD. A Windows 10 laptop still needs a real transfer test even if FocalCircuit opens.

## 1. Check the laptop without installing anything

Connect and power on the camera and printers if available. Open **Windows PowerShell** from Start as a normal user. Review and paste the block below. It reads local system information and makes one anonymous request to the site's public WordPress index. It does not change settings, print, read photos, upload files or ask for a password. No need to change script execution policy.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    try {
        $os = Get-CimInstance Win32_OperatingSystem
        $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
        "Windows build $($os.BuildNumber) / $($os.Caption)"
        "64-bit OS $([Environment]::Is64BitOperatingSystem) / CPU architecture $($cpu.Architecture) (9 means x64)"
        $letter = (Split-Path -Qualifier $env:USERPROFILE).TrimEnd(':')
        $drive = Get-PSDrive -Name $letter
        "Free space on profile drive {0:N1} GiB" -f ($drive.Free / 1073741824)
    } catch { Write-Warning "Could not read all system details. Check Settings > System > About and File Explorer." }
    try {
        $usb = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\VID_054C*' })
        "Sony USB device entries found $($usb.Count)"
        $usb | Select-Object -Property @('FriendlyName', 'Status') | Format-Table -AutoSize
    } catch { Write-Warning "Check the USB camera in Device Manager." }
    try {
        "Print Spooler $((Get-Service -Name Spooler).Status)"
        $queues = @(Get-Printer)
        "Printer queues found $($queues.Count)"
        $fields = @('Name', 'DriverName', 'PortName', 'PrinterStatus', 'JobCount')
        $queues | Select-Object -Property $fields | Format-Table -AutoSize -Wrap
    } catch { Write-Warning "Check Windows Printers & scanners and Print Spooler." }
    try {
        $index = Invoke-RestMethod -UseBasicParsing -Uri 'https://www.proppedproductions.com/wp-json/' -MaximumRedirection 0 -TimeoutSec 45
        $media = $index.routes.'/wp/v2/media'
        "Media POST advertised $($media.methods -contains 'POST')"
        "Application passwords advertised $($null -ne $index.authentication.'application-passwords')"
    } catch { Write-Warning "Cannot read the public WordPress index directly. Check internet access and HTTPS." }
}
```

Look for these results. A warning means the check needs attention or a manual check.

| Check | What to look for |
| --- | --- |
| Computer | 64-bit Windows and CPU architecture 9. [Qt 6.12](https://doc.qt.io/qt-6.12/windows.html) lists Windows 10 version 1809 or later. Allow room for every original and edit. The app warns below 10 GiB and setup stops below 1 GiB. |
| Camera | A Sony USB entry is only a clue. Multiple entries may belong to one device. The actual test is a new JPEG in step 2. |
| Printing | Spooler running, two distinct Canon queues on the correct ports and no unexpected jobs. Check which physical printer each queue controls. A listed queue can still be offline. |
| WordPress | Both values should be True. These only check what the site advertises. Signing in and publishing still need a separate trial. |

## 2. Check the physical shutter and drivers

1. If Imaging Edge Remote is available, connect by USB in PC Remote mode and select the camera. Set a new, empty local destination outside `Pictures\FocalCircuit`. Enable JPEG transfer to the computer. Use the camera's shutter for three different test shots. Confirm three complete, distinct JPEGs arrive and can be opened. Repeat after reconnecting. If this fails, resolve Sony transfer before testing the app. Prefer a Windows 11 station if the current Sony software cannot run on the laptop.
2. Inspect each Canon queue's printing preferences. For a 4×6 trial, look for **4×6**, **Photo Paper Plus Glossy II**, **Standard**, color, one copy, simplex and borderless. Check 5×7 separately. Keep all printers on the same size for each shoot. Driver options alone cannot prove edge coverage.

For a live preview trial, check that a moving picture appears in **Remote**. Press **Ctrl+L** only if it is hidden. Keep Remote restored. [Windows window capture](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow) requires Windows 10 build 18362 or later. The **Windows thumbnail** option uses a separate method.

## 3. Optional offline check of the portable app

Download the Windows x64 ZIP and SHA256SUMS from the private release. Compare the ZIP's SHA-256 from `Get-FileHash .\FocalCircuit-Windows-x64-Alpha5.zip` with the Windows line in SHA256SUMS. Close earlier versions and extract the complete verified ZIP to a new directory. Open the new FocalCircuit-Alpha5 folder. In the folder containing `FocalCircuit.exe` and `_internal`, open PowerShell and run the following. The alpha is unsigned. Follow your computer's software policies.

```powershell
(Start-Process -FilePath '.\FocalCircuit.exe' -ArgumentList '--self-test' -Wait -PassThru -ErrorAction Stop).ExitCode
```

Expect exit code **0**. This uses a temporary station, simulated photo and virtual printers. It does not submit real prints or publish to WordPress.

## 4. Verify the direct JPEG on site

In **Shoot setup** use `https://www.proppedproductions.com` with the **www**. The bare domain redirects. Use a dedicated WordPress uploader and enter its application password only in the app. No guest page, new subdomain or extra plugin is needed for this workflow. The QR points at the edited JPEG. Files and sequential names are public and can be discovered without the QR. Use a non-sensitive test subject and a unique shoot prefix.

The station waits for the upload and verifies the HTTPS host, filename and downloaded bytes before issuing a new QR. When offline, photo work can continue. Keep track of outstanding QR sheets by filename. Scan two different sheets on a signed-out phone over cellular and compare both images and names. Reprint two copies of one order and verify the single new QR still opens that order. Complete the [equipment checklist](QUALIFICATION.md) before approving live use.

### What passed away from the laptop

- The [Windows and Linux builds](https://github.com/rbrtbiehl/FocalCircuit/actions/runs/48961073328) passed automated tests and packaged self-tests. The Windows runner did not certify Windows 10.
- The public site advertised the media upload route and application passwords. A pre-existing JPEG returned HTTP 200 directly over HTTPS on the same host with a JPEG header. No live login, upload or site changes were made.
- An isolated WordPress test used synthetic photos and virtual printers. Two orders were deferred through a station restart and uploaded in reverse order. Both decoded QR links returned the matching edited JPEG byte for byte. The 4×6 image was reduced to 4096×2731 and the 5×7 image stayed at 1100×1540. A two-copy reprint brought the totals to six photo proofs, three QR proofs and two uploads. The reprinted QR decoded to the same URL as the selected order.
