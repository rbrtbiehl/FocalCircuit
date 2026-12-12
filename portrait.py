"""On-device, transient face quality screening. No identity matching."""

import sys
import os

os.environ.setdefault("MPLBACKEND", "Agg")
import threading
from pathlib import Path

_lock = threading.Lock()
_model = None


def issues(scores):
    flags = []
    if max(scores.get("eyeBlink" + s, 0) for s in ("Left", "Right")) > 0.50:
        flags.append("possible blink")
    for a, b in (("In", "Out"), ("Out", "In"), ("Up", "Up"), ("Down", "Down")):
        if (
            min(
                scores.get("eyeLook" + a + "Left", 0),
                scores.get("eyeLook" + b + "Right", 0),
            )
            > 0.4
        ):
            flags.append("possible off-camera gaze")
            break
    return flags


def check(image):
    global _model
    with _lock:
        # Vision does not use audio. Avoid a PortAudio device probe on import.
        sys.modules.setdefault("sounddevice", None)
        import mediapipe as mp
        import numpy as np

        if _model is None:
            path = Path(__file__).parent / "models" / "face_landmarker.task"
            opt = mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_buffer=path.read_bytes()),
                num_faces=12,
                output_face_blendshapes=True,
            )
            _model = mp.tasks.vision.FaceLandmarker.create_from_options(opt)
        result = _model.detect(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=np.array(image))
        )
        flags = []
        for landmarks, categories in zip(
            result.face_landmarks, result.face_blendshapes
        ):
            face = issues({x.category_name: x.score for x in categories})
            x, y = landmarks[1].x, landmarks[1].y
            if abs(landmarks[33].x - landmarks[263].x) * image.width < 32:
                face.append("eyes too small")
            if face:
                flags.append(f"{x:.0%} across, {y:.0%} down • " + ", ".join(face))
        n = len(result.face_landmarks)
        if not n:
            flags.append("No face detected")
        if n >= 12:
            flags.append("Group exceeds reliable coverage")
        return n, flags


def close():
    global _model
    if _model is not None:
        _model.close()
        _model = None


import atexit

atexit.register(close)
