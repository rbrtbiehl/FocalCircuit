# FocalCircuit dependencies

The Windows setup ZIP contains FocalCircuit source files, launch scripts, original brand graphics, and documentation. Setup retrieves the components below directly from upstream services into a local environment on the operator’s computer. Each component remains subject to its own terms. Keep that environment, the downloaded model, and any locally built executable out of copies of the setup ZIP.

| Component | Purpose and upstream terms |
| --- | --- |
| Python 3.12 x64 | Install separately from [Python.org](https://www.python.org/downloads/windows/). See the [Python license](https://docs.python.org/3.12/license.html). |
| PySide6 Essentials, Qt and Shiboken | User interface. See [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) and [Qt open-source obligations](https://www.qt.io/development/open-source-lgpl-obligations). |
| Pillow, qrcode | Photo rendering and guest codes. [Pillow](https://pillow.readthedocs.io/en/stable/about.html#license) and [qrcode](https://pypi.org/project/qrcode/). |
| Requests | Network access. [Requests license](https://github.com/psf/requests/blob/main/LICENSE). |
| pywin32, windows-capture | Windows device integration and preview. [pywin32](https://github.com/mhammond/pywin32/blob/main/LICENSE.txt) and [windows-capture](https://pypi.org/project/windows-capture/2.0.1/). |
| MediaPipe and Face Landmarker | Local portrait checks. [MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) and [Google model documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker). The model downloader checks the SHA-256 of Google’s float16 version 1 bundle. |
| OpenCV, FFmpeg and NumPy | Dependencies of the image processing stack. [OpenCV wheel licensing](https://github.com/opencv/opencv-python#licensing), [FFmpeg](https://ffmpeg.org/legal.html), [NumPy](https://numpy.org/doc/stable/license.html). |

For exact local versions run `.venv\Scripts\python.exe -m pip list` from the extracted folder. Wheel notices are typically under `.venv\Lib\site-packages` in the package or its corresponding .dist-info directory. Users may inspect, modify, replace, and debug compatible library versions under the applicable licenses. Keep a separate copy of customized environments before running setup again.

Sony Imaging Edge Remote and printer drivers are installed separately under their vendors’ terms. Online publishing and optional AI features use services configured by the operator.
