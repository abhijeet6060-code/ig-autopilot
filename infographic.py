"""Infographic series carousel (1080x1350) — "X is 6 different jobs" format.

Slides: a cover that maps 6 parts around a hub, one detail slide per part
(6 cards each, rotating between three layouts), and a "Follow us" outro.
Everything is drawn at 2x and downsampled, so lines and text stay crisp.

Data shape (from content.generate_infographic):
{
  "series": "AI MARKETING",
  "cover": {"big": "AI", "lead": "IS", "box": "6 DIFFERENT JOBS.",
            "subtitle": "Master every part to *grow faster.*",
            "hub_label": "AI", "hub_icon": "sparkle"},
  "parts": [{"title": "Prompt Writing", "icon": "pencil", "subtitle": "...*hl*...",
             "hub_label": "PROMPTS", "items": [{"title": "...", "desc": "...*hl*...", "icon": "doc"} x6]} x6]
}
Words wrapped in *asterisks* get a marker highlight.
"""
import math
import os
import re
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import images  # reuse the Inter variable-font loader

S = 2                      # supersampling factor
W, H = 1080, 1350
HERE = os.path.dirname(os.path.abspath(__file__))

PAPER = (248, 246, 241)
INK = (17, 17, 17)
SOFT_INK = (60, 60, 64)
WHITE = (255, 255, 255)


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


PALETTES = [
    {"name": "Classic Blue", "primary": "#1F5FE0", "tile_a": "#2CC6EF", "tile_b": "#FFC93C", "marker": "#FFD84D", "badge": "#DCE9FF"},
    {"name": "Violet",       "primary": "#6A3BE4", "tile_a": "#A991FF", "tile_b": "#FF9CBB", "marker": "#FFD84D", "badge": "#E9E2FF"},
    {"name": "Emerald",      "primary": "#0B8F63", "tile_a": "#3FD9A3", "tile_b": "#FFC23D", "marker": "#FFE066", "badge": "#D6F5E8"},
    {"name": "Coral",        "primary": "#E0483E", "tile_a": "#FF9466", "tile_b": "#FFCC47", "marker": "#FFD84D", "badge": "#FFE3DC"},
]
PALETTES = [{k: (_hex(v) if k != "name" else v) for k, v in p.items()} for p in PALETTES]


def pick_palette(idx=None):
    if idx is not None:
        return PALETTES[idx % len(PALETTES)]
    return PALETTES[int(time.time() // (12 * 3600)) % len(PALETTES)]


def P(v):
    return int(round(v * S))


def _mix(c, other, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c, other))


# ------------------------------------------------------------------ fonts

_SERIF = {}


def serif(size, italic=False):
    key = (size, italic)
    if key not in _SERIF:
        name = "georgiaz.ttf" if italic else "georgiab.ttf"
        path = os.path.join(HERE, "fonts", name)
        _SERIF[key] = ImageFont.truetype(path, P(size)) if os.path.exists(path) else images.font(900, P(size))
    return _SERIF[key]


def sans(weight, size):
    return images.font(weight, P(size))


# ------------------------------------------------------------------ text primitives (all coords logical)

SHEAR = 0.2


def tlen(text, f):
    return ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=f) / S


def text_at(base, x, baseline, text, f, fill, italic=False):
    """Draw text with its baseline at `baseline` (logical px)."""
    if not italic:
        ImageDraw.Draw(base).text((P(x), P(baseline)), text, font=f, fill=fill, anchor="ls")
        return
    asc, desc = f.getmetrics()
    w = int(tlen(text, f) * S) + 10
    pad = int(SHEAR * (asc + desc)) + 6
    layer = Image.new("RGBA", (w + pad, asc + desc), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((0, asc), text, font=f, fill=fill + (255,), anchor="ls")
    layer = layer.transform(layer.size, Image.AFFINE, (1, SHEAR, -SHEAR * asc, 0, 1, 0), resample=Image.BICUBIC)
    base.alpha_composite(layer, (P(x), P(baseline) - asc))


def condensed(base, x, baseline, text, f, fill, squeeze=0.84, italic=False, measure_only=False):
    """Horizontally squeezed display text (serif headlines). Returns logical width."""
    asc, desc = f.getmetrics()
    w = int(tlen(text, f) * S) + 12
    if measure_only:
        return w * squeeze / S
    pad = int(SHEAR * (asc + desc)) + 6 if italic else 0
    layer = Image.new("RGBA", (w + pad, asc + desc), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((0, asc), text, font=f, fill=fill + (255,), anchor="ls")
    if italic:
        layer = layer.transform(layer.size, Image.AFFINE, (1, SHEAR, -SHEAR * asc, 0, 1, 0), resample=Image.BICUBIC)
    layer = layer.resize((max(1, int(layer.width * squeeze)), layer.height), Image.LANCZOS)
    base.alpha_composite(layer, (P(x), P(baseline) - asc))
    return w * squeeze / S


def _tokens(text):
    out = []
    for i, part in enumerate(re.split(r"\*", text or "")):
        words = part.split()
        # punctuation straight after a highlight sticks to the highlighted word
        if words and out and not part[:1].isspace() and not words[0][0].isalnum():
            out[-1] = (out[-1][0] + words[0], out[-1][1])
            words = words[1:]
        for word in words:
            out.append((word, i % 2 == 1))
    return out


def rich_wrap(text, f_reg, f_hl, max_w):
    lines, cur, cur_w = [], [], 0
    space = tlen(" ", f_reg)
    for word, hl in _tokens(text):
        ww = tlen(word, f_hl if hl else f_reg) + (4 if hl else 0)
        add = ww + (space if cur else 0)
        if cur and cur_w + add > max_w:
            lines.append(cur)
            cur, cur_w = [(word, hl)], ww
        else:
            cur.append((word, hl))
            cur_w += add
    if cur:
        lines.append(cur)
    return lines


def _line_w(line, f_reg, f_hl):
    space = tlen(" ", f_reg)
    return sum(tlen(w, f_hl if h else f_reg) + (4 if h else 0) for w, h in line) + space * (len(line) - 1)


def draw_rich(base, x, top, lines, f_reg, f_hl, size, color, marker, lh=1.25, align="left", box_w=0):
    """Draw wrapped rich lines; `top` is the top of the first line box. Returns bottom y."""
    d = ImageDraw.Draw(base)
    space = tlen(" ", f_reg)
    y = top
    for line in lines:
        lw = _line_w(line, f_reg, f_hl)
        lx = x + (box_w - lw) / 2 if align == "center" else x
        baseline = y + size * 0.95
        # marker runs first
        cx, run = lx, None
        spans = []
        for i, (w, h) in enumerate(line):
            ww = tlen(w, f_hl if h else f_reg) + (4 if h else 0)
            if h and run is None:
                run = cx
            if run is not None and (not h or i == len(line) - 1):
                end = cx + ww if h else cx - space
                spans.append((run, end))
                run = None
            cx += ww + space
        for a, b in spans:
            d.rounded_rectangle([P(a - 6), P(baseline - size * 0.82), P(b + 6), P(baseline + size * 0.22)],
                                radius=P(size * 0.28), fill=marker)
        cx = lx
        for w, h in line:
            if h:
                text_at(base, cx + 2, baseline, w, f_hl, INK, italic=True)
                cx += tlen(w, f_hl) + 4 + space
            else:
                text_at(base, cx, baseline, w, f_reg, color)
                cx += tlen(w, f_reg) + space
        y += size * lh
    return y


def fit_rich(text, weight_reg, max_w, max_h, sizes, lh=1.25, max_lines=4):
    for s in sizes:
        fr, fh = sans(weight_reg, s), sans(800, s)
        lines = rich_wrap(text, fr, fh, max_w)
        if len(lines) <= max_lines and len(lines) * s * lh <= max_h:
            return fr, fh, s, lines
    s = sizes[-1]
    fr, fh = sans(weight_reg, s), sans(800, s)
    return fr, fh, s, rich_wrap(text, fr, fh, max_w)[:max_lines]


def plain_wrap(text, f, max_w):
    lines, cur = [], ""
    for word in (text or "").split():
        t = f"{cur} {word}".strip()
        if cur and tlen(t, f) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ shapes

def shadow(base, box, radius, blur=18, alpha=34, dy=10):
    x0, y0, x1, y1 = box
    m = blur * 3
    layer = Image.new("RGBA", (P(x1 - x0 + 2 * m), P(y1 - y0 + 2 * m)), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle([P(m), P(m), P(m + x1 - x0), P(m + y1 - y0)], radius=P(radius),
                                            fill=(40, 50, 80, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(P(blur)))
    base.alpha_composite(layer, (P(x0 - m), P(y0 - m + dy)))


def card(base, box, radius=26):
    shadow(base, box, radius)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([P(v) for v in box], radius=P(radius), fill=(255, 255, 253), outline=(234, 232, 226), width=P(1.5))


def grad_tile(base, x, y, size, color, radius=None):
    radius = radius if radius is not None else size * 0.26
    shadow(base, (x, y, x + size, y + size), radius, blur=10, alpha=40, dy=6)
    n = P(size)
    top, bot = _mix(color, WHITE, 0.28), color
    g = Image.new("RGBA", (n, n))
    gd = ImageDraw.Draw(g)
    for i in range(n):
        gd.line([(0, i), (n, i)], fill=_mix(top, bot, i / n) + (255,))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=P(radius), fill=255)
    base.paste(g, (P(x), P(y)), mask)


def badge(base, x, y, text, th, solid=False):
    f = sans(800, 20)
    w = tlen(text, f) + 22
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([P(x), P(y), P(x + w), P(y + 32)], radius=P(16),
                        fill=th["primary"] if solid else th["badge"])
    text_at(base, x + 11, y + 23, text, f, WHITE if solid else th["primary"])
    return w


def num_circle(base, cx, cy, n, th, r=19):
    d = ImageDraw.Draw(base)
    d.ellipse([P(cx - r), P(cy - r), P(cx + r), P(cy + r)], fill=th["primary"])
    f = sans(800, 22)
    t = str(n)
    text_at(base, cx - tlen(t, f) / 2, cy + 8, t, f, WHITE)


def connector(base, p0, p3, th, horizontal=True, dots=True):
    (x0, y0), (x3, y3) = p0, p3
    if horizontal:
        c1, c2 = (x0 + (x3 - x0) * 0.5, y0), (x3 - (x3 - x0) * 0.5, y3)
    else:
        c1, c2 = (x0, y0 + (y3 - y0) * 0.5), (x3, y3 - (y3 - y0) * 0.5)
    pts = []
    for i in range(41):
        t = i / 40
        x = (1 - t) ** 3 * x0 + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t ** 2 * c2[0] + t ** 3 * x3
        y = (1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t ** 2 * c2[1] + t ** 3 * y3
        pts.append((P(x), P(y)))
    d = ImageDraw.Draw(base)
    d.line(pts, fill=th["primary"], width=P(2.6), joint="curve")
    if dots:
        dot(base, p0, th)


def dot(base, p, th):
    x, y = p
    d = ImageDraw.Draw(base)
    d.ellipse([P(x - 8), P(y - 8), P(x + 8), P(y + 8)], fill=WHITE, outline=th["primary"], width=P(3))
    d.ellipse([P(x - 3.5), P(y - 3.5), P(x + 3.5), P(y + 3.5)], fill=th["primary"])


def brush(base, x, y, w, h, color, angle=-3):
    """Hand-painted marker blob behind a heading number."""
    m = 20
    layer = Image.new("RGBA", (P(w + 2 * m), P(h + 2 * m)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([P(m), P(m + 6), P(m + w), P(m + h)], radius=P(h * 0.38), fill=color + (255,))
    d.rounded_rectangle([P(m + 10), P(m), P(m + w - 6), P(m + h - 10)], radius=P(h * 0.4), fill=color + (255,))
    d.ellipse([P(m - 8), P(m + h * 0.3), P(m + 26), P(m + h * 0.85)], fill=color + (255,))
    layer = layer.rotate(angle, resample=Image.BICUBIC, expand=False)
    base.alpha_composite(layer, (P(x - m), P(y - m)))


def sparks(base, x, y, th, scale=1.0):
    d = ImageDraw.Draw(base)
    for ang, ln in ((-60, 26), (-25, 30), (10, 24)):
        a = math.radians(ang)
        x0, y0 = x + math.cos(a) * 10 * scale, y + math.sin(a) * 10 * scale
        x1, y1 = x + math.cos(a) * (10 + ln) * scale, y + math.sin(a) * (10 + ln) * scale
        d.line([(P(x0), P(y0)), (P(x1), P(y1))], fill=th["primary"], width=P(4))


# ------------------------------------------------------------------ icons
# Each icon is drawn in a box of `s` logical px centred on (cx, cy).

def icon(base, name, cx, cy, s, color=INK, wt=3.2):
    d = ImageDraw.Draw(base)
    k = s / 2
    w = P(wt)

    def X(u):
        return P(cx + u * k)

    def Y(v):
        return P(cy + v * k)

    def box(u0, v0, u1, v1):
        return [X(u0), Y(v0), X(u1), Y(v1)]

    def line(*pts):
        d.line([(X(u), Y(v)) for u, v in pts], fill=color, width=w, joint="curve")

    def rr(u0, v0, u1, v1, r=0.15, fill=None):
        d.rounded_rectangle(box(u0, v0, u1, v1), radius=P(r * k), outline=color, width=w, fill=fill)

    def circ(u, v, r, fill=None):
        d.ellipse(box(u - r, v - r, u + r, v + r), outline=None if fill else color, width=w, fill=fill)

    def poly(pts, fill=None):
        d.polygon([(X(u), Y(v)) for u, v in pts], outline=color, width=w, fill=fill)

    n = (name or "").lower()
    if n in ("search", "seo"):
        circ(-0.18, -0.18, 0.52)
        line((0.2, 0.2), (0.78, 0.78))
    elif n in ("users", "audience", "team", "community"):
        circ(0, -0.38, 0.24); circ(-0.55, -0.22, 0.18); circ(0.55, -0.22, 0.18)
        d.arc(box(-0.5, -0.05, 0.5, 0.95), 180, 360, fill=color, width=w)
        d.arc(box(-0.95, 0.05, -0.15, 0.75), 180, 300, fill=color, width=w)
        d.arc(box(0.15, 0.05, 0.95, 0.75), 240, 360, fill=color, width=w)
        line((-0.5, 0.45), (0.5, 0.45))
    elif n in ("layers", "stack"):
        poly([(0, -0.75), (0.8, -0.3), (0, 0.15), (-0.8, -0.3)])
        line((-0.8, 0.12), (0, 0.57), (0.8, 0.12))
    elif n in ("laptop", "tool", "computer"):
        rr(-0.62, -0.62, 0.62, 0.28, 0.1)
        line((-0.85, 0.55), (0.85, 0.55))
    elif n in ("target", "goal", "intent"):
        circ(-0.08, 0.08, 0.72); circ(-0.08, 0.08, 0.42); circ(-0.08, 0.08, 0.12, fill=color)
        line((-0.08, 0.08), (0.7, -0.7)); line((0.45, -0.75), (0.75, -0.75), (0.75, -0.45))
    elif n in ("chart", "analytics", "bars", "data"):
        for i, hgt in enumerate((0.35, 0.65, 0.95, 1.35)):
            u = -0.7 + i * 0.42
            d.rounded_rectangle(box(u, 0.7 - hgt, u + 0.26, 0.7), radius=P(0.06 * k), fill=color)
    elif n in ("folder", "organize"):
        poly([(-0.8, -0.55), (-0.25, -0.55), (-0.1, -0.38), (0.8, -0.38), (0.8, 0.6), (-0.8, 0.6)])
    elif n in ("doc", "document", "content", "page"):
        poly([(-0.55, -0.8), (0.25, -0.8), (0.6, -0.45), (0.6, 0.8), (-0.55, 0.8)])
        for v in (-0.2, 0.15, 0.48):
            line((-0.3, v), (0.35, v))
    elif n in ("gear", "settings", "technical", "automation"):
        for i in range(8):
            a = math.radians(i * 45)
            line((math.cos(a) * 0.5, math.sin(a) * 0.5), (math.cos(a) * 0.8, math.sin(a) * 0.8))
        circ(0, 0, 0.55); circ(0, 0, 0.2)
    elif n in ("pencil", "write", "edit", "copy"):
        poly([(0.45, -0.8), (0.8, -0.45), (-0.4, 0.75), (-0.8, 0.8), (-0.75, 0.4)])
        line((0.25, -0.6), (0.6, -0.25))
    elif n in ("link", "backlinks", "chain"):
        for (u, v) in ((-0.3, 0.3), (0.3, -0.3)):
            pts = []
            for i in range(37):
                a = math.radians(i * 10)
                x = math.cos(a) * 0.48
                y = math.sin(a) * 0.22
                rx = (x - y) * 0.7071 + u
                ry = (x + y) * 0.7071 + v
                pts.append((rx, ry))
            line(*pts)
    elif n in ("bulb", "idea", "insight"):
        circ(0, -0.2, 0.5)
        line((-0.22, 0.32), (-0.22, 0.6), (0.22, 0.6), (0.22, 0.32))
        line((-0.15, 0.8), (0.15, 0.8))
        for a in (-150, -90, -30):
            r = math.radians(a)
            line((math.cos(r) * 0.68, -0.2 + math.sin(r) * 0.68), (math.cos(r) * 0.88, -0.2 + math.sin(r) * 0.88))
    elif n in ("megaphone", "pr", "announce", "ads"):
        poly([(-0.7, -0.2), (0.45, -0.7), (0.45, 0.6), (-0.7, 0.2)])
        line((-0.45, 0.25), (-0.3, 0.75))
        line((0.65, -0.25), (0.85, -0.35)); line((0.65, 0.1), (0.88, 0.12))
    elif n in ("robot", "bot", "ai_agent", "agent"):
        rr(-0.65, -0.45, 0.65, 0.65, 0.3)
        circ(-0.28, 0.08, 0.11, fill=color); circ(0.28, 0.08, 0.11, fill=color)
        line((0, -0.45), (0, -0.75)); circ(0, -0.82, 0.08, fill=color)
        line((-0.2, 0.38), (0.2, 0.38))
    elif n in ("chat", "message", "comment", "answer"):
        rr(-0.8, -0.65, 0.8, 0.4, 0.25)
        line((-0.35, 0.4), (-0.5, 0.75), (0.0, 0.4))
        line((-0.4, -0.25), (0.4, -0.25)); line((-0.4, 0.05), (0.15, 0.05))
    elif n in ("calendar", "schedule", "plan"):
        rr(-0.75, -0.6, 0.75, 0.75, 0.15)
        line((-0.75, -0.25), (0.75, -0.25))
        line((-0.35, -0.8), (-0.35, -0.45)); line((0.35, -0.8), (0.35, -0.45))
        for u in (-0.4, 0, 0.4):
            for v in (0.08, 0.42):
                circ(u, v, 0.08, fill=color)
    elif n in ("mail", "email", "newsletter"):
        rr(-0.8, -0.55, 0.8, 0.6, 0.1)
        line((-0.75, -0.45), (0, 0.1), (0.75, -0.45))
    elif n in ("star", "review", "quality", "expertise"):
        pts = []
        for i in range(10):
            a = math.radians(-90 + i * 36)
            r = 0.8 if i % 2 == 0 else 0.36
            pts.append((math.cos(a) * r, math.sin(a) * r + 0.05))
        poly(pts)
    elif n in ("globe", "web", "website", "global"):
        circ(0, 0, 0.75)
        d.ellipse(box(-0.32, -0.75, 0.32, 0.75), outline=color, width=w)
        line((-0.75, 0), (0.75, 0)); line((-0.62, -0.38), (0.62, -0.38)); line((-0.62, 0.38), (0.62, 0.38))
    elif n in ("phone", "mobile", "sms"):
        rr(-0.42, -0.8, 0.42, 0.8, 0.2)
        line((-0.12, 0.55), (0.12, 0.55))
    elif n in ("clock", "time", "speed", "fast"):
        circ(0, 0, 0.75)
        line((0, -0.45), (0, 0), (0.35, 0.2))
    elif n in ("dollar", "money", "revenue", "budget", "roi"):
        circ(0, 0, 0.78)
        f = sans(800, int(s * 0.62))
        tw = tlen("$", f)
        text_at(base, cx - tw / 2, cy + s * 0.22, "$", f, color)
    elif n in ("check", "checklist", "done", "audit"):
        rr(-0.72, -0.72, 0.72, 0.72, 0.2)
        line((-0.38, 0.0), (-0.08, 0.3), (0.42, -0.3))
    elif n in ("code", "dev", "html"):
        line((-0.35, -0.5), (-0.8, 0), (-0.35, 0.5)); line((0.35, -0.5), (0.8, 0), (0.35, 0.5))
        line((0.15, -0.65), (-0.15, 0.65))
    elif n in ("video", "reel", "youtube"):
        rr(-0.8, -0.55, 0.8, 0.55, 0.2)
        poly([(-0.2, -0.28), (0.32, 0), (-0.2, 0.28)], fill=color)
    elif n in ("trend", "growth", "rank", "up"):
        line((-0.8, 0.55), (-0.3, 0.05), (0.05, 0.35), (0.75, -0.45))
        line((0.35, -0.48), (0.78, -0.48), (0.78, -0.05))
    elif n in ("refresh", "update", "loop", "repeat"):
        d.arc(box(-0.7, -0.7, 0.7, 0.7), 200, 340, fill=color, width=w)
        d.arc(box(-0.7, -0.7, 0.7, 0.7), 20, 160, fill=color, width=w)
        line((0.48, -0.75), (0.68, -0.42), (0.32, -0.32)); line((-0.48, 0.75), (-0.68, 0.42), (-0.32, 0.32))
    elif n in ("shop", "store", "ecommerce", "business"):
        line((-0.8, -0.2), (-0.65, -0.7), (0.65, -0.7), (0.8, -0.2))
        d.arc(box(-0.8, -0.45, -0.27, 0.05), 0, 180, fill=color, width=w)
        d.arc(box(-0.27, -0.45, 0.27, 0.05), 0, 180, fill=color, width=w)
        d.arc(box(0.27, -0.45, 0.8, 0.05), 0, 180, fill=color, width=w)
        line((-0.65, 0.0), (-0.65, 0.75), (0.65, 0.75), (0.65, 0.0))
    elif n in ("at", "mention", "social"):
        circ(0, 0, 0.25)
        d.arc(box(-0.75, -0.75, 0.75, 0.75), 20, 340, fill=color, width=w)
        line((0.25, -0.2), (0.25, 0.25)); d.arc(box(0.25, -0.1, 0.75, 0.4), 0, 180, fill=color, width=w)
    elif n in ("rocket", "launch"):
        poly([(0, -0.85), (0.32, -0.35), (0.32, 0.4), (-0.32, 0.4), (-0.32, -0.35)])
        circ(0, -0.18, 0.12)
        poly([(-0.32, 0.05), (-0.62, 0.45), (-0.32, 0.4)]); poly([(0.32, 0.05), (0.62, 0.45), (0.32, 0.4)])
        line((0, 0.55), (0, 0.85))
    elif n in ("eye", "visibility", "brand"):
        d.chord(box(-0.85, -0.55, 0.85, 0.55), 180, 360, outline=color, width=w)
        d.chord(box(-0.85, -0.55, 0.85, 0.55), 0, 180, outline=color, width=w)
        circ(0, 0, 0.22, fill=color)
    else:  # sparkle / ai
        def star4(u, v, r):
            poly([(u, v - r), (u + r * 0.26, v - r * 0.26), (u + r, v), (u + r * 0.26, v + r * 0.26),
                  (u, v + r), (u - r * 0.26, v + r * 0.26), (u - r, v), (u - r * 0.26, v - r * 0.26)], fill=color)
        star4(-0.12, 0.08, 0.72)
        star4(0.58, -0.58, 0.26)


# ------------------------------------------------------------------ page chrome

def new_page():
    base = Image.new("RGBA", (P(W), P(H)), PAPER + (255,))
    noise = Image.effect_noise((P(W) // 2, P(H) // 2), 18).resize((P(W), P(H))).convert("RGBA")
    noise.putalpha(10)
    base.alpha_composite(noise)
    return base


def chrome(base, th, series, handle):
    d = ImageDraw.Draw(base)
    f = sans(600, 22)
    label = " ".join((series or "").upper())
    text_at(base, 52, 84, label, f, SOFT_INK, italic=True)
    lx = 52 + tlen(label, f) + 22
    d.line([(P(lx), P(77)), (P(lx + 70), P(77))], fill=SOFT_INK, width=P(2))
    for i in range(3):  # slanted bars top-right
        x = 960 + i * 22
        d.polygon([(P(x + 10), P(62)), (P(x + 22), P(62)), (P(x + 12), P(90)), (P(x), P(90))],
                  fill=th["tile_a"] if i == 0 else th["primary"])
    # bottom-left blob + arcs
    d.pieslice([P(-170), P(H - 120), P(170), P(H + 220)], 270, 360, fill=th["primary"])
    d.arc([P(-120), P(H - 170), P(330), P(H + 260)], 200, 330, fill=_mix(th["tile_a"], PAPER, 0.3), width=P(2))
    d.arc([P(60), P(H - 110), P(520), P(H + 300)], 205, 300, fill=_mix(th["tile_a"], PAPER, 0.45), width=P(2))
    # handle bottom-right
    fh = sans(800, 28)
    h = handle.lstrip("@")
    hw = tlen(h, fh)
    x = W - 52 - hw
    text_at(base, x, H - 52, h, fh, INK, italic=True)
    for i in range(2):
        sx = x - 52 + i * 16
        d.polygon([(P(sx + 10), P(H - 76)), (P(sx + 20), P(H - 76)), (P(sx + 10), P(H - 50)), (P(sx), P(H - 50))],
                  fill=th["tile_a"] if i == 0 else th["primary"])


def subtitle_pill(base, th, text, top, x0=52, x1=W - 52, size=32):
    fr, fh, s, lines = fit_rich(text, 500, x1 - x0 - 90, 2 * size * 1.3, [size, size - 2, size - 4, size - 6], lh=1.3, max_lines=2)
    hgt = len(lines) * s * 1.3 + 34
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([P(x0), P(top), P(x1), P(top + hgt)], radius=P(hgt / 2), fill=(255, 255, 253),
                        outline=_mix(th["tile_a"], PAPER, 0.15), width=P(3))
    draw_rich(base, x0, top + 15, lines, fr, fh, s, INK, th["marker"], lh=1.3, align="center", box_w=x1 - x0)
    return top + hgt


def part_header(base, th, num, title):
    """'01.' on a marker blob + condensed serif title."""
    fnum = serif(108, italic=True)
    numtxt = f"{num:02d}."
    nw = condensed(base, 0, 0, numtxt, fnum, INK, squeeze=0.9, italic=True, measure_only=True)
    x0, base_y = 60, 250
    avail = W - x0 - nw - 40 - 90
    # title: up to 2 lines, condensed serif
    for size in range(124, 63, -4):
        f = serif(size)
        words = title.split()
        lines, cur = [], ""
        for wd in words:
            t = f"{cur} {wd}".strip()
            if cur and condensed(base, 0, 0, t, f, INK, measure_only=True) > avail:
                lines.append(cur)
                cur = wd
            else:
                cur = t
        lines.append(cur)
        if len(lines) <= 2 and all(condensed(base, 0, 0, l, f, INK, measure_only=True) <= avail for l in lines):
            break
    lh = size * 0.92
    block_top = 150
    first_base = block_top + size * 0.78
    num_base = first_base + (lh * (len(lines) - 1)) / 2 + 6
    brush(base, x0 - 12, num_base - 92, nw + 34, 96, th["marker"])
    condensed(base, x0, num_base, numtxt, fnum, INK, squeeze=0.9, italic=True)
    tx = x0 + nw + 26
    yb = first_base
    last_w = 0
    for l in lines:
        last_w = condensed(base, tx, yb, l, f, INK)
        yb += lh
    sparks(base, tx + last_w + 10, first_base + lh * (len(lines) - 1) - size * 0.55, th)
    return first_base + lh * (len(lines) - 1) + size * 0.3


# ------------------------------------------------------------------ cards

def item_card(base, th, box, n, item, tile_color, compact_desc=True):
    """Card: icon tile + badge + title on top row, description beneath."""
    x0, y0, x1, y1 = box
    card(base, box)
    pad = 20
    tile = min(78, (y1 - y0) * 0.45)
    if not item.get("desc"):  # title-only card: centre the row vertically
        y0 = y0 + (y1 - y0 - tile) / 2 - pad
    grad_tile(base, x0 + pad, y0 + pad, tile, tile_color)
    icon(base, item.get("icon"), x0 + pad + tile / 2, y0 + pad + tile / 2, tile * 0.6, INK, wt=3.6)
    d = ImageDraw.Draw(base)
    tx = x0 + pad + tile + 16
    d.line([(P(tx - 8), P(y0 + pad + 4)), (P(tx - 8), P(y0 + pad + tile - 4))], fill=th["primary"], width=P(2.5))
    badge(base, tx, y0 + pad - 4, f"{n:02d}", th)
    tw = x1 - tx - pad
    for ts in (30, 28, 26, 24, 22):
        ft = sans(800, ts)
        tl = plain_wrap(item.get("title", ""), ft, tw)
        if len(tl) <= 2 and all(tlen(l, ft) <= tw for l in tl):
            break
    yb = y0 + pad + 32 + ts * 0.95
    for l in tl[:2]:
        text_at(base, tx, yb, l, ft, INK)
        yb += ts * 1.05
    desc = item.get("desc", "")
    if desc:
        top = max(y0 + pad + tile + 12, yb - ts * 0.6)
        fr, fh, s, lines = fit_rich(desc, 450, x1 - x0 - 2 * pad, y1 - top - pad, [25, 24, 23, 22, 21, 20, 19, 18], lh=1.28, max_lines=3)
        draw_rich(base, x0 + pad, top, lines, fr, fh, s, SOFT_INK, th["marker"], lh=1.28)


def hub_circle(base, th, cx, cy, r, label, icon_name):
    d = ImageDraw.Draw(base)
    for k, a in ((1.55, 0.10), (1.3, 0.18)):
        d.ellipse([P(cx - r * k), P(cy - r * k), P(cx + r * k), P(cy + r * k)], outline=_mix(th["tile_a"], PAPER, 0.5),
                  width=P(1.5))
    shadow(base, (cx - r, cy - r, cx + r, cy + r), r, blur=22, alpha=60, dy=12)
    n = P(2 * r)
    g = Image.new("RGBA", (n, n))
    gd = ImageDraw.Draw(g)
    top, bot = _mix(th["primary"], WHITE, 0.25), _mix(th["primary"], INK, 0.12)
    for i in range(n):
        gd.line([(0, i), (n, i)], fill=_mix(top, bot, i / n) + (255,))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, n - 1, n - 1], fill=255)
    base.paste(g, (P(cx - r), P(cy - r)), mask)
    d.ellipse([P(cx - r), P(cy - r), P(cx + r), P(cy + r)], outline=WHITE, width=P(6))
    icon(base, icon_name, cx, cy - r * 0.32, r * 0.5, WHITE, wt=4)
    words = (label or "").upper().split()
    lines = [" ".join(words)] if len(words) < 2 else [" ".join(words[:len(words) // 2]), " ".join(words[len(words) // 2:])]
    for fs in (52, 46, 40, 34, 30, 26):
        f = sans(900, fs)
        if all(tlen(l, f) <= r * 1.6 for l in lines):
            break
    yb = cy + r * 0.12 + fs * 0.6
    for l in lines:
        text_at(base, cx - tlen(l, f) / 2, yb, l, f, WHITE)
        yb += fs * 1.0
    d.rounded_rectangle([P(cx - r * 0.3), P(yb - fs * 0.55), P(cx + r * 0.3), P(yb - fs * 0.55 + 7)], radius=P(4),
                        fill=th["marker"])


# ------------------------------------------------------------------ layouts (body region top..bottom)

BOTTOM = 1250


def layout_hub_grid(base, th, items, top, hub_label, hub_icon, cover=False):
    gap = 22
    cw = 330
    rows = 3
    ch = (BOTTOM - top - gap * (rows - 1)) / rows
    cx, cy = W / 2, top + (BOTTOM - top) / 2
    r = 118 if cover else 108
    for i, it in enumerate(items[:6]):
        col, row = (0, i) if i < 3 else (1, i - 3)
        x0 = 36 if col == 0 else W - 36 - cw
        y0 = top + row * (ch + gap)
        box = (x0, y0, x0 + cw, y0 + ch)
        edge = (x0 + cw, y0 + ch / 2) if col == 0 else (x0, y0 + ch / 2)
        hub_pt = (cx - r if col == 0 else cx + r, cy + (row - 1) * r * 0.55)
        connector(base, edge, hub_pt, th, dots=False)
        item_card(base, th, box, i + 1, it, th["tile_b"] if (i % 2 == 0) == (col == 0) else th["tile_a"])
        dot(base, edge, th)
    hub_circle(base, th, cx, cy, r, hub_label, hub_icon)


def layout_hub_list(base, th, items, top, hub_label, hub_icon):
    gap = 16
    n = min(6, len(items))
    x0, x1 = 352, W - 34
    rh = (BOTTOM - top - gap * (n - 1)) / n
    # hub tile on the left
    hw, hh = 258, 300
    hx, hy = 30, top + (BOTTOM - top) / 2 - hh / 2
    for i in range(n):
        y = top + i * (rh + gap)
        connector(base, (x0 - 4, y + rh / 2), (hx + hw, hy + 40 + i * (hh - 80) / max(1, n - 1)), th, dots=False)
    card(base, (hx, hy, hx + hw, hy + hh), radius=34)
    grad_tile(base, hx + hw / 2 - 62, hy + 30, 124, th["primary"])
    icon(base, hub_icon, hx + hw / 2, hy + 92, 64, WHITE, wt=5)
    words = (hub_label or "").upper().split()
    lines = plain_wrap(" ".join(words), sans(900, 44), hw - 36) or [""]
    for fs in (48, 44, 40, 36, 32, 28):
        f = sans(900, fs)
        lines = plain_wrap(" ".join(words), f, hw - 36)
        if len(lines) <= 2 and all(tlen(l, f) <= hw - 36 for l in lines):
            break
    yb = hy + 200 + fs * 0.4
    for l in lines[:2]:
        text_at(base, hx + hw / 2 - tlen(l, f) / 2, yb, l, f, INK)
        yb += fs * 1.0
    ImageDraw.Draw(base).arc([P(hx + 50), P(yb - fs * 0.7), P(hx + hw - 50), P(yb - fs * 0.7 + 22)], 20, 160,
                             fill=th["marker"], width=P(6))
    for i, it in enumerate(items[:n]):
        y = top + i * (rh + gap)
        card(base, (x0, y, x1, y + rh), radius=24)
        tile = min(76, rh - 30)
        color = th["tile_a"] if i % 2 == 0 else th["tile_b"]
        grad_tile(base, x0 + 18, y + (rh - tile) / 2, tile, color)
        icon(base, it.get("icon"), x0 + 18 + tile / 2, y + rh / 2, tile * 0.6, INK, wt=3.6)
        dot(base, (x0, y + rh / 2), th)
        nx = x0 + 18 + tile + 30
        num_circle(base, nx, y + rh / 2, i + 1, th, r=17)
        d = ImageDraw.Draw(base)
        d.line([(P(nx + 30), P(y + 22)), (P(nx + 30), P(y + rh - 22))], fill=_mix(INK, WHITE, 0.6), width=P(2))
        tx = nx + 44
        tw = x1 - tx - 18
        ft = sans(800, 28)
        for ts in (29, 27, 25, 23):
            ft = sans(800, ts)
            if tlen(it.get("title", ""), ft) <= tw:
                break
        text_at(base, tx, y + 18 + ts * 0.9, it.get("title", ""), ft, INK)
        fr, fh, s, lines = fit_rich(it.get("desc", ""), 450, tw, rh - ts - 34, [23, 22, 21, 20, 19, 18], lh=1.22, max_lines=2)
        draw_rich(base, tx, y + 22 + ts * 1.1, lines, fr, fh, s, SOFT_INK, th["marker"], lh=1.22)


def browser_mock(base, th, box):
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(base)
    glow = Image.new("RGBA", (P(x1 - x0 + 160), P(y1 - y0 + 160)), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([P(60), P(60), P(x1 - x0 + 100), P(y1 - y0 + 100)], radius=P(40),
                                           fill=th["tile_a"] + (90,))
    glow = glow.filter(ImageFilter.GaussianBlur(P(28)))
    base.alpha_composite(glow, (P(x0 - 80), P(y0 - 80)))
    d.rounded_rectangle([P(x0), P(y0), P(x1), P(y1)], radius=P(26), fill=(250, 252, 255), outline=th["primary"], width=P(5))
    d.rounded_rectangle([P(x0), P(y0), P(x1), P(y0 + 58)], radius=P(26), fill=th["primary"])
    d.rectangle([P(x0), P(y0 + 34), P(x1), P(y0 + 58)], fill=th["primary"])
    for i, c in enumerate(((255, 95, 87), (255, 189, 46), (40, 200, 64))):
        d.ellipse([P(x0 + 22 + i * 26), P(y0 + 20), P(x0 + 40 + i * 26), P(y0 + 38)], fill=c)
    d.rounded_rectangle([P(x0 + 110), P(y0 + 16), P(x1 - 30), P(y0 + 42)], radius=P(13), fill=(255, 255, 255, 230))
    # sidebar
    for i in range(5):
        c = th["primary"] if i == 1 else _mix(th["tile_a"], WHITE, 0.6)
        d.rounded_rectangle([P(x0 + 24), P(y0 + 86 + i * 30), P(x0 + 104), P(y0 + 98 + i * 30)], radius=P(6), fill=c)
    # chart area
    cx0, cy0, cx1, cy1 = x0 + 130, y0 + 80, x1 - 140, y0 + (y1 - y0) * 0.66
    d.rounded_rectangle([P(cx0), P(cy0), P(cx1), P(cy1)], radius=P(14), fill=_mix(th["tile_a"], WHITE, 0.88))
    pts = [(0, 0.85), (0.18, 0.6), (0.36, 0.68), (0.55, 0.42), (0.72, 0.5), (0.92, 0.18)]
    xy = [(P(cx0 + 20 + u * (cx1 - cx0 - 40)), P(cy0 + 14 + v * (cy1 - cy0 - 28))) for u, v in pts]
    d.polygon(xy + [(xy[-1][0], P(cy1 - 8)), (xy[0][0], P(cy1 - 8))], fill=_mix(th["tile_a"], WHITE, 0.6))
    d.line(xy, fill=th["primary"], width=P(4), joint="curve")
    for p in xy:
        d.ellipse([p[0] - P(7), p[1] - P(7), p[0] + P(7), p[1] + P(7)], fill=WHITE, outline=th["primary"], width=P(3))
    # donut
    dx, dy, dr = x1 - 72, y0 + 140, 44
    d.ellipse([P(dx - dr), P(dy - dr), P(dx + dr), P(dy + dr)], outline=th["tile_b"], width=P(16))
    d.arc([P(dx - dr), P(dy - dr), P(dx + dr), P(dy + dr)], -90, 150, fill=th["primary"], width=P(16))
    # stat tiles
    tw = (x1 - x0 - 130 - 30 - 20) / 3
    for i, ic in enumerate(("eye", "check", "chart")):
        tx = x0 + 130 + i * (tw + 10)
        ty = cy1 + 14
        d.rounded_rectangle([P(tx), P(ty), P(tx + tw), P(y1 - 18)], radius=P(12), fill=WHITE, outline=(226, 232, 242), width=P(2))
        icon(base, ic, tx + 30, ty + (y1 - 18 - ty) / 2, 26, th["primary"], wt=3)
        d.rounded_rectangle([P(tx + 56), P(ty + (y1 - 18 - ty) / 2 - 4), P(tx + tw - 16), P(ty + (y1 - 18 - ty) / 2 + 4)],
                            radius=P(4), fill=_mix(th["tile_a"], WHITE, 0.55))


def layout_grid_mock(base, th, items, top):
    gap = 22
    cw = (W - 2 * 32 - 2 * gap) / 3
    ch = max(200, min(250, (BOTTOM - top - 300 - 120) / 2))
    mock_top, mock_bot = top + ch + 60, BOTTOM - ch - 60
    for row in (0, 1):
        for col in range(3):
            i = row * 3 + col
            if i >= len(items):
                continue
            x0 = 32 + col * (cw + gap)
            y0 = top if row == 0 else BOTTOM - ch
            ex = x0 + cw / 2
            if row == 0:
                connector(base, (ex, y0 + ch), (W / 2 + (col - 1) * 120, mock_top), th, horizontal=False, dots=False)
            else:
                connector(base, (ex, y0), (W / 2 + (col - 1) * 120, mock_bot), th, horizontal=False, dots=False)
    browser_mock(base, th, (150, mock_top, W - 150, mock_bot))
    for row in (0, 1):
        for col in range(3):
            i = row * 3 + col
            if i >= len(items):
                continue
            x0 = 32 + col * (cw + gap)
            y0 = top if row == 0 else BOTTOM - ch
            item_card(base, th, (x0, y0, x0 + cw, y0 + ch), i + 1, items[i], th["tile_a"] if i % 2 == 0 else th["tile_b"])
            dot(base, (x0 + cw / 2, y0 + ch if row == 0 else y0), th)


# ------------------------------------------------------------------ slides

def slide_cover(th, data, handle):
    base = new_page()
    chrome(base, th, data.get("series", ""), handle)
    cv = data.get("cover", {})
    big, lead, boxt = cv.get("big", ""), cv.get("lead", "IS"), cv.get("box", "")
    # Big serif word(s)
    for size in range(300, 119, -10):
        f = serif(size)
        if condensed(base, 0, 0, big, f, INK, measure_only=True) <= W - 180:
            break
    bw = condensed(base, 0, 0, big, f, INK, measure_only=True)
    yb = 150 + size * 0.74
    condensed(base, (W - bw) / 2, yb, big, f, INK)
    sparks(base, (W + bw) / 2 + 6, yb - size * 0.62, th, scale=1.4)
    # lead + boxed phrase
    for s2 in range(104, 47, -4):
        fl, fb = serif(s2), serif(s2)
        lw = condensed(base, 0, 0, lead, fl, INK, measure_only=True) if lead else 0
        bxw = condensed(base, 0, 0, boxt, fb, WHITE, measure_only=True) + 36
        if lw + 14 + bxw <= W - 96:
            break
    total = lw + (14 if lead else 0) + bxw
    x = (W - total) / 2
    yb2 = yb + s2 * 1.05
    if lead:
        condensed(base, x, yb2, lead, fl, INK)
        x += lw + 14
    d = ImageDraw.Draw(base)
    d.rectangle([P(x), P(yb2 - s2 * 0.84), P(x + bxw), P(yb2 + s2 * 0.16)], fill=th["primary"])
    condensed(base, x + 18, yb2, boxt, fb, WHITE)
    d.arc([P(x + bxw * 0.15), P(yb2 + s2 * 0.18), P(x + bxw * 0.85), P(yb2 + s2 * 0.18 + 30)], 200, 340,
          fill=th["marker"], width=P(8))
    bottom = subtitle_pill(base, th, cv.get("subtitle", ""), yb2 + s2 * 0.42 + 40, x0=110, x1=W - 110, size=34)
    parts = [{"title": p.get("title", ""), "icon": p.get("icon")} for p in data.get("parts", [])[:6]]
    layout_hub_grid(base, th, parts, max(bottom + 46, 640), cv.get("hub_label", big), cv.get("hub_icon", "sparkle"), cover=True)
    return base


def slide_part(th, data, part, n, handle):
    base = new_page()
    chrome(base, th, data.get("series", ""), handle)
    y = part_header(base, th, n, part.get("title", ""))
    y = subtitle_pill(base, th, part.get("subtitle", ""), y + 18)
    items = part.get("items", [])[:6]
    layout = (n - 1) % 3
    top = y + 40
    if layout == 0:
        layout_hub_list(base, th, items, top, part.get("hub_label") or part.get("title", ""), part.get("icon"))
    elif layout == 1:
        layout_hub_grid(base, th, items, top, part.get("hub_label") or part.get("title", ""), part.get("icon"))
    else:
        layout_grid_mock(base, th, items, top)
    return base


def slide_follow(th, data, handle):
    base = new_page()
    chrome(base, th, data.get("series", ""), handle)
    f = serif(200)
    w1 = condensed(base, 0, 0, "Follow", f, INK, measure_only=True)
    w2 = condensed(base, 0, 0, "us.", f, INK, measure_only=True)
    y1 = 380
    condensed(base, (W - w1) / 2, y1, "Follow", f, INK)
    brush(base, (W - w2) / 2 - 24, y1 + 40, w2 + 48, 150, th["marker"], angle=-2)
    condensed(base, (W - w2) / 2, y1 + 175, "us.", f, INK)
    sparks(base, (W + w2) / 2 + 30, y1 + 40, th, scale=1.4)
    yb = subtitle_pill(base, th, "Daily *AI & marketing* playbooks, explained simply.", y1 + 260, x0=110, x1=W - 110, size=34)
    # handle card
    cy = yb + 70
    cw = 620
    cx0 = (W - cw) / 2
    card(base, (cx0, cy, cx0 + cw, cy + 150), radius=34)
    grad_tile(base, cx0 + 26, cy + 27, 96, th["primary"])
    icon(base, "users", cx0 + 74, cy + 75, 50, WHITE, wt=4)
    fh = sans(900, 40)
    text_at(base, cx0 + 146, cy + 70, handle, fh, INK)
    text_at(base, cx0 + 146, cy + 112, "New series every week", sans(500, 26), SOFT_INK)
    # save / share chips
    chips = [("Save", "doc"), ("Share", "link"), ("Follow", "star")]
    chip_w = 200
    sx = (W - (3 * chip_w + 2 * 24)) / 2
    for i, (lbl, ic) in enumerate(chips):
        x = sx + i * (chip_w + 24)
        card(base, (x, cy + 200, x + chip_w, cy + 280), radius=40)
        grad_tile(base, x + 14, cy + 212, 56, th["tile_a"] if i % 2 == 0 else th["tile_b"], radius=28)
        icon(base, ic, x + 42, cy + 240, 28, INK, wt=3)
        text_at(base, x + 84, cy + 251, lbl, sans(800, 30), INK)
    return base


# ------------------------------------------------------------------ entry point

def render(data, handle, out_dir, theme_idx=None):
    os.makedirs(out_dir, exist_ok=True)
    th = pick_palette(theme_idx)
    parts = data.get("parts", [])[:6]
    slides = [lambda: slide_cover(th, data, handle)]
    for i, p in enumerate(parts, 1):
        slides.append(lambda p=p, i=i: slide_part(th, data, p, i, handle))
    slides.append(lambda: slide_follow(th, data, handle))
    print(f"[infographic] Rendering {len(slides)} slides, palette: {th['name']}")
    paths = []
    for i, make in enumerate(slides, 1):
        img = make().resize((W, H), Image.LANCZOS).convert("RGB")
        p = os.path.join(out_dir, f"slide_{i}.jpg")
        img.save(p, "JPEG", quality=94, subsampling=0)
        paths.append(p)
    print(f"[infographic] Rendered {len(paths)} slides in {out_dir}")
    return paths
