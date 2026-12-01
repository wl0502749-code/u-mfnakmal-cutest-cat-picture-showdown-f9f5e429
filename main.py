#!/usr/bin/env python3
"""Cutest Cat Picture Showdown - entry.

Draws "Mochi", a tiny ginger kitten caught mid-yawn while tucked into her
favourite cardboard box in a sunbeam, as a 1024x1024 PNG using only the
Python standard library. No network, no files besides this one, no
randomness beyond a fixed seed: the same bytes come out every run.

Writes /output/entry.png (PNG, 1024x1024, under the 1 MiB gate).
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
OUT = "/output/entry.png"
SEED = 20261201

# ---------------------------------------------------------------- palette
WALL_TOP = (251, 238, 220)
WALL_BOT = (246, 223, 190)
FLOOR_TOP = (231, 193, 147)
FLOOR_BOT = (211, 166, 102)
FLOOR_LINE = (192, 138, 82)
KRAFT = (201, 154, 94)
KRAFT_DARK = (168, 123, 66)
KRAFT_LIGHT = (217, 180, 126)
BOX_INNER = (138, 90, 46)
TAPE = (185, 138, 82)
FUR = (242, 169, 80)
FUR_DARK = (222, 138, 46)
FUR_LIGHT = (253, 214, 150)
CREAM = (253, 246, 234)
PINK_INNER = (246, 168, 160)
PINK_NOSE = (232, 122, 122)
PINK_BOW = (232, 122, 138)
AMBER = (232, 154, 46)
AMBER_LIGHT = (242, 188, 98)
DARK = (46, 28, 16)
MOUTH_DARK = (110, 47, 36)
TONGUE = (240, 145, 140)
BLUSH = (242, 160, 160)
WHISKER = (255, 248, 236)
YARN = (232, 106, 90)
YARN_DARK = (194, 74, 62)
CAPTION = (110, 84, 52)
HEART = (232, 122, 138)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def blend(base, over, alpha):
    return tuple(int(round(base[i] + (over[i] - base[i]) * alpha)) for i in range(3))


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(H)]

    # -- low level ------------------------------------------------------
    def px(self, x, y, rgb, alpha=1.0):
        if 0 <= x < W and 0 <= y < H:
            row = self.rows[y]
            i = x * 3
            if alpha >= 0.999:
                row[i], row[i + 1], row[i + 2] = rgb
            else:
                row[i] = int(round(row[i] + (rgb[0] - row[i]) * alpha))
                row[i + 1] = int(round(row[i + 1] + (rgb[1] - row[i + 1]) * alpha))
                row[i + 2] = int(round(row[i + 2] + (rgb[2] - row[i + 2]) * alpha))

    def hspan(self, y, x0, x1, rgb, alpha=1.0, base=None):
        """Fill row y from x0 to x1 (inclusive floats) with rgb.

        base: optional callable(y) -> rgb of what lies underneath, used to
        pre-blend an alpha fill with one C-level slice assignment per row.
        With no base, alpha<1 blends pixel by pixel (slower, exact).
        Edge pixels get analytic coverage for smooth outlines.
        """
        if y < 0 or y >= H or x1 < 0 or x0 >= W:
            return
        row = self.rows[y]
        fx0, fx1 = max(float(x0), 0.0), min(float(x1), float(W - 1))
        if fx1 < fx0:
            return
        ix0, ix1 = int(math.floor(fx0)), int(math.floor(fx1))
        if alpha >= 0.999 and base is None:
            if ix1 > ix0:
                if ix1 - ix0 - 1 > 0:
                    row[(ix0 + 1) * 3:ix1 * 3] = bytes(rgb) * (ix1 - ix0 - 1)
                self.px(ix0, y, rgb, ix0 + 1 - fx0)
                self.px(ix1, y, rgb, fx1 - ix1)
            else:
                self.px(ix0, y, rgb, fx1 - fx0)
            return
        if base is not None:
            col = blend(base(y), rgb, alpha)
            if ix1 > ix0:
                if ix1 - ix0 - 1 > 0:
                    row[(ix0 + 1) * 3:ix1 * 3] = bytes(col) * (ix1 - ix0 - 1)
                self.px(ix0, y, blend(base(y), rgb, alpha * (ix0 + 1 - fx0)), 1.0)
                self.px(ix1, y, blend(base(y), rgb, alpha * (fx1 - ix1)), 1.0)
                return
            # single-pixel span
            self.px(ix0, y, blend(base(y), rgb, alpha * (fx1 - fx0)), 1.0)
            return
        # no base: per-pixel blend
        for x in range(ix0, ix1 + 1):
            cov = 1.0
            if x == ix0:
                cov = min(1.0, ix0 + 1 - fx0)
            if x == ix1:
                cov = min(cov, fx1 - ix1)
            if cov > 0:
                self.px(x, y, rgb, alpha * cov)

    # -- shapes ---------------------------------------------------------
    def ellipse(self, cx, cy, rx, ry, rgb, alpha=1.0, base=None):
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(H - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            hw = rx * math.sqrt(1.0 - dy * dy)
            self.hspan(y, cx - hw, cx + hw, rgb, alpha, base)

    def circle(self, cx, cy, r, rgb, alpha=1.0, base=None):
        self.ellipse(cx, cy, r, r, rgb, alpha, base)

    def poly(self, pts, rgb, alpha=1.0, base=None):
        """Scanline polygon fill (pts: list of (x, y))."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(H - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.hspan(y, xs[k], xs[k + 1], rgb, alpha, base)

    def rrect(self, x0, y0, x1, y1, r, rgb, alpha=1.0, base=None):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                          (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for k in range(9):
                a = math.radians(a0 + k * 11.25)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, rgb, alpha, base)

    def stroke(self, pts, width, rgb, alpha=1.0, base=None):
        """Polyline with round joins/caps, drawn as quads + joint circles."""
        r = width / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            L = math.hypot(dx, dy)
            if L == 0:
                continue
            nx, ny = -dy / L * r, dx / L * r
            self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                       (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
                      rgb, alpha, base)
        for (x, y) in pts:
            self.circle(x, y, r, rgb, alpha, base)

# ------------------------------------------------------------------ font
# Tiny 5x7 bitmap font, only the glyphs the caption needs.
FONT = {
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "o": (".....", ".###.", "#...#", "#...#", "#...#", "#...#", ".###."),
    "c": (".....", ".####", "#....", "#....", "#....", "#....", ".####"),
    "h": ("#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "i": (".....", "..#..", ".....", ".##..", "..#..", "..#..", ".###."),
    ",": (".....", ".....", ".....", ".....", ".##..", ".##..", ".#..."),
    "m": (".....", ".....", "##.##", "#.#.#", "#.#.#", "#...#", "#...#"),
    "d": ("....#", "....#", ".####", "#...#", "#...#", "#...#", ".###."),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "y": (".....", ".....", "#...#", "#...#", ".###.", "...#.", ".##.."),
    "a": (".....", ".###.", "#...#", "#...#", ".####", "....#", ".###."),
    "w": (".....", ".....", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "n": (".....", ".....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "f": ("..##.", ".#..#", ".#...", "####.", ".#...", ".#...", ".#..."),
    "r": (".....", ".....", "#.##.", "##..#", "#....", "#....", "#...."),
    "t": (".#...", ".#...", "####.", ".#...", ".#...", ".#...", "..##."),
    "e": (".....", ".###.", "#...#", "#####", "#....", "#...#", ".###."),
    "b": ("#....", "#....", "####.", "#...#", "#...#", "#...#", "####."),
    "x": (".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"),
    "v": (".....", ".....", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "u": (".....", ".....", "#...#", "#...#", "#...#", "#...#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def draw_text(cv, text, cx, y, scale, rgb):
    adv = 6 * scale
    x = cx - (len(text) * adv - scale) // 2
    for ch in text:
        g = FONT.get(ch, FONT[" "])
        for r, line in enumerate(g):
            for c, bit in enumerate(line):
                if bit == "#":
                    for dy in range(scale):
                        cv.hspan(y + r * scale + dy,
                                 x + c * scale, x + (c + 1) * scale - 1, rgb)
        x += adv


# ------------------------------------------------------------------ scene
def wall_at(y):
    return lerp(WALL_TOP, WALL_BOT, min(max(y / 760.0, 0.0), 1.0))


def floor_at(y):
    return lerp(FLOOR_TOP, FLOOR_BOT, min(max((y - 760) / 264.0, 0.0), 1.0))


def background(cv):
    for y in range(0, 760):
        cv.rows[y] = bytearray(bytes(wall_at(y)) * W)
    for y in range(760, H):
        cv.rows[y] = bytearray(bytes(floor_at(y)) * W)
    # sun glow, top right
    cv.ellipse(830, 150, 300, 240, (255, 243, 207), 0.45, base=wall_at)
    cv.ellipse(830, 150, 160, 130, (255, 248, 224), 0.30, base=wall_at)
    # diagonal sunbeam
    cv.poly([(0, 0), (340, 0), (120, 760), (0, 760)],
            (255, 250, 225), 0.07, base=wall_at)
    # soft bokeh
    for (x, y, r, a) in ((150, 180, 70, 0.12), (880, 420, 46, 0.10),
                         (120, 520, 40, 0.10), (920, 120, 60, 0.12),
                         (700, 90, 34, 0.10), (240, 330, 28, 0.08)):
        cv.circle(x, y, r, (255, 246, 220), a, base=wall_at)
    # floor plank lines
    for y in (830, 910, 990):
        cv.hspan(y, 0, W - 1, FLOOR_LINE, 0.22, base=floor_at)
        cv.hspan(y + 1, 0, W - 1, FLOOR_LINE, 0.12, base=floor_at)


def rug(cv):
    cv.ellipse(512, 905, 450, 105, (246, 227, 194), 1.0)
    cv.ellipse(512, 905, 400, 88, (239, 211, 168), 1.0)
    cv.ellipse(512, 905, 330, 70, (249, 234, 208), 1.0)


def box_back(cv):
    # open flaps, small and tucked against the box top corners
    cv.poly([(302, 690), (262, 646), (284, 632), (318, 670)], KRAFT_DARK)
    cv.poly([(722, 690), (762, 646), (740, 632), (706, 670)], KRAFT_DARK)
    # dark opening of the box, a soft ellipse behind the kitten
    cv.ellipse(512, 692, 150, 24, BOX_INNER)
    # soft shadow on the rug, under the box (per-pixel blend: base unknown)
    cv.ellipse(512, 955, 260, 26, (122, 82, 48), 0.18)


def box_front(cv):
    # front face: outline, then face
    cv.rrect(296, 688, 728, 952, 16, KRAFT_DARK)
    cv.rrect(300, 692, 724, 948, 14, KRAFT)
    cv.hspan(700, 302, 722, KRAFT_LIGHT, 0.8, base=lambda y: KRAFT)
    cv.hspan(701, 302, 722, KRAFT_LIGHT, 0.5, base=lambda y: KRAFT)
    # packing tape down the middle
    for y in range(692, 949):
        cv.rows[y][498 * 3:526 * 3] = bytes(blend(KRAFT, TAPE, 0.6)) * 28
    # little heart on the front
    cv.circle(500, 872, 14, HEART)
    cv.circle(524, 872, 14, HEART)
    cv.poly([(488, 878), (536, 878), (512, 908)], HEART)


def kitten(cv):
    # chest peeking above the box rim
    cv.ellipse(512, 762, 135, 120, CREAM)
    # ears (behind the head)
    cv.poly([(330, 420), (352, 300), (452, 380)], FUR_DARK)
    cv.poly([(694, 420), (672, 300), (572, 380)], FUR_DARK)
    cv.poly([(352, 392), (362, 322), (428, 372)], PINK_INNER)
    cv.poly([(672, 392), (662, 322), (596, 372)], PINK_INNER)
    # head
    cv.ellipse(512, 520, 205, 180, FUR)
    # cheek fluff tufts
    cv.poly([(312, 560), (284, 596), (330, 602)], FUR)
    cv.poly([(712, 560), (740, 596), (694, 602)], FUR)
    # forehead tabby stripes
    for pts in ([(470, 352), (478, 402)], [(512, 340), (512, 396)],
                [(554, 352), (546, 402)]):
        cv.stroke(pts, 15, FUR_DARK, 0.75, base=lambda y: FUR)
    # cheek stripes
    cv.stroke([(340, 520), (368, 528)], 10, FUR_DARK, 0.55, base=lambda y: FUR)
    cv.stroke([(684, 520), (656, 528)], 10, FUR_DARK, 0.55, base=lambda y: FUR)
    # blush
    cv.ellipse(392, 585, 30, 18, BLUSH, 0.35, base=lambda y: FUR)
    cv.ellipse(632, 585, 30, 18, BLUSH, 0.35, base=lambda y: FUR)
    # eyes: outline, amber iris, light, slit pupil, highlights, lid line
    for cx in (438, 586):
        cv.circle(cx, 505, 40, (90, 58, 34))
        cv.circle(cx, 505, 36, AMBER)
        cv.ellipse(cx, 497, 26, 24, AMBER_LIGHT, 0.8, base=lambda y: AMBER)
        cv.ellipse(cx, 505, 9, 20, DARK)
        cv.circle(cx - 12, 491, 10, (255, 255, 255), 0.95)
        cv.circle(cx + 12, 517, 4, (255, 255, 255), 0.7)
        arc = []
        for k in range(13):
            a = math.radians(195 + k * 12.5)
            arc.append((cx + 40 * math.cos(a), 505 + 40 * math.sin(a)))
        cv.stroke(arc, 5, (90, 58, 34), 0.85)
    # nose + yawning mouth
    cv.poly([(496, 592), (528, 592), (512, 612)], PINK_NOSE)
    cv.stroke([(512, 612), (512, 622)], 3, (90, 58, 34), 0.8)
    cv.ellipse(512, 648, 24, 30, MOUTH_DARK)
    cv.ellipse(512, 662, 15, 12, TONGUE)
    # whiskers (kept short so they stay on the face, clear of the flaps)
    for pts in ([(376, 565), (312, 554), (262, 550)],
                [(376, 590), (308, 590), (258, 592)],
                [(376, 615), (314, 626), (266, 636)]):
        cv.stroke(pts, 3, WHISKER, 0.9)
    for pts in ([(648, 565), (712, 554), (762, 550)],
                [(648, 590), (716, 590), (766, 592)],
                [(648, 615), (710, 626), (758, 636)]):
        cv.stroke(pts, 3, WHISKER, 0.9)
    # little pink bow on the right ear
    cv.poly([(640, 396), (668, 378), (668, 414)], PINK_BOW)
    cv.poly([(668, 396), (696, 378), (696, 414)], PINK_BOW)
    cv.circle(668, 396, 8, (210, 100, 118))


def paws(cv):
    # paws draped over the box rim (drawn after the front face)
    for cx in (428, 596):
        cv.ellipse(cx, 700, 46, 30, CREAM)
        for dx in (-14, 0, 14):
            cv.stroke([(cx + dx, 706), (cx + dx, 722)], 3, (200, 170, 135), 0.6)


def yarn(cv):
    cv.circle(838, 872, 58, YARN)
    # wound strands, drawn as arcs across the ball (not just at its rim)
    for (rad, a0, a1) in ((42, 200, 340), (42, 20, 160), (26, 110, 250),
                          (26, 290, 60)):
        arc = []
        for k in range(15):
            a = math.radians(a0 + (a1 - a0) * k / 14.0)
            arc.append((838 + rad * math.cos(a), 872 + rad * math.sin(a)))
        cv.stroke(arc, 6, YARN_DARK, 0.85)
    cv.ellipse(820, 850, 18, 12, (255, 255, 255), 0.35, base=lambda y: YARN)
    # loose strand curling toward the box
    cv.stroke([(800, 910), (770, 930), (742, 938), (724, 934)], 4,
              YARN_DARK, 0.85)


def grain(cv, rng):
    for _ in range(2200):
        x = rng.randrange(W)
        y = rng.randrange(H)
        light = rng.random() < 0.5
        cv.px(x, y, (255, 250, 235) if light else (120, 85, 50),
              0.05 if light else 0.04)


# -------------------------------------------------------------------- png
def write_png(path, rows):
    raw = b"".join(b"\x00" + bytes(row) for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rng = random.Random(SEED)
    cv = Canvas()
    background(cv)
    rug(cv)
    box_back(cv)     # flaps, inside, shadow
    kitten(cv)       # chest, head, face (front face will tuck its bottom in)
    box_front(cv)    # front face over the kitten's lower body
    paws(cv)         # paws drape over the rim last
    yarn(cv)
    grain(cv, rng)
    draw_text(cv, "Mochi, mid-yawn in her favourite box", 512, 978, 2, CAPTION)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    size = write_png(OUT, cv.rows)
    print(f"wrote {OUT}: {W}x{H} PNG, {size} bytes")


if __name__ == "__main__":
    main()
