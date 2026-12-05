#!/usr/bin/env python3
"""
Synthesises the three ORIGINAL sound effects used by the `public` build of
PokéCharge Sounds (safe to commit and share — no game audio involved):

  sfx_catch.ogg   whoosh + pop    (watch placed on the charger)
  sfx_wobble.ogg  soft double tock (played 3× after the catch)
  sfx_caught.ogg  click + rising chime (battery reaches 100%)

Usage (from wear/):  pip install numpy  &&  python tools/make_public_sfx.py
Needs ffmpeg on PATH for the OGG encode.
"""
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "sounds" / "src" / "public" / "res" / "raw"


def t(sec):
    return np.arange(int(SR * sec)) / SR


def env(n, attack=0.004, release=None):
    a = max(1, int(SR * attack))
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    if release:
        r = min(n, int(SR * release))
        e[-r:] *= np.linspace(1, 0, r)
    return e


def blip(f0, f1, dur, decay):
    x = t(dur)
    f = np.linspace(f0, f1, x.size)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-x / decay) * env(x.size)


def catch():
    rng = np.random.default_rng(7)
    x = t(0.22)
    noise = rng.standard_normal(x.size)
    # rising band-limited whoosh: moving-average smoothing that shortens over time
    k = np.linspace(40, 6, x.size).astype(int)
    cs = np.cumsum(np.insert(noise, 0, 0))
    sm = np.array([(cs[i + 1] - cs[max(0, i + 1 - k[i])]) / k[i] for i in range(x.size)])
    whoosh = sm * np.sin(np.pi * x / x[-1]) ** 2 * 0.9
    pop = blip(520, 1250, 0.16, 0.045) * 0.9
    return np.concatenate([whoosh, pop, np.zeros(int(SR * 0.05))])


def wobble():
    def tock(f):
        body = blip(f, f * 0.8, 0.09, 0.018)
        tick = blip(f * 2.7, f * 2.2, 0.09, 0.008)
        return body + 0.35 * tick
    gap = np.zeros(int(SR * 0.07))
    return np.concatenate([tock(330), gap, tock(300) * 0.85, np.zeros(int(SR * 0.04))])


def caught():
    click = blip(1800, 900, 0.05, 0.01) * 0.7
    notes = [1046.5, 1318.5, 1568.0, 2093.0]  # C6 E6 G6 C7
    parts = [click, np.zeros(int(SR * 0.08))]
    for i, f in enumerate(notes):
        d = 0.11 if i < 3 else 0.55
        x = t(d)
        tone = (np.sin(2 * np.pi * f * x) + 0.3 * np.sin(2 * np.pi * 2 * f * x)) * np.exp(-x / (0.08 if i < 3 else 0.22))
        parts.append(tone * env(x.size, release=0.02) * 0.6)
    return np.concatenate(parts)


def write_ogg(name, sig):
    sig = sig / max(1e-9, np.abs(sig).max()) * 0.8
    pcm = (sig * 32767).astype(np.int16)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        with wave.open(tmp.name, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        dst = OUT / f"{name}.ogg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name,
                        "-c:a", "libvorbis", "-q:a", "5", str(dst)], check=True)
    Path(tmp.name).unlink(missing_ok=True)
    print(f"  {dst.name:16} {pcm.size / SR:.2f}s  {dst.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    write_ogg("sfx_catch", catch())
    write_ogg("sfx_wobble", wobble())
    write_ogg("sfx_caught", caught())
    print(f"✓ public sounds written to {OUT}")
