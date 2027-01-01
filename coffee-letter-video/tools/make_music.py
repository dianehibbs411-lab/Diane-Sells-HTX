#!/usr/bin/env python3
"""Rebuild assets/music-bed.m4a. Only needed if that file is lost. Needs numpy.

A minute of slow, warm chords with no beat and no melody, made to sit far
below a voice. It is synthesized here, so there is nothing to license.
"""
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR, STEP, LENGTH = 48000, 5.0, 9.0
CHORDS = [(174.61, 261.63, 349.23, 440.00), (146.83, 220.00, 349.23, 440.00),
          (116.54 * 2, 293.66, 349.23, 440.00), (130.81, 261.63, 392.00, 523.25)]
COUNT = 12

t = np.arange(int(SR * LENGTH)) / SR
env = np.sin(np.pi * np.clip(t / LENGTH, 0, 1)) ** 1.4
size = int(SR * STEP * COUNT)
out = np.zeros((size, 2))
for i in range(COUNT):
    at = (int(i * STEP * SR) + np.arange(len(t))) % size   # wraps, so the loop has no seam
    for j, hz in enumerate(CHORDS[i % 4]):
        for side, detune in ((0, 0.999), (1, 1.001)):
            f = 2 * np.pi * hz * detune * t
            tone = np.sin(f + j) + 0.16 * np.sin(2 * f + j) + 0.04 * np.sin(3 * f)
            out[at, side] += tone * env / (1 + 0.45 * j)
out *= 0.4 / np.abs(out).max()

with tempfile.TemporaryDirectory() as tmp:
    wav = Path(tmp) / "bed.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", "lowpass=f=1400",
                    "-c:a", "aac", "-b:a", "96k",
                    str(Path(__file__).resolve().parent.parent / "assets/music-bed.m4a")], check=True)
