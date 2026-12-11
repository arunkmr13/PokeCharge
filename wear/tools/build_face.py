#!/usr/bin/env python3
"""
PokéCharge Watch — watch face generator.

Reads ../balls.yaml and your Poké Ball PNGs, then writes everything the
:wear:face module needs:

  face/src/main/res/raw/watchface.xml          (Watch Face Format v2)
  face/src/main/res/drawable-nodpi/ball_XX.webp      (charging sprites)
  face/src/main/res/drawable-nodpi/ball_XX_amb.webp  (dimmed, for Always On)
  face/src/main/res/drawable-nodpi/star.webp         (100% sparkle)
  face/src/main/res/drawable-nodpi/preview.webp      (watch face picker preview)
  build/ring_colors.json                              (what colour each ball got)

Usage (from the wear/ folder):
  pip install pillow pyyaml
  python tools/build_face.py
"""
from __future__ import annotations

import colorsys
import json
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

WEAR = Path(__file__).resolve().parent.parent
CFG_PATH = WEAR / "balls.yaml"
RES = WEAR / "face" / "src" / "main" / "res"
DRAWABLE = RES / "drawable-nodpi"
RAW = RES / "raw"
BUILD = WEAR / "build"
# The companion app (:wear:sounds) draws the same charging screen, so it gets the same balls.
COMPANION_RES = WEAR / "sounds" / "src" / "main" / "res"

BAND = 5  # percent per ball
BALL_CY = 0.465  # ball centre, as a fraction of the canvas height
TIME_Y = 72      # below Samsung's charging bolt at the top of the screen
CLOCK_Y = 92     # everyday face: top of the Poké-style clock
CLOCK_PX = 160   # render size for the clock glyphs (then scaled into the face)


# ---------------------------------------------------------------- sprites ---

def find_sprite(source_dir: Path, filename: str) -> Path:
    hits = sorted(source_dir.rglob(filename))
    if not hits:
        sys.exit(f"✗ {filename} not found under {source_dir}")
    return hits[0]


def clear_background(im: Image.Image, threshold: int = 14) -> Image.Image:
    """Turn the flat black canvas around the ball transparent (flood fill from the edges)."""
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    seen = bytearray(w * h)
    stack = [(x, y) for x in (0, w - 1) for y in range(0, h, 8)] + \
            [(x, y) for y in (0, h - 1) for x in range(0, w, 8)]
    while stack:
        x, y = stack.pop()
        i = y * w + x
        if seen[i]:
            continue
        seen[i] = 1
        r, g, b, a = px[x, y]
        if max(r, g, b) > threshold:
            continue
        px[x, y] = (0, 0, 0, 0)
        if x > 0: stack.append((x - 1, y))
        if x < w - 1: stack.append((x + 1, y))
        if y > 0: stack.append((x, y - 1))
        if y < h - 1: stack.append((x, y + 1))
    return im


def load_ball(path: Path, size: int) -> Image.Image:
    im = Image.open(path).convert("RGB")
    # Downscale big sources first so the flood fill stays fast.
    if max(im.size) > 600:
        im = im.resize((600, round(600 * im.size[1] / im.size[0])), Image.NEAREST)
    im = clear_background(im)
    bbox = im.getchannel("A").getbbox()
    im = im.crop(bbox)
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.size[0]) // 2, (side - im.size[1]) // 2))
    return sq.resize((size, size), Image.LANCZOS)


def ambient_version(im: Image.Image) -> Image.Image:
    alpha = im.getchannel("A")
    rgb = im.convert("RGB")
    rgb = ImageEnhance.Color(rgb).enhance(0.3)
    rgb = ImageEnhance.Brightness(rgb).enhance(0.45)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def pick_color(im: Image.Image) -> str:
    """Strongest hue in the top half of the ball, lifted so it shows on black."""
    w, h = im.size
    buckets: dict[int, list[float]] = {}
    for y in range(int(h * 0.06), int(h * 0.45)):
        for x in range(int(w * 0.1), int(w * 0.9), 2):
            r, g, b, a = im.getpixel((x, y))
            if a < 200:
                continue
            hh, ss, vv = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if ss < 0.25 or vv < 0.25:
                continue
            e = buckets.setdefault(int(hh * 36), [0, 0, 0, 0])
            e[0] += r; e[1] += g; e[2] += b; e[3] += 1
    if not buckets:
        return "#e6e6e6"
    r, g, b, n = max(buckets.values(), key=lambda e: e[3])
    hh, ss, vv = colorsys.rgb_to_hsv(r / n / 255, g / n / 255, b / n / 255)
    r, g, b = colorsys.hsv_to_rgb(hh, min(1.0, ss * 1.05), max(vv, 0.82))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def make_star(size: int = 28) -> Image.Image:
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    c = s / 2
    pts = []
    for k in range(8):
        a = -math.pi / 2 + k * math.pi / 4
        rad = c if k % 2 == 0 else c * 0.28
        pts.append((c + rad * math.cos(a), c + rad * math.sin(a)))
    ImageDraw.Draw(im).polygon(pts, fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.LANCZOS)


# -------------------------------------------------------------------- XML ---

def attr(v: str) -> str:
    return escape(v, {'"': "&quot;"})


def argb(hex_rgb: str, alpha: int = 255) -> str:
    return "#%02X%s" % (alpha, hex_rgb.lstrip("#").upper())


def wiggle_expr(period: float) -> str:
    """Piecewise-linear shake: −16° → +14° → −9° → +5° → 0, then rest."""
    t = f"([SECOND_MILLISECOND] % {period})"
    keys = [(0.0, 0), (0.15, -16), (0.33, 14), (0.51, -9), (0.69, 5), (0.9, 0)]
    expr = "0"
    for (t0, a0), (t1, a1) in reversed(list(zip(keys, keys[1:]))):
        seg = f"{a0} + {a1 - a0} * ({t} - {t0}) / {round(t1 - t0, 3)}"
        expr = f"({t} < {t1}) ? ({seg}) : ({expr})"
    return expr


class Face:
    def __init__(self, cfg: dict, colors: list[str]):
        self.f = cfg["face"]
        self.balls = cfg["balls"]
        self.cfg = cfg
        self.clock_glyphs = {}   # char -> (width, height) in canvas units, set by main()
        self.clock_h = 96
        self.colors = colors
        self.C = self.f["canvas"]
        self.n = self.f["ring_dots"]
        self.out: list[str] = []
        self.ind = 0

    # tiny XML writer
    def o(self, s: str):
        self.out.append("  " * self.ind + s)

    def open(self, s: str):
        self.o(s); self.ind += 1

    def close(self, s: str):
        self.ind -= 1; self.o(s)

    def dot_xy(self, k: int):
        a = -math.pi / 2 + k * 2 * math.pi / self.n
        cx = self.C / 2 + self.f["ring_radius"] * math.cos(a)
        cy = self.C / 2 + self.f["ring_radius"] * math.sin(a)
        r = self.f["dot_radius"]
        return round(cx - r, 1), round(cy - r, 1), round(2 * r, 1)

    def ellipses(self, ks, color: str):
        for k in ks:
            x, y, d = self.dot_xy(k)
            self.open(f'<Ellipse x="{x}" y="{y}" width="{d}" height="{d}">')
            self.o(f'<Fill color="{argb(color)}"/>')
            self.close("</Ellipse>")

    def text(self, name, y, h, size, color, content, weight="NORMAL", params=(), alpha_amb=None):
        C = self.C
        self.open(f'<PartText name="{name}" x="0" y="{y}" width="{C}" height="{h}">')
        if alpha_amb is not None:
            self.o(f'<Variant mode="AMBIENT" target="alpha" value="{alpha_amb}"/>')
        self.open('<Text align="CENTER">')
        font = f'<Font family="SYNC_TO_DEVICE" size="{size}" weight="{weight}" color="{argb(color)}">'
        # Text must sit inline: any whitespace inside <Font>/<Template> is rendered and shifts the text.
        if params:
            ps = "".join(f'<Parameter expression="{attr(p)}"/>' for p in params)
            self.o(f"{font}<Template>{escape(content)}{ps}</Template></Font>")
        else:
            self.o(f"{font}{escape(content)}</Font>")
        self.close("</Text>")
        self.close("</PartText>")

    # ---- scene pieces
    def charging_band(self, i: int):
        C, f = self.C, self.f
        col = self.colors[i]
        full = i == len(self.balls) - 1
        bs = f["ball_size"]
        bx, by = (C - bs) // 2, round(C * BALL_CY - bs / 2)

        self.open(f'<Group name="band_{i:02d}" x="0" y="0" width="{C}" height="{C}">')

        # lit ring — dots that are always on in this band, dimmed in Always On
        self.open(f'<Group name="lit_{i:02d}" x="0" y="0" width="{C}" height="{C}">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="115"/>')
        first_dyn = self.n if full else (BAND * i * self.n) // 100
        if first_dyn > 0:
            self.open(f'<PartDraw name="lit_static_{i:02d}" x="0" y="0" width="{C}" height="{C}">')
            self.ellipses(range(first_dyn), col)
            self.close("</PartDraw>")
        if not full:
            last_dyn = ((BAND * i + BAND - 1) * self.n) // 100
            for k in range(first_dyn, last_dyn + 1):
                # lit when the battery has passed this dot; blink when it is the next one
                lit = f"[BATTERY_PERCENT] * {self.n} >= {(k + 1) * 100}"
                nxt = f"[BATTERY_PERCENT] * {self.n} >= {k * 100}"
                expr = f"({lit}) ? 255 : (({nxt}) ? (([MILLISECOND] < 550) ? 255 : 30) : 0)"
                x, y, d = self.dot_xy(k)
                self.open(f'<PartDraw name="dot_{k:02d}" x="0" y="0" width="{C}" height="{C}">')
                self.o(f'<Transform target="alpha" value="{attr(expr)}"/>')
                self.ellipses([k], col)
                self.close("</PartDraw>")
        self.close("</Group>")

        # ball — wiggling while charging, still at 100%
        self.open(f'<Group name="ball_{i:02d}" x="{bx}" y="{by}" width="{bs}" height="{bs}" pivotX="0.5" pivotY="0.88">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
        if not full:
            self.o(f'<Transform target="angle" value="{attr(wiggle_expr(f["wiggle_period_s"]))}"/>')
        self.open(f'<PartImage x="0" y="0" width="{bs}" height="{bs}">')
        self.o(f'<Image resource="ball_{i:02d}"/>')
        self.close("</PartImage>")
        self.close("</Group>")

        # Always On: static dimmed ball
        self.open(f'<PartImage name="ball_amb_{i:02d}" x="{bx}" y="{by}" width="{bs}" height="{bs}" alpha="0">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="255"/>')
        self.o(f'<Image resource="ball_{i:02d}_amb"/>')
        self.close("</PartImage>")

        if full:  # sparkles
            for n, (sx, sy, sz, off) in enumerate([(126, 124, 28, 0.0), (302, 114, 22, 0.66), (312, 266, 20, 1.33)]):
                tw = f"([SECOND_MILLISECOND] + {off}) % 2"
                a = f"(({tw}) < 1) ? (30 + 225 * ({tw})) : (30 + 225 * (2 - ({tw})))"
                self.open(f'<PartImage name="star_{n}" x="{sx}" y="{sy}" width="{sz}" height="{sz}" tintColor="{argb(col)}">')
                self.o(f'<Transform target="alpha" value="{attr(a)}"/>')
                self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
                self.o('<Image resource="star"/>')
                self.close("</PartImage>")

        self.text(f"pct_{i:02d}", 302, 44, 30, col, "%s%%", "BOLD", ["[BATTERY_PERCENT]"], alpha_amb=170)
        label = "Caught!" if full else self.balls[i]["name"]
        self.text(f"name_{i:02d}", 348, 28, 14, "#9aa0ae", label, alpha_amb=0)
        self.close("</Group>")

    def band_selector(self):
        P = "[BATTERY_PERCENT]"
        last = len(self.balls) - 1
        per_q = 5                                    # bands per quarter (25%)
        self.open("<Condition>")
        self.open("<Expressions>")
        self.o(f'<Expression name="full"><![CDATA[{P} >= 100]]></Expression>')
        for q in range(4):
            lo, hi = q * 25, (q + 1) * 25
            self.o(f'<Expression name="q{q}"><![CDATA[{P} >= {lo} && {P} < {hi}]]></Expression>')
        self.close("</Expressions>")
        self.open('<Compare expression="full">')
        self.charging_band(last)
        self.close("</Compare>")
        for q in range(4):
            self.open(f'<Compare expression="q{q}">')
            self.open("<Condition>")
            self.open("<Expressions>")
            bands = range(q * per_q, (q + 1) * per_q)
            for i in bands:
                lo, hi = BAND * i, BAND * (i + 1)
                self.o(f'<Expression name="b{i:02d}"><![CDATA[{P} >= {lo} && {P} < {hi}]]></Expression>')
            self.close("</Expressions>")
            for i in bands:
                self.open(f'<Compare expression="b{i:02d}">')
                self.charging_band(i)
                self.close("</Compare>")
            self.open("<Default>")                   # unreachable; never the Master Ball
            self.charging_band(bands[-1])
            self.close("</Default>")
            self.close("</Condition>")
            self.close("</Compare>")
        self.open("<Default>")                       # no reading yet: first ball, not Master
        self.charging_band(0)
        self.close("</Default>")
        self.close("</Condition>")

    # ------------------------------------------------------------ everyday ---
    def ball_index(self, name: str) -> int:
        for i, b in enumerate(self.balls):
            if b["name"] == name:
                return i
        sys.exit(f"✗ partner ball '{name}' is not in the balls list")

    def everyday(self):
        """Off-charger face: date, Poké-style clock, 3 editable slots, a partner ball that changes
        every hour, a step ring in the partner's colour, and an editable bottom slot (next event)."""
        C = self.C
        self.open(f'<Group name="everyday" x="0" y="0" width="{C}" height="{C}">')
        # unlit ring (hidden in Always On): one dotted circle
        self.dotted_ring("steps_unlit", self.f["unlit_color"], amb_alpha=0)

        self.text("ev_date", 52, 30, 19, "#9aa0ae", "%s %s %s · %s%%", "MEDIUM",
                  ["[DAY_OF_WEEK_S]", "[DAY]", "[MONTH_S]", "[BATTERY_PERCENT]"])
        ch = self.clock_h
        self.open(f'<DigitalClock x="0" y="{CLOCK_Y}" width="{C}" height="{ch}">')
        self.open(f'<TimeText format="hh:mm" hourFormat="SYNC_TO_DEVICE" align="CENTER" x="0" y="0" width="{C}" height="{ch}">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="120"/>')
        self.o(f'<BitmapFont family="pokeclock" size="{ch}"/>')
        self.close("</TimeText>")
        self.close("</DigitalClock>")

        # partner ball + step ring: a different ball every hour (balls.yaml → partner_hours)
        hours = self.cfg.get("partner_hours")
        if not hours or len(hours) != 24:
            sys.exit("✗ balls.yaml needs partner_hours: a list of 24 ball names (00:00 … 23:00)")
        idx = [self.ball_index(n) for n in hours]
        H = "[HOUR_0_23]"
        # two levels (4 blocks of 6 hours) so no Condition holds more than 6 branches
        self.open("<Condition>")
        self.open("<Expressions>")
        for q in range(4):
            self.o(f'<Expression name="hq{q}"><![CDATA[{H} >= {q * 6} && {H} < {q * 6 + 6}]]></Expression>')
        self.close("</Expressions>")
        for q in range(4):
            self.open(f'<Compare expression="hq{q}">')
            self.open("<Condition>")
            self.open("<Expressions>")
            for h in range(q * 6, q * 6 + 6):
                self.o(f'<Expression name="h{h:02d}"><![CDATA[{H} == {h}]]></Expression>')
            self.close("</Expressions>")
            for h in range(q * 6, q * 6 + 6):
                self.open(f'<Compare expression="h{h:02d}">')
                self.partner(idx[h], h)
                self.close("</Compare>")
            self.open("<Default>")
            self.partner(idx[q * 6], q * 6)
            self.close("</Default>")
            self.close("</Condition>")
            self.close("</Compare>")
        self.open("<Default>")
        self.partner(idx[0], 0)
        self.close("</Default>")
        self.close("</Condition>")

        self.close("</Group>")

    def dotted_ring(self, name, color, lit_expr=None, amb_alpha=None):
        """The 60-dot ring as ONE dashed arc (round caps make each dash a dot), so a coloured
        ring costs one element instead of 60. 0° is 12 o'clock; dots sit at every 6°."""
        C, r = self.C, self.f["ring_radius"]
        spacing = 2 * math.pi * r / self.n
        dot = 2 * self.f["dot_radius"]
        self.open(f'<PartDraw name="{name}" x="0" y="0" width="{C}" height="{C}">')
        if amb_alpha is not None:
            self.o(f'<Variant mode="AMBIENT" target="alpha" value="{amb_alpha}"/>')
        if lit_expr:
            self.o(f'<Transform target="alpha" value="{attr(f"({lit_expr}) >= 1 ? 255 : 0")}"/>')
        end = (self.n - 1) * 360 / self.n + 0.5
        self.open(f'<Arc centerX="{C / 2}" centerY="{C / 2}" width="{2 * r}" height="{2 * r}" startAngle="0" endAngle="{end}">')
        if lit_expr:
            self.o(f'<Transform target="endAngle" value="{attr(f"(floor({lit_expr}) - 1) * {360 / self.n} + 0.5")}"/>')
        self.o(f'<Stroke color="{argb(color)}" thickness="{dot}" cap="ROUND" dashIntervals="0.01 {spacing - 0.01:.4f}"/>')
        self.close("</Arc>")
        self.close("</PartDraw>")

    def slots(self):
        """Editable info slots. WFF only allows ComplicationSlot directly under Scene, so their
        content hides itself while charging instead of living inside the off-charger branch."""
        for n, (cx, default) in enumerate([(106, "SUNRISE_SUNSET"), (225, "STEP_COUNT"), (344, "HEART_RATE")]):
            self.short_slot(n + 1, cx - 52, 196, 104, 72, default)
        self.long_slot(4, 85, 376, 280, 36, "NEXT_EVENT")

    def partner(self, i: int, hour: int):
        C, col = self.C, self.colors[i]
        tag = f"h{hour:02d}"
        self.open(f'<Group name="partner_{tag}" x="0" y="0" width="{C}" height="{C}">')
        # step ring: lit dots in the partner's colour (dimmed in Always On)
        steps = f"(([STEP_PERCENT] > 100) ? 100 : [STEP_PERCENT]) * {self.n} / 100"
        self.dotted_ring(f"steps_lit_{tag}", col, lit_expr=steps, amb_alpha=115)
        # ball with an occasional bob
        bs, by = 100, 274
        bx = (C - bs) // 2
        t = "([SECOND_MILLISECOND] % 4)"
        ang = (f"({t} < 2.8) ? 0 : (({t} < 3.04) ? (-8 * ({t} - 2.8) / 0.24) : "
               f"(({t} < 3.28) ? (-8 + 15 * ({t} - 3.04) / 0.24) : "
               f"(({t} < 3.52) ? (7 - 10 * ({t} - 3.28) / 0.24) : (-3 + 3 * ({t} - 3.52) / 0.48))))")
        self.open(f'<Group name="partner_ball_{tag}" x="{bx}" y="{by}" width="{bs}" height="{bs}" pivotX="0.5" pivotY="0.88">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
        self.o(f'<Transform target="angle" value="{attr(ang)}"/>')
        self.open(f'<PartImage x="0" y="0" width="{bs}" height="{bs}">')
        self.o(f'<Image resource="ball_{i:02d}"/>')
        self.close("</PartImage>")
        self.close("</Group>")
        self.open(f'<PartImage name="partner_amb_{tag}" x="{bx}" y="{by}" width="{bs}" height="{bs}" alpha="0">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="255"/>')
        self.o(f'<Image resource="ball_{i:02d}_amb"/>')
        self.close("</PartImage>")
        self.close("</Group>")

    def short_slot(self, slot, x, y, w, h, default):
        self.open(f'<ComplicationSlot slotId="{slot}" name="slot_{slot}" x="{x}" y="{y}" width="{w}" height="{h}" '
                  f'supportedTypes="SHORT_TEXT EMPTY" isCustomizable="TRUE">')
        self.o(f'<DefaultProviderPolicy defaultSystemProvider="{default}" defaultSystemProviderType="SHORT_TEXT"/>')
        self.o(f'<BoundingRoundBox x="0" y="0" width="{w}" height="{h}" cornerRadius="18"/>')
        self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
        self.open('<Complication type="SHORT_TEXT">')
        self.hide_while_charging(w, h)
        self.open(f'<PartImage x="{w // 2 - 14}" y="2" width="28" height="28" tintColor="#FFCFD2DA">')
        self.o('<Image resource="[COMPLICATION.MONOCHROMATIC_IMAGE]"/>')
        self.close("</PartImage>")
        self.open(f'<PartText x="0" y="34" width="{w}" height="32">')
        self.open('<Text align="CENTER" ellipsis="TRUE">')
        self.o('<Font family="SYNC_TO_DEVICE" size="23" weight="BOLD" color="#FFF2F3F6"><Template>%s<Parameter expression="[COMPLICATION.TEXT]"/></Template></Font>')
        self.close("</Text>")
        self.close("</PartText>")
        self.close("</Group>")
        self.close("</Complication>")
        self.o('<Complication type="EMPTY"/>')
        self.close("</ComplicationSlot>")

    def hide_while_charging(self, w, h):
        self.open(f'<Group name="hc" x="0" y="0" width="{w}" height="{h}">')
        self.o(f'<Transform target="alpha" value="{attr("[BATTERY_CHARGING_STATUS] ? 0 : 255")}"/>')

    def long_slot(self, slot, x, y, w, h, default):
        self.open(f'<ComplicationSlot slotId="{slot}" name="slot_{slot}" x="{x}" y="{y}" width="{w}" height="{h}" '
                  f'supportedTypes="LONG_TEXT SHORT_TEXT EMPTY" isCustomizable="TRUE">')
        self.o(f'<DefaultProviderPolicy defaultSystemProvider="{default}" defaultSystemProviderType="LONG_TEXT"/>')
        self.o(f'<BoundingRoundBox x="0" y="0" width="{w}" height="{h}" cornerRadius="16"/>')
        self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
        for typ in ("LONG_TEXT", "SHORT_TEXT"):
            self.open(f'<Complication type="{typ}">')
            self.hide_while_charging(w, h)
            self.open(f'<PartText x="0" y="4" width="{w}" height="28">')
            self.open('<Text align="CENTER" ellipsis="TRUE">')
            self.o('<Font family="SYNC_TO_DEVICE" size="17" weight="MEDIUM" color="#FFCFD2DA"><Template>%s<Parameter expression="[COMPLICATION.TEXT]"/></Template></Font>')
            self.close("</Text>")
            self.close("</PartText>")
            self.close("</Group>")
            self.close("</Complication>")
        self.o('<Complication type="EMPTY"/>')
        self.close("</ComplicationSlot>")

    def build(self) -> str:
        C, f = self.C, self.f
        self.o('<?xml version="1.0" encoding="utf-8"?>')
        self.o("<!-- Generated by tools/build_face.py from balls.yaml. Do not edit by hand. -->")
        self.open(f'<WatchFace width="{C}" height="{C}" clipShape="CIRCLE">')
        self.o('<Metadata key="CLOCK_TYPE" value="DIGITAL"/>')
        self.o('<Metadata key="PREVIEW_TIME" value="10:08:32"/>')
        self.open("<BitmapFonts>")
        self.open('<BitmapFont name="pokeclock">')
        for ch, (w, h) in self.clock_glyphs.items():
            res = "clk_colon" if ch == ":" else f"clk_{ch}"
            self.o(f'<Character name="{ch}" resource="{res}" width="{w}" height="{h}"/>')
        self.close("</BitmapFont>")
        self.close("</BitmapFonts>")
        self.open('<Scene backgroundColor="#FF000000">')
        self.open(f'<Group name="root" x="0" y="0" width="{C}" height="{C}">')
        self.open("<Condition>")
        self.open("<Expressions>")
        self.o('<Expression name="charging"><![CDATA[[BATTERY_CHARGING_STATUS]]]></Expression>')
        self.close("</Expressions>")

        # ---------------- on the charger
        self.open('<Compare expression="charging">')
        self.open(f'<Group name="charging" x="0" y="0" width="{C}" height="{C}">')
        # unlit ring (hidden in Always On)
        self.open(f'<PartDraw name="ring_unlit" x="0" y="0" width="{C}" height="{C}">')
        self.o('<Variant mode="AMBIENT" target="alpha" value="0"/>')
        self.ellipses(range(self.n), f["unlit_color"])
        self.close("</PartDraw>")
        # time
        self.open(f'<DigitalClock x="0" y="{TIME_Y}" width="{C}" height="34">')
        self.open(f'<TimeText format="hh:mm" hourFormat="SYNC_TO_DEVICE" align="CENTER" x="0" y="0" width="{C}" height="34">')
        self.o('<Font family="SYNC_TO_DEVICE" size="22" weight="SEMI_BOLD" color="#FFCFD2DA"/>')
        self.close("</TimeText>")
        self.close("</DigitalClock>")
        # Ball selection. Every branch has an explicit range, Master Ball only at >= 100%,
        # and no Condition holds more than 6 branches (outer: 4 quarters + full, inner: 5 bands).
        self.band_selector()
        self.close("</Group>")
        self.close("</Compare>")

        # ---------------- off the charger: everyday Pokédex face
        self.open("<Default>")
        self.everyday()
        self.close("</Default>")

        self.close("</Condition>")
        self.close("</Group>")
        self.slots()
        self.close("</Scene>")
        self.close("</WatchFace>")
        return "\n".join(self.out) + "\n"


# ---------------------------------------------------------------- preview ---

def render_preview(cfg, sprites, colors, pct=47) -> Image.Image:
    f = cfg["face"]; C = f["canvas"]; n = f["ring_dots"]
    i = min(len(sprites) - 2, pct // BAND)
    s = 2
    im = Image.new("RGBA", (C * s, C * s), (0, 0, 0, 255))
    d = ImageDraw.Draw(im)
    lit = pct * n // 100
    for k in range(n):
        a = -math.pi / 2 + k * 2 * math.pi / n
        cx = (C / 2 + f["ring_radius"] * math.cos(a)) * s
        cy = (C / 2 + f["ring_radius"] * math.sin(a)) * s
        r = f["dot_radius"] * s
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=colors[i] if k <= lit else f["unlit_color"])
    bs = f["ball_size"] * s
    ball = sprites[i].resize((bs, bs), Image.LANCZOS)
    im.alpha_composite(ball, ((C * s - bs) // 2, round(C * BALL_CY * s - bs / 2)))
    try:
        fb = ImageFont.truetype("DejaVuSans-Bold.ttf", 30 * s)
        fs = ImageFont.truetype("DejaVuSans.ttf", 22 * s)
    except OSError:
        fb = fs = ImageFont.load_default()
    d.text((C * s / 2, 324 * s), f"{pct}%", fill=colors[i], font=fb, anchor="mm")
    d.text((C * s / 2, (TIME_Y + 17) * s), "10:08", fill="#cfd2da", font=fs, anchor="mm")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, C * s - 1, C * s - 1], fill=255)
    im.putalpha(mask)
    return im.resize((C, C), Image.LANCZOS)


# ------------------------------------------------------------------ clock ---

def write_clock_glyphs(cfg):
    """Poké-style digits (same look as the phone's clock) as BitmapFont images."""
    from poke_clock import render
    ttf = (CFG_PATH.parent / cfg["face"].get("clock_font", "../app/src/main/res/font/google_sans_flex.ttf")).resolve()
    if not ttf.is_file():
        sys.exit(f"✗ clock font not found: {ttf}")
    target_h = cfg["face"].get("clock_height", 96)
    glyphs = render(str(ttf), CLOCK_PX)
    for old in DRAWABLE.glob("clk_*.webp"):
        old.unlink()
    sizes = {}
    for ch, im in glyphs.items():
        scale = target_h / im.height
        name = "clk_colon" if ch == ":" else f"clk_{ch}"
        im.save(DRAWABLE / f"{name}.webp", "WEBP", quality=92, alpha_quality=100, method=6)
        sizes[ch] = (round(im.width * scale), target_h)
    return sizes, target_h


# -------------------------------------------------------------- companion ---

def write_companion(balls, sprites, colors):
    """Same balls, names and ring colours for the companion app's full-time charging screen."""
    dr = COMPANION_RES / "drawable-nodpi"
    vals = COMPANION_RES / "values"
    dr.mkdir(parents=True, exist_ok=True); vals.mkdir(parents=True, exist_ok=True)
    for old in dr.glob("pc_ball_*.webp"):
        old.unlink()
    for i, im in enumerate(sprites):
        im.save(dr / f"pc_ball_{i:02d}.webp", "WEBP", quality=90, alpha_quality=100, method=6)
    names = "\n".join(f"        <item>{escape(b['name'])}</item>" for b in balls)
    cols = "\n".join(f"        <item>{c}</item>" for c in colors)
    drs = "\n".join(f"        <item>@drawable/pc_ball_{i:02d}</item>" for i in range(len(balls)))
    (vals / "pc_balls.xml").write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<!-- Generated by tools/build_face.py from balls.yaml. Do not edit by hand. -->
<resources>
    <string-array name="pc_ball_names">
{names}
    </string-array>
    <string-array name="pc_ball_colors">
{cols}
    </string-array>
    <array name="pc_ball_drawables">
{drs}
    </array>
</resources>
""", encoding="utf-8")


# ------------------------------------------------------------------- main ---

def main():
    cfg = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))
    src = (CFG_PATH.parent / cfg["source_dir"]).resolve()
    if not src.is_dir():
        sys.exit(f"✗ source_dir not found: {src}\n  Copy your Poké Ball PNG folder there or edit balls.yaml.")
    balls = cfg["balls"]
    if len(balls) != 100 // BAND + 1:
        sys.exit(f"✗ balls.yaml needs exactly {100 // BAND + 1} balls (one per {BAND}% band + the 100% ball), found {len(balls)}")

    DRAWABLE.mkdir(parents=True, exist_ok=True); RAW.mkdir(parents=True, exist_ok=True); BUILD.mkdir(exist_ok=True)
    for old in DRAWABLE.glob("ball_*.webp"):
        old.unlink()

    size = cfg["face"]["ball_size"]
    sprites, colors, report = [], [], []
    for i, b in enumerate(balls):
        im = load_ball(find_sprite(src, b["file"]), size)
        col = b.get("color") or pick_color(im)
        im.save(DRAWABLE / f"ball_{i:02d}.webp", "WEBP", quality=90, alpha_quality=100, method=6)
        ambient_version(im).save(DRAWABLE / f"ball_{i:02d}_amb.webp", "WEBP", quality=85, alpha_quality=100, method=6)
        sprites.append(im); colors.append(col)
        lo = i * BAND
        rng = "100%" if i == len(balls) - 1 else f"{lo}–{lo + BAND - 1}%"
        report.append({"band": rng, "name": b["name"], "color": col, "auto": "color" not in b})
        print(f"  {rng:>7}  {b['name']:<14} {col}{'' if 'color' in b else '  (auto)'}")

    write_companion(balls, sprites, colors)
    make_star().save(DRAWABLE / "star.webp", "WEBP", lossless=True)
    render_preview(cfg, sprites, colors).save(DRAWABLE / "preview.webp", "WEBP", quality=92)
    face = Face(cfg, colors)
    face.clock_glyphs, face.clock_h = write_clock_glyphs(cfg)
    (RAW / "watchface.xml").write_text(face.build(), encoding="utf-8")
    (BUILD / "ring_colors.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    total = sum(p.stat().st_size for p in DRAWABLE.glob("*.webp"))
    print(f"✓ watchface.xml + {len(balls) * 2 + 2} drawables ({total / 1024:.0f} KB) written to {RES.relative_to(WEAR)}")


if __name__ == "__main__":
    main()
