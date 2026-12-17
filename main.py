"""A tiny earnest kitchen robot, dusted in flour, proudly holding up a
hilariously lopsided sourdough loaf.

Pure-stdlib rasterizer: shapes are scanline-filled on a 2048x2048
supersampled canvas (design space 1024x1024), box-downsampled for
anti-aliasing, and written as a PNG with zlib. No Pillow needed.
"""

import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = 1024 * S          # canvas edge in device pixels
px = bytearray(W * W * 3)


def _span(y, x0, x1, color):
    if y < 0 or y >= W:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    row = (y * W + x0) * 3
    px[row:row + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x, y, w, h, color):
    for yy in range(int(y * S), int((y + h) * S)):
        _span(yy, x * S, (x + w) * S - 1, color)


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            _span(yy, (cx - dx) * S, (cx + dx) * S, color)
        return
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    reach = math.hypot(rx, ry)
    for yy in range(int((cy - reach) * S), int((cy + reach) * S) + 1):
        for xx in range(int((cx - reach) * S), int((cx + reach) * S) + 1):
            dx, dy = xx / S - cx, yy / S - cy
            u = (dx * cos_r + dy * sin_r) / rx
            v = (-dx * sin_r + dy * cos_r) / ry
            if u * u + v * v <= 1:
                _span(yy, xx, xx, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def polygon(points, color):
    ys = [p[1] for p in points]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        nodes = []
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(yy, nodes[i] * S, nodes[i + 1] * S, color)


def capsule(x1, y1, x2, y2, r, color):
    """Thick line segment with round caps."""
    minx, maxx = min(x1, x2) - r, max(x1, x2) + r
    miny, maxy = min(y1, y2) - r, max(y1, y2) + r
    vx, vy = x2 - x1, y2 - y1
    length2 = vx * vx + vy * vy or 1.0
    for yy in range(int(miny * S), int(maxy * S) + 1):
        y = yy / S
        run_start = None
        for xx in range(int(minx * S), int(maxx * S) + 1):
            x = xx / S
            t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / length2))
            inside = (x - x1 - t * vx) ** 2 + (y - y1 - t * vy) ** 2 <= r * r
            if inside and run_start is None:
                run_start = xx
            elif not inside and run_start is not None:
                _span(yy, run_start, xx - 1, color)
                run_start = None
        if run_start is not None:
            _span(yy, run_start, int(maxx * S), color)


def rrect(x, y, w, h, r, color):
    rect(x + r, y, w - 2 * r, h, color)
    rect(x, y + r, w, h - 2 * r, color)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circle(cx, cy, r, color)


def ring(cx, cy, r, thick, color):
    for yy in range(int((cy - r) * S), int((cy + r) * S) + 1):
        dy = yy / S - cy
        if abs(dy) >= r:
            continue
        dx = math.sqrt(r * r - dy * dy)
        inner = r - thick
        if abs(dy) < inner:
            di = math.sqrt(inner * inner - dy * dy)
            _span(yy, (cx - dx) * S, (cx - di) * S, color)
            _span(yy, (cx + di) * S, (cx + dx) * S, color)
        else:
            _span(yy, (cx - dx) * S, (cx + dx) * S, color)


def sparkle(cx, cy, r, color):
    polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], color)


def write_png(path):
    out = bytearray()
    half = W // 2
    for y in range(half):
        out.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(half):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2)
            out.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2)
            out.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", half, half, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(out), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# ---------------------------------------------------------------- scene
CREAM = (252, 238, 214)
WALL = (250, 226, 190)
ARCH = (244, 199, 148)
COUNTER = (176, 116, 72)
COUNTER_TOP = (205, 146, 94)
TEAL = (64, 166, 160)
TEAL_DARK = (38, 122, 120)
MINT = (168, 224, 210)
FACE = (38, 52, 66)
EYE = (255, 240, 190)
CORAL = (244, 114, 96)
CRUST = (196, 116, 52)
CRUST_DARK = (158, 82, 34)
CRUMB = (246, 214, 160)
WHITE = (255, 253, 248)
WOOD = (150, 96, 58)


def draw():
    # wall: soft vertical gradient + big arch window glow behind hero
    for y in range(1024):
        t = y / 1024
        color = tuple(int(WALL[i] + (CREAM[i] - WALL[i]) * t) for i in range(3))
        rect(0, y, 1024, 1, color)
    ellipse(512, 470, 400, 430, ARCH)
    ellipse(512, 470, 368, 398, (250, 219, 172))
    # hanging utensils silhouettes, kept quiet at the edges
    capsule(120, 90, 120, 210, 7, WOOD)
    ellipse(120, 250, 34, 48, WOOD)
    capsule(904, 90, 904, 200, 7, WOOD)
    circle(904, 245, 44, WOOD)
    circle(904, 245, 34, (250, 219, 172))
    # bunting
    for i, color in enumerate([CORAL, TEAL, (246, 190, 84), CORAL, TEAL]):
        x = 212 + i * 150
        polygon([(x, 66 + (i % 2) * 14), (x + 92, 66 + ((i + 1) % 2) * 14),
                 (x + 46, 140)], color)

    # counter
    rect(0, 836, 1024, 188, COUNTER)
    rect(0, 820, 1024, 26, COUNTER_TOP)
    # flour spill + footprints on the counter
    ellipse(512, 866, 260, 24, WHITE)
    ellipse(380, 892, 100, 15, WHITE)
    ellipse(660, 894, 110, 15, WHITE)

    # ---- robot body (behind the loaf, arms raised)
    # legs / feet
    rrect(420, 792, 62, 52, 20, TEAL_DARK)
    rrect(542, 792, 62, 52, 20, TEAL_DARK)
    ellipse(448, 848, 52, 18, FACE)
    ellipse(576, 848, 52, 18, FACE)
    # torso: rounded mint belly with a coral apron heart pocket
    rrect(392, 560, 240, 258, 72, TEAL)
    ellipse(512, 700, 92, 104, MINT)
    circle(512, 640, 17, CORAL)
    polygon([(497, 648), (527, 648), (512, 676)], CORAL)
    # raised arms reaching up to the board
    capsule(408, 606, 300, 430, 34, TEAL)
    capsule(616, 606, 724, 430, 34, TEAL)
    capsule(408, 606, 300, 430, 20, MINT)
    capsule(616, 606, 724, 430, 20, MINT)

    # ---- head: dome, face screen, proud upturned eyes
    circle(512, 452, 128, TEAL)
    ellipse(512, 466, 104, 92, FACE)
    # eyes looking up at the loaf, sparkle highlights
    ellipse(468, 448, 21, 30, EYE)
    ellipse(556, 448, 21, 30, EYE)
    circle(475, 434, 7, WHITE)
    circle(563, 434, 7, WHITE)
    # happy open smile
    ellipse(512, 502, 30, 20, CORAL)
    ellipse(512, 492, 32, 16, FACE)
    # rosy cheeks, one dusted with flour
    ellipse(430, 496, 24, 14, CORAL)
    ellipse(594, 496, 24, 14, CORAL)
    ellipse(594, 490, 26, 12, WHITE)
    # ear caps + antenna with a star
    circle(386, 462, 30, CORAL)
    circle(638, 462, 30, CORAL)
    capsule(512, 330, 512, 282, 9, TEAL_DARK)
    sparkle(512, 258, 34, (246, 190, 84))

    # ---- the lopsided loaf on a board, held high
    # board first, tilted
    polygon([(238, 398), (800, 330), (822, 374), (258, 444)], WOOD)
    polygon([(238, 398), (800, 330), (806, 348), (246, 418)], (176, 122, 78))
    # mitt hands gripping the board ends
    circle(292, 414, 42, CORAL)
    circle(732, 396, 42, CORAL)
    ellipse(292, 400, 30, 20, WHITE)   # flour on the mitts
    ellipse(726, 382, 28, 18, WHITE)
    # loaf body: tall golden dome, bulging lopsided to the right,
    # sagging on the left — the comedy is in the silhouette
    ellipse(512, 268, 238, 146, CRUST, rot=-0.08)
    ellipse(668, 238, 124, 108, CRUST, rot=-0.35)     # the bulge
    ellipse(330, 322, 84, 58, CRUST_DARK, rot=0.25)   # the sag
    ellipse(512, 246, 212, 122, (214, 140, 70), rot=-0.08)
    ellipse(656, 218, 100, 84, (214, 140, 70), rot=-0.35)
    ellipse(470, 196, 130, 52, (230, 166, 92), rot=-0.12)  # top light
    # pale scoring slashes across the crust
    for cx, cy, rot in [(392, 240, -0.5), (512, 208, -0.5), (632, 196, -0.5)]:
        ellipse(cx, cy, 56, 15, CRUMB, rot=rot)
    # a bite of steam + flour dust cloud around the loaf
    for cx, cy, r in [(300, 196, 26), (356, 168, 18), (726, 150, 22),
                      (776, 190, 15), (512, 128, 16)]:
        circle(cx, cy, r, WHITE)
    # flour splotches all over the robot
    for cx, cy, r in [(452, 372, 20), (584, 356, 14), (430, 612, 24),
                      (600, 668, 18), (486, 760, 22), (556, 586, 12)]:
        ellipse(cx, cy, r, r * 0.62, WHITE)

    # ---- props: flour sack left, rolling pin right, sparkles
    polygon([(96, 824), (116, 692), (216, 692), (238, 824)], (232, 204, 164))
    rrect(112, 664, 108, 44, 16, (214, 178, 132))
    ellipse(166, 668, 52, 20, WHITE)
    circle(166, 756, 30, CORAL)
    ellipse(166, 750, 30, 12, (232, 204, 164))
    capsule(786, 792, 934, 748, 26, (222, 178, 124))
    capsule(756, 800, 792, 790, 13, WOOD)
    capsule(930, 750, 966, 740, 13, WOOD)
    for cx, cy, r in [(196, 330, 26), (838, 300, 30), (872, 520, 20),
                      (152, 540, 18), (640, 108, 18)]:
        sparkle(cx, cy, r, (246, 190, 84))


def main():
    draw()
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    write_png(os.path.join(output_dir, "entry.png"))


if __name__ == "__main__":
    main()
