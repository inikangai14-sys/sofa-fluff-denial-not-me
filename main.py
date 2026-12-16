#!/usr/bin/env python3
"""Sofa Fluff Denial - a golden retriever who definitely did not touch the cushion.

Pure-stdlib deterministic renderer. Draws a 1024x1024 editorial-cartoon scene
at 2x supersampling with analytic span fills, then box-downsamples and writes
a PNG using only zlib/struct. No Pillow, no network, no randomness beyond a
fixed seed, so every run is byte-identical.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
S = 2                      # supersample factor
SW, SH = W * S, H * S
rng = random.Random(20261216)

# ---------------------------------------------------------------- canvas
buf = bytearray(SW * SH * 3)
_LUT_CACHE = {}


def _span(y, x0, x1, col, alpha=255):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0)); x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    base = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        buf[base:base + n * 3] = bytes(col) * n
    else:
        key = (col, alpha)
        luts = _LUT_CACHE.get(key)
        if luts is None:
            a = alpha / 255.0
            luts = tuple(bytes(int(v * (1 - a) + c * a) for v in range(256)) for c in col)
            _LUT_CACHE[key] = luts
        for ch in range(3):
            seg = slice(base + ch, base + n * 3, 3)
            buf[seg] = bytes(buf[seg]).translate(luts[ch])


def lerp(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def ellipse(cx, cy, rx, ry, col, alpha=255, rot=0.0):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    if rot == 0.0:
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            _span(y, cx - dx, cx + dx, col, alpha)
    else:
        ca, sa = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
        exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        # quadratic coefficients for rotated ellipse row intervals
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(int(cy - exty), int(cy + exty) + 1):
            dy = y - cy
            B = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
            C = dy * dy * ((sa / rx) ** 2 + (ca / ry) ** 2) - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            _span(y, cx + (-B - sq) / (2 * A), cx + (-B + sq) / (2 * A), col, alpha)


def grad_ellipse(cx, cy, rx, ry, dark, light, rot=0.0, lx=-0.35, ly=-0.45, steps=26):
    """Smooth radial-ish gradient: nested ellipses drifting toward the light."""
    for i in range(steps + 1):
        t = i / steps
        f = 1.0 - 0.82 * t
        ellipse(cx + lx * rx * 0.55 * t, cy + ly * ry * 0.55 * t,
                max(1.5, rx * f), max(1.5, ry * f), lerp(dark, light, t ** 0.8), rot=rot)


def polygon(pts, col, alpha=255):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], col, alpha)


def rrect(x0, y0, x1, y1, r, col, alpha=255):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(9):
            a = math.radians(a0 + k * 11.25)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    polygon(pts, col, alpha)


def grad_rrect(x0, y0, x1, y1, r, dark, light, steps=22):
    for i in range(steps + 1):
        t = i / steps
        inset = t * min(x1 - x0, y1 - y0) * 0.30
        rrect(x0 + inset * 0.4, y0 + inset, x1 - inset, y1 - inset * 0.25,
              max(4, r - inset * 0.5), lerp(dark, light, t ** 0.85))


def capsule(x1, y1, x2, y2, r, col, alpha=255):
    d = math.hypot(x2 - x1, y2 - y1)
    n = max(1, int(d / max(1.0, r * 0.45)))
    for i in range(n + 1):
        t = i / n
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, col, alpha)


def polyline(pts, r, col, alpha=255):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col, alpha)


def arc(cx, cy, rx, ry, a0, a1, r, col, alpha=255):
    n = max(6, int(abs(a1 - a0) * max(rx, ry) / max(1.0, r * 0.8)))
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
            cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    polyline(pts, r, col, alpha)


def blob_pts(cx, cy, rx, ry, seed, jag=0.30, n=26):
    r = random.Random(seed)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        f = 1.0 + jag * (r.random() - 0.5) * 2
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    return pts


def fluff(cx, cy, rx, ry, seed, shadow=True):
    """A torn tuft of cushion stuffing: jagged edge, fibre strokes, soft shadow.
    Deliberately NOT a smooth cloud - fibres and creases sell 'stuffing'."""
    if shadow:
        ellipse(cx + rx * 0.10, cy + ry * 0.55, rx * 0.92, ry * 0.55, (120, 92, 70), 70)
    base = blob_pts(cx, cy, rx, ry, seed)
    polygon(base, (226, 216, 196))
    for i in range(1, 9):                      # nested shading toward top-left light
        t = i / 8
        polygon(blob_pts(cx - rx * 0.16 * t, cy - ry * 0.22 * t,
                         rx * (1 - 0.55 * t), ry * (1 - 0.55 * t), seed + i, jag=0.34),
                lerp((232, 222, 202), (255, 252, 244), t))
    r = random.Random(seed * 7 + 1)
    for _ in range(int(rx * 0.34)):            # fibre strokes, kept whisper-light
        a = r.uniform(0, 2 * math.pi); d = r.uniform(0.15, 0.92)
        x, y = cx + rx * d * math.cos(a), cy + ry * d * math.sin(a)
        ln = r.uniform(6, 15); aa = r.uniform(0, 2 * math.pi)
        col = (255, 255, 250) if r.random() < 0.65 else (214, 202, 180)
        capsule(x, y, x + ln * math.cos(aa), y + ln * math.sin(aa), 1.5, col, 110)
    for _ in range(2):                         # crease arcs
        a0 = r.uniform(0, 6.28)
        arc(cx + r.uniform(-rx, rx) * 0.4, cy + r.uniform(-ry, ry) * 0.4,
            rx * r.uniform(0.25, 0.45), ry * r.uniform(0.25, 0.45),
            a0, a0 + r.uniform(1.2, 2.4), 1.8, (206, 192, 168), 90)


# stroke font for the little sign (unit box, y down)
FONT = {
    'N': [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    'O': [[(0.15, 0), (0.85, 0), (1, 0.25), (1, 0.75), (0.85, 1), (0.15, 1), (0, 0.75), (0, 0.25), (0.15, 0)]],
    'T': [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    'M': [[(0, 1), (0, 0), (0.5, 0.55), (1, 0), (1, 1)]],
    'E': [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, 0.5), (0.8, 0.5)]],
    '!': [[(0.5, 0), (0.5, 0.68)], [(0.5, 0.92), (0.5, 1.0)]],
    ' ': [],
}


def text(s, x, y, h, col, r=4.2, rot=0.0):
    w = h * 0.72
    ca, sa = math.cos(rot), math.sin(rot)
    for ci, ch in enumerate(s):
        for stroke in FONT.get(ch, []):
            pts = []
            for ux, uy in stroke:
                lx, ly = ci * w * 1.18 + ux * w, uy * h
                pts.append((x + lx * ca - ly * sa, y + lx * sa + ly * ca))
            polyline(pts, r, col)


# ---------------------------------------------------------------- palette
WALL_T, WALL_B = (250, 226, 182), (238, 192, 138)
FLOOR_T, FLOOR_B = (172, 116, 72), (128, 80, 48)
TEAL_D, TEAL, TEAL_L = (18, 82, 80), (28, 112, 108), (52, 146, 140)
GOLD_D, GOLD, GOLD_L = (176, 108, 38), (222, 156, 66), (248, 196, 110)
CREAM, CREAM_D = (253, 238, 205), (238, 210, 160)
EAR_D, EAR_L = (146, 82, 30), (196, 122, 52)
INK = (52, 34, 22)


def scene():
    # ---- wall: vertical gradient + wainscot line
    for y in range(0, 700):
        _span(y * S, 0, SW - 1, lerp(WALL_T, WALL_B, y / 700))
        _span(y * S + 1, 0, SW - 1, lerp(WALL_T, WALL_B, y / 700))
    for y in range(688, 704):
        _span(y * S, 0, SW - 1, (214, 164, 112)); _span(y * S + 1, 0, SW - 1, (214, 164, 112))
    # sun glow upper left
    for i in range(18, 0, -1):
        ellipse(150, 110, i * 26, i * 20, (255, 240, 200), 7)
    # crooked picture frame with a bone, knocked sideways by the 'incident'
    fr = [(86, 92), (268, 66), (292, 238), (110, 264)]
    polygon(fr, (120, 74, 40))
    polygon([(104, 108), (254, 86), (274, 222), (124, 244)], (252, 244, 224))
    capsule(150, 190, 228, 150, 13, (214, 178, 120))          # bone
    for bx, by in ((142, 178), (150, 202), (226, 136), (234, 160)):
        ellipse(bx, by, 17, 17, (214, 178, 120))
    # paw print smudge on the wall, right side
    ellipse(880, 150, 26, 20, (206, 158, 104), 160)
    for dx, dy in ((-34, -26), (-12, -38), (12, -38), (34, -26)):
        ellipse(880 + dx, 150 + dy, 11, 14, (206, 158, 104), 160)

    # ---- floor: planks with perspective-ish seams
    for y in range(700, 1024):
        c = lerp(FLOOR_T, FLOOR_B, (y - 700) / 324)
        _span(y * S, 0, SW - 1, c); _span(y * S + 1, 0, SW - 1, c)
    for i, yy in enumerate(range(742, 1024, 56)):
        capsule(0, yy, 1024, yy, 2.2, (104, 62, 36), 170)
        for xx in range((i * 173) % 300, 1024, 300):
            capsule(xx, yy, xx - 14, yy + 54, 2.0, (104, 62, 36), 130)
    # rug
    ellipse(512, 905, 470, 128, (146, 52, 44))
    ellipse(512, 905, 430, 112, (168, 66, 52))
    ellipse(512, 905, 372, 92, (146, 52, 44))
    ellipse(512, 905, 330, 78, (176, 80, 58))

    # ---- sofa shadow, then sofa body (slightly listing to the right)
    ellipse(512, 812, 452, 62, (90, 54, 34), 120)
    grad_rrect(104, 238, 928, 668, 64, TEAL_D, TEAL)                    # backrest, tall
    # left back cushion, still intact and smug about it
    grad_rrect(146, 276, 452, 600, 44, (22, 94, 92), (66, 158, 150))
    arc(252, 420, 84, 104, 0.3, 2.8, 3, TEAL_D, 120)                    # cushion piping hint
    ellipse(238, 420, 13, 13, TEAL_D)                                   # button
    # right back cushion: RIPPED OPEN, tear placed where the dog cannot hide it
    grad_rrect(584, 276, 892, 606, 44, (16, 76, 76), (44, 128, 124))
    torn = [(688, 330), (772, 292), (842, 332), (886, 306), (874, 414),
            (896, 486), (806, 516), (744, 466), (688, 502), (676, 406)]
    polygon(torn, (10, 46, 48))                                         # dark cavity
    polygon([(712, 350), (792, 322), (856, 362), (862, 452), (786, 492), (716, 460)],
            (24, 66, 64))
    # fabric flaps hanging from the tear, with stitch dashes
    polygon([(688, 330), (772, 292), (756, 396), (694, 410)], (36, 124, 120))
    polygon([(886, 306), (874, 414), (812, 380), (828, 330)], (30, 110, 106))
    polygon([(744, 466), (806, 516), (768, 584), (712, 532)], (26, 100, 98))
    for x1, y1, x2, y2 in ((704, 340, 758, 316), (850, 330, 870, 396), (738, 488, 766, 556)):
        for t in [i / 6 for i in range(6)]:
            capsule(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                    x1 + (x2 - x1) * (t + 0.09), y1 + (y2 - y1) * (t + 0.09), 2.4, CREAM, 200)
    # stuffing bursting out of the tear, fibres still attached to the seam
    fluff(786, 402, 104, 88, 11, shadow=False)
    fluff(706, 478, 66, 52, 12, shadow=False)
    fluff(862, 472, 60, 48, 13, shadow=False)
    # springs escaping the cushion, drawn over the stuffing so they read
    for sx, ph in ((756, 0.0), (846, 1.7)):
        pts = [(sx + 17 * math.sin(ph + t * 24.0), 470 - t * 228) for t in
               [i / 72 for i in range(73)]]
        polyline(pts, 6.5, (74, 84, 94))
        polyline([(x - 2, y - 2) for x, y in pts], 2.4, (205, 216, 224))
    for x1, y1, x2, y2 in ((726, 380, 692, 344), (846, 368, 882, 328), (776, 484, 768, 540)):
        capsule(x1, y1, x2, y2, 2.0, (240, 232, 212), 190)
    # seat base + arms
    grad_rrect(150, 606, 874, 792, 40, TEAL_D, TEAL)
    grad_rrect(64, 438, 216, 788, 56, (16, 76, 76), (58, 150, 142))     # left arm
    grad_rrect(812, 452, 962, 800, 56, (14, 70, 70), (48, 138, 132))   # right arm, sagging
    ellipse(140, 470, 66, 34, (86, 178, 168), 130)                      # arm highlights
    ellipse(888, 484, 64, 32, (76, 164, 156), 120)
    arc(140, 612, 58, 150, -1.2, 1.2, 3.5, TEAL_D, 110)                 # arm seams
    arc(888, 626, 58, 150, 1.95, 4.35, 3.5, TEAL_D, 110)
    grad_rrect(216, 600, 420, 676, 30, (24, 98, 96), (64, 154, 146))    # seat cushions peek out
    grad_rrect(612, 600, 812, 676, 30, (20, 90, 88), (56, 144, 138))
    for lx in (190, 834):                                               # stubby legs
        polygon([(lx - 18, 788), (lx + 18, 788), (lx + 12, 838), (lx - 12, 838)], (92, 56, 32))

    # airborne tufts, mid-explosion, with fibre trails back to the cushion
    for cx, cy, r, sd in ((238, 300, 46, 21), (356, 196, 34, 22), (660, 168, 40, 23),
                          (852, 238, 52, 24), (930, 392, 36, 25), (118, 430, 34, 26),
                          (540, 120, 28, 27)):
        for k in range(3):
            a = rng.uniform(0, 6.28)
            capsule(cx, cy, cx + (r + 14) * math.cos(a), cy + (r + 14) * math.sin(a),
                    1.8, (244, 238, 222), 150)
        fluff(cx, cy, r, r * 0.78, sd, shadow=False)

    # ================= THE DOG =================
    # tail wagging out to the right, fluff stuck to it
    for i in range(16, 0, -1):
        t = i / 16
        ellipse(668 + 128 * t, 806 - 96 * math.sin(t * 2.2) + 30 * t,
                30 + 26 * t, 26 + 20 * t, lerp(GOLD_L, GOLD_D, t))
    fluff(796, 742, 34, 26, 31, shadow=False)
    # body: proud upright sit, layered gold gradient
    grad_ellipse(492, 688, 238, 252, GOLD_D, GOLD_L, lx=-0.30, ly=-0.5)
    # haunches
    grad_ellipse(322, 806, 118, 104, GOLD_D, GOLD, lx=-0.4, ly=-0.4)
    grad_ellipse(664, 806, 118, 104, (164, 98, 34), GOLD, lx=0.3, ly=-0.4)
    # cream chest with zigzag fur edge
    grad_ellipse(492, 706, 138, 196, CREAM_D, (255, 248, 228), lx=-0.2, ly=-0.5)
    arc(492, 742, 118, 150, 0.5, 2.6, 4, CREAM_D, 120)                  # soft belly shading
    # hind paws splayed, toe beans and all
    for px, flip in ((286, -1), (700, 1)):
        grad_ellipse(px, 918, 92, 44, GOLD_D, GOLD_L, lx=flip * 0.3, ly=-0.6)
        for k in (-1, 0, 1):
            capsule(px + k * 34, 892, px + k * 38, 918, 3.2, (150, 92, 34), 170)
    # grounded front leg (viewer left), paw planted innocently
    capsule(404, 640, 392, 856, 47, GOLD)
    capsule(392, 640, 382, 850, 30, GOLD_L, 160)
    grad_ellipse(390, 884, 66, 36, GOLD_D, GOLD_L, ly=-0.7)
    for k in (-1, 0, 1):
        capsule(390 + k * 30, 862, 390 + k * 34, 888, 3.2, (150, 92, 34), 170)
    # RAISED front leg (viewer right): the universal 'stop / I swear' paw
    capsule(606, 662, 768, 572, 46, GOLD)
    capsule(596, 648, 754, 560, 28, GOLD_L, 150)
    grad_ellipse(812, 524, 64, 78, GOLD_D, GOLD_L, rot=-0.35, lx=-0.3, ly=-0.5)
    ellipse(812, 548, 30, 26, (146, 84, 66))                            # main pad
    for dx, dy in ((-40, -34), (-14, -48), (14, -48), (40, -34)):
        ellipse(812 + dx, 524 + dy, 13, 16, (164, 98, 76))              # toe pads
    fluff(756, 468, 30, 22, 32, shadow=False)                           # fluff on the raised paw

    # ---- head: the focal point, big and shameless
    # ears first (floppy, darker, one flipped by the blast)
    grad_ellipse(300, 408, 84, 168, EAR_D, EAR_L, rot=0.22, lx=-0.4, ly=-0.4)
    grad_ellipse(672, 396, 80, 158, (132, 72, 26), EAR_L, rot=-0.30, lx=0.35, ly=-0.45)
    polygon([(646, 262), (716, 300), (664, 356)], (206, 134, 62))       # flipped ear tip
    for i in range(14):                                                 # ear fur strokes
        x = 262 + rng.uniform(0, 70); y = 300 + i * 16
        capsule(x, y, x - 8, y + 34, 3.0, (128, 72, 28), 65)
        x = 640 + rng.uniform(0, 64); y = 292 + i * 15
        capsule(x, y, x + 9, y + 32, 3.0, (120, 66, 26), 65)
    grad_ellipse(486, 374, 208, 190, GOLD_D, (252, 206, 128), lx=-0.32, ly=-0.5)
    # cheek fluff tufts
    for cx, cy, sd in ((334, 500, 41), (640, 492, 42)):
        polygon(blob_pts(cx, cy, 40, 52, sd, jag=0.12), (240, 188, 104))
        polygon(blob_pts(cx, cy - 8, 29, 40, sd + 5, jag=0.12), (248, 202, 124))
    # forehead shine + fur strokes
    ellipse(424, 252, 96, 52, (255, 226, 160), 110)
    for i in range(15):
        x = 356 + rng.uniform(0, 260); y = 222 + rng.uniform(0, 44)
        capsule(x, y, x + rng.uniform(-8, 8), y + 20, 2.6, (206, 142, 64), 70)
    # muzzle
    grad_ellipse(486, 478, 118, 84, CREAM_D, (255, 250, 234), ly=-0.55)
    ellipse(486, 446, 52, 34, INK)                                      # nose
    ellipse(468, 434, 17, 10, (255, 255, 255), 220)                     # nose shine
    capsule(486, 476, 486, 498, 4.5, (120, 78, 44))                     # philtrum
    # smug, suppressed, totally-innocent mouth: asymmetric wavy grin
    arc(448, 488, 46, 40, 0.25, 1.62, 6.5, (110, 66, 36))
    arc(528, 482, 50, 44, 1.48, 2.90, 6.5, (110, 66, 36))
    polygon([(504, 524), (536, 518), (532, 542), (508, 544)], (255, 255, 255))  # one tooth
    capsule(504, 524, 536, 518, 3.2, (110, 66, 36))
    ellipse(356, 478, 34, 20, (244, 150, 120), 90)                      # blush
    ellipse(618, 470, 34, 20, (244, 150, 120), 90)
    # eyes: wide, pupils slid sideways toward the wreckage
    for ex in (408, 566):
        ellipse(ex, 368, 41, 47, (255, 253, 248))
        ellipse(ex + 17, 374, 21, 25, (96, 54, 26))
        ellipse(ex + 18, 376, 12, 15, (30, 18, 12))
        ellipse(ex + 11, 362, 7, 7, (255, 255, 255))
        arc(ex, 362, 43, 49, 3.45, 5.95, 6.5, (140, 86, 34))            # upper lid line
    # raised innocent brows, one higher than the other
    arc(408, 306, 52, 30, 3.55, 5.85, 9, (146, 86, 32))
    arc(566, 292, 52, 30, 3.55, 5.85, 9, (146, 86, 32))
    # a single fluff halo tuft perched on top, plus one drifting by the nose
    fluff(486, 176, 62, 36, 51, shadow=False)
    fluff(612, 428, 24, 18, 52, shadow=False)
    fluff(300, 560, 36, 27, 53, shadow=False)                           # stuck to left ear

    # crooked bowtie: dressed for court, your honour
    polygon([(492, 596), (414, 562), (414, 634)], (178, 38, 48))
    polygon([(492, 596), (566, 552), (574, 626)], (196, 46, 56))
    for bx, by in ((446, 584), (448, 614), (536, 576), (540, 606)):
        ellipse(bx, by, 7, 7, (255, 226, 200))
    grad_ellipse(492, 596, 24, 26, (140, 26, 38), (214, 64, 74), ly=-0.6)

    # feathery tail plume curling out beside the right haunch, still wagging
    grad_ellipse(798, 806, 86, 38, GOLD_D, GOLD_L, rot=-0.55, lx=0.4, ly=-0.5)
    for i in range(8):
        x = 748 + i * 13
        capsule(x, 838 - i * 7, x + 22, 812 - i * 8, 3.0, (196, 128, 52), 110)
    # torn fabric scrap draped near the grounded paw (evidence, Exhibit A)
    polygon([(452, 896), (540, 878), (566, 928), (520, 962), (458, 946)], TEAL)
    polygon([(470, 902), (532, 890), (548, 922), (512, 946), (474, 934)], TEAL_L)
    fluff(512, 918, 40, 26, 61)

    # ---- foreground fluff piles framing the scene
    fluff(150, 872, 112, 62, 71)
    fluff(884, 866, 116, 64, 72)
    fluff(96, 968, 126, 54, 73)
    fluff(930, 962, 124, 56, 74)
    fluff(648, 962, 92, 46, 75)
    fluff(330, 970, 84, 42, 76)
    for cx, cy, r, sd in ((238, 790, 40, 81), (812, 776, 44, 82), (560, 820, 30, 83)):
        fluff(cx, cy, r, r * 0.7, sd)

    # little protest sign, foreground left
    capsule(196, 892, 188, 982, 9, (110, 70, 38))
    board = [(38, 800), (372, 776), (386, 898), (52, 924)]
    polygon([(x + 6, y + 10) for x, y in board], (90, 54, 30))
    polygon(board, (150, 98, 54))
    polygon([(54, 816), (358, 794), (370, 882), (66, 906)], (172, 116, 66))
    text("NOT ME!", 76, 822, 54, (255, 244, 214), r=5.0, rot=-0.045)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = r0 + SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6; i1 = r1 + x * 6; j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    prev = bytes(stride)
    for y in range(H):
        row = rgb[y * stride:(y + 1) * stride]
        # Paeth filter, computed in a tight loop
        filt = bytearray(stride)
        for i in range(stride):
            a = row[i - 3] if i >= 3 else 0
            b = prev[i]
            c = prev[i - 3] if i >= 3 else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            filt[i] = (row[i] - pr) & 0xFF
        raw.append(4)
        raw += filt
        prev = row

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    scene()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(data)


if __name__ == "__main__":
    main()
