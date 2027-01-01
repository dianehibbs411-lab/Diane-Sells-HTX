#!/usr/bin/env python3
"""Rebuild the ambient music bed and the stand-in sample photo and clips.

Only needed if those files are lost. Needs numpy as well as Pillow and FFmpeg.
The music is synthesized here, so there is nothing to license.
"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from render import DARK, H, MUTED, OFFWHITE, PINK, W, font  # noqa: E402

SR = 48000


def music():
    """Four slow, soft chords. Voiced mid-range so phone speakers can play it."""
    chords = [(220.00, 329.63, 440.00, 554.37), (185.00, 277.18, 440.00, 554.37),
              (146.83, 293.66, 369.99, 554.37), (164.81, 329.63, 493.88, 659.26)]
    step, length = 4.0, 6.0
    out = np.zeros((int(SR * (step * 4 + 2)), 2))
    t = np.arange(int(SR * length)) / SR
    env = np.clip(t / 1.6, 0, 1) ** 1.5 * np.clip((length - t) / 2.2, 0, 1) ** 1.5
    for i, chord in enumerate(chords):
        s = int(i * step * SR)
        for j, hz in enumerate(chord):
            for side, detune in ((0, 0.9985), (1, 1.0015)):
                f = hz * detune
                tone = sum(a * np.sin(2 * np.pi * f * k * t + j)
                           for k, a in ((1, 1.0), (2, 0.28), (3, 0.08)))
                swell = 1 + 0.12 * np.sin(2 * np.pi * 0.21 * t + j + side)
                out[s:s + len(t), side] += (tone * swell * env)[:len(out) - s] / (1 + j * 0.35)
    out *= 0.5 / np.abs(out).max()
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "bed.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes((out * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af",
                        "lowpass=f=2400,aecho=0.8:0.6:90|170:0.25|0.18", "-c:a", "aac",
                        "-b:a", "128k", str(ROOT / "assets/ambient-bed.m4a")], check=True)


def house():
    """A plain drawing, so nobody mistakes it for a real listing photo."""
    im = Image.new("RGB", (1800, 1200))
    d = ImageDraw.Draw(im)
    for y in range(1200):
        k = y / 1200
        d.line((0, y, 1800, y), fill=(int(150 + 70 * k), int(186 + 40 * k), int(214 + 16 * k)))
    for x, y, r in ((90, 520, 230), (330, 590, 170), (1500, 560, 190), (1730, 480, 260)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(84, 112, 88))
    im = im.filter(ImageFilter.GaussianBlur(7))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 850, 1800, 1200), fill=(112, 142, 94))
    d.polygon([(1130, 850), (1410, 850), (1600, 1200), (1060, 1200)], fill=(204, 200, 192))
    d.polygon([(800, 850), (880, 850), (930, 1010), (1100, 1040), (1100, 1090), (880, 1060)],
              fill=(204, 200, 192))
    brick, trim, roof, glass = (176, 122, 102), (240, 236, 228), (74, 72, 76), (82, 100, 118)
    d.rectangle((380, 560, 1450, 850), fill=brick)
    d.polygon([(330, 565), (520, 370), (1330, 370), (1500, 565)], fill=roof)
    d.rectangle((1110, 540, 1430, 850), fill=(188, 134, 112))
    d.polygon([(1070, 548), (1270, 380), (1470, 548)], fill=(92, 90, 94))
    d.polygon([(1130, 540), (1270, 424), (1410, 540)], fill=trim)
    d.rectangle((1150, 620, 1390, 850), fill=trim)
    for y in range(676, 850, 58):
        d.line((1150, y, 1390, y), fill=(204, 200, 192), width=4)
    d.rectangle((770, 530, 910, 850), fill=(150, 102, 86))
    d.polygon([(735, 535), (840, 420), (945, 535)], fill=(92, 90, 94))
    d.rectangle((794, 620, 886, 850), fill=trim)
    d.rectangle((806, 634, 874, 850), fill=(53, 87, 153))
    for x in (440, 600, 970):
        w = 110 if x < 900 else 100
        d.rectangle((x - 8, 622, x + w + 8, 778), fill=trim)
        d.rectangle((x, 630, x + w, 770), fill=glass)
        d.line((x + w / 2, 630, x + w / 2, 770), fill=trim, width=5)
        d.line((x, 700, x + w, 700), fill=trim, width=5)
    for x in range(400, 760, 62):
        d.ellipse((x, 800, x + 84, 880), fill=(70, 100, 72))
    for x in (950, 1010):
        d.ellipse((x, 806, x + 84, 880), fill=(70, 100, 72))
    im.save(ROOT / "sample/sample-house.jpg", quality=90)


def clip(name, seconds, title):
    im = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(im)
    d.ellipse((400, 480, 680, 760), fill=(72, 72, 74))
    d.pieslice((270, 810, 810, 1410), 180, 360, fill=(72, 72, 74))
    d.text((W / 2, 270), title, font=font("Lora-SemiBold", 72), fill=OFFWHITE, anchor="mm")
    d.text((W / 2, 360), "Your recorded clip goes here", font=font("Inter-Medium", 42),
           fill=MUTED, anchor="mm")
    d.rectangle((W / 2 - 48, 185, W / 2 + 48, 190), fill=PINK)
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "c.png"
        im.save(png)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-r", "30", "-i", str(png),
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(seconds),
                        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                        "-c:v", "libx264", "-crf", "20", "-colorspace", "bt709",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac",
                        str(ROOT / "sample" / name)], check=True)


if __name__ == "__main__":
    music()
    house()
    clip("sample-opener.mp4", 5, "Diane\u2019s opener")
    clip("sample-closer.mp4", 18, "Diane\u2019s closer")
