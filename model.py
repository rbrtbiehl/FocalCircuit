"""Fetch the versioned Google face model and check its digest before use."""

import hashlib
from pathlib import Path

import requests

path = Path(__file__).parent / "models" / "face_landmarker.task"
expected = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
    r = requests.get(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        timeout=90,
    )
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != expected:
        raise ValueError("Incorrect model checksum")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(r.content)
