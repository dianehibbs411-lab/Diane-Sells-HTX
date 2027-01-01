#!/usr/bin/env python3
"""Render one Coffee Letter follow-up video from one property JSON file.

    python3 render.py properties/123-main.json

Needs Python 3.9+, Pillow and FFmpeg. See README.md.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:
    sys.exit("Pillow is missing. Run: python3 -m pip install -r requirements.txt")

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
MARGIN = 84
XFADE = 0.4          # seconds of picture crossfade between sections
CARD_SECONDS = 11.0
END_SECONDS = 3.2
VOICE_LUFS, BED_LUFS = -16, -25
TARGET_RANGE = (30, 38)

PINK = (255, 103, 196)
CHARCOAL = (47, 47, 47)
DARK = (30, 30, 31)
OFFWHITE = (244, 242, 238)
MUTED = (200, 197, 191)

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
    c["since"] = off.strftime("%B %Y")

    stats = raw.get("stats")
    if not isinstance(stats, list) or not 3 <= len(stats) <= 4:
        raise Problem('"stats" needs 3 or 4 entries')
    c["stats"] = []
    for i, s in enumerate(stats, 1):
        if not isinstance(s, dict):
            raise Problem(f'stat {i} needs a "label" and a "value"')
        label, value = s.get("label"), s.get("value")
        if value is None or not str(value).strip() or not str(label or "").strip():
            raise Problem(f"stat {i} is missing its label or value. "
                          "Nothing is filled in for you.")
        c["stats"].append((check_text(str(label), f"stat {i} label"),
                           check_text(str(value), f"stat {i} value")))
    c["source"] = check_text(str(raw.get("stats_source") or ""), "stats_source")
    if not c["source"]:
        warn('no "stats_source", so the card will not say where the numbers came from.')

    for key in ("front_photo", "opener_clip", "closer_clip"):
        if not raw.get(key):
            raise Problem(f'"{key}" is missing from {path.name}')
        c[key] = (ROOT / raw[key]).resolve()   # absolute paths also work
        if not c[key].is_file():
            raise Problem(f"{key}: no file at {c[key]}")
        if not c["sample"] and (ROOT / "sample") in c[key].parents:
            raise Problem(f"{key} still points at the sample folder")

    c["focus"] = raw.get("photo_focus", 0.5)
    if not isinstance(c["focus"], (int, float)) or not 0 <= c["focus"] <= 1:
        raise Problem('"photo_focus" must be between 0 (left) and 1 (right)')
    c["output"] = (ROOT / (raw.get("output_path") or f"output/{path.stem}.mp4")).resolve()
    if c["output"].suffix.lower() != ".mp4":
        raise Problem('"output_path" must end in .mp4')
    return c


# ---------------------------------------------------------------- drawing

_fonts = {}


def font(name, size):
    if (name, size) not in _fonts:
        ext = "ttf" if name.startswith("Lora") else "otf"
        _fonts[name, size] = ImageFont.truetype(
            str(ROOT / "assets/fonts" / f"{name}.{ext}"), size)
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


def balance(lines, f, width):
    """Narrow the wrap until lines are even, so no single word is left alone."""
    text, n = " ".join(lines), len(lines)
    while len(lines) > 1 and width > 200:
        tighter = wrap(text, f, width - 10)
        if len(tighter) > n or max(map(f.getlength, tighter)) > width - 10:
            break
        lines, width = tighter, width - 10
    return lines


def draw_lines(d, x, y, lines, f, fill, leading=1.2, anchor="la"):
    for line in lines:
        d.text((x, y), line, font=f, fill=fill, anchor=anchor)
        y += round(f.size * leading)
    return y


def layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def sprite(img):
    """Trim a full-frame layer to what is drawn on it, so frames paste fast."""
    box = img.getbbox()
    return img.crop(box), box[:2]


def paste(frame, spr, opacity=1.0, dy=0.0):
    img, (x, y) = spr
    if opacity <= 0:
        return
    mask = img.getchannel("A")
    if opacity < 1:
        mask = mask.point(lambda v: round(v * opacity))
    frame.paste(img, (x, y + round(dy)), mask)


def ease(t, start, length):
    p = min(1.0, max(0.0, (t - start) / length))
    return p * p * (3 - 2 * p)


def sample_tag():
    im = layer()
    d = ImageDraw.Draw(im)
    f = font("Inter-Bold", 30)
    half = f.getlength("SAMPLE DATA") / 2 + 30
    d.rounded_rectangle((W / 2 - half, 56, W / 2 + half, 116), 30, fill=PINK)
    d.text((W / 2, 86), "SAMPLE DATA", font=f, fill=DARK, anchor="mm")
    return im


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
    if im.width < 1000:
        warn(f"the house photo is only {im.width} pixels wide and may look soft.")
    im.thumbnail((2600, 2600), Image.LANCZOS)
    return im


def photo_crop(im, h, zoom, focus):
    scale = min(im.width / W, im.height / h) / zoom
    bw, bh = W * scale, h * scale
    x, y = (im.width - bw) * focus, (im.height - bh) * 0.5
    return im.resize((W, h), Image.BICUBIC, box=(x, y, x + bw, y + bh))


PHOTO_TALL, PHOTO_SHORT = 1120, 620


def card_frames(c, total_s):
    """Photo and address first, then the photo settles up top and the card builds."""
    photo = load_photo(c["front_photo"])
    street, _, city = (p.strip() for p in c["address"].partition(","))
    inner = W - 2 * MARGIN

    intro = layer()
    d = ImageDraw.Draw(intro)
    d.rectangle((MARGIN, 1210, MARGIN + 96, 1216), fill=PINK)
    f, lines = fit(street, "Lora-SemiBold", range(100, 62, -4), inner, 2)
    y = draw_lines(d, MARGIN, 1250, lines, f, OFFWHITE, 1.15)
    f, lines = fit(c["subdivision"], "Inter-SemiBold", range(54, 38, -2), inner, 2)
    y = draw_lines(d, MARGIN, y + 26, lines, f, OFFWHITE)
    if city:
        f, lines = fit(city, "Inter-Medium", range(42, 30, -2), inner, 2)
        draw_lines(d, MARGIN, y + 8, lines, f, MUTED)
    intro = sprite(intro)

    # Address stays on the photo while the card is up.
    strip = layer()
    d = ImageDraw.Draw(strip)
    for i in range(260):
        d.line((0, PHOTO_SHORT - 260 + i, W, PHOTO_SHORT - 260 + i),
               fill=(0, 0, 0, round(215 * (i / 260) ** 0.8)))
    f, lines = fit(street, "Inter-SemiBold", range(50, 34, -2), inner)
    d.text((MARGIN, PHOTO_SHORT - 40), lines[0], font=f, fill=OFFWHITE, anchor="ls")
    strip = sprite(strip)

    title = layer()
    d = ImageDraw.Draw(title)
    d.rectangle((MARGIN, 684, MARGIN + 96, 690), fill=PINK)
    f, lines = fit(f"What\u2019s happened in {c['subdivision']} since {c['since']}",
                   "Lora-SemiBold", range(68, 50, -2), inner, 3)
    lines = balance(lines, f, inner)
    y = draw_lines(d, MARGIN, 712, lines, f, OFFWHITE, 1.18)
    title = sprite(title)

    top, bottom = y + 30, 1752
    row_h = min(210, (bottom - top) // len(c["stats"]))
    panel_bottom = top + row_h * len(c["stats"])
    panel = layer()
    ImageDraw.Draw(panel).rounded_rectangle(
        (MARGIN - 30, top, W - MARGIN + 30, panel_bottom), 36, fill=CHARCOAL)
    panel = sprite(panel)

    rows = []
    for i, (label, value) in enumerate(c["stats"]):
        im = layer()
        d = ImageDraw.Draw(im)
        mid = top + row_h * i + row_h / 2
        if i:
            d.rectangle((MARGIN + 10, mid - row_h / 2, W - MARGIN - 10, mid - row_h / 2 + 1),
                        fill=(92, 92, 92))
        x0, x1 = MARGIN + 14, W - MARGIN - 14
        vf, vl = fit(value, "Inter-Bold", range(96, 46, -2), x1 - x0)
        beside = x1 - x0 - vf.getlength(vl[0]) - 36
        if beside >= 300:
            lf, ll = fit(label, "Inter-Medium", range(42, 32, -2), beside, 3)
            draw_lines(d, x0, mid - (len(ll) - 1) * lf.size * 0.6, ll, lf, MUTED, 1.2, "lm")
            d.text((x1, mid), vl[0], font=vf, fill=(255, 255, 255), anchor="rm")
        else:   # long value, such as a price range: label on top, value full width
            vf, vl = fit(value, "Inter-Bold", range(76, 46, -2), x1 - x0)
            lf, ll = fit(label, "Inter-Medium", range(38, 30, -2), x1 - x0)
            d.text((x0, mid - 46), ll[0], font=lf, fill=MUTED, anchor="lm")
            d.text((x0, mid + 28), vl[0], font=vf, fill=(255, 255, 255), anchor="lm")
        rows.append(sprite(im))

    note = None
    if c["source"]:
        note = layer()
        f, lines = fit("Source: " + c["source"], "Inter-Medium", range(30, 24, -1), inner, 2)
        draw_lines(ImageDraw.Draw(note), MARGIN, panel_bottom + 28, lines, f, MUTED)
        note = sprite(note)
    tag = sprite(sample_tag()) if c["sample"] else None

    move = 3.0
    for n in range(round(total_s * FPS)):
        t = n / FPS
        p = ease(t, move, 0.9)
        fr = Image.new("RGB", (W, H), DARK)
        h = round(PHOTO_TALL + (PHOTO_SHORT - PHOTO_TALL) * p)
        fr.paste(photo_crop(photo, h, 1 + 0.05 * t / total_s, c["focus"]), (0, 0))
        show = ease(t, 0.35, 0.6)
        paste(fr, intro, show * (1 - ease(t, move, 0.35)), 24 * (1 - show))
        paste(fr, strip, ease(t, move + 0.85, 0.4))
        paste(fr, title, ease(t, move + 0.45, 0.5))
        paste(fr, panel, ease(t, move + 0.7, 0.5))
        for i, r in enumerate(rows):
            a = ease(t, move + 1.0 + 0.3 * i, 0.5)
            paste(fr, r, a, 20 * (1 - a))
        if note:
            paste(fr, note, ease(t, move + 1.2 + 0.3 * len(rows), 0.5))
        if tag:
            paste(fr, tag)
        yield fr


def end_card(c):
    im = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(im)
    # Broker name is kept at more than half the size of the agent name,
    # the TREC advertising minimum (22 TAC 535.155).
    d.text((W / 2, 760), END_CARD["name"], font=font("Lora-SemiBold", 116), fill=OFFWHITE, anchor="mm")
    d.text((W / 2, 872), END_CARD["broker"], font=font("Inter-SemiBold", 62), fill=OFFWHITE, anchor="mm")
    d.rectangle((W / 2 - 60, 958, W / 2 + 60, 963), fill=PINK)
    d.text((W / 2, 1060), END_CARD["phone"], font=font("Inter-SemiBold", 68), fill=OFFWHITE, anchor="mm")
    d.text((W / 2, 1160), END_CARD["site"], font=font("Inter-Medium", 54), fill=OFFWHITE, anchor="mm")
    if c["sample"]:
        t = sample_tag()
        im.paste(t, (0, 0), t)
    return im


# ---------------------------------------------------------------- captions

CAP_SIZE, CAP_WIDTH, CAP_BOTTOM = 60, 860, 1610


WEAK_ENDINGS = set("a an the and or but so to of in on at for with from your my i i'm we "
                   "just if whose that what local is was it's could can quick".split())


def chunk(text):
    """Split into short phrases, at most two caption lines, breaking where speech does."""
    f = font("Inter-SemiBold", CAP_SIZE)
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        words = sentence.split()
        best = [(0, [])]   # best[i] = (cost, phrases) covering the first i words
        for i in range(1, len(words) + 1):
            options = []
            for j in range(max(0, i - 8), i):
                phrase = " ".join(words[j:i])
                if i - j > 1 and len(wrap(phrase, f, CAP_WIDTH)) > 2:
                    continue
                cost = best[j][0] + 4 + (i - j - 5) ** 2
                if i < len(words):
                    last = words[i - 1].lower().replace("\u2019", "'")
                    cost += 14 if last in WEAK_ENDINGS else -6 if last[-1] in ",;:" else 0
                options.append((cost, best[j][1] + [phrase]))
            best.append(min(options, key=lambda o: o[0]))
        out += best[-1][1]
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
        parts = chunk(m.group(9))
        total, pos = sum(map(len, parts)), 0
        for p in parts:
            cues.append((a + (b - a) * pos / total, a + (b - a) * (pos + len(p)) / total, p))
            pos += len(p)
    if not cues:
        raise Problem(f"{path.name} has no captions in it")
    return cues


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


def time_script(text, spans, name):
    parts = chunk(text)
    if not parts:
        raise Problem(f"{name} is empty")
    talk = sum(b - a for a, b in spans)
    pace = len(text.split()) / talk
    if not 1.5 <= pace <= 4.5:
        warn(f"{name} works out to {pace:.1f} words a second. "
             "Check that it matches what was actually said.")

    def at(x, ending):
        for a, b in spans:
            if x < b - a or (ending and x <= b - a + 1e-6):
                return a + x
            x -= b - a
        return spans[-1][1]

    weights = [len(p) + (6 if p[-1] in ".!?" else 0) for p in parts]
    total, pos, cues = sum(weights), 0, []
    for p, w in zip(parts, weights):
        cues.append((at(talk * pos / total, False), at(talk * (pos + w) / total, True), p))
        pos += w
    return cues


def write_srt(path, cues):
    def s(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    path.write_text("\n".join(f"{i}\n{s(a)} --> {s(b)}\n{t}\n"
                              for i, (a, b, t) in enumerate(cues, 1)), encoding="utf-8")


def caption_png(text, path):
    f = font("Inter-SemiBold", CAP_SIZE)
    lines = wrap(text, f, CAP_WIDTH)
    if len(lines) == 2:   # balance the two lines
        words = text.split()
        options = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
        lines = min(options, key=lambda o: max(map(f.getlength, o)))
    lh = round(CAP_SIZE * 1.28)
    bw = max(map(f.getlength, lines)) / 2 + 40
    im = layer()
    d = ImageDraw.Draw(im)
    top = CAP_BOTTOM - lh * len(lines) - 44
    d.rounded_rectangle((W / 2 - bw, top, W / 2 + bw, CAP_BOTTOM), 28, fill=(20, 20, 21, 215))
    for i, line in enumerate(lines):
        d.text((W / 2, top + 22 + lh * (i + 0.5)), line, font=f, fill=(255, 255, 255), anchor="mm")
    im.save(path)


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


MEZZ = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
RGB_TO_709 = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1"


def talking_clip(c, key, tmp):
    src = c[key]
    v, a, dur = probe(src)
    if not v:
        raise Problem(f"{src.name} has no picture")

    level = level_filter(src, VOICE_LUFS) if a else None
    if level is None and not c["sample"]:
        raise Problem(f"{src.name} has no sound. Check the microphone and record it again.")
    wav = tmp / f"{key}.wav"
    if level:
        run(["ffmpeg", "-y", "-i", src, "-vn", "-af", f"{level},afade=t=in:d=0.03",
             "-ac", "2", "-ar", "48000", "-t", dur, wav])
    else:
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", dur, wav])

    srt, txt = src.with_suffix(".srt"), src.with_suffix(".txt")
    if srt.is_file():
        cues, used = parse_srt(srt), srt
    elif txt.is_file():
        used = txt
        spans = speech_spans(wav, dur) if level else [(0.0, dur)]
        cues = time_script(txt.read_text(encoding="utf-8-sig"), spans, txt.name)
        write_srt(c["output"].with_name(f"{src.stem}.captions.srt"), cues)
    else:
        raise Problem(f"No captions for {src.name}. Put the words you said in {txt}")
    cues = [(s, e, check_text(t, f"Caption in {used.name}")) for s, e, t in cues]

    rot = next((abs(int(float(s["rotation"]))) for s in v.get("side_data_list", [])
                if "rotation" in s), 0)
    w, h = (v["height"], v["width"]) if rot % 180 == 90 else (v["width"], v["height"])
    if w > h:
        warn(f"{src.name} was filmed sideways. Only the middle of it will show.")

    vf = []
    if v.get("color_transfer") in ("arib-std-b67", "smpte2084"):   # iPhone HDR
        if " zscale " in run(["ffmpeg", "-hide_banner", "-filters"]).stdout:
            vf += ["zscale=t=linear:npl=203", "format=gbrpf32le", "zscale=p=bt709",
                   "tonemap=mobius:desat=0", "zscale=t=bt709:m=bt709:r=tv"]
        else:
            warn(f"{src.name} is HDR and this FFmpeg cannot convert it, so color may look flat. "
                 "Turn off HDR Video in the iPhone camera settings.")
    vf += [f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos:"
           "out_color_matrix=bt709:out_range=tv",
           f"crop={W}:{H}", f"fps={FPS}", "setsar=1", "format=yuv420p"]

    inputs, graph, last = ["-i", src], [f"[0:v]{','.join(vf)}[b0]"], "b0"
    overlays = []
    for i, (s, e, text) in enumerate(cues):
        nxt = cues[i + 1][0] if i + 1 < len(cues) else dur
        e = min(nxt, e + 0.5)           # hold through short pauses so it never flickers
        png = tmp / f"{key}{i}.png"
        caption_png(text, png)
        overlays.append((png, f":enable='gte(t,{s:.3f})*lt(t,{e:.3f})'"))
    if c["sample"]:
        sample_tag().save(tmp / "tag.png")
        overlays.append((tmp / "tag.png", ""))
    for i, (png, when) in enumerate(overlays, 1):
        inputs += ["-i", png]
        graph.append(f"[{last}][{i}:v]overlay=0:0{when}[b{i}]")
        last = f"b{i}"
    out = tmp / f"{key}.mp4"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(graph),
         "-map", f"[{last}]", "-t", dur, *MEZZ, out])
    return out, wav, probe(out)[2]


def encode_frames(frames, out):
    p = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", RGB_TO_709, *MEZZ, str(out)],
        stdin=subprocess.PIPE)
    try:
        for fr in frames:
            p.stdin.write(fr.tobytes())
    finally:
        p.stdin.close()
        code = p.wait()
    if code:
        raise Problem("FFmpeg could not encode the neighborhood card")


def render(c, max_mb):
    c["output"].parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        print("1/4  Leveling and captioning your opener and closer")
        opener, opener_wav, d1 = talking_clip(c, "opener_clip", tmp)
        closer, closer_wav, d3 = talking_clip(c, "closer_clip", tmp)
        if min(d1, d3) < 1.5:
            raise Problem("The opener or closer is shorter than 1.5 seconds")

        print("2/4  Drawing the neighborhood card")
        card, end = tmp / "card.mp4", tmp / "end.mp4"
        encode_frames(card_frames(c, CARD_SECONDS), card)
        encode_frames([end_card(c)] * round(END_SECONDS * FPS), end)

        print("3/4  Joining everything")
        at_card = d1 - XFADE
        at_closer = at_card + CARD_SECONDS - XFADE
        at_end = at_closer + d3 - XFADE
        total = at_end + END_SECONDS
        bed = ROOT / "assets/ambient-bed.m4a"
        # Music starts after Diane's last word and is gone before she speaks again.
        bed_len = at_closer - d1
        small = max_mb < 6
        tail = ",scale=720:1280:flags=lanczos" if small else ""
        g = [f"[{i}:v]settb=AVTB,fps={FPS},format=yuv420p[v{i}]" for i in range(4)]
        g += [f"[v0][v1]xfade=fade:duration={XFADE}:offset={at_card:.3f}[x1]",
              f"[x1][v2]xfade=fade:duration={XFADE}:offset={at_closer:.3f}[x2]",
              f"[x2][v3]xfade=fade:duration={XFADE}:offset={at_end:.3f}{tail},setsar=1,format=yuv420p[v]",
              f"[6:a]{level_filter(bed, BED_LUFS)},atrim=0:{bed_len:.3f},"
              f"afade=t=in:d=1.0,afade=t=out:st={bed_len - 1.4:.3f}:d=1.4,"
              f"adelay={round(d1 * 1000)}:all=1[m]",
              f"[5:a]adelay={round(at_closer * 1000)}:all=1[c]",
              "[4:a][m][c]amix=inputs=3:normalize=0:duration=longest,"
              f"alimiter=limit=0.84:level=0,apad,atrim=0:{total:.3f}[a]"]
        inputs = []
        for p in (opener, card, closer, end, opener_wav, closer_wav):
            inputs += ["-i", p]
        inputs += ["-stream_loop", "-1", "-i", bed]

        audio_k = 64 if small else 128
        budget = max_mb * 0.92 * 8000 / total - audio_k
        draft = tmp / "final.mp4"
        for _ in range(4):
            rate = round(min(5000, budget))
            if rate < 200:
                raise Problem(f"Cannot fit {total:.0f} seconds into {max_mb} MB")
            run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(g), "-map", "[v]", "-map", "[a]",
                 "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-crf", "20",
                 "-maxrate", f"{rate}k", "-bufsize", f"{rate * 2}k",
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                 "-c:a", "aac", "-b:a", f"{audio_k}k", "-ar", "48000",
                 "-t", f"{total:.3f}", "-movflags", "+faststart", draft])
            mb = draft.stat().st_size / 1e6
            if mb <= max_mb:
                break
            budget = rate * 0.85 * max_mb / mb
        else:
            raise Problem(f"Could not get the video under {max_mb} MB")

        print("4/4  Checking the finished file")
        v, a, dur = probe(draft)
        want = (720, 1280) if small else (W, H)
        if (v["width"], v["height"], v["codec_name"], a["codec_name"]) != (*want, "h264", "aac"):
            raise Problem("The finished file did not come out in the expected format")
        shutil.copyfile(draft, c["output"])

    print(f"\nDone: {c['output']}\n      {dur:.1f} seconds, {mb:.1f} MB, {want[0]}x{want[1]}")
    if not TARGET_RANGE[0] <= dur <= TARGET_RANGE[1]:
        warn(f"the plan was {TARGET_RANGE[0]} to {TARGET_RANGE[1]} seconds. "
             f"Opener is {d1:.0f}s and closer is {d3:.0f}s.")
    if c["sample"]:
        print("      This is the SAMPLE. Do not text it to anyone.")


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
