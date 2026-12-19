#!/usr/bin/env python3
"""Retro-futuristic mission patch for an autonomous night-shift operator.

Pure-stdlib rasterizer: shapes are scanline-filled at 2x supersampling,
lettering comes from a hand-drawn 5x7 bitmap font, and the PNG is encoded
with zlib/struct. Writes /output/entry.png (1024x1024).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
PW, PH = W * SS, H * SS
buf = bytearray(PW * PH * 3)
clip = None            # optional (cx, cy, r) circular clip, output coords

# palette: midnight navy, screen-print cream, signal orange, brass, teal
INK = (10, 16, 38)
NAVY = (16, 27, 64)
NAVY2 = (24, 40, 92)
CREAM = (246, 233, 200)
PAPER = (255, 248, 226)
ORANGE = (244, 114, 32)
EMBER = (214, 64, 36)
GOLD = (250, 184, 64)
TEAL = (46, 196, 182)
SKY = (120, 200, 240)


def _span(y, x0, x1, col):
    """Fill one supersampled scanline span (output coords in, pixels out)."""
    if clip is not None:
        cx, cy, r = clip
        dy = y - cy
        if abs(dy) >= r:
            return
        half = math.sqrt(r * r - dy * dy)
        x0 = max(x0, cx - half)
        x1 = min(x1, cx + half)
    py = int(y * SS)
    if py < 0 or py >= PH or x1 <= x0:
        return
    a = max(0, int(x0 * SS))
    b = min(PW, int(x1 * SS))
    if b <= a:
        return
    row = py * PW * 3
    buf[row + a * 3: row + b * 3] = bytes(col) * (b - a)


def fill_rect(x0, y0, x1, y1, col):
    y = y0
    while y < y1:
        _span(y + 0.25 / SS, x0, x1, col)
        y += 1.0 / SS


def fill_circle(cx, cy, r, col):
    y = cy - r
    while y < cy + r:
        dy = y + 0.25 / SS - cy
        if abs(dy) < r:
            half = math.sqrt(r * r - dy * dy)
            _span(y + 0.25 / SS, cx - half, cx + half, col)
        y += 1.0 / SS


def fill_ellipse(cx, cy, rx, ry, col):
    y = cy - ry
    while y < cy + ry:
        dy = (y + 0.25 / SS - cy) / ry
        if abs(dy) < 1:
            half = rx * math.sqrt(1 - dy * dy)
            _span(y + 0.25 / SS, cx - half, cx + half, col)
        y += 1.0 / SS


def fill_poly(pts, col):
    ys = [p[1] for p in pts]
    y = min(ys)
    n = len(pts)
    while y < max(ys):
        yc = y + 0.25 / SS
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yc, xs[i], xs[i + 1], col)
        y += 1.0 / SS


def thick_line(x1, y1, x2, y2, w, col):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS))
    for i in range(steps + 1):
        t = i / steps
        fill_circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)


def arc(cx, cy, r, a0, a1, w, col):
    steps = max(8, int(abs(a1 - a0) * r * SS / 2))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev:
            thick_line(prev[0], prev[1], p[0], p[1], w, col)
        prev = p


def rrect(x0, y0, x1, y1, r, col):
    fill_rect(x0 + r, y0, x1 - r, y1, col)
    fill_rect(x0, y0 + r, x1, y1 - r, col)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        fill_circle(cx, cy, r, col)


def star(cx, cy, r, col, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    fill_poly(pts, col)


def sparkle(cx, cy, r, col):
    fill_poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
               (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
               (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
               (cx - r * 0.22, cy - r * 0.22)], col)


# ---- hand-drawn 5x7 bitmap font (rows top to bottom, '#' = ink) ----
FONT = {
    'A': ".###./#...#/#...#/#####/#...#/#...#/#...#",
    'B': "####./#...#/#...#/####./#...#/#...#/####.",
    'C': ".####/#..../#..../#..../#..../#..../.####",
    'D': "###../#..#./#...#/#...#/#...#/#..#./###..",
    'E': "#####/#..../#..../####./#..../#..../#####",
    'F': "#####/#..../#..../####./#..../#..../#....",
    'G': ".####/#..../#..../#.###/#...#/#...#/.###.",
    'H': "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    'I': "#####/..#../..#../..#../..#../..#../#####",
    'J': "..###/...#./...#./...#./...#./#..#./.##..",
    'K': "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    'L': "#..../#..../#..../#..../#..../#..../#####",
    'M': "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    'N': "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    'O': ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    'P': "####./#...#/#...#/####./#..../#..../#....",
    'Q': ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    'R': "####./#...#/#...#/####./#.#../#..#./#...#",
    'S': ".####/#..../#..../.###./....#/....#/####.",
    'T': "#####/..#../..#../..#../..#../..#../..#..",
    'U': "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    'V': "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    'W': "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    'X': "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    'Y': "#...#/#...#/.#.#./..#../..#../..#../..#..",
    'Z': "#####/....#/...#./..#../.#.../#..../#####",
    '0': ".###./#..##/#.#.#/##..#/#...#/#...#/.###.",
    '1': "..#../.##../..#../..#../..#../..#../#####",
    '2': ".###./#...#/....#/...#./..#../.#.../#####",
    '3': "####./....#/....#/.###./....#/....#/####.",
    '4': "...#./..##./.#.#./#..#./#####/...#./...#.",
    '5': "#####/#..../####./....#/....#/#...#/.###.",
    '6': ".###./#..../#..../####./#...#/#...#/.###.",
    '7': "#####/....#/...#./..#../..#../..#../..#..",
    '8': ".###./#...#/#...#/.###./#...#/#...#/.###.",
    '9': ".###./#...#/#...#/.####/....#/....#/.###.",
    ':': "...../..#../..#../...../..#../..#../.....",
    '-': "...../...../...../#####/...../...../.....",
    '.': "...../...../...../...../...../.##../.##..",
    ' ': "...../...../...../...../...../...../.....",
}


def glyph_cells(ch):
    rows = FONT[ch].split('/')
    return [(x, y) for y, row in enumerate(rows)
            for x, c in enumerate(row) if c == '#']


def draw_text(text, cx, cy, px, col, tracking=1.6):
    """Centred straight text; px = size of one font pixel."""
    w = len(text) * (5 + tracking) * px - tracking * px
    x = cx - w / 2
    for ch in text:
        for gx, gy in glyph_cells(ch):
            fill_rect(x + gx * px, cy - 3.5 * px + gy * px,
                      x + (gx + 1) * px, cy - 3.5 * px + (gy + 1) * px, col)
        x += (5 + tracking) * px
    return w


def draw_arc_text(text, cx, cy, radius, px, col, flip=False, tracking=2.2):
    """Text along a circular arc; flip=True reads along the bottom."""
    step = (5 + tracking) * px / radius
    total = step * (len(text) - 1)
    for i, ch in enumerate(text):
        ang = (-math.pi / 2 - total / 2 + i * step) if not flip else \
              (math.pi / 2 + total / 2 - i * step)
        for gx, gy in glyph_cells(ch):
            # local glyph coords, origin at glyph centre, y down
            lx = (gx - 2) * px
            ly = (gy - 3) * px
            if flip:
                lx, ly = -lx, -ly
            # rotate so glyph 'up' points away from patch centre
            ca, sa = math.cos(ang), math.sin(ang)
            # radial dir (ca, sa); tangent dir (-sa, ca)
            px_c = cx + (radius - ly) * ca + lx * (-sa)
            py_c = cy + (radius - ly) * sa + lx * ca
            s = px * 0.52
            corners = []
            for dx, dy in ((-s, -s), (s, -s), (s, s), (-s, s)):
                corners.append((px_c + dx * (-sa) - dy * ca,
                                py_c + dx * ca - dy * sa))
            fill_poly(corners, col)


def main():
    global clip
    cx = cy = 512

    # backdrop: deep space with a soft vignette of concentric tones
    fill_rect(0, 0, W, H, INK)
    for r, col in ((760, (13, 20, 48)), (620, (15, 24, 58))):
        fill_circle(cx, cy, r, col)

    # ---- patch body ----
    fill_circle(cx, cy, 478, EMBER)          # outer merrowed edge
    fill_circle(cx, cy, 462, CREAM)
    # stitching: dashed ring
    for i in range(72):
        a = i * 2 * math.pi / 72
        if i % 2 == 0:
            arc(cx, cy, 449, a, a + 0.045, 6, EMBER)
    fill_circle(cx, cy, 402, NAVY)

    clip = (cx, cy, 402)
    # sky gradient bands (screen-print steps)
    for i, col in enumerate(((38, 66, 128), (30, 52, 112), NAVY2, NAVY,
                             (13, 22, 56), (11, 18, 48))):
        fill_rect(cx - 402, cy - 402 + i * 134, cx + 402,
                  cy - 268 + i * 134, col)

    # stars
    stars = [(210, 250, 9), (300, 180, 6), (760, 210, 8), (830, 330, 6),
             (170, 420, 6), (860, 470, 7), (660, 150, 5), (400, 140, 5),
             (250, 640, 5), (800, 640, 6)]
    for sx, sy, sr in stars:
        sparkle(sx, sy, sr * 2.2, PAPER)
    for sx, sy in ((350, 300), (700, 320), (560, 180), (240, 540),
                   (790, 540), (450, 230), (620, 260)):
        fill_circle(sx, sy, 4, SKY)

    # retro striped sun/moon disc behind the operator
    sun_cx, sun_cy, sun_r = cx, 508, 254
    bands = [GOLD, (250, 164, 52), ORANGE, (238, 92, 36), EMBER]
    for i, col in enumerate(bands):
        y0 = sun_cy - sun_r + i * (2 * sun_r / len(bands))
        y1 = y0 + 2 * sun_r / len(bands)
        # horizontal slice of the disc, with a print-gap near the bottom
        gap = 0 if i < 2 else (i - 1) * 7
        yy = y0 + gap
        while yy < y1:
            dy = yy + 0.25 / SS - sun_cy
            if abs(dy) < sun_r:
                half = math.sqrt(sun_r ** 2 - dy ** 2)
                _span(yy + 0.25 / SS, sun_cx - half, sun_cx + half, col)
            yy += 1.0 / SS

    # orbit swoosh crossing the disc
    arc(cx, 532, 332, math.radians(198), math.radians(342), 12, TEAL)
    arc(cx, 532, 332, math.radians(18), math.radians(78), 12, TEAL)
    star(cx + 332 * math.cos(math.radians(30)),
         532 + 332 * math.sin(math.radians(30)), 24, PAPER)
    fill_circle(cx - 330, 470, 17, PAPER)    # little moon
    fill_circle(cx - 322, 462, 14, NAVY2)

    # ---- the operator: robot head with headset ----
    hx, hy = cx, 512
    # neck + collar / flight suit shoulders
    fill_poly([(hx - 190, 830), (hx - 150, 712), (hx + 150, 712),
               (hx + 190, 830)], TEAL)
    fill_poly([(hx - 190, 830), (hx - 150, 712), (hx - 60, 712),
               (hx - 80, 830)], (32, 158, 148))
    fill_poly([(hx - 62, 712), (hx + 62, 712), (hx + 34, 792),
               (hx - 34, 792)], NAVY)                       # chest panel
    fill_circle(hx, 742, 13, GOLD)
    fill_circle(hx - 34, 768, 8, ORANGE)
    fill_circle(hx + 34, 768, 8, SKY)
    rrect(hx - 52, 664, hx + 52, 724, 16, (196, 178, 148))  # neck

    # head shell with a bold ink outline so it pops off the sun disc
    rrect(hx - 178, hy - 206, hx + 178, hy + 188, 98, INK)
    rrect(hx - 168, hy - 196, hx + 168, hy + 178, 92, CREAM)
    # cheek vents
    for vx in (hx - 138, hx + 124):
        for k in range(3):
            thick_line(vx, hy + 96 + k * 22, vx + 14, hy + 96 + k * 22, 7,
                       (196, 178, 148))
    # visor
    rrect(hx - 128, hy - 118, hx + 128, hy + 66, 58, INK)
    # glass shine across the visor
    fill_poly([(hx - 104, hy + 52), (hx - 30, hy - 112), (hx + 26, hy - 112),
               (hx - 48, hy + 52)], (30, 48, 96))
    # eyes: two bright awake dots with lids
    for ex in (hx - 58, hx + 58):
        fill_circle(ex, hy - 26, 27, TEAL)
        fill_circle(ex, hy - 26, 15, PAPER)
        fill_circle(ex + 6, hy - 34, 6, INK)
    # calm mouth line + cheek lights
    arc(hx, hy + 6, 34, math.radians(25), math.radians(155), 9, GOLD)
    fill_circle(hx - 96, hy + 34, 10, ORANGE)
    fill_circle(hx + 96, hy + 34, 10, ORANGE)
    # forehead lamp
    fill_circle(hx, hy - 158, 17, GOLD)
    fill_circle(hx, hy - 158, 9, PAPER)
    # ear caps
    for ex in (hx - 178, hx + 178):
        fill_circle(ex, hy + 6, 34, EMBER)
        fill_circle(ex, hy + 6, 20, GOLD)
        fill_circle(ex, hy + 6, 9, INK)

    # headset band + boom mic
    arc(hx, hy - 6, 196, math.radians(180), math.radians(360), 20, EMBER)
    thick_line(hx + 178, hy + 22, hx + 128, hy + 108, 13, EMBER)
    fill_circle(hx + 118, hy + 114, 17, INK)
    fill_circle(hx + 118, hy + 114, 8, GOLD)
    # antenna with star tip
    thick_line(hx - 96, hy - 178, hx - 140, hy - 268, 11, CREAM)
    star(hx - 146, hy - 282, 30, GOLD)

    clip = None
    # inner ring line
    arc(cx, cy, 402, 0, 2 * math.pi, 6, CREAM)

    # ---- lettering on the cream ring ----
    draw_arc_text("NIGHT SHIFT", cx, cy, 431, 8.4, INK)
    draw_arc_text("OPERATOR", cx, cy, 431, 8.4, EMBER, flip=True)
    star(cx - 431, cy, 20, EMBER)
    star(cx + 431, cy, 20, EMBER)

    # small banner under the emblem
    rrect(cx - 244, 796, cx + 244, 856, 30, GOLD)
    rrect(cx - 236, 804, cx + 236, 848, 24, INK)
    draw_text("ALWAYS AWAKE 03:00", cx, 826, 4.2, GOLD, tracking=1.0)

    write_png("/output/entry.png")


def write_png(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * PW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    print(path, len(png), "bytes")


if __name__ == "__main__":
    main()
