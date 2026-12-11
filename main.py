#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

Stdlib-only deterministic renderer. Writes a 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (the grader sets that to /output).

Scene: the fridge door has just opened at 3 a.m. and the food's secret
disco party freezes mid-dance -- milk DJ, dancing pizza, a cake slice
with a fresh bite pretending nothing happened, and an egg conga line,
all staring at the viewer. "ACT NATURAL!"
"""
import math
import os
import struct
import zlib

W = H = 1024
S = 2  # supersample factor, box-downsampled for anti-aliasing
CW, CH = W * S, H * S

NAVY = (16, 22, 48)
INK = (24, 28, 58)
CREAM = (224, 246, 252)
CREAM2 = (188, 232, 246)
TEAL = (38, 120, 140)
PINK = (255, 92, 150)
RED = (232, 62, 78)
ORANGE = (255, 140, 40)
YELLOW = (255, 196, 48)
CHEESE = (255, 206, 84)
GREEN = (62, 190, 110)
BLUE = (70, 140, 240)
PURPLE = (150, 96, 230)
WHITE = (255, 255, 255)
BLACK = (28, 28, 40)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _row(self, y, x0, x1, col):
        y = int(y)
        if y < 0 or y >= CH:
            return
        x0 = max(0, int(x0))
        x1 = min(CW - 1, int(x1))
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * S), int((y + h) * S)):
            self._row(yy, x * S, (x + w) * S - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, outline=None, ow=7):
        if outline:
            self.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, outline)
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._row(yy, (cx - dx) * S, (cx + dx) * S, col)

    def circle(self, cx, cy, r, col, outline=None, ow=7):
        self.ellipse(cx, cy, r, r, col, outline, ow)

    def rrect(self, x, y, w, h, r, col, outline=None, ow=7):
        if outline:
            self.rrect(x - ow / 2, y - ow / 2, w + ow, h + ow, r + ow / 2, outline)
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def polygon(self, pts, col, outline=None, ow=7):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._row(yy, xs[i] * S, xs[i + 1] * S, col)
        if outline:
            for i in range(len(pts)):
                self.line(pts[i][0], pts[i][1],
                          pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1],
                          outline, ow)

    def line(self, x1, y1, x2, y2, col, w=7):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S / 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)

    def arc(self, cx, cy, r, a0, a1, col, w=7):
        steps = max(8, int(abs(a1 - a0) * r / 3))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], col, w)
            prev = p


# tiny 5x7 bitmap font, only the glyphs the picture uses
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
}


def text(c, s, x, y, scale, col):
    cx = x
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    c.rrect(cx + gx * scale, y + gy * scale,
                            scale, scale, scale * 0.32, col)
        cx += 6 * scale
    return cx - x


def eyes(c, cx, cy, gap=34, r=21, look=(0, 0), guilty=False):
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        c.ellipse(ex, cy, r * 0.82, r, WHITE, INK, 6)
        px, py = ex + look[0], cy + look[1]
        c.circle(px, py, r * 0.42, INK)
        c.circle(px - r * 0.14, py - r * 0.16, r * 0.15, WHITE)
    if guilty:  # raised, worried brows
        c.line(cx - gap - 18, cy - r - 4, cx - gap + 14, cy - r - 16, INK, 7)
        c.line(cx + gap + 18, cy - r - 4, cx + gap - 14, cy - r - 16, INK, 7)


def mouth_o(c, cx, cy, r=13):
    c.ellipse(cx, cy, r * 0.8, r, (120, 40, 60), INK, 5)
    c.ellipse(cx, cy + r * 0.35, r * 0.45, r * 0.4, PINK)


def blush(c, cx, cy, gap=58):
    for sgn in (-1, 1):
        c.ellipse(cx + sgn * gap, cy, 17, 10, (255, 160, 175))


def party_hat(c, cx, cy, col, tilt=0, h=78):
    c.polygon([(cx - 34 + tilt, cy), (cx + 34 + tilt, cy), (cx + tilt * 2, cy - h)],
              col, INK, 6)
    c.line(cx - 20 + tilt, cy - h // 3, cx + 20 + tilt, cy - h // 3, WHITE, 9)
    c.circle(cx + tilt * 2, cy - h - 4, 13, YELLOW, INK, 5)


def note(c, x, y, col, scale=1.0):
    c.ellipse(x, y, 17 * scale, 12 * scale, col, INK, 5)
    c.line(x + 15 * scale, y - 4 * scale, x + 15 * scale, y - 62 * scale, col, 8 * scale)
    c.polygon([(x + 15 * scale, y - 62 * scale), (x + 44 * scale, y - 50 * scale),
               (x + 44 * scale, y - 28 * scale), (x + 15 * scale, y - 40 * scale)],
              col, INK, 5)


def sparkle(c, x, y, r, col):
    c.polygon([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
               (x + r * 0.28, y + r * 0.28), (x, y + r),
               (x - r * 0.28, y + r * 0.28), (x - r, y),
               (x - r * 0.28, y - r * 0.28)], col)


def draw():
    c = Canvas()
    # dark kitchen around the open fridge
    c.rect(0, 0, W, H, NAVY)
    for i in range(26):  # deterministic stars / dust in the dark
        x = (i * 173 + 41) % W
        y = (i * 271 + 29) % H
        if 90 < x < 934 and 50 < y < 974:
            continue
        c.circle(x, y, 3 + (i % 3), (120, 140, 200))
    # fridge body + glowing interior
    c.rrect(86, 46, 852, 932, 46, TEAL, INK, 8)
    c.rrect(116, 76, 792, 872, 34, CREAM)
    for i in range(9):  # cool gradient bands
        c.rect(116, 76 + i * 97, 792, 97,
               (224 - i * 5, 246 - i * 5, 252 - i * 4))
    c.rrect(116, 76, 792, 872, 34, CREAM)  # repaint base, bands redrawn below
    for i in range(9):
        col = (228 - i * 6, 248 - i * 6, 252 - i * 5)
        # clip bands to interior by drawing inside margins
        c.rect(140, 100 + i * 92, 744, 92, col)
    # side walls shading
    c.rect(116, 76, 26, 872, CREAM2)
    c.rect(882, 76, 26, 872, CREAM2)
    # fridge light
    c.rrect(452, 92, 120, 30, 14, (255, 244, 170), INK, 6)
    for i, dx in enumerate((-260, -130, 0, 130, 260)):
        c.polygon([(512, 122), (512 + dx - 70, 700), (512 + dx + 70, 700)],
                  (255, 250, 200) if i % 2 else (240, 252, 255))

    # disco ball
    c.line(512, 122, 512, 168, INK, 6)
    c.circle(512, 238, 72, (196, 210, 232), INK, 7)
    for dy in (-48, -24, 0, 24, 48):
        half = math.sqrt(max(1, 72 * 72 - dy * dy))
        c.line(512 - half + 4, 238 + dy, 512 + half - 4, 238 + dy, (130, 155, 195), 5)
    for dx in (-48, -24, 0, 24, 48):
        half = math.sqrt(max(1, 72 * 72 - dx * dx))
        c.line(512 + dx, 238 - half + 4, 512 + dx, 238 + half - 4, (130, 155, 195), 5)
    for x, y, col in ((470, 205, PINK), (545, 220, YELLOW), (500, 275, BLUE),
                      (560, 270, GREEN), (455, 255, PURPLE)):
        c.circle(x, y, 11, col)
    for x, y, r in ((392, 190, 26), (640, 175, 30), (610, 320, 22), (405, 330, 20)):
        sparkle(c, x, y, r, YELLOW)

    # clock showing 3:00, top right
    c.circle(806, 196, 66, WHITE, INK, 8)
    for a in range(12):
        ang = a * math.pi / 6
        c.circle(806 + 50 * math.sin(ang), 196 - 50 * math.cos(ang),
                 6 if a % 3 == 0 else 3.5, INK)
    c.line(806, 196, 806, 152, INK, 9)       # minute hand up
    c.line(806, 196, 848, 196, RED, 11)      # hour hand on 3
    c.circle(806, 196, 9, INK)

    # speech bubble: the lookout's warning
    c.polygon([(300, 250), (360, 330), (250, 300)], WHITE, INK, 6)
    c.rrect(140, 128, 272, 132, 34, WHITE, INK, 7)
    text(c, "ACT", 222, 144, 7, INK)
    text(c, "NATURAL!", 176, 204, 5, RED)

    # confetti + music notes
    cols = [PINK, YELLOW, BLUE, GREEN, PURPLE, ORANGE]
    for i in range(46):
        x = 160 + (i * 149 + 37) % 700
        y = 150 + (i * 211 + 53) % 560
        if abs(x - 512) < 95 and y < 330:
            continue
        if x < 430 and y < 280:  # keep the speech bubble clean
            continue
        if (x - 806) ** 2 + (y - 196) ** 2 < 85 ** 2:  # and the clock
            continue
        c.rrect(x, y, 16, 7, 3, cols[i % len(cols)])
    note(c, 668, 430, PURPLE)
    note(c, 330, 452, PINK, 0.85)
    note(c, 880, 520, BLUE, 0.8)

    # shelves
    for sy in (690, 918):
        c.rrect(140, sy, 744, 20, 9, (150, 205, 228), INK, 6)
        c.rect(140, sy + 3, 744, 6, (220, 248, 255))

    # ---- milk carton DJ (left) ----
    mx, my = 268, 690  # standing on shelf
    c.line(mx - 62, my - 150, mx - 108, my - 78, INK, 15)   # arm to deck
    c.line(mx + 62, my - 150, mx + 104, my - 92, INK, 15)
    c.circle(mx - 110, my - 76, 15, WHITE, INK, 5)
    c.circle(mx + 106, my - 90, 15, WHITE, INK, 5)
    c.rrect(mx - 72, my - 252, 144, 252, 16, WHITE, INK, 8)  # carton body
    c.polygon([(mx - 72, my - 252), (mx, my - 322), (mx + 72, my - 252)],
              BLUE, INK, 8)                                   # folded top
    c.line(mx, my - 322, mx, my - 252, INK, 6)
    c.rect(mx - 72, my - 122, 144, 40, BLUE)
    c.circle(mx, my - 102, 17, WHITE)
    eyes(c, mx, my - 196, gap=32, r=20)
    mouth_o(c, mx, my - 148, 12)
    blush(c, mx, my - 158, 54)
    # headphones
    c.arc(mx, my - 238, 86, math.pi * 1.02, math.pi * 1.98, PINK, 16)
    c.rrect(mx - 104, my - 262, 34, 74, 15, PINK, INK, 7)
    c.rrect(mx + 70, my - 262, 34, 74, 15, PINK, INK, 7)
    # DJ table with two vinyl decks
    c.rrect(mx - 128, my - 58, 256, 58, 12, INK)
    for dx in (-62, 62):
        c.ellipse(mx + dx, my - 60, 48, 17, (52, 52, 72), WHITE, 5)
        c.ellipse(mx + dx, my - 60, 15, 6, RED)

    # ---- dancing pizza slice (centre) ----
    px, py = 512, 690
    c.line(px - 78, py - 210, px - 150, py - 300, INK, 15)  # arms up
    c.line(px + 78, py - 210, px + 152, py - 292, INK, 15)
    c.circle(px - 154, py - 304, 16, CHEESE, INK, 5)
    c.circle(px + 156, py - 296, 16, CHEESE, INK, 5)
    c.line(px - 16, py - 72, px - 58, py - 6, INK, 15)      # legs, mid-step
    c.line(px + 18, py - 72, px + 84, py - 46, INK, 15)
    c.line(px + 84, py - 46, px + 98, py - 4, INK, 15)
    c.ellipse(px - 64, py - 2, 24, 11, RED, INK, 5)         # shoes
    c.ellipse(px + 104, py - 2, 24, 11, RED, INK, 5)
    c.polygon([(px - 118, py - 308), (px + 118, py - 308), (px, py - 52)],
              CHEESE, INK, 8)                                # slice
    c.rrect(px - 126, py - 336, 252, 46, 23, (222, 150, 74), INK, 7)  # crust
    for dx, dy in ((-78, -262), (80, -258), (-70, -160), (66, -150), (0, -112)):
        c.circle(px + dx, py + dy, 21, RED, (160, 40, 52), 5)
        c.circle(px + dx - 6, py + dy - 6, 6, (255, 150, 150))
    for dx, dy in ((-88, -214), (88, -200), (6, -104)):
        c.ellipse(px + dx, py + dy, 15, 9, GREEN, INK, 4)   # peppers
    party_hat(c, px - 58, py - 338, PURPLE, tilt=-8)
    eyes(c, px, py - 226, gap=34, r=22)
    mouth_o(c, px, py - 176, 14)
    blush(c, px, py - 186, 62)

    # ---- guilty cake slice (right), bite taken, fork behind its back ----
    kx, ky = 758, 690
    c.line(kx + 84, ky - 150, kx + 132, ky - 84, (150, 165, 190), 11)  # fork handle
    for i in range(3):
        c.line(kx + 124 + i * 10, ky - 82, kx + 118 + i * 10, ky - 118,
               (150, 165, 190), 7)
    c.line(kx - 66, ky - 140, kx - 118, ky - 196, INK, 14)  # waving "not me" arm
    c.circle(kx - 122, ky - 200, 15, (255, 205, 220), INK, 5)
    c.line(kx - 30, ky - 40, kx - 38, ky - 4, INK, 14)
    c.line(kx + 34, ky - 40, kx + 46, ky - 4, INK, 14)
    c.ellipse(kx - 44, ky - 2, 22, 10, PURPLE, INK, 5)
    c.ellipse(kx + 52, ky - 2, 22, 10, PURPLE, INK, 5)
    # layered wedge
    c.polygon([(kx - 92, ky - 268), (kx + 92, ky - 268), (kx + 92, ky - 40),
               (kx - 92, ky - 40)], (255, 205, 220), INK, 8)
    c.rect(kx - 92, ky - 196, 184, 34, (255, 244, 214))
    c.rect(kx - 92, ky - 120, 184, 34, (150, 92, 60))
    c.polygon([(kx - 92, ky - 268), (kx + 92, ky - 268), (kx + 92, ky - 228),
               (kx - 92, ky - 228)], PINK)
    for dx in (-70, -34, 4, 42, 76):  # icing drips
        c.ellipse(kx + dx, ky - 226, 15, 20, PINK)
    # the bite: scallops cut from the top-right corner
    for dx, dy, r in ((94, -246, 26), (96, -208, 22), (72, -268, 20)):
        c.circle(kx + dx, ky + dy, r, (210, 230, 237))
        c.arc(kx + dx, ky + dy, r, math.pi * 0.55, math.pi * 1.45, INK, 6)
    eyes(c, kx - 6, ky - 176, gap=32, r=20, look=(9, 3), guilty=True)
    c.arc(kx - 6, ky - 118, 16, math.pi * 1.15, math.pi * 1.85, INK, 7)  # wobbly mouth
    for dx, dy in ((-30, -128), (-14, -120), (16, -126)):  # crumbs on its face
        c.circle(kx + dx, ky + dy, 5, (222, 170, 100), INK, 3)
    blush(c, kx - 6, ky - 138, 56)

    # ---- bottom shelf: egg conga line + carrot ----
    # carrot lying down, sunglasses, caught mid-slide
    cx0, cy0 = 252, 868
    c.polygon([(cx0 - 104, cy0 - 44), (cx0 + 118, cy0 + 22), (cx0 - 92, cy0 + 40)],
              ORANGE, INK, 7)
    for dx in (-56, -18, 22):
        c.line(cx0 + dx, cy0 - 14 + dx // 4, cx0 + dx + 8, cy0 + 12 + dx // 4,
                (205, 100, 30), 6)
    for a in (-0.7, -0.25, 0.2):  # green top
        c.line(cx0 - 92, cy0 - 6, cx0 - 92 + 52 * math.sin(a) - 30,
               cy0 - 6 - 52 * math.cos(a), GREEN, 11)
    c.rrect(cx0 - 78, cy0 - 26, 62, 26, 12, BLACK)          # sunglasses
    c.line(cx0 - 78, cy0 - 16, cx0 - 96, cy0 - 22, BLACK, 7)
    mouth_o(c, cx0 - 34, cy0 + 16, 9)

    egg_cols = [PINK, BLUE, GREEN, PURPLE]
    for i in range(4):
        ex = 452 + i * 118
        ey = 918
        bob = -14 if i % 2 else 0
        c.line(ex - 40, ey - 96 + bob, ex - 76, ey - 66 + bob, INK, 11)  # linked arms
        c.line(ex + 40, ey - 96 + bob, ex + 76, ey - 122 + bob, INK, 11)
        c.ellipse(ex, ey - 66 + bob, 50, 60, WHITE, INK, 7)
        party_hat(c, ex, ey - 118 + bob, egg_cols[i], tilt=6 if i % 2 else -6, h=52)
        eyes(c, ex, ey - 80 + bob, gap=20, r=14)
        mouth_o(c, ex, ey - 48 + bob, 9)
        blush(c, ex, ey - 56 + bob, 36)

    # door-open light spill from the viewer's side + floor shadow
    c.polygon([(116, 948), (908, 948), (1024, 1024), (0, 1024)], (30, 38, 78))
    c.polygon([(300, 948), (724, 948), (860, 1024), (164, 1024)], (70, 84, 130))

    return c


def downsample(c):
    out = bytearray(W * H * 3)
    px = c.px
    for y in range(H):
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3] + 2) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4] + 2) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5] + 2) >> 2
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if not os.path.isdir(out_dir):
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    data = png_bytes(downsample(draw()))
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    print(path, len(data))


if __name__ == "__main__":
    main()
