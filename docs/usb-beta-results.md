# FocalCircuit 0.6.1 Beta 3 • Software verification

December 12, 2026. These pre-release results cover the Beta 3 station on `codex/direct-usb-beta`. The GitHub release process builds the final installer on Windows and verifies the embedded archive again.

## Results

- Compiled the Windows x64 .NET installer with Mono. Ran its non-installing `--verify-package` check. Verified that the embedded archive has the same SHA-256 as the separate setup ZIP. This checks package contents only.
- Resolved the Windows x64 CPython 3.12 wheel set using pip's cross-platform dry run. Verified the two pinned camera and preview wheels. Tested the pure Python pyftpdlib build separately. The Windows installer downloads dependencies and the Google model. It does not replace the camera driver.
- Ran the extracted station's `app.py --self-test` with Python 3.12.3, the verified local portrait model and a temporary archive on Linux x86-64. The test exercised a simulator subprocess, live frames, shutter, JPEG intake, portrait model startup and a local proof. No physical device was opened.
- Ran the suite against the extracted code with the project tests copied into the temporary directory. 76 passed and six were skipped there. Ran the additional encrypted transfer test with localhost permission separately. In total **77 passed, five require native Windows**. The five are desktop window capture, DWM thumbnail, pin/focus, Remote window selection and printer enumeration.
- The encrypted loopback test used a temporary trust root and synthetic JPEGs. It exercised encryption requirements, upload, blocked retrieval, filename reuse, possible replay and incomplete JPEG handling. No network outside this computer was used for that test.
- Alternated software and simulated body releases through the packaged Qt app for 100 photos with Review open. All 100 had different digests, all archived bytes matched and no staged JPEG or partial file remained. No production order, card, printer, web account or AI service was used.
- Measured 12 local file arrivals per size with `python docs/sony_intake_benchmark.py`. For 14.15 MB and 35.51 MB JPEGs, the median completed rename to intake signal was 88 ms and 109 ms. The previous local benchmark was 700 ms and 770 ms. This excludes USB transfer and display time.

## What remains

Use [TESTER.md](../TESTER.md) and [QUALIFICATION.md](../QUALIFICATION.md) for Windows setup, per-body camera tests, actual Wi-Fi, printer and QR verification. The host had no attached Sony camera. The hardware adapter was exercised with mocked device calls and the real AlphaWire enum definitions. Single-file correlation after a command is temporal because the driver supplies no guaranteed unique shutter ID. Never mix body and software releases during a request.

## Rebuild

Use the Windows build instructions in [README.md](../README.md). Run the full test suite with `FC_LOOPBACK=1` to include the isolated FTPS transfer. The Windows workflows include installation and shortcut checks. After changing any packaged file, rebuild the ZIP and review its SHA-256 before updating the pinned value in Setup.cs and .github/workflows/build.yml. The package builder normalizes line endings and timestamps. Keep generated binaries out of source control.
