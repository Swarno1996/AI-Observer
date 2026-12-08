"""AI Observer Plate I: the lighthouse. Past mistakes are rocks it has charted; a search
lights only the rocks on this request's course; buoys show each lesson's guard.

python3 lighthouse.py out.svg   (needs inkkit.py beside it and the IM Fell fonts)
"""
import math
import sys
from inkkit import *

W, H = 2400, 1060
b = [paper(W, H, seed=91, tone="#ebe1c8")]
SEA = "#d9d3bd"

# sea: short wave marks
r = Rand("waves")
for k in range(230):
    x, y = r.uni(520, 2330), r.uni(250, 1000)
    if 1640 < x < 2330 and y < 500:
        continue
    L = r.uni(18, 34)
    pts = [(x + L * t, y + 3 * math.sin(t * 2 * math.pi)) for t in [j / 8 for j in range(9)]]
    b.append(stroke(pts, 1.1, "wv%d" % k, opacity=0.45))

# headland with the lighthouse
land = blob(250, 860, 360, 300, "headland", rough=0.12, harm=7)
b.append('<path d="%s" fill="%s"/>' % (path_d(land, True), LAND))
for k, d in enumerate((14, 30, 48)):
    b.append(stroke(grow(land, 250, 860, d), 0.9, "ripple%d" % k, taper=0, closed=True, opacity=0.5 - k * 0.13))
b.append(stroke(land, 3.2, "coast", taper=0, closed=True))
for k in range(26):
    x = 70 + k * 17
    b.append(stroke([(x, 700 + (k % 3) * 6), (x - 10, 728 + (k % 3) * 6)], 1.1, "lh%d" % k, opacity=0.6))

tx, base, top = 330, 650, 330
tower = [(tx - 48, base), (tx - 31, top), (tx + 31, top), (tx + 48, base)]
b.append('<path d="%s" fill="#f3ead6"/>' % path_d(tower, True))
for k in range(3):
    y0 = base - 40 - k * 95
    y1 = y0 - 38
    f = lambda y: 48 - 17 * (base - y) / (base - top)
    band = [(tx - f(y0), y0), (tx - f(y1), y1), (tx + f(y1), y1), (tx + f(y0), y0)]
    b.append('<path d="%s" fill="%s" fill-opacity="0.85"/>' % (path_d(band, True), RED))
b.append(stroke(jitter_line(tower + [tower[0]], 0.6, "tw"), 2.8, "tower", taper=0))
b.append(stroke(jitter_line(rect_pts(tx - 36, top - 56, 72, 56), 0.5, "lamp"), 2.4, "lampr", taper=0))
b.append('<rect x="%d" y="%d" width="64" height="48" fill="#f2c14e" fill-opacity="0.85"/>' % (tx - 32, top - 52))
b.append(stroke([(tx - 44, top - 56), (tx, top - 92), (tx + 44, top - 56)], 3, "roof", taper=0))
b.append(stroke([(tx - 50, top), (tx + 50, top)], 3, "gallery", taper=0))

# the beam of one search: a wedge towards the rocks on the ship's course
lx, ly = tx + 30, top - 28
a0, a1 = math.radians(9), math.radians(24)
far = 1380
wedge = [(lx, ly), (lx + far * math.cos(a0), ly + far * math.sin(a0)), (lx + far * math.cos(a1), ly + far * math.sin(a1))]
b.append('<path d="%s" fill="#f2c14e" fill-opacity="0.22"/>' % path_d(wedge, True))
for a, s in ((a0, "e0"), (a1, "e1")):
    edge = [(lx + d * math.cos(a), ly + d * math.sin(a)) for d in range(0, far, 20)]
    for k, run in enumerate(dashed(edge, 22, 12)):
        b.append(stroke(run, 1.2, "beam%s%d" % (s, k), color="#a5781f", taper=0.3))
mid = math.radians(16.5)
b.append(curved_text([(lx + d * math.cos(mid), ly - 14 + d * math.sin(mid)) for d in range(260, 760, 20)],
                     "search: only what this request needs", "italic", 30, INK, spacing=2))

# rocks = lessons; buoys = guards
GUARD_MARK = {"note": 0, "check": 1, "ask": 2, "stop": 3}
rocks = [("L1", "ask", 1050, 610, True), ("L4", "check", 1230, 700, True), ("L7", "stop", 1420, 640, True),
         ("L2", "note", 820, 890, False), ("L5", "ask", 1600, 900, False), ("L3", "check", 1990, 820, False),
         ("L6", "note", 2150, 640, False)]


def buoy(x, y, guard, seed):
    out = []
    body = [(x - 13, y + 22), (x - 9, y - 16), (x + 9, y - 16), (x + 13, y + 22)]
    color = RED if guard == "stop" else "#f3ead6"
    out.append('<path d="%s" fill="%s"/>' % (path_d(body, True), color))
    for k in range(GUARD_MARK[guard] if guard != "stop" else 0):
        yy = y + 12 - k * 10
        out.append(stroke([(x - 11, yy), (x + 11, yy)], 3, seed + "band%d" % k, taper=0))
    out.append(stroke(jitter_line(body + [body[0]], 0.4, seed), 2, seed + "o", taper=0))
    out.append(stroke([(x, y - 16), (x, y - 34)], 2, seed + "pole", taper=0))
    out.append(stroke([(x - 7, y - 34), (x + 7, y - 34)], 2, seed + "cap", taper=0))
    out.append(stroke([(x - 22, y + 26), (x + 22, y + 26)], 1, seed + "wl", opacity=0.6))
    return "\n".join(out)


for lid, guard, x, y, lit in rocks:
    rock = blob(x, y, 46, 26, "rock" + lid, rough=0.25, harm=6)
    b.append('<path d="%s" fill="%s"/>' % (path_d(rock, True), "#8c7a5c" if lit else "#b9a98a"))
    b.append(stroke(rock, 2.4 if lit else 1.6, "rk" + lid, taper=0, closed=True, opacity=1 if lit else 0.6))
    for k in range(4):
        b.append(stroke([(x - 26 + k * 14, y - 4), (x - 32 + k * 14, y + 12)], 1, "rh%s%d" % (lid, k), opacity=0.7))
    b.append(buoy(x + 66, y - 6, guard, "by" + lid))
    b.append(text(x, y + 62, "%s  %s" % (lid, guard), "italic", 24, INK, "middle", opacity=1 if lit else 0.55))

# a wreck by L4: a relapse, its buoy raised one step
wx, wy = 1180, 668
b.append(stroke([(wx, wy), (wx + 18, wy - 58)], 3, "mast"))
b.append(stroke([(wx + 6, wy - 30), (wx + 34, wy - 40)], 2, "spar"))
b.append(text(1235, 808, "relapse: the buoy goes up a step", "italic", 23, RED, "middle"))

# the ship: a short prompt, its course bending round the lit rocks after the scope question
sx, sy = 1960, 560
hull = [(sx - 60, sy), (sx + 60, sy), (sx + 40, sy + 24), (sx - 44, sy + 24)]
b.append('<path d="%s" fill="#6b4f2e"/>' % path_d(hull, True))
b.append(stroke(hull + [hull[0]], 2.2, "hull", taper=0))
b.append(stroke([(sx, sy), (sx, sy - 110)], 2.6, "smast", taper=0))
sail = [(sx + 4, sy - 104), (sx + 4, sy - 12), (sx + 58, sy - 14)]
b.append('<path d="%s" fill="#f3ead6"/>' % path_d(sail, True))
b.append(stroke(sail + [sail[0]], 2, "sail", taper=0))
b.append(text(sx, sy + 62, "a request, often a short one", "italic", 24, INK, "middle"))
course = []
for t in [j / 80 for j in range(81)]:
    x = sx - 80 - t * 1260
    y = sy + 10 + 250 * math.sin(math.pi * t) ** 1.4 + 40 * t
    course.append((x, y))
for k, run in enumerate(dashed(course, 16, 10)):
    b.append(stroke(run, 2.2, "course%d" % k, color=RED, taper=0.3))
b.append(text(1130, 905, "asks the scope question, then sails round", "italic", 24, RED, "middle"))

# legend: guards and tiers
lx0, ly0 = 1700, 130
b.append(text(lx0, ly0, "GUARDS", "sc", 26, RED, "start", spacing=5))
for k, g in enumerate(("note", "check", "ask", "stop")):
    x = lx0 + 30 + k * 150
    b.append(buoy(x, ly0 + 70, g, "lg" + g))
    b.append(text(x, ly0 + 140, g, "italic", 24, INK, "middle"))
b.append(text(lx0, ly0 + 205, "TIERS", "sc", 26, RED, "start", spacing=5))
steps = [("I", "level 1"), ("II", "level 3, 50%"), ("III", "level 6, 70%"), ("IV", "level 10, 80%"), ("V", "level 15, 90%")]
for k, (num, gate) in enumerate(steps):
    x, y = lx0 + k * 124, ly0 + 330 - k * 26
    b.append(stroke([(x, y), (x + 124, y)], 2.4, "step%d" % k, taper=0))
    b.append(stroke([(x + 124, y), (x + 124, y - 26)], 2.4, "rise%d" % k, taper=0))
    b.append(text(x + 62, y - 8, num, "roman", 26, INK, "middle"))
    b.append(text(x + 62, y + 30, gate, "italic", 19, INK, "middle"))

b.append(text(110, 128, "PLATE I", "sc", 28, RED, "start", spacing=8))
b.append(text(110, 182, "The Lighthouse", "roman", 54, INK, "start"))
b.append(text(110, 222, "rocks are mistakes it has charted; buoys are the guards; percentages are discipline, saves against relapses", "italic", 26, INK, "start"))
b.append(frame(W, H, 34, "lhframe"))
open(sys.argv[1], "w").write(svg(W, H, "\n".join(b)))
