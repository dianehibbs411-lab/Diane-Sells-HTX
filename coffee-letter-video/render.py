#!/usr/bin/env python3
"""Render one Coffee Letter follow-up video from one property JSON file.

    python3 render.py properties/123-main.json

One unbroken take of Diane runs the whole way through. She opens full screen,
eases into a small corner bubble while the homeowner's photos move behind her,
then eases back to full screen for the close. Needs Python 3.9+, Pillow and
FFmpeg. See README.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    sys.exit("Pillow is missing. Run: python3 -m pip install -r requirements.txt")

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
MARGIN = 72

# Timing, in seconds
MORPH = 1.5          # Diane easing between full screen and the corner bubble
DISSOLVE = 1.2       # one home photo into the next
STAT_GAP = 1.1       # second stat pill follows the first
STAT_HOLD = 7.5
END_FADE = 0.9
END_SECONDS = 3.4
TARGET_RANGE = (30, 40)

# Layout. The caption pill never moves or changes size.
CAPTION = (MARGIN, 1316, W - MARGIN, 1490)
BUBBLE = (W - MARGIN - 290, 1530, W - MARGIN, 1850)
BUBBLE_RADIUS = 60
PHOTO_H, PHOTO_FADE = 1380, 460
STATS_TOP = 170

VOICE_LUFS, BED_LUFS = -16, -37

PINK = (255, 103, 196)
DARK = (24, 24, 26)
WHITE = (255, 255, 255)
SOFT = (222, 220, 216)
PILL = (18, 18, 20, 190)

END_CARD = {
    "name": "Diane Hibbs",
    "broker": "eXp Realty, Kingwood",
    "phone": "918-688-1428",
    "site": "DianeSellsHTX.com",
}


class Problem(Exception):
    """Something Diane can fix. Shown as plain text, no traceback."""


def warn(msg):
    print(f"  Heads up: {msg}")


def run(cmd, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if p.returncode:
        raise Problem("FFmpeg could not finish a step:\n" + p.stderr[-1500:])
    return p


# ---------------------------------------------------------------- text rules

def check_text(text, where):
    """Diane's on-screen wording rules. Fails instead of silently rewriting."""
    if re.search("[\u2010-\u2015\u2212]", text):
        raise Problem(f'{where} contains a long dash: "{text}"\n'
                      'Use "to" for ranges, or a comma or period.')
    if re.search(r"\bC\.?M\.?A\b", text, re.I):
        raise Problem(f'{where} uses the word "CMA": "{text}"')
    if re.search(r"\bpast[\s-]+clients?\b", text, re.I):
        raise Problem(f'{where} uses the phrase "past client": "{text}"')
    if re.search(r"[\[\]{}]|\bTBD\b|\bXX+\b|REPLACE", text):
        raise Problem(f'{where} still looks like a blank to fill in: "{text}"')
    return re.sub(r"(?<=\w)'(?=\w)", "\u2019", text.strip())


def load_config(path):
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise Problem(f"No file at {path}")
    except json.JSONDecodeError as e:
        raise Problem(f"{path.name} has a typo on line {e.lineno}: {e.msg}. "
                      "Usually a missing comma or quote mark.")

    c = {"sample": raw.get("sample") is True}
    for key in ("address", "subdivision"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise Problem(f'"{key}" is missing from {path.name}')
        c[key] = check_text(raw[key], key)

    try:
        off = date.fromisoformat(str(raw.get("off_market_date")))
    except ValueError:
        raise Problem('"off_market_date" must look like 2026-03-14')
    if off > date.today():
        raise Problem(f"off_market_date {off} is in the future")

    stats = raw.get("neighborhood_stats")
    if not isinstance(stats, list) or not 1 <= len(stats) <= 2:
        raise Problem('"neighborhood_stats" needs 1 or 2 entries')
    c["stats"] = []
    for i, s in enumerate(stats, 1):
        if not isinstance(s, dict):
            raise Problem(f'stat {i} needs a "value" and a "label"')
        value, label = s.get("value"), s.get("label")
        if value is None or not str(value).strip() or not str(label or "").strip():
            raise Problem(f"stat {i} is missing its value or label. "
                          "Nothing is filled in for you.")
        for blank, real in (("{subdivision}", c["subdivision"]), ("{month}", off.strftime("%B")),
                            ("{month_year}", off.strftime("%B %Y"))):
            label = str(label).replace(blank, real)
        c["stats"].append((check_text(str(value), f"stat {i} value"),
                           check_text(label, f"stat {i} label")))

    def find(key, value):
        p = (ROOT / str(value)).resolve()   # absolute paths also work
        if not p.is_file():
            raise Problem(f"{key}: no file at {p}")
        return p

    photos = raw.get("home_photos")
    if not isinstance(photos, list) or not photos:
        raise Problem('"home_photos" needs at least one photo, front of the house first')
    c["photos"] = [find("home_photos", p) for p in photos]
    if not raw.get("diane_clip"):
        raise Problem(f'"diane_clip" is missing from {path.name}')
    c["clip"] = find("diane_clip", raw["diane_clip"])
    c["face"] = raw.get("face_center", [0.5, 0.36])
    if (not isinstance(c["face"], list) or len(c["face"]) != 2
            or not all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in c["face"])):
        raise Problem('"face_center" must be two numbers from 0 to 1, such as [0.5, 0.36]')
    c["output"] = (ROOT / (raw.get("output_path") or f"output/{path.stem}.mp4")).resolve()
    if c["output"].suffix.lower() != ".mp4":
        raise Problem('"output_path" must end in .mp4')
    return c


# ---------------------------------------------------------------- script and captions

MARKERS = ("photos", "stats", "close")
CAP_SIZE, CAP_TEXT_W = 52, CAPTION[2] - CAPTION[0] - 96

WEAK_ENDINGS = set("a an the and or but so to of in on at for with from your my i i'm we "
                   "just if whose that what local is was it's could can quick good".split())


def chunk(text):
    """Split into short phrases, at most two caption lines, breaking where speech does."""
    f = font("SemiBold", CAP_SIZE)
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        words = sentence.split()
        best = [(0, [])]   # best[i] = (cost, phrases) covering the first i words
        for i in range(1, len(words) + 1):
            options = []
            for j in range(max(0, i - 8), i):
                phrase = " ".join(words[j:i])
                if i - j > 1 and len(wrap(phrase, f, CAP_TEXT_W)) > 2:
                    continue
                cost = best[j][0] + 4 + (i - j - 5) ** 2
                if i < len(words):
                    last = words[i - 1].lower().replace("\u2019", "'")
                    cost += 14 if last in WEAK_ENDINGS else -6 if last[-1] in ",;:" else 0
                options.append((cost, best[j][1] + [phrase]))
            best.append(min(options, key=lambda o: o[0]))
        out += best[-1][1]
    return out


def read_script(path):
    """[(marker or None, sentence)] from the text file of what Diane says."""
    out, marker = [], None
    for piece in re.split(r"(\[\w+\])", path.read_text(encoding="utf-8-sig")):
        m = re.fullmatch(r"\[(\w+)\]", piece)
        if m:
            marker = m.group(1).lower()
            continue
        for s in re.split(r"(?<=[.!?])\s+", " ".join(piece.split())):
            if s:
                out.append((marker, s))
                marker = None
    return out


def parse_srt(path):
    stamp = r"(\d+):(\d+):(\d+)[,.](\d+)"
    cues = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").replace("\r", "")):
        m = re.search(stamp + r"\s*-->\s*" + stamp + r"[^\n]*\n(.+)", block, re.S)
        if not m:
            continue
        g = [int(x) for x in m.groups()[:8]]
        a, b = (g[i] * 3600 + g[i + 1] * 60 + g[i + 2] + g[i + 3] / 1000 for i in (0, 4))
        text = " ".join(m.group(9).split())
        tag = re.match(r"\[(\w+)\]\s*", text)
        if tag:
            text = text[tag.end():]
        cues.append((a, b, tag and tag.group(1).lower(), text))
    return cues


def write_srt(path, cues):
    def s(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    path.write_text("\n".join(
        f"{i}\n{s(a)} --> {s(b)}\n{'[' + m + '] ' if m else ''}{t}\n"
        for i, (a, b, m, t) in enumerate(cues, 1)), encoding="utf-8")


def speech_spans(media, dur):
    """Where Diane is talking, found from the pauses in the leveled audio."""
    log = run(["ffmpeg", "-hide_banner", "-i", media, "-vn",
               "-af", "silencedetect=noise=-34dB:d=0.3", "-f", "null", "-"]).stderr
    spans, pos = [], 0.0
    for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", log):
        t = min(dur, max(0.0, float(m.group(2))))
        if m.group(1) == "start":
            if t - pos > 0.08:
                spans.append((pos, t))
            pos = dur
        else:
            pos = t
    if dur - pos > 0.08:
        spans.append((pos, dur))
    return spans or [(0.0, dur)]


def time_script(script, spans, name):
    """Match each sentence to Diane's pauses, then time the phrases inside it.

    Sentence lengths are estimated from the text. Among all ways to place the
    sentence breaks, keep the one that fits those lengths and lands on real
    pauses. Points without a pause are allowed, for when she runs on.
    """
    words = sum(len(s.split()) for _, s in script)
    talk = sum(b - a for a, b in spans)
    pace = words / talk
    if not 1.5 <= pace <= 4.5:
        warn(f"{name} works out to {pace:.1f} words a second. "
             "Check that it matches what was actually said.")

    # Candidate breaks: (talk time so far, end of speech, start of speech, pause)
    points, done = [(0.0, spans[0][0], spans[0][0], 0.0)], 0.0
    for i, (a, b) in enumerate(spans):
        for k in range(1, int((b - a) / 0.2)):
            points.append((done + k * 0.2, a + k * 0.2, a + k * 0.2, 0.0))
        done += b - a
        nxt = spans[i + 1][0] if i + 1 < len(spans) else b
        points.append((done, b, nxt, nxt - b))

    def size(s):
        return len(s) + 4
    total = sum(size(s) for _, s in script)
    best = {0: (0.0, [0])}
    for _, s in script:
        want, step = talk * size(s) / total, {}
        for j in range(1, len(points)):
            options = [(cost + (points[j][0] - points[i][0] - want) ** 2 / want
                        - 1.2 * min(points[j][3], 0.6), path + [j])
                       for i, (cost, path) in best.items() if i < j]
            if options:
                step[j] = min(options)
        best = step
    if len(points) - 1 not in best:
        raise Problem(f"{name} has more sentences than the recording has room for")
    path = best[len(points) - 1][1]

    def at(x, ending):
        for a, b in spans:
            if x < b - a - 1e-6 or (ending and x <= b - a + 1e-6):
                return a + x
            x -= b - a
        return spans[-1][1]

    cues = []
    for (marker, s), i, j in zip(script, path, path[1:]):
        parts = chunk(s)
        t0, t1 = points[i][0], points[j][0]
        whole, pos = sum(map(len, parts)), 0
        for p in parts:
            cues.append((at(t0 + (t1 - t0) * pos / whole, False),
                         at(t0 + (t1 - t0) * (pos + len(p)) / whole, True), marker, p))
            pos, marker = pos + len(p), None
    return cues


def get_cues(c, wav, dur, silent):
    srt, txt = c["clip"].with_suffix(".srt"), c["clip"].with_suffix(".txt")
    if srt.is_file():
        cues, used = parse_srt(srt), srt
    elif txt.is_file():
        script, used = read_script(txt), txt
        if not script:
            raise Problem(f"{txt.name} is empty")
        cues = time_script(script, [(0.0, dur)] if silent else speech_spans(wav, dur), txt.name)
        write_srt(c["output"].with_suffix(".captions.srt"), cues)
    else:
        raise Problem(f"No captions for {c['clip'].name}. Put the words you said in {txt}")

    marks = [(m, a) for a, _, m, _ in cues if m]
    if tuple(m for m, _ in marks) != MARKERS:
        raise Problem(f"{used.name} needs [photos], [stats] and [close], once each, in that order")
    if re.search(r"starbucks|gift card", " ".join(t for *_, t in cues), re.I):
        warn("the script mentions the gift card again.")
    final = []
    for a, b, _, t in cues:
        parts = chunk(check_text(t, f"Caption in {used.name}"))
        whole, pos = sum(map(len, parts)), 0
        for p in parts:
            final.append((a + (b - a) * pos / whole, p))
            pos += len(p)
    return final, dict(marks)


# ---------------------------------------------------------------- drawing

_fonts = {}


def font(name, size):
    if (name, size) not in _fonts:
        _fonts[name, size] = ImageFont.truetype(
            str(ROOT / "assets/fonts" / f"Inter-{name}.otf"), size)
    return _fonts[name, size]


def wrap(text, f, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and f.getlength(trial) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines


def fit(text, name, sizes, width, max_lines=1):
    """Largest size that fits. Raises rather than letting text run off screen."""
    for size in sizes:
        f = font(name, size)
        lines = wrap(text, f, width)
        if len(lines) <= max_lines and all(f.getlength(x) <= width for x in lines):
            return f, lines
    raise Problem(f'"{text}" is too long to read on a phone. Please shorten it.')


def balance(text, f, width):
    """Wrap, then even out the line lengths so no single word is left alone."""
    lines = wrap(text, f, width)
    while len(lines) > 1 and width > 200:
        tighter = wrap(text, f, width - 10)
        if len(tighter) > len(lines) or max(map(f.getlength, tighter)) > width - 10:
            break
        lines, width = tighter, width - 10
    return lines


def fit(text, name, sizes, width, max_lines=1):
    """Largest size that fits. Raises rather than letting text run off screen."""
    for size in sizes:
        f = font(name, size)
        lines = balance(text, f, width)
        if len(lines) <= max_lines and all(f.getlength(x) <= width for x in lines):
            return f, lines
    raise Problem(f'"{text}" is too long to read on a phone. Please shorten it.')


def layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def sprite(img):
    """Trim a full-frame layer to what is drawn on it, so frames paste fast."""
    box = img.getbbox()
    return img.crop(box), box[:2]


def paste(frame, spr, opacity=1.0, dy=0.0):
    img, (x, y) = spr
    if opacity <= 0.003:
        return
    mask = img.getchannel("A")
    if opacity < 1:
        mask = mask.point(lambda v: round(v * opacity))
    frame.paste(img, (x, y + round(dy)), mask)


def ease(t, start, length):
    """0 to 1 with zero speed and zero acceleration at both ends."""
    p = min(1.0, max(0.0, (t - start) / length))
    return p * p * p * (p * (6 * p - 15) + 10)


def rounded_mask(w, h, r, scale=3):
    m = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), r * scale, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def soft_shadow(box, radius, blur, alpha):
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).rounded_rectangle(box, radius, fill=alpha)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    out = layer()
    out.putalpha(im)
    return out


def load_photo(path):
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    try:
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    except Exception:
        raise Problem(f"Could not open the photo {path.name}. Save it as a JPG and try again.")
    if min(im.size) < 700:
        warn(f"{path.name} is only {im.width}x{im.height} and may look soft.")
    im.thumbnail((2800, 2800), Image.LANCZOS)
    return im


def vertical_gradient(stops):
    """An L image, W x H, from [(y, alpha), ...]."""
    col = Image.new("L", (1, H))
    for y in range(H):
        for (y0, a0), (y1, a1) in zip(stops, stops[1:]):
            if y0 <= y <= y1:
                k = (y - y0) / max(1, y1 - y0)
                col.putpixel((0, y), round(a0 + (a1 - a0) * k * k * (3 - 2 * k)))
                break
    return col.resize((W, H))


class Scene:
    """Everything needed to draw any frame on its own, so frames can run in parallel."""

    def __init__(self, c, cues, marks, talk_len, total):
        self.talk_len, self.total = talk_len, total
        self.cues, self.face = cues, c["face"]
        self.t_out = marks["photos"] - 0.35
        self.t_back = marks["close"] - 0.35
        self.t_stats = marks["stats"] + 0.2
        # Photos have to outlast the move back to full screen
        span = self.t_back + MORPH - self.t_out
        if self.t_back - self.t_out < 2 * MORPH:
            raise Problem("[photos] and [close] are too close together in the script")
        photos = c["photos"]
        most = max(1, int(span / 3.5))
        if len(photos) > most:
            warn(f"using the first {most} of {len(photos)} photos so each stays up long enough.")
            photos = photos[:most]
        self.each = span / len(photos)
        self.photos = [load_photo(p) for p in photos]
        self.backs = []
        for im in self.photos:
            b = ImageOps.fit(im, (135, 240)).filter(ImageFilter.GaussianBlur(9))
            self.backs.append(b.resize((W, H), Image.BICUBIC).point(lambda v: round(v * 0.42)))
        self.photo_mask = vertical_gradient(
            [(0, 255), (PHOTO_H - PHOTO_FADE, 255), (PHOTO_H, 0), (H, 0)]).crop((0, 0, W, PHOTO_H))
        self.scrim = vertical_gradient([(0, 120), (560, 50), (900, 50), (1320, 120), (H, 150)])
        self.cam_scrim = vertical_gradient([(0, 0), (1050, 0), (1400, 110), (H, 150)])
        self.black = Image.new("RGB", (W, H), (0, 0, 0))

        x0, y0, x1, y1 = BUBBLE
        self.bubble_mask = rounded_mask(x1 - x0, y1 - y0, BUBBLE_RADIUS)
        self.shadow = sprite(soft_shadow((x0, y0 + 8, x1, y1 + 8), BUBBLE_RADIUS, 22, 150))
        self.tag = self.draw_address(c)
        self.stats = self.draw_stats(c["stats"])
        self.pill = self.draw_caption_pill()
        self.words = [self.draw_caption(t) for _, t in cues]
        self.end = self.draw_end_card()

    def draw_address(self, c):
        """Bottom left, beside Diane."""
        im = layer()
        d = ImageDraw.Draw(im)
        width = BUBBLE[0] - MARGIN - 64
        street = c["address"].partition(",")[0].strip()
        f, lines = fit(street, "SemiBold", range(50, 36, -2), width, 2)
        g, sub = fit(c["subdivision"], "Medium", range(36, 28, -2), width, 2)
        tall = len(lines) * f.size * 1.2 + 14 + len(sub) * g.size * 1.25
        y = (BUBBLE[1] + BUBBLE[3]) / 2 - tall / 2
        for line in lines:
            d.text((MARGIN + 8, y), line, font=f, fill=WHITE)
            y += f.size * 1.2
        y += 14
        for line in sub:
            d.text((MARGIN + 8, y), line, font=g, fill=SOFT)
            y += g.size * 1.25
        return sprite(im)

    def draw_stats(self, stats):
        """Floating pills. Both share one width, sized from the text plus real padding."""
        pad_x, pad_y, gap, tick = 52, 36, 30, 6
        room = W - 2 * MARGIN - 2 * pad_x - tick - 28
        rows = []
        for value, label in stats:
            if font("Bold", 64).getlength(value) <= room * 0.5:      # "4  homes sold nearby"
                vf, _ = fit(value, "Bold", range(84, 62, -2), room * 0.5)
                lf, ll = fit(label, "Medium", range(42, 32, -2),
                             room - vf.getlength(value) - gap, 2)
                rows.append((False, vf, value, lf, ll))
            else:                                    # a price range: value above its label
                vf, _ = fit(value, "Bold", range(66, 46, -2), room)
                lf, ll = fit(label, "Medium", range(38, 32, -2), room, 2)
                rows.append((True, vf, value, lf, ll))

        def across(row, column):
            stacked, vf, value, lf, ll = row
            words = max(map(lf.getlength, ll))
            return max(vf.getlength(value), words) if stacked else column + gap + words

        # Line the labels up in one column when there is room to
        column = max([r[1].getlength(r[2]) for r in rows if not r[0]], default=0)
        aligned = all(across(r, column) <= room for r in rows)
        need = max(across(r, column if aligned else r[1].getlength(r[2])) for r in rows)
        wide = need + 2 * pad_x + tick + 28
        out, y = [], STATS_TOP
        for stacked, vf, value, lf, ll in rows:
            words_h = len(ll) * lf.size * 1.26
            tall = (vf.size * 1.25 + words_h if stacked else max(vf.size, words_h)) + 2 * pad_y
            box = ((W - wide) / 2, y, (W + wide) / 2, y + tall)
            im = soft_shadow((box[0], box[1] + 8, box[2], box[3] + 8), 44, 22, 90)
            plate = layer()
            d = ImageDraw.Draw(plate)
            d.rounded_rectangle(box, 44, fill=PILL)
            x, mid = box[0] + pad_x, y + tall / 2
            bar = tall / 2 - pad_y if stacked else 28
            d.rounded_rectangle((x, mid - bar, x + tick, mid + bar), 3, fill=PINK)
            x += tick + 28
            if stacked:
                d.text((x, y + pad_y + vf.size * 0.55), value, font=vf, fill=WHITE, anchor="lm")
                mid = y + tall - pad_y - words_h / 2
            else:
                d.text((x, mid), value, font=vf, fill=WHITE, anchor="lm")
                x += (column if aligned else vf.getlength(value)) + gap
            for i, line in enumerate(ll):
                d.text((x, mid + (i - (len(ll) - 1) / 2) * lf.size * 1.26), line,
                       font=lf, fill=WHITE, anchor="lm")
            out.append(sprite(Image.alpha_composite(im, plate)))
            y += tall + 24
        return out

    def draw_caption_pill(self):
        im = layer()
        ImageDraw.Draw(im).rounded_rectangle(CAPTION, 44, fill=PILL)
        return sprite(im)

    def draw_caption(self, text):
        f = font("SemiBold", CAP_SIZE)
        lines = balance(text, f, CAP_TEXT_W)
        im = layer()
        d = ImageDraw.Draw(im)
        mid = (CAPTION[1] + CAPTION[3]) / 2
        for i, line in enumerate(lines):
            d.text((W / 2, mid + (i - (len(lines) - 1) / 2) * CAP_SIZE * 1.26), line,
                   font=f, fill=WHITE, anchor="mm")
        return sprite(im)

    def draw_end_card(self):
        im = Image.blend(self.backs[0], Image.new("RGB", (W, H), DARK), 0.72)
        d = ImageDraw.Draw(im)
        # Broker name stays at least half the size of the agent name, the TREC
        # advertising minimum (22 TAC 535.155).
        for y, key, name, size, color in ((690, "name", "Bold", 100, WHITE),
                                          (815, "broker", "Medium", 52, SOFT),
                                          (1105, "phone", "SemiBold", 62, WHITE),
                                          (1215, "site", "Medium", 46, SOFT)):
            d.text((W / 2, y), END_CARD[key], font=font(name, size), fill=color, anchor="mm")
        d.rounded_rectangle((W / 2 - 44, 958, W / 2 + 44, 963), 2, fill=PINK)
        return im

    def photo(self, i, t):
        """Slow push and drift, alternating direction. Motion runs through the dissolves."""
        im = self.photos[i]
        life = self.each + DISSOLVE
        k = min(1.0, max(0.0, (t - self.t_out - i * self.each) / life))
        zoom = 1.03 + 0.09 * (k if i % 2 == 0 else 1 - k)
        across = 0.34 + 0.32 * k if i % 2 == 0 else 0.66 - 0.32 * k
        s = min(im.width / W, im.height / PHOTO_H) / zoom
        bw, bh = W * s, PHOTO_H * s
        x, y = (im.width - bw) * across, (im.height - bh) * 0.5
        sharp = im.resize((W, PHOTO_H), Image.BICUBIC, box=(x, y, x + bw, y + bh))
        out = self.backs[i].copy()
        out.paste(sharp, (0, 0), self.photo_mask)
        return out

    def background(self, t):
        u = max(0.0, t - self.t_out)
        i = min(len(self.photos) - 1, int(u / self.each))
        fr = self.photo(i, t)
        into = u - i * self.each
        if i and into < DISSOLVE:
            fr = Image.blend(self.photo(i - 1, t), fr, ease(into, 0, DISSOLVE))
        fr.paste(self.black, (0, 0), self.scrim)
        return fr

    def place_diane(self, fr, cam, p):
        """p = 0 is full screen, p = 1 is the corner bubble."""
        bw, bh = BUBBLE[2] - BUBBLE[0], BUBBLE[3] - BUBBLE[1]
        box = [round(a + (b - a) * p) for a, b in zip((0, 0, W, H), BUBBLE)]
        w, h = box[2] - box[0], box[3] - box[1]
        # The bubble shows head and shoulders: a tighter crop around her face
        tw = W * 0.72
        th = tw * bh / bw
        fx = min(max(self.face[0] * W - tw / 2, 0), W - tw)
        fy = min(max(self.face[1] * H - th * 0.46, 0), H - th)
        cw = W + (tw - W) * p
        ch = cw * h / w
        if ch > H:
            ch, cw = H, H * w / h
        x = min(max(fx * p + (W - cw) / 2 * (1 - p), 0), W - cw)
        y = min(max(fy * p + (H - ch) / 2 * (1 - p), 0), H - ch)
        im = cam.resize((w, h), Image.BICUBIC, box=(x, y, x + cw, y + ch), reducing_gap=2.0)
        mask = self.bubble_mask if p == 1 else rounded_mask(w, h, round(BUBBLE_RADIUS * min(1, p * 4)), 2)
        paste(fr, self.shadow, max(0.0, p * 4 - 3))
        fr.paste(im, box[:2], mask)

    def frame(self, n, cam):
        t = n / FPS
        p = ease(t, self.t_out, MORPH) - ease(t, self.t_back, MORPH)
        if p <= 0:
            fr = cam
        else:
            fr = self.background(t)
            paste(fr, self.tag, ease(t, self.t_out + 0.8, 0.7) - ease(t, self.t_back - 0.2, 0.6))
            self.place_diane(fr, cam, p)
        if p < 1:   # keep the lower third readable over full-screen video
            fr.paste(self.black, (0, 0), self.cam_scrim.point(lambda v: round(v * (1 - p))))

        off = min(self.t_stats + STAT_HOLD, self.t_back - 0.5)
        for i, s in enumerate(self.stats):
            a = ease(t, self.t_stats + i * STAT_GAP, 0.8)
            paste(fr, s, a - ease(t, off, 0.7), 26 * (1 - a))

        end = self.talk_len - END_FADE
        up = ease(t, self.cues[0][0] - 0.1, 0.4)
        paste(fr, self.pill, up)
        now = max((i for i, (s, _) in enumerate(self.cues) if s <= t), default=None)
        if now is not None:
            a = ease(t, self.cues[now][0], 0.2)
            if now:
                paste(fr, self.words[now - 1], 1 - ease(t, self.cues[now][0], 0.14))
            paste(fr, self.words[now], a)
        if t > end:
            fr = Image.blend(fr, self.end, ease(t, end, END_FADE))
        return fr


_scene = None


def _start_worker(scene):
    global _scene
    _scene = scene


def _draw(n, raw):
    return _scene.frame(n, Image.frombytes("RGB", (W, H), raw)).tobytes()


# ---------------------------------------------------------------- video

def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", path]).stdout)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return v, a, float(data["format"]["duration"])


def loudness(path, target):
    log = run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af",
               f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"]).stderr
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def level_filter(path, target):
    """Two-pass loudness leveling. None when the track is effectively silent."""
    m = loudness(path, target)
    if m["input_i"] == "-inf" or float(m["input_i"]) < -60:
        return None
    return (f"loudnorm=I={target}:TP=-1.5:LRA=11:linear=true:measured_I={m['input_i']}:"
            f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
            f"measured_thresh={m['input_thresh']}:offset={m['target_offset']},aresample=48000")


def camera_filter(v, name):
    rot = next((abs(int(float(s["rotation"]))) for s in v.get("side_data_list", [])
                if "rotation" in s), 0)
    w, h = (v["height"], v["width"]) if rot % 180 == 90 else (v["width"], v["height"])
    if w > h:
        warn(f"{name} was filmed sideways. Only the middle of it will show.")
    vf = []
    if v.get("color_transfer") in ("arib-std-b67", "smpte2084"):   # iPhone HDR
        if " zscale " in run(["ffmpeg", "-hide_banner", "-filters"]).stdout:
            vf += ["zscale=t=linear:npl=203", "format=gbrpf32le", "zscale=p=bt709",
                   "tonemap=mobius:desat=0", "zscale=t=bt709:m=bt709:r=tv"]
        else:
            warn(f"{name} is HDR and this FFmpeg cannot convert it, so color may look flat. "
                 "Turn off HDR Video in the iPhone camera settings.")
    return ",".join(vf + [f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
                          f"crop={W}:{H}", f"fps={FPS}", "format=rgb24"])


def camera_frames(path, vf, count):
    """Diane's frames in order. Holds the last one under the fade to the end card."""
    size, last = W * H * 3, None
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(path), "-an", "-vf", vf,
                          "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    try:
        for _ in range(count):
            raw = p.stdout.read(size)
            if len(raw) == size:
                last = raw
            elif last is None:
                raise Problem(f"FFmpeg could not read the picture in {path.name}")
            yield last
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def draw_all(scene, source, sink):
    workers = max(1, min(8, os.cpu_count() or 1))
    with ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(scene,)) as pool:
        waiting = deque()
        for n, raw in enumerate(source):
            waiting.append(pool.submit(_draw, n, raw))
            if len(waiting) >= workers * 2:
                sink.write(waiting.popleft().result())
        while waiting:
            sink.write(waiting.popleft().result())


def render(c, max_mb):
    c["output"].parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        print("1/3  Leveling your voice and timing the captions")
        src = c["clip"]
        v, a, dur = probe(src)
        if not v:
            raise Problem(f"{src.name} has no picture")
        level = level_filter(src, VOICE_LUFS) if a else None
        if level is None and not c["sample"]:
            raise Problem(f"{src.name} has no sound. Check the microphone and record it again.")
        talk_len = dur + 0.5                 # a breath after her last word
        total = talk_len + END_SECONDS - END_FADE
        voice = tmp / "voice.wav"
        if level:
            run(["ffmpeg", "-y", "-i", src, "-vn", "-af", f"{level},afade=t=in:d=0.05,"
                 f"afade=t=out:st={dur - 0.15:.3f}:d=0.15", "-ac", "2", "-ar", "48000", voice])
        else:
            warn("the clip has no voice, so captions are only evenly spaced. Fine for a test.")
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", dur, voice])
        cues, marks = get_cues(c, voice, dur, level is None)
        scene = Scene(c, cues, marks, talk_len + END_FADE, total)

        print("2/3  Drawing the video")
        small = max_mb < 6
        out_w, out_h = (720, 1280) if small else (W, H)
        audio_k = 64 if small else 128
        # bufsize of one second keeps the file inside the budget in a single pass
        rate = round(min(5000, max_mb * 0.94 * 8000 / (total + 1) - audio_k))
        if rate < 250:
            raise Problem(f"Cannot fit {total:.0f} seconds into {max_mb} MB")
        bed = ROOT / "assets/music-bed.m4a"
        sound = (f"[2:a]{level_filter(bed, BED_LUFS)},atrim=0:{total:.3f},"
                 f"afade=t=in:d=2.5,afade=t=out:st={total - 2.8:.3f}:d=2.8[m];"
                 f"[1:a]apad,atrim=0:{total:.3f}[v];"
                 "[v][m]amix=inputs=2:normalize=0,alimiter=limit=0.84:level=0[a]")
        draft = tmp / "final.mp4"
        enc = subprocess.Popen([str(x) for x in (
            "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", FPS, "-i", "-", "-i", voice, "-stream_loop", "-1", "-i", bed,
            "-filter_complex", f"[0:v]scale={out_w}:{out_h}:flags=lanczos:out_color_matrix=bt709:"
            f"out_range=tv,format=yuv420p,setsar=1[p];{sound}", "-map", "[p]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-crf", "20",
            "-maxrate", f"{rate}k", "-bufsize", f"{rate}k",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", f"{audio_k}k", "-ar", "48000",
            "-t", f"{total:.3f}", "-movflags", "+faststart", draft)], stdin=subprocess.PIPE)
        try:
            draw_all(scene, camera_frames(src, camera_filter(v, src.name), round(total * FPS)),
                     enc.stdin)
        except BrokenPipeError:
            pass
        finally:
            try:
                enc.stdin.close()
            except BrokenPipeError:
                pass
            code = enc.wait()
        if code:
            raise Problem("FFmpeg could not encode the video")

        print("3/3  Checking the finished file")
        v, a, length = probe(draft)
        if (v["width"], v["height"], v["codec_name"], a["codec_name"]) != (out_w, out_h, "h264", "aac"):
            raise Problem("The finished file did not come out in the expected format")
        mb = draft.stat().st_size / 1e6
        if mb > max_mb:
            raise Problem(f"The video came out at {mb:.1f} MB, over the {max_mb} MB limit")
        shutil.copyfile(draft, c["output"])

    print(f"\nDone: {c['output']}\n      {length:.1f} seconds, {mb:.1f} MB, {out_w}x{out_h}")
    if not TARGET_RANGE[0] <= length <= TARGET_RANGE[1]:
        warn(f"the plan was about 35 seconds. Your recording is {dur:.0f} seconds.")
    if c["sample"]:
        print('      This used a file marked "sample". Do not text it to anyone.')


def main():
    ap = argparse.ArgumentParser(description="Render a Coffee Letter follow-up video.")
    ap.add_argument("config", type=Path, help="property JSON file")
    ap.add_argument("--max-mb", type=float, default=14.5,
                    help="size limit in MB. Under 6 switches to 720x1280 (default 14.5)")
    args = ap.parse_args()
    try:
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                raise Problem(f"{tool} is not installed. See README.md.")
        render(load_config(args.config), args.max_mb)
    except Problem as e:
        sys.exit(f"\nStopped: {e}")


if __name__ == "__main__":
    main()
