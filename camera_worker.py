"""One private process per USB session. No Qt, window automation or station database."""

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from PIL import Image

from usb_driver import Rejected, Simulator, SonyUSB


def journal(folder, event, **details):
    with (folder / "transfers.jsonl").open("a", encoding="utf8") as log:
        log.write(json.dumps(dict(at=time.time(), event=event, **details)) + "\n")
        log.flush()
        os.fsync(log.fileno())


def previous_transfers(folder, model):
    log = folder / "transfers.jsonl"
    known = set()
    if log.exists():
        with log.open(encoding="utf8") as stream:
            for line in stream:
                try:
                    entry = json.loads(line)
                    if entry.get("event") == "saved" and entry["key"].startswith(
                        model + "_"
                    ):
                        known.add((entry["name"], entry["sha256"]))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue  # a torn journal tail never removes its staged file
    return known


def store_file(folder, key, data):
    """Publish exactly once only after a complete local write and JPEG decode."""
    part = folder / (key + ".part")
    with part.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    if not data.endswith(b"\xff\xd9"):
        raise ValueError(
            "Expected a complete JPEG. Check transfer format and camera-inbox for .part files."
        )
    with Image.open(part, formats=["JPEG"]) as photo:
        size = photo.size
        photo.draft("RGB", (1000, 1000))
        photo.load()
    part.rename(part.with_suffix(".jpg"))
    return size


def scan_usb(link):
    """Enumerate in a disposable process. Never send native handles to Qt."""
    reports = []
    backend = SonyUSB(reports.append)
    rows, error = [], ""
    try:
        rows = backend.scan()
    except Exception as exc:
        error = (
            str(exc)[:200]
            if isinstance(exc, RuntimeError)
            else "USB scan failed. Check setup."
        )
    finally:
        backend.close()
    link.send((rows, reports[-1] if reports else "", error))
    link.close()


def session(link, stop, folder, session_id, simulator, selection=None):
    backend = (
        Simulator()
        if simulator
        else SonyUSB(lambda text: link.send(("usb-report", text)), selection=selection)
    )
    try:
        run_camera(link, stop, Path(folder), session_id, backend)
    except (EOFError, BrokenPipeError):
        pass
    except Exception as exc:
        link.send(("error", str(exc)[:230] or type(exc).__name__))
    finally:
        backend.close()
        link.close()


def run_camera(link, stop, folder, session_id, backend):
    folder.mkdir(exist_ok=True, parents=True)
    if shutil.disk_usage(folder).free < 2**30:
        raise RuntimeError("Free at least 1 GiB on the archive drive.")
    model = backend.open()
    # Files waiting at connect cannot be assigned to a new shoot or an armed test.
    backlog = backend.pending()
    seq = 0
    active = None
    preview = frame_waiting = False
    next_frame = pulse = 0
    preview_misses = 0
    uncertain = 0
    last_count = -1
    previous = None
    known = previous_transfers(folder, backend.model)
    announced = False
    inflight = set()
    journal(folder, "connect", session=session_id, model=model, pending=backlog)
    while not stop.is_set():
        now = time.monotonic()
        if now >= pulse:
            link.send(("heartbeat",))
            pulse = now + 1
        if active and now > active[1]:
            raise RuntimeError(
                "No JPEG after the shutter request. Check the card and inbox before reconnecting. No retry."
            )
        count = backend.pending()
        if count != last_count:
            link.send(("queue", count))
            last_count = count
        if count and len(inflight) < 3:
            if shutil.disk_usage(folder).free < 2**30:
                raise RuntimeError(
                    "Low disk space. Check pending transfers on the camera."
                )
            seq += 1
            key = f"{backend.model}_{session_id}_{seq:06d}"
            journal(folder, "downloading", key=key)
            name, data = backend.download()
            size = store_file(folder, key, data)
            identity = (name, hashlib.sha256(data).hexdigest())
            # Do not turn a stale device buffer into a stream of duplicate orders.
            repeated = identity == previous and backend.model != "SIM"
            previous = identity
            reason = ""
            if active and (count != 1 or time.monotonic() > active[1]):
                uncertain = count
            if repeated:
                reason = "Repeated camera file. Compare with the last order."
            elif identity in known and backend.model != "SIM":
                reason = "Possible retransmission. Compare with the previous order."
            elif backlog or not announced:
                reason = "File was waiting at connection."
                backlog = max(0, backlog - 1)
            elif uncertain:
                reason = "Uncertain shutter result. Compare shots with the card."
            uncertain = max(0, uncertain - 1)
            known.add(identity)
            request = active[0] if active else None
            journal(
                folder,
                "saved",
                key=key,
                name=name,
                size=size,
                sha256=identity[1],
                request=request,
                hold=reason,
            )
            inflight.add(key)
            link.send(("file", key, name, size, request, reason))
            active = None
            if repeated:
                raise RuntimeError(
                    "Repeated file held. Check camera-inbox before reconnecting."
                )
            # A device may need time to advance its pending count.
            stop.wait(0.05)
            continue
        if not announced and not count:
            info = backend.settings()
            link.send(("ready", model, info))
            announced = True
            backlog = 0
        if link.poll(0.02):
            op, *args = link.recv()
            if op == "frame-read":
                frame_waiting = False
            elif op == "received":
                inflight.discard(args[0])
            elif op == "preview":
                preview = args[0]
                preview_misses = 0
            elif op in ("shoot", "physical", "set", "refresh"):
                try:
                    if active or count or not announced:
                        raise Rejected("Wait for the previous transfer.")
                    if op in ("shoot", "physical"):
                        ticket, deadline, expected_seq = args
                        if time.monotonic() >= deadline or seq != expected_seq:
                            raise Rejected(
                                "A transfer arrived or the request expired. No shot sent."
                            )
                        if op == "physical" and backend.model != "SIM":
                            raise Rejected("Body simulation unavailable.")
                        backend.shoot(stop, deadline)
                        if op == "shoot":
                            active = (ticket, time.monotonic() + 15)
                            link.send(("released", ticket))
                    else:
                        if op == "set":
                            backend.change(*args)
                        link.send(
                            (
                                "settings",
                                backend.settings(),
                                "Setting verified."
                                if op == "set"
                                else "Settings refreshed.",
                            )
                        )
                except Rejected as exc:
                    if op in ("set", "refresh"):
                        link.send(("settings", backend.settings(), str(exc)))
                    else:
                        link.send(("rejected", args[0], str(exc)))
            continue
        if count:
            continue
        if preview and not frame_waiting and not active and now >= next_frame:
            next_frame = now + 0.1
            frame = backend.preview()
            if frame and len(frame) <= 4 * 1024 * 1024:
                frame_waiting = True
                preview_misses = 0
                link.send(("frame", frame))
            else:
                preview_misses += 1
                if preview_misses >= 30:
                    preview = False
                    link.send(
                        (
                            "preview-error",
                            "Live view unavailable. Frame on the camera or retry Live view.",
                        )
                    )
        else:
            stop.wait(0.035)
