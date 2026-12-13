# FocalCircuit dependencies

The Windows setup ZIP contains FocalCircuit source files, launch scripts, original brand graphics, and documentation. Setup retrieves the components below directly from upstream services into a local environment on the operator’s computer. Each component remains subject to its own terms. Keep that environment, the downloaded model, and any locally built executable out of copies of the setup ZIP.

| Component | Purpose and upstream terms |
| --- | --- |
| Python 3.12–3.14 x64 | Setup checks for a compatible installation and offers [Python.org’s Windows installer](https://www.python.org/downloads/release/python-31411/) if needed. See the [Python license](https://docs.python.org/3/license.html). |
| Windows components | Optional repair links open Microsoft’s [Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and [Media Feature Pack](https://support.microsoft.com/en-us/windows/experience/platform-variants/media-feature-pack-for-windows-n) resources. No Microsoft installer is bundled. |
| PySide6 Essentials, Qt and Shiboken | User interface. See [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) and [Qt open-source obligations](https://www.qt.io/development/open-source-lgpl-obligations). |
| Pillow, qrcode | Photo rendering and guest codes. [Pillow](https://pillow.readthedocs.io/en/stable/about.html#license) and [qrcode](https://pypi.org/project/qrcode/). |
| Requests | Network access. [Requests license](https://github.com/psf/requests/blob/main/LICENSE). |
| pywin32, windows-capture | Windows device integration and preview. [pywin32](https://github.com/mhammond/pywin32/blob/main/LICENSE.txt) and [windows-capture](https://pypi.org/project/windows-capture/2.0.1/). |
| MediaPipe and Face Landmarker | Local portrait checks. [MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) and [Google model documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker). The model downloader checks the SHA-256 of Google’s float16 version 1 bundle. |
| OpenCV, FFmpeg and NumPy | Dependencies of the image processing stack. [OpenCV wheel licensing](https://github.com/opencv/opencv-python#licensing), [FFmpeg](https://ffmpeg.org/legal.html), [NumPy](https://numpy.org/doc/stable/license.html). |
| [AlphaWire 0.1.2](https://pypi.org/project/awire/0.1.2/) and [CFFI](https://pypi.org/project/cffi/) | Direct Sony USB adapter. AlphaWire is an independent MIT-licensed project. No Sony developer package is included. |
| [pyftpdlib 2.2.0](https://pypi.org/project/pyftpdlib/2.2.0/), [PyOpenSSL](https://pypi.org/project/pyOpenSSL/), [cryptography](https://pypi.org/project/cryptography/), [pyasyncore](https://pypi.org/project/pyasyncore/) and [pyasynchat](https://pypi.org/project/pyasynchat/) | Optional wireless receiver and session certificates. Setup builds the verified pyftpdlib source package locally. |

For exact local versions run `.venv\Scripts\python.exe -m pip list` from the extracted folder. Wheel notices are typically under `.venv\Lib\site-packages` in the package or its corresponding .dist-info directory. Users may inspect, modify, replace, and debug compatible library versions under the applicable licenses. Keep a separate copy of customized environments before running setup again.

Direct USB can load an existing [libusbK](https://github.com/mcuee/libusbk) library from Windows or a locally installed Sony driver. The installer does not distribute that library or change device drivers. Sony Imaging Edge Remote is optional. It and printer drivers are installed separately under their vendors’ terms. Online publishing and optional AI features use services configured by the operator.

## AlphaWire 0.1.2 • MIT notice

The Windows installer retrieves AlphaWire from PyPI. Its license follows as supplied with the wheel.

```text
Copyright (c) 2026 Mark Watson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
