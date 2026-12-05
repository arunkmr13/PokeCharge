#!/usr/bin/env python3
"""
Prepares YOUR OWN sound clips (e.g. downloaded from Myinstants) for the
`personal` build of PokéCharge Sounds. Output goes to the gitignored
sounds/sfx-local/res/raw/ folder, so the clips never enter Git.

For each clip it: trims leading/trailing silence, converts to mono 44.1 kHz,
evens out loudness, caps length, and encodes OGG Vorbis.

Usage (from wear/):
  python tools/prep_sfx.py --catch  "Pokeball catch.mp3" \
                           --wobble "Pokeball waiting.mp3" \
                           --caught "Pokemon in.mp3"

Needs ffmpeg on PATH.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sounds" / "sfx-local" / "res" / "raw"
MAX_SECONDS = {"sfx_catch": 3.0, "sfx_wobble": 1.5, "sfx_caught": 4.0}

FILTERS = (
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02,"
    "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,"
    "loudnorm=I=-16:TP=-1.5:LRA=11,"
    "afade=t=out:st={fade}:d=0.08"
)


def convert(src: Path, name: str):
    if not src.is_file():
        sys.exit(f"✗ not found: {src}")
    cap = MAX_SECONDS[name]
    dst = OUT / f"{name}.ogg"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
           "-af", FILTERS.format(fade=cap - 0.08), "-t", str(cap),
           "-ac", "1", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "5", str(dst)]
    subprocess.run(cmd, check=True)
    print(f"  {src.name}  →  {dst.relative_to(OUT.parents[2])}")


def main():
    if not shutil.which("ffmpeg"):
        sys.exit("✗ ffmpeg not found on PATH (Windows: winget install Gyan.FFmpeg)")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catch", required=True, type=Path, help="played when the watch goes on the charger")
    ap.add_argument("--wobble", required=True, type=Path, help="played 3x right after the catch")
    ap.add_argument("--caught", required=True, type=Path, help="played once at 100%%")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    convert(a.catch, "sfx_catch")
    convert(a.wobble, "sfx_wobble")
    convert(a.caught, "sfx_caught")
    print("✓ personal clips ready — build with the 'personal' flavour (see wear/README.md)")


if __name__ == "__main__":
    main()
