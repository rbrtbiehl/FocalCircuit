import base64
import io
import json
import math

import qrcode
import requests
from PIL import (
    Image,
    ImageCms,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
    ImageStat,
)

LIMITS = dict(exposure=50, warmth=10, tint=10, contrast=10, saturation=10)
NEUTRAL = dict.fromkeys(LIMITS, 0)
DEFAULT_PAPER = "Canon Photo Paper Plus Glossy II"


def stock_key(size, paper):
    return size + "|" + paper.strip().casefold()


SIZES = {"4x6": (1200, 1800), "5x7": (1500, 2100)}


def load(source, small=False):
    with Image.open(source) as raw:
        if raw.format != "JPEG":
            raise ValueError("JPEG required")
        if small:
            raw.draft("RGB", (1000, 1000))
        im = ImageOps.exif_transpose(raw).convert("RGB")
        if im.info.get("icc_profile"):
            im = ImageCms.profileToProfile(
                im,
                ImageCms.ImageCmsProfile(io.BytesIO(im.info["icc_profile"])),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
        im.info.clear()
        if small:
            im.thumbnail((1280, 1280))
        return im


def crop(im, opts, small=False, web=False):
    dims = SIZES[opts["size"]]
    if im.width > im.height:
        dims = dims[::-1]
    if web:
        factor = min(4096 / max(dims), im.width / dims[0], im.height / dims[1])
        dims = tuple(max(1, round(n * factor)) for n in dims)
    elif small:
        dims = tuple(n // 2 for n in dims)
    return ImageOps.fit(
        im, dims, Image.Resampling.LANCZOS, centering=(opts.get("pan", 50) / 100,) * 2
    )


def render(im, o, graphic=None):
    gain = 2 ** (o["exposure"] / 100)
    w, t = o["warmth"] / 100, o["tint"] / 100
    out = im.point(
        [
            round(min(255, i * gain * f))
            for f in (1 + w + t / 2, 1 - t, 1 - w + t / 2)
            for i in range(256)
        ]
    )
    out = ImageEnhance.Contrast(out).enhance(1 + o["contrast"] / 100)
    out = ImageEnhance.Color(out).enhance(1 + o["saturation"] / 100)
    shadows = o.get("shadows", 0) / 100
    highlights = o.get("highlights", 0) / 100
    if shadows or highlights:
        curve = [
            max(
                0,
                min(
                    255,
                    round(
                        i
                        + 160
                        * (i / 255)
                        * (1 - i / 255)
                        * (shadows * (1 - i / 255) + highlights * i / 255)
                    ),
                ),
            )
            for i in range(256)
        ]
        out = out.point(curve * 3)
    if o.get("vibrance"):
        mask = ImageOps.invert(out.convert("HSV").getchannel("S"))
        out = Image.composite(
            ImageEnhance.Color(out).enhance(1 + o["vibrance"] / 100), out, mask
        )
    if o.get("sharpness"):
        out = out.filter(
            ImageFilter.UnsharpMask(
                radius=max(im.size) / 1600, percent=o["sharpness"], threshold=3
            )
        )
    if graphic is not None and o.get("logo_on", True):
        scale = min(
            out.width * o["width"] / 100 / graphic.width, out.height / graphic.height
        )
        layer = graphic.resize(
            tuple(max(1, round(n * scale)) for n in graphic.size),
            Image.Resampling.LANCZOS,
        )
        layer.putalpha(layer.getchannel("A").point(lambda a: a * o["opacity"] / 100))
        out.paste(
            layer,
            (
                round((out.width - layer.width) * o["x"]),
                round((out.height - layer.height) * o["y"]),
            ),
            layer,
        )
    return out


def local(im):
    stat = ImageStat.Stat(im)
    lum = ImageStat.Stat(im.convert("L")).median[0]
    r, g, b = stat.mean
    return dict(
        exposure=max(-40, min(40, round(60 * math.log2(115 / max(1, lum))))),
        warmth=max(-6, min(6, round((b - r) / 6))),
        tint=max(-5, min(5, round((g - (r + b) / 2) / 6))),
        contrast=4,
        saturation=2,
    )


def validate(data):
    if (
        not isinstance(data, dict)
        or data.keys() != LIMITS.keys()
        or any(type(v) != int or abs(v) > LIMITS[k] for k, v in data.items())
    ):
        raise ValueError("Out of range")
    return data


def advise(im, key, model):
    prompt = f"Give subtle natural photo corrections. Protect highlights and intentional lighting. Return only JSON of integer deltas. Absolute limits {LIMITS}. Exposure is hundredths of a stop, positive warmth adds red and reduces blue, positive tint reduces green. Use zeros if unsure."
    return validate(vision(im, key, model, prompt))


def vision(im, key, model, prompt):
    preview = im.copy()
    preview.thumbnail((768, 768))
    buf = io.BytesIO()
    preview.save(buf, "JPEG", quality=80)
    res = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + key},
        json={
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": "data:image/jpeg;base64,"
                                + base64.b64encode(buf.getvalue()).decode()
                            },
                        },
                    ],
                }
            ],
        },
        timeout=5,
        allow_redirects=False,
    )
    res.raise_for_status()
    return json.loads(res.json()["choices"][0]["message"]["content"])


def sheet(url, size, code):
    page = Image.new("RGB", SIZES[size], "white")
    width, height = page.size
    qr = qrcode.QRCode(border=5, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    # 2.15 inches including the quiet zone at 300 ppi, using whole pixels per module.
    qr.box_size = max(5, 645 // (qr.modules_count + 10))
    stamp = qr.make_image().convert("1")
    if stamp.width > width - 300:
        raise ValueError("Use a shorter WordPress URL")
    top = 140
    page.paste(stamp, ((width - stamp.width) // 2, top))
    draw = ImageDraw.Draw(page)
    filename = code + ".jpg"
    for pt in range(33, 14, -1):
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", pt)
        except OSError:
            font = ImageFont.load_default(size=pt)
        if draw.textlength(filename, font=font) <= width - 250:
            break
    draw.text(
        (width // 2, top + stamp.height + 18),
        filename,
        fill="black",
        font=font,
        anchor="mm",
    )
    return page.convert("1", dither=Image.Dither.NONE)


def move_logo(options, canvas, layer, dx, dy):
    scale = min(
        canvas.width * options["width"] / 100 / layer.width,
        canvas.height / layer.height,
    )
    for key, d, used in (
        ("x", dx, scale * layer.width / canvas.width),
        ("y", dy, scale * layer.height / canvas.height),
    ):
        options[key] = max(0, min(1, options[key] + d / max(0.001, 1 - used)))
