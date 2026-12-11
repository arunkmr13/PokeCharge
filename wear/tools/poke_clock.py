"""
Poké-style clock digits for the watch face, matching the phone app's PokeClock
(app/src/main/java/dev/arun/chargecatch/ui/ScreenSaverScreen.kt):

  Google Sans Flex (weight 1000, width 104, roundness 100, optical size 144),
  navy rim around a blue outline, yellow gradient fill with a soft gloss on top,
  a short extruded navy shadow down-right, and a slight tilt per digit.
  The colon is two matching dots.

Used by build_face.py to render 0–9 and ":" as images for a WFF BitmapFont.
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

NAVY = (0x16, 0x23, 0x4F)
BLUE = (0x2F, 0x62, 0xC2)
Y_LIGHT = (0xFF, 0xE8, 0x67)
Y_MID = (0xFF, 0xCB, 0x05)
Y_DEEP = (0xF5, 0xB4, 0x00)

# Phone values are relative to a 78 sp digit (~205 px on a Pixel 10); scaled by the font size here.
RIM = 17 / 205          # navy rim, outward
OUTLINE = 10 / 205      # blue outline, outward
EXTRUDE_STEPS = 5
EXTRUDE = (2.4 / 205, 3.15 / 205)
TILTS = [-4, 3, -3, 4]


def _dilate(mask: np.ndarray, r: float) -> np.ndarray:
    k = max(1, int(round(r)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
    return cv2.dilate(mask, kernel)


def _shift(mask: np.ndarray, dx: float, dy: float) -> np.ndarray:
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(mask, m, (mask.shape[1], mask.shape[0]))


def _gradient(h: int, w: int, top: int, bottom: int) -> np.ndarray:
    """Vertical light → mid → deep yellow across the glyph's own height."""
    out = np.zeros((h, w, 3), np.float32)
    ys = np.clip((np.arange(h) - top) / max(1, bottom - top), 0, 1)
    stops = [(0.0, Y_LIGHT), (0.5, Y_MID), (1.0, Y_DEEP)]
    for c in range(3):
        out[:, :, c] = np.interp(ys, [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    return out


def _compose(mask: np.ndarray, size: int) -> Image.Image:
    h, w = mask.shape
    rim = _dilate(mask, RIM * size)
    outline = _dilate(mask, OUTLINE * size)
    extr = np.zeros_like(mask)
    for step in range(EXTRUDE_STEPS, 0, -1):
        extr = np.maximum(extr, _shift(rim, step * EXTRUDE[0] * size, step * EXTRUDE[1] * size))

    ys = np.where(mask.max(axis=1) > 0)[0]
    top, bottom = (ys.min(), ys.max()) if len(ys) else (0, h)
    rgb = np.zeros((h, w, 3), np.float32)
    alpha = np.maximum(extr, rim).astype(np.float32) / 255

    def paint(layer_mask, color):
        a = layer_mask.astype(np.float32)[..., None] / 255
        nonlocal rgb
        rgb = rgb * (1 - a) + np.asarray(color, np.float32) * a

    paint(np.maximum(extr, rim), NAVY)
    paint(outline, BLUE)
    a = mask.astype(np.float32)[..., None] / 255
    rgb = rgb * (1 - a) + _gradient(h, w, top, bottom) * a
    # gloss: white 45% at the top fading out by 42% of the glyph height
    g = np.clip(1 - (np.arange(h) - top) / max(1, 0.42 * (bottom - top)), 0, 1) * 0.45
    ga = (a[..., 0] * g[:, None])[..., None]
    rgb = rgb * (1 - ga) + 255 * ga

    img = np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def render(ttf: str, size: int) -> dict[str, Image.Image]:
    """Returns {char: RGBA image}, all the same height so they share a baseline."""
    font = ImageFont.truetype(ttf, size)
    try:
        font.set_variation_by_axes([144, 104, 1000, 100, 0])   # opsz, wdth, wght, ROND, slnt
    except Exception:
        pass
    pad = int(size * 0.35)
    H = int(size * 1.15) + 2 * pad
    base_y = pad + int(size * 0.92)
    glyphs = {}
    for i, ch in enumerate("0123456789"):
        W = int(size * 0.95) + 2 * pad
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).text((pad, base_y), ch, font=font, fill=255, anchor="ls")
        img = _compose(np.array(m), size)
        img = img.rotate(-TILTS[int(ch) % len(TILTS)], resample=Image.BICUBIC, center=(W / 2, H / 2))
        glyphs[ch] = img

    # colon: two dots, each navy disc + blue ring + yellow centre, with a navy shadow
    d = int(size * 0.218)
    gap = int(size * 0.23)
    W = d + 2 * pad
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    cap_mid = base_y - int(size * 0.33)
    sx, sy = int(size * 0.038), int(size * 0.051)
    for cy in (cap_mid - (d + gap) // 2, cap_mid + (d + gap) // 2):
        x0, y0 = pad, cy - d // 2
        dr.ellipse([x0 + sx, y0 + sy, x0 + d + sx, y0 + d + sy], fill=NAVY)
        dr.ellipse([x0, y0, x0 + d, y0 + d], fill=NAVY)
        b = max(1, int(size * 0.026))
        dr.ellipse([x0 + b, y0 + b, x0 + d - b, y0 + d - b], fill=BLUE)
        y = b + max(1, int(size * 0.038))
        dr.ellipse([x0 + y, y0 + y, x0 + d - y, y0 + d - y], fill=Y_MID)
    glyphs[":"] = img

    # trim empty columns, keep the common height
    out = {}
    for ch, im in glyphs.items():
        bbox = im.getchannel("A").getbbox()
        x0, x1 = (bbox[0], bbox[2]) if bbox else (0, im.width)
        out[ch] = im.crop((max(0, x0 - 1), 0, min(im.width, x1 + 1), im.height))
    # trim common empty rows top/bottom
    top = min(im.getchannel("A").getbbox()[1] for im in out.values())
    bot = max(im.getchannel("A").getbbox()[3] for im in out.values())
    return {ch: im.crop((0, max(0, top - 1), im.width, min(im.height, bot + 1))) for ch, im in out.items()}
