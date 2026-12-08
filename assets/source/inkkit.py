"""Small kit for hand-inked SVG plates: pressure strokes, coastlines, lettering on curves.

Everything is deterministic: the same seed text always draws the same plate.
"""
import hashlib
import math
import os
from PIL import ImageFont

INK = "#2a2018"
RED = "#9a2a1c"
PAPER = "#efe5cf"
LAND = "#e6d6b0"

# IM Fell English from github.com/google/fonts (ofl/imfellenglish, ofl/imfellenglishsc), installed for fontconfig
FONT_DIR = os.environ.get("FELL_DIR", os.path.expanduser("~/.fonts"))
FONTS = {
    "roman": os.path.join(FONT_DIR, "IMFeENrm28P.ttf"),
    "italic": os.path.join(FONT_DIR, "IMFeENit28P.ttf"),
    "sc": os.path.join(FONT_DIR, "IMFeENsc28P.ttf"),
}
FAMILY = {"roman": ("IM FELL English", "normal"), "italic": ("IM FELL English", "italic"),
          "sc": ("IM FELL English SC", "normal")}


class Rand:
    """Deterministic pseudo random source seeded from text."""

    def __init__(self, seed):
        self.state = int(hashlib.sha1(str(seed).encode()).hexdigest()[:12], 16)

    def __call__(self):
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        return (self.state >> 11) / float(1 << 53)

    def uni(self, a, b):
        return a + (b - a) * self()


def harmonics(seed, n=6, decay=1.3):
    r = Rand(seed)
    return [(k, r.uni(0, 2 * math.pi), 1.0 / (k ** decay)) for k in range(2, 2 + n)]


def noise(h, t):
    return sum(a * math.sin(k * t + p) for k, p, a in h)


def fmt(v):
    return ("%.1f" % v).rstrip("0").rstrip(".")


def path_d(pts, close=False):
    d = "M" + " L".join(fmt(x) + "," + fmt(y) for x, y in pts)
    return d + (" Z" if close else "")


def jitter_line(pts, amp, seed, steps=6):
    """Resample a polyline and push it sideways with low frequency noise."""
    out = []
    h = harmonics(seed, 4, 1.1)
    total = 0.0
    seg = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        seg.append(L)
        total += L
    s = 0.0
    for i, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
        L = seg[i] or 1
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        n = max(2, int(L / steps))
        for j in range(n):
            t = j / n
            u = (s + L * t) / max(total, 1) * 2 * math.pi
            off = amp * noise(h, u * 1.7)
            out.append((x0 + (x1 - x0) * t + nx * off, y0 + (y1 - y0) * t + ny * off))
        s += L
    out.append(pts[-1])
    return out


def stroke(pts, width, seed, color=INK, taper=0.25, pressure=0.35, opacity=1.0, closed=False):
    """Filled outline of a pen stroke whose width swells and tapers like real ink."""
    if closed:
        pts = pts + [pts[0], pts[1]]
    h = harmonics(str(seed) + "w", 3, 1.0)
    n = len(pts)
    left, right = [], []
    for i in range(n):
        x, y = pts[i]
        xa, ya = pts[max(0, i - 1)]
        xb, yb = pts[min(n - 1, i + 1)]
        dx, dy = xb - xa, yb - ya
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        t = i / max(1, n - 1)
        end = 1.0
        if not closed and taper:
            end = min(1.0, t / taper, (1 - t) / taper) if taper else 1.0
            end = 0.25 + 0.75 * max(0.0, end) ** 0.6
        w = width * (1 + pressure * noise(h, t * 9)) * end / 2
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    d = path_d(left + right[::-1], close=True)
    op = "" if opacity >= 1 else ' fill-opacity="%s"' % fmt(opacity)
    return '<path d="%s" fill="%s"%s/>' % (d, color, op)


def blob(cx, cy, rx, ry, seed, n=180, rough=0.22, harm=8, fine=0.025):
    """A star shaped landmass outline."""
    h = harmonics(seed, harm, 1.15)
    h2 = harmonics(str(seed) + "fine", 10, 0.6)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        r = 1 + rough * noise(h, t) + fine * noise(h2, t * 3)
        pts.append((cx + rx * r * math.cos(t), cy + ry * r * math.sin(t)))
    return pts


def grow(pts, cx, cy, d):
    """Offset a star shaped outline outward by roughly d pixels."""
    out = []
    for x, y in pts:
        vx, vy = x - cx, y - cy
        L = math.hypot(vx, vy) or 1
        out.append((x + vx / L * d, y + vy / L * d))
    return out


def dashed(pts, on, off):
    """Split a polyline into dash runs."""
    runs, cur, acc, drawing = [], [pts[0]], 0.0, True
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        acc += math.hypot(x1 - x0, y1 - y0)
        if drawing:
            cur.append((x1, y1))
            if acc >= on:
                runs.append(cur)
                acc, drawing, cur = 0.0, False, []
        else:
            if acc >= off:
                acc, drawing, cur = 0.0, True, [(x1, y1)]
    if drawing and len(cur) > 1:
        runs.append(cur)
    return runs


_font_cache = {}


def font(style, size):
    key = (style, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONTS[style], size)
    return _font_cache[key]


def text_width(s, style, size, spacing=0):
    return font(style, size).getlength(s) + spacing * max(0, len(s) - 1)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, style="roman", size=24, color=INK, anchor="start", spacing=0, opacity=1.0, rotate=0):
    fam, sty = FAMILY[style]
    a = {"start": "start", "middle": "middle", "end": "end"}[anchor]
    extra = ' letter-spacing="%s"' % fmt(spacing) if spacing else ""
    if opacity < 1:
        extra += ' fill-opacity="%s"' % fmt(opacity)
    if rotate:
        extra += ' transform="rotate(%s %s %s)"' % (fmt(rotate), fmt(x), fmt(y))
    return ('<text x="%s" y="%s" font-family="%s" font-style="%s" font-size="%s" fill="%s" text-anchor="%s"%s>%s</text>'
            % (fmt(x), fmt(y), fam, sty, fmt(size), color, a, extra, esc(s)))


def curved_text(pts, s, style="italic", size=30, color=INK, spacing=8, opacity=1.0):
    """Set lettering along a polyline glyph by glyph (librsvg has no textPath)."""
    f = font(style, size)
    total_len = 0.0
    segs = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        segs.append((total_len, L, x0, y0, x1, y1))
        total_len += L
    tw = text_width(s, style, size, spacing)
    pos = (total_len - tw) / 2
    out = []
    for ch in s:
        w = f.getlength(ch)
        mid = pos + w / 2
        for s0, L, x0, y0, x1, y1 in segs:
            if s0 <= mid <= s0 + L or (s0 + L >= total_len - 0.01 and mid > s0):
                t = (mid - s0) / (L or 1)
                x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
                if ch.strip():
                    out.append(text(x, y, ch, style, size, color, "middle", 0, opacity, ang))
                break
        pos += w + spacing
    return "\n".join(out)


def paper(w, h, seed=7, tone=PAPER):
    """Laid paper with fibres, a few foxing marks and a darker edge."""
    r = Rand(seed)
    fox = []
    for _ in range(14):
        fox.append('<circle cx="%s" cy="%s" r="%s" fill="#b08a4a" fill-opacity="%s" filter="url(#soft)"/>'
                   % (fmt(r.uni(0, w)), fmt(r.uni(0, h)), fmt(r.uni(6, 34)), fmt(r.uni(0.03, 0.08))))
    laid = "".join('<line x1="0" y1="%s" x2="%s" y2="%s" stroke="#a88b55" stroke-opacity="0.05" stroke-width="1"/>'
                   % (fmt(y), w, fmt(y)) for y in range(0, h, 7))
    return f"""
<defs>
  <filter id="fibre" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.9 0.35" numOctaves="3" seed="{seed}"/>
    <feColorMatrix type="matrix" values="0 0 0 0 0.42  0 0 0 0 0.33  0 0 0 0 0.2  0 0 0 0.55 -0.12"/>
  </filter>
  <filter id="soft"><feGaussianBlur stdDeviation="9"/></filter>
  <radialGradient id="edge" cx="50%" cy="50%" r="75%">
    <stop offset="0.62" stop-color="#7a5a2a" stop-opacity="0"/>
    <stop offset="1" stop-color="#7a5a2a" stop-opacity="0.32"/>
  </radialGradient>
</defs>
<rect width="{w}" height="{h}" fill="{tone}"/>
{laid}
<rect width="{w}" height="{h}" filter="url(#fibre)" opacity="0.55"/>
{''.join(fox)}
<rect width="{w}" height="{h}" fill="url(#edge)"/>
"""


def rect_pts(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]


def frame(w, h, m, seed, bars=True):
    """Double neatline with an alternating graduated border, drawn by hand."""
    out = []
    out.append(stroke(jitter_line(rect_pts(m, m, w - 2 * m, h - 2 * m), 0.8, seed + "a"), 3.2, seed + "a", taper=0))
    i = m + 14
    out.append(stroke(jitter_line(rect_pts(i, i, w - 2 * i, h - 2 * i), 0.6, seed + "b"), 1.4, seed + "b", taper=0))
    if bars:
        step = 46
        k = 0
        x = m
        while x + step <= w - m:
            if k % 2 == 0:
                for yy in (m + 3, h - m - 11):
                    out.append('<rect x="%s" y="%s" width="%s" height="8" fill="%s" fill-opacity="0.85"/>' % (fmt(x), fmt(yy), step, INK))
            x += step
            k += 1
        k = 0
        y = m
        while y + step <= h - m:
            if k % 2 == 0:
                for xx in (m + 3, w - m - 11):
                    out.append('<rect x="%s" y="%s" width="8" height="%s" fill="%s" fill-opacity="0.85"/>' % (fmt(xx), fmt(y), step, INK))
            y += step
            k += 1
    return "\n".join(out)


def svg(w, h, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">\n%s\n</svg>\n'
            % (w, h, w, h, body))
