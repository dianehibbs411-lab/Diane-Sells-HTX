"""Shared renderer for Diane's faceless text-over-photo clips.

Each shot: (background_path, seconds, blocks) where blocks = [(text, size, font_path), ...].
Look: plain white bold Inter over a ~50% dark overlay, slow push-in on the photo.
"""
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BOLD = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
SEMI = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
FPS = 30

# Text box per format. Reel keeps clear of TikTok/Reels top bar, right icons and bottom caption.
FORMATS = {
    "reel": dict(W=1080, H=1920, left=90, right=950, center_y=860),
    "carousel": dict(W=1080, H=1350, left=100, right=980, center_y=675),
}


def _wrap(d, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_layer(blocks, fmt):
    W, H = fmt["W"], fmt["H"]
    maxw = fmt["right"] - fmt["left"]
    cx = (fmt["left"] + fmt["right"]) // 2
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rows = []
    for i, (txt, size, fp) in enumerate(blocks):
        f = ImageFont.truetype(fp, size)
        for ln in _wrap(d, txt, f, maxw):
            rows.append([ln, f, size, int(size * 0.22)])
        if i < len(blocks) - 1:
            nxt = blocks[i + 1][1]
            rows[-1][3] = int(size * 0.7) if nxt < size else int(size * 0.2)
    total = sum(r[2] + r[3] for r in rows) - rows[-1][3]
    y = fmt["center_y"] - total // 2
    for ln, f, size, gap in rows:
        d.text((cx - d.textlength(ln, font=f) / 2, y), ln, font=f, fill="white")
        y += size + gap
    a = layer.split()[3].filter(ImageFilter.GaussianBlur(6))
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow.putalpha(a.point(lambda v: min(255, int(v * 0.8))))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(shadow, (0, 4))
    out.alpha_composite(layer)
    return out


def background(path, fmt, headroom=1.12):
    W, H = fmt["W"], fmt["H"]
    im = Image.open(path).convert("RGB")
    tw, th = int(W * headroom), int(H * headroom)
    s = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    l, t = (im.width - tw) // 2, (im.height - th) // 2
    return im.crop((l, t, l + tw, t + th))


def render(shots, out, fmt_name):
    fmt = FORMATS[fmt_name]
    W, H = fmt["W"], fmt["H"]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
                           "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 125))
    for bg_path, dur, blocks in shots:
        bg = background(bg_path, fmt)
        txt = text_layer(blocks, fmt)
        n = round(dur * FPS)
        for i in range(n):
            z = 1.12 - 0.08 * i / max(1, n - 1)
            cw, ch = int(W * z), int(H * z)
            l, t = (bg.width - cw) // 2, (bg.height - ch) // 2
            fr = bg.crop((l, t, l + cw, t + ch)).resize((W, H), Image.BILINEAR).convert("RGBA")
            fr.alpha_composite(dark)
            fr.alpha_composite(txt)
            ff.stdin.write(fr.convert("RGB").tobytes())
    ff.stdin.close()
    ff.wait()
