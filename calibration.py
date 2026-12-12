"""Relative printer matching. Geometry is defined by the four chart crosses."""

from statistics import median

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

import imaging

PATCHES = [(n, n, n) for n in (32, 68, 104, 140, 176, 212)] + [
    (194, 137, 106),
    (145, 89, 65),
    (233, 186, 155),
    (115, 69, 47),
    (211, 153, 151),
    (164, 114, 99),
    (192, 55, 52),
    (219, 140, 42),
    (200, 201, 61),
    (75, 157, 79),
    (70, 163, 176),
    (65, 99, 193),
    (133, 81, 169),
    (199, 90, 154),
    (64, 109, 96),
    (98, 123, 144),
    (133, 145, 85),
    (137, 116, 82),
]


def target(size, shot, name):
    w, h = imaging.SIZES[size]
    page = Image.new("RGB", (w, h), "#d0d0d0")
    d = ImageDraw.Draw(page)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 32)
    except OSError:
        font = ImageFont.load_default(size=32)
    d.text((w // 2, h * 0.065), name[:42], anchor="mm", fill="black", font=font)
    x, y = w * 0.1, h * 0.13
    dx, dy = w * 0.8 / 6, h * 0.38 / 4
    for i, rgb in enumerate(PATCHES):
        a, b = x + i % 6 * dx, y + i // 6 * dy
        d.rectangle((a + 3, b + 3, a + dx - 3, b + dy - 3), fill=rgb)
    for a, b in corners(page):
        d.ellipse((a - 27, b - 27, a + 27, b + 27), fill="white")
        d.line((a - 24, b, a + 24, b), "black", 6)
        d.line((a, b - 24, a, b + 24), "black", 6)
    page.paste(ImageOps.fit(shot, (w, h - round(0.56 * h))), (0, round(0.56 * h)))
    return page


def corners(page):
    return [
        (round(x * page.width), round(y * page.height))
        for x, y in ((0.1, 0.13), (0.9, 0.13), (0.9, 0.51), (0.1, 0.51))
    ]


def sample(photo, pts):
    a, b, c, d = pts
    if min(b[0] - a[0], c[0] - d[0]) < 150 or min(c[1] - b[1], d[1] - a[1]) < 85:
        raise ValueError(
            "Use a larger straight-on photo and mark clockwise from top left."
        )
    panel = photo.transform(
        (480, 320), Image.Transform.QUAD, a + d + c + b, Image.Resampling.BILINEAR
    )
    patches = []
    for i in range(24):
        x, y = i % 6 * 80 + 40, i // 6 * 80 + 40
        stats = ImageStat.Stat(panel.crop((x - 16, y - 16, x + 16, y + 16)))
        if max(stats.stddev) > 14:
            raise ValueError("Uneven patch. Check alignment, reflections and shadows.")
        patches.append(stats.median)
    for channel in zip(*patches[:6]):
        if (
            min(b - a for a, b in zip(channel, channel[1:])) < 8
            or channel[-1] > 251
            or channel[0] < 4
        ):
            raise ValueError(
                "Gray ramp unreadable. Retake with even light and locked exposure."
            )
    return panel, patches


def compare(image, points):
    left, a = sample(image, points[:4])
    right, b = sample(image, points[4:])
    gains = []
    for ref, other in zip(zip(*a), zip(*b)):
        ratio = median(x / y for x, y in zip(ref, other) if 30 < y < 225)
        if not 0.75 < ratio < 1.3:
            raise ValueError(
                "Difference too large. Check printer settings and lighting."
            )
        gains.append(round(min(1.12, max(0.88, ratio)), 4))
    preview = Image.new("RGB", (960, 320))
    preview.paste(left)
    preview.paste(right, (480, 0))
    error = sum(abs(x - y) for pair in zip(a, b) for x, y in zip(*pair)) / 72
    return preview, dict(gains=gains, mean_error=round(error, 2))


def correct(im, profile):
    return im.point(
        [min(255, round(i * g)) for g in profile["gains"] for i in range(256)]
    )


def assess(panel, key, model):
    prompt = "Inspect two photographed color patch panels. Left is reference and right is printer to adjust. Identify visible color casts, glare, shadows, clipping or misalignment. Return only JSON with boolean retake and string reason under 180 characters. No instructions."
    reply = imaging.vision(panel, key, model, prompt)
    if type(reply.get("retake")) != bool or not isinstance(reply.get("reason"), str):
        raise ValueError("Invalid AI response")
    return ("Retake advised. " if reply["retake"] else "AI review • ") + reply[
        "reason"
    ][:180]
