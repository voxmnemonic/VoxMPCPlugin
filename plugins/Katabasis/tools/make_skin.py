#!/usr/bin/env python3
"""Katabasis skin builder: turns the SDK-generated skin into the Velvet Static look.

    python3 plugins/Katabasis/tools/make_skin.py [--sdk ~/mpc-sdk] [--preview]

1. Runs the SDK's gen_ui.py on ui.json + build/params.json (run tools/build.sh once first).
2. Restyles it: page backgrounds (velvet curtains, valance, scanlines, static), pixel-ring
   knobs, pixel faders, ON/OFF chips, switch segments with their captions baked in
   (labels on top of buttons swallow taps on the MPC), and a wider-margin layout.
3. Builds the EYE page: a hooded figure on a stair into fire, whose eyes, tears, flames,
   wisp and static are film strips that follow the plugin's read-only Eye parameters,
   plus four Meter widgets for input and output.
4. Writes everything to plugins/Katabasis/skins/ (the build copies that folder verbatim)
   and, with --preview, page previews to plugins/Katabasis/docs/preview/.

All art is drawn here from code. Colours and ideas follow Vox's Velvet Static project;
no Velvet Static code or bitmaps are copied (that project is GPL, this one MIT).
To restyle, edit PALETTE and the draw_* functions, then rerun and rebuild.
"""
import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "skins")

# ---------------------------------------------------------------------------
# Palette (Velvet Static's values). Swap here to restyle every page.
# ---------------------------------------------------------------------------
PALETTE = {
    "black": (0, 0, 0),
    "v": [(14, 1, 3), (26, 2, 5), (40, 3, 7), (56, 5, 10), (74, 7, 13),
          (94, 9, 16), (116, 12, 20), (140, 16, 24), (166, 22, 30), (196, 30, 38)],   # velvet ramp v[0..9]
    "red": (235, 30, 40),
    "bone": [(52, 46, 38), (110, 100, 84), (176, 164, 140), (232, 220, 192)],
    "static": [(24, 24, 24), (56, 56, 56), (100, 100, 100), (160, 160, 160)],
    "flash": (255, 250, 240),
    "void": (6, 4, 6),
    "ember": (255, 96, 24),
    "flame": (255, 196, 72),
    "tear": [(16, 34, 110), (52, 120, 255), (176, 226, 255)],
}
P = PALETTE
W, H = 1280, 628          # tab area
PX = 4                    # art pixel size on page backgrounds
MARGIN_X = 50             # first column's left edge
PITCH = 296               # column pitch (controls are 278 wide)
EYE_ROW_Y = 512           # the EYE page's single row of controls

FOOTERS = {   # original lines, one per page
    "EYE": "IT WATCHES WHAT YOU SING.",
    "DRIVE": "DISTORTION IS A CONFESSION.",
    "GHOSTS": "YOU WERE NEVER SINGING ALONE.",
    "ECHO": "EVERY WORD COMES BACK CHANGED.",
    "CRYPT": "THE ROOM GOES DOWN FURTHER THAN THE STAIRS.",
    "HAUNT": "IT MOVES WHEN YOU ARE NOT LOOKING.",
}
SEG_CAPTIONS = {"Route": ["SER", "PAR", "SPLIT"], "Echo Mode": ["STR", "PING", "SCAT", "RISE"],
                "Throw To": ["ECHO", "CRYPT", "BOTH"]}

# ---------------------------------------------------------------------------
# An original 5x7 pixel font (capitals, digits, a little punctuation).
# ---------------------------------------------------------------------------
_F = {'A': ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'], 'B': ['####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'], 'C': ['.####', '#....', '#....', '#....', '#....', '#....', '.####'], 'D': ['####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'], 'E': ['#####', '#....', '#....', '####.', '#....', '#....', '#####'], 'F': ['#####', '#....', '#....', '####.', '#....', '#....', '#....'], 'G': ['.####', '#....', '#....', '#.###', '#...#', '#...#', '.####'], 'H': ['#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'], 'I': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '#####'], 'J': ['....#', '....#', '....#', '....#', '#...#', '#...#', '.###.'], 'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'], 'L': ['#....', '#....', '#....', '#....', '#....', '#....', '#####'], 'M': ['#...#', '##.##', '#.#.#', '#...#', '#...#', '#...#', '#...#'], 'N': ['#...#', '##..#', '#.#.#', '#..##', '#...#', '#...#', '#...#'], 'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'P': ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'], 'Q': ['.###.', '#...#', '#...#', '#...#', '#.#.#', '#..#.', '.##.#'], 'R': ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'], 'S': ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'], 'T': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'], 'U': ['#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'V': ['#...#', '#...#', '#...#', '#...#', '#...#', '.#.#.', '..#..'], 'W': ['#...#', '#...#', '#...#', '#.#.#', '#.#.#', '##.##', '#...#'], 'X': ['#...#', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '#...#'], 'Y': ['#...#', '#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..'], 'Z': ['#####', '....#', '...#.', '..#..', '.#...', '#....', '#####'], '0': ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'], '1': ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'], '2': ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'], '3': ['####.', '....#', '....#', '.###.', '....#', '....#', '####.'], '4': ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'], '5': ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'], '6': ['.###.', '#....', '#....', '####.', '#...#', '#...#', '.###.'], '7': ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'], '8': ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'], '9': ['.###.', '#...#', '#...#', '.####', '....#', '....#', '.###.'], '.': ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..'], ',': ['.....', '.....', '.....', '.....', '.##..', '..#..', '.#...'], '-': ['.....', '.....', '.....', '.###.', '.....', '.....', '.....'], "'": ['..#..', '..#..', '.....', '.....', '.....', '.....', '.....'], '?': ['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..'], '!': ['..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..'], '/': ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'], ':': ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.....'], ' ': ['.....', '.....', '.....', '.....', '.....', '.....', '.....']}
FONT = _F


def text_px(img, x, y, s, col, scale=1):
    """Draw pixel text on a low-res canvas (one font pixel = `scale` canvas pixels)."""
    d = img.load()
    for ch in s.upper():
        g = FONT.get(ch, FONT["?"])
        for r, row in enumerate(g):
            for c, on in enumerate(row):
                if on == "#":
                    for yy in range(scale):
                        for xx in range(scale):
                            X, Y = x + c * scale + xx, y + r * scale + yy
                            if 0 <= X < img.width and 0 <= Y < img.height:
                                d[X, Y] = col if len(col) == 4 else col + (255,)
        x += 6 * scale
    return x


def text_w(s, scale=1):
    return len(s) * 6 * scale - scale if s else 0


def up(img, k):
    return img.resize((img.width * k, img.height * k), Image.NEAREST)


def scanlines(img, period=PX):
    """Dim the lower half of every pixel row (CRT look)."""
    px = img.load()
    for y in range(img.height):
        if (y % period) >= period // 2:
            for x in range(img.width):
                p = px[x, y]
                px[x, y] = (p[0] * 3 // 4, p[1] * 3 // 4, p[2] * 3 // 4) + tuple(p[3:])
    return img


def rgba(c, a=255):
    return tuple(c) + (a,)


def hexc(c, a=255):
    return "%02x%02x%02x%02x" % ((a,) + tuple(c))

# ---------------------------------------------------------------------------
# Page backgrounds (drawn at 1/4 size, scaled up with nearest neighbour)
# ---------------------------------------------------------------------------
LW, LH = W // PX, H // PX     # 320 x 157


def isin(phase):
    return math.sin(phase * 2 * math.pi / 256)


def curtain(img, x0, w, y0, y1, seed):
    px = img.load()
    for y in range(y0, y1):
        ripple = int(isin(y * 2 + seed) * 3)
        hem = (y - (y1 - 20)) // 5 if y > y1 - 20 else 0
        for i in range(w):
            a = isin((x0 + i + ripple + seed) * 21)
            b = isin((x0 + i + seed) * 9 + 40) / 2
            shade = int(5 + (a + b) * 127 / 40 / 1.0 * 0.35) - hem
            # fold edges darker toward the page side
            shade = max(1, min(10, shade))
            px[x0 + i, y] = rgba(P["v"][shade - 1])


def valance(img):
    px = img.load()
    for x in range(LW):
        bump = abs(isin((x * 128 // 20) & 127)) * 3
        for y in range(0, 6 + int(bump)):
            shade = 9 - y if y < 6 else 3
            px[x, y] = rgba(P["v"][max(0, min(9, shade - (x % 20 == 0)))])
        # gold-ish tassel line
        px[x, 5 + int(bump)] = rgba(P["v"][2])


def static_noise(img, box, density, rnd):
    px = img.load()
    x0, y0, x1, y1 = box
    for _ in range(int((x1 - x0) * (y1 - y0) * density)):
        x, y = rnd.randrange(x0, x1), rnd.randrange(y0, y1)
        if px[x, y][:3] == P["black"]:
            px[x, y] = rgba(P["static"][rnd.randrange(0, 2)])


def base_page(name, rnd):
    img = Image.new("RGBA", (LW, LH), rgba(P["black"]))
    static_noise(img, (0, 0, LW, LH), 0.012, rnd)
    curtain(img, 0, 11, 0, LH - 7, 0)
    curtain(img, LW - 11, 11, 0, LH - 7, 97)
    valance(img)
    # footer: a red mark and the page's line
    d = ImageDraw.Draw(img)
    d.rectangle([0, LH - 7, LW, LH], fill=rgba(P["void"]))
    d.rectangle([14, LH - 5, 16, LH - 3], fill=rgba(P["red"]))
    text = FOOTERS.get(name, "")
    x = (LW - text_w(text)) // 2
    small = Image.new("RGBA", (LW, 7), (0, 0, 0, 0))
    text_px(small, x, 0, text, rgba(P["bone"][1]))
    img.alpha_composite(small, (0, LH - 7 + 0))
    return img



def hooded(img, cx, top, scale, shade_shift, alpha=255):
    """A small cowled silhouette (used for the GHOSTS page's doubles)."""
    px = img.load()
    h = int(60 * scale)
    for y in range(top, top + h):
        t = (y - top) / h
        half = int((3 + 14 * t ** 0.8) * scale) if t > 0.1 else int(1 + 30 * t * scale)
        for x in range(cx - half, cx + half + 1):
            edge = abs(x - cx) / max(1, half)
            sh = max(0, min(9, shade_shift + int(2 * (1 - edge))))
            if 0 <= x < img.width and 0 <= y < img.height:
                px[x, y] = rgba(P["v"][sh], alpha)
    for y in range(top + int(8 * scale), top + int(22 * scale)):
        half = max(1, int((5 - abs(y - (top + 15 * scale)) / 3) * scale))
        for x in range(cx - half, cx + half + 1):
            px[x, y] = rgba(P["void"])
    ey = top + int(15 * scale)
    for ex in (cx - int(4 * scale), cx + int(4 * scale)):
        px[ex, ey] = rgba(P["tear"][1] if shade_shift > 2 else P["tear"][0])


def motif(img, name):
    d = ImageDraw.Draw(img)
    if name == "GHOSTS":      # the singer and two fading doubles
        hooded(img, 205, 40, 1.1, 1)
        hooded(img, 275, 40, 1.1, 1)
        hooded(img, 240, 34, 1.3, 4)
        text_px(img, 236 - text_w("ONE VOICE, THREE MOUTHS") // 2, 128, "ONE VOICE, THREE MOUTHS", rgba(P["bone"][0]))
    elif name == "ECHO":      # a corridor of arches into the dark
        for k in range(7):
            w = 120 - k * 16; h = 110 - k * 14
            x0 = 240 - w // 2; y0 = 18 + k * 7
            d.rectangle([x0, y0, x0 + w, y0 + h], outline=rgba(P["v"][max(0, 7 - k)]))
            d.arc([x0, y0 - w // 4, x0 + w, y0 + w // 4], 180, 360, fill=rgba(P["v"][max(0, 7 - k)]))
        d.rectangle([236, 74, 244, 84], fill=rgba(P["void"]))
        d.point((240, 79), fill=rgba(P["red"]))
    elif name == "CRYPT":     # a narrow door and a stair that keeps going down
        x0, x1 = 248, 296
        d.rectangle([x0, 16, x1, 140], fill=rgba(P["void"]), outline=rgba(P["v"][3]))
        for k in range(14):
            y = 40 + k * 7
            inset = k * 1
            d.line([(x0 + 4 + inset, y), (x1 - 4 - inset, y)], fill=rgba(P["static"][1] if k < 5 else P["v"][max(0, 5 - k // 3)]))
        text_px(img, 272 - text_w("DOWN") // 2, 24, "DOWN", rgba(P["red"]))
    elif name == "HAUNT":     # a moth circling a dead bulb
        cx, cy = 236, 60
        d.line([(cx, 12), (cx, cy - 8)], fill=rgba(P["static"][1]))
        d.ellipse([cx - 6, cy - 8, cx + 6, cy + 4], outline=rgba(P["bone"][0]), fill=rgba(P["void"]))
        for a in range(0, 360, 30):
            r = 34
            x = cx + int(r * math.cos(math.radians(a))); y = cy + int(r * 0.55 * math.sin(math.radians(a)))
            d.rectangle([x, y, x + 1, y], fill=rgba(P["v"][5]))
        mx, my = cx + 30, cy + 14   # the moth (drawn at 2x)
        for (dx, dy, c) in [(-3, -1, 1), (-2, -2, 2), (-2, -1, 2), (-1, 0, 3), (0, 0, 3), (0, 1, 3), (1, 0, 3), (2, -2, 2), (2, -1, 2), (3, -1, 1), (-2, 1, 1), (2, 1, 1)]:
            d.rectangle([mx + 2 * dx, my + 2 * dy, mx + 2 * dx + 1, my + 2 * dy + 1], fill=rgba(P["bone"][c]))
        text_px(img, cx - text_w("DO NOT LOOK AT THE LIGHT") // 2, 128, "DO NOT LOOK AT THE LIGHT", rgba(P["bone"][0]))


def column_rules(img, n_cols):
    """Faint dotted velvet rules between control columns."""
    px = img.load()
    for c in range(1, n_cols):
        x = (MARGIN_X + c * PITCH - 9) // PX
        for y in range(10, LH - 10, 3):
            px[x, y] = rgba(P["v"][2])

# ---------------------------------------------------------------------------
# The EYE scene: static parts on the background, moving parts as film strips
# ---------------------------------------------------------------------------
FIG_CX = LW // 2           # figure centre (low-res)
FIG_TOP = 26
EYE_Y = 47                 # eye line (low-res)
EYE_DX = 5                 # eye offset from centre


def draw_stairs_and_fire(img):
    d = ImageDraw.Draw(img)
    # archway: a dark doorway in a velvet wall
    for i in range(36):
        t = i / 35
        half = int(70 - 40 * t)
        d.line([(FIG_CX - half, 14 + i * 3), (FIG_CX + half, 14 + i * 3)], fill=rgba(P["void"]), width=1)
    # stairs descending toward the viewer into the fire glow
    for k in range(9):
        y = 78 + k * 5
        half = 22 + k * 9
        col = P["static"][1] if k < 3 else P["bone"][0]
        d.rectangle([FIG_CX - half, y, FIG_CX + half, y], fill=rgba(col))
        d.rectangle([FIG_CX - half, y + 1, FIG_CX + half, y + 4], fill=rgba(P["static"][0]))
    # fire glow at the floor (static); the moving flames sit on top
    for y in range(100, 124):
        t = (y - 100) / 24
        col = P["v"][int(2 + t * 6)]
        d.line([(30, y), (LW - 30, y)], fill=rgba(col))


def draw_figure(img):
    """An original hooded figure: tall cowl, empty face, folded hands."""
    px = img.load()
    cx = FIG_CX
    for y in range(FIG_TOP, 96):
        t = (y - FIG_TOP) / (96 - FIG_TOP)
        half = int(7 + 16 * t ** 0.8) if y > FIG_TOP + 6 else int(3 + (y - FIG_TOP))
        for x in range(cx - half, cx + half + 1):
            edge = abs(x - cx) / max(1, half)
            fold = math.sin((x - cx) * 0.9) * 0.5 + 0.5
            shade = 1 + int(3 * (1 - edge) * fold) + (1 if edge > 0.85 else 0)
            px[x, y] = rgba(P["v"][min(9, shade)])
    # the face: a void inside the cowl
    for y in range(FIG_TOP + 10, FIG_TOP + 32):
        half = 6 - abs(y - (FIG_TOP + 21)) // 3
        for x in range(cx - half, cx + half + 1):
            px[x, y] = rgba(P["void"])
    # dim eye slits (the eye film strip draws over these)
    for ex in (cx - EYE_DX, cx + EYE_DX):
        for x in range(ex - 2, ex + 2):
            px[x, EYE_Y] = rgba(P["v"][4])
    # hands, bone
    for x in range(cx - 4, cx + 5):
        px[x, 70] = rgba(P["bone"][1]); px[x, 71] = rgba(P["bone"][0])


def eye_background(rnd):
    img = base_page("EYE", rnd)
    draw_stairs_and_fire(img)
    draw_figure(img)
    # meter wells and captions
    d = ImageDraw.Draw(img)
    for x in (17, 25, LW - 29, LW - 21):
        d.rectangle([x - 1, 28, x + 5, 107], fill=rgba(P["void"]), outline=rgba(P["v"][2]))
    text_px(img, 16, 110, "IN", rgba(P["bone"][2]))
    text_px(img, LW - 33, 110, "OUT", rgba(P["bone"][2]))
    return img


# Film strips. Each returns (frames list of RGBA images at FULL page scale, (x, y) bounds origin).
N_FRAMES = 32


def strip(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w, h * len(frames)), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


def eyes_frames():
    frames = []
    w, h = 30, 9                  # low-res box around both eyes
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = im.load()
        cx, cy = w // 2, h // 2
        for ex in (cx - EYE_DX, cx + EYE_DX):
            core = P["red"] if t < 0.5 else (P["flame"] if t > 0.85 else P["ember"])
            for x in range(ex - 2, ex + 2):
                px[x, cy] = rgba(core if t > 0.05 else P["v"][5])
            if t > 0.3:   # glow halo
                r = int(1 + t * 4)
                for dy in range(-r, r + 1):
                    for dx in range(-r - 2, r + 2):
                        x, y = ex + dx, cy + dy
                        if 0 <= x < w and 0 <= y < h and px[x, y][3] == 0 and abs(dy) + abs(dx) // 2 <= r:
                            a = int(200 * t * (1 - (abs(dy) + abs(dx) / 2) / (r + 1.5)))
                            if a > 0:
                                px[x, y] = rgba(P["red"], max(0, min(255, a)))
            if t > 0.9:
                px[ex - 1, cy] = rgba(P["flash"])
        frames.append(up(im, PX))
    return frames, ((FIG_CX - w // 2) * PX, (EYE_Y - h // 2) * PX)


def tears_frames():
    frames = []
    w, h = 30, 40
    rnd = random.Random(7)
    drops = [(rnd.random(), rnd.random()) for _ in range(8)]
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = im.load()
        cx = w // 2
        for ex in (cx - EYE_DX, cx + EYE_DX):
            length = int(t * (h - 4))
            for y in range(1, 1 + length):
                fade = 1 - y / (h + 1)
                col = P["tear"][2] if y < 3 else (P["tear"][1] if y < length * 0.7 else P["tear"][0])
                px[ex, y] = rgba(col, int(255 * (0.4 + 0.6 * fade)))
                if t > 0.6 and y % 4 == 0:
                    px[ex + (1 if (y // 4) % 2 else -1), y] = rgba(P["tear"][0], 160)
            for (a, b) in drops:   # stray drops further down as the tail grows
                if t > 0.4 and a < t:
                    y = int(4 + b * (h - 6) * t)
                    if 0 < y < h:
                        px[ex + (1 if a > 0.5 else 0), y] = rgba(P["tear"][1], 200)
        frames.append(up(im, PX))
    return frames, ((FIG_CX - w // 2) * PX, (EYE_Y + 1) * PX)


def flame_frames(seed):
    frames = []
    w, h = 26, 26
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        rnd = random.Random(seed * 1000 + f)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = im.load()
        height = 2 + t * (h - 3)
        for x in range(w):
            edge = abs(x - w / 2) / (w / 2)
            col_h = height * (1 - edge ** 1.6) * (0.75 + 0.5 * rnd.random())
            for yy in range(int(col_h)):
                y = h - 1 - yy
                k = yy / max(1, col_h)
                if k > 0.85 and rnd.random() < 0.5:
                    continue
                col = P["flame"] if k < 0.25 and t > 0.3 else P["ember"] if k < 0.6 else P["red"] if k < 0.85 else P["v"][7]
                px[x, y] = rgba(col)
        # embers rising
        for _ in range(int(t * 6)):
            x, y = rnd.randrange(2, w - 2), rnd.randrange(0, int(h - height) + 1)
            px[x, y] = rgba(P["ember"] if rnd.random() < 0.5 else P["flame"])
        frames.append(up(im, PX))
    return frames


def wisp_frames():
    frames = []
    w, h = 160, 12
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = im.load()
        x0 = int(6 + t * (w - 12))
        for dx in range(-26, 27):   # trail toward the centre
            x = x0 + dx
            if 0 <= x < w and ((dx < 0) == (t > 0.5) or abs(t - 0.5) < 0.02):
                a = max(0, 140 - abs(dx) * 6)
                if a > 0 and (x * 7) % 3:
                    px[x, h // 2 + int(math.sin(x * 0.7) * 1.5)] = rgba(P["tear"][0], a)
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                r = abs(dx) + abs(dy)
                if r <= 3:
                    col = P["flash"] if r == 0 else P["tear"][2] if r == 1 else P["tear"][1] if r == 2 else P["tear"][0]
                    px[x0 + dx, h // 2 + dy] = rgba(col, 255 if r < 3 else 150)
        frames.append(up(im, PX))
    return frames, ((FIG_CX - w // 2) * PX, 15 * PX)


def wings_frames():
    frames = []
    w, h = 200, 14
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        rnd = random.Random(500 + f)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = im.load()
        reach = int(t * (w / 2 - 26))
        for side in (-1, 1):
            for i in range(reach):
                x = w // 2 + side * (26 + i)
                for y in range(h):
                    p = (1 - i / max(1, reach)) * 0.35 * (1 - abs(y - h / 2) / (h / 2))
                    if rnd.random() < p:
                        px[x, y] = rgba(P["static"][rnd.randrange(1, 4)], 200)
        frames.append(up(im, PX))
    return frames, ((FIG_CX - w // 2) * PX, 52 * PX)


def meter_images():
    w, h = 20, 316        # full-scale pixels: 5 x 79 low-res
    def ladder(lit):
        im = Image.new("RGBA", (5, 79), (0, 0, 0, 0))
        px = im.load()
        for y in range(79):
            if y % 2 == 0:
                for x in range(5):
                    if lit:
                        k = 1 - y / 78
                        px[x, y] = rgba(P["flame"] if k > 0.9 else P["red"] if k > 0.7 else P["v"][8])
                    else:
                        px[x, y] = rgba(P["v"][1])
        return up(im, PX)
    return ladder(False), ladder(True)

# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------


def knob_strip(bipolar=False):
    frames = []
    S, K = 30, 3          # 30x30 low-res, x3 = 90
    for f in range(127):
        t = f / 126
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        px = im.load()
        c = (S - 1) / 2
        a0, a1 = math.radians(135), math.radians(405)
        av = a0 + (a1 - a0) * t
        amid = a0 + (a1 - a0) * 0.5
        for y in range(S):
            for x in range(S):
                dx, dy = x - c, y - c
                r = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                if ang < math.radians(90):
                    ang += 2 * math.pi
                if r <= 9.6:
                    shade = 2 + (1 if dy < -2 else 0)
                    px[x, y] = rgba(P["v"][shade] if r < 8.6 else P["v"][4])
                elif 11.5 <= r <= 13.8 and a0 <= ang <= a1:
                    lo, hi = (min(amid, av), max(amid, av)) if bipolar else (a0, av)
                    px[x, y] = rgba(P["red"] if lo <= ang <= hi else P["v"][2])
        # pointer
        for i in range(2, 9):
            x = int(round(c + math.cos(av) * i)); y = int(round(c + math.sin(av) * i))
            px[x, y] = rgba(P["bone"][3])
        frames.append(up(im, K))
    return strip(frames)


def fader_strip(bipolar=False):
    frames = []
    w, h, K = 124, 18, 2
    for f in range(127):
        t = f / 126
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 6, w - 1, 11], fill=rgba(P["v"][1]), outline=rgba(P["v"][3]))
        xv = int(1 + t * (w - 4))
        x0, x1 = (min(w // 2, xv), max(w // 2, xv)) if bipolar else (1, xv)
        if x1 > x0:
            d.rectangle([x0, 7, x1, 10], fill=rgba(P["red"]))
        for k in range(0, w, 12):
            d.point((k, 14), fill=rgba(P["v"][4]))
        d.rectangle([xv - 1, 3, xv + 1, 14], fill=rgba(P["bone"][3]))
        frames.append(up(im, K))
    return strip(frames)


def chip(text, on, w, h):
    """A switch segment / toggle chip with its caption baked in (2x pixels)."""
    lw, lh = w // 2, h // 2
    im = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, lw - 1, lh - 1], fill=rgba(P["red"] if on else P["v"][0]), outline=rgba(P["red"] if on else P["v"][3]))
    tx = (lw - text_w(text)) // 2
    text_px(im, tx, (lh - 7) // 2, text, rgba(P["bone"][3] if on else P["bone"][1]))
    return up(im, 2)

# ---------------------------------------------------------------------------
# TUI.json surgery
# ---------------------------------------------------------------------------


def entry(name, ctype, data, bounds, remap=None, focus="No"):
    return {"version": 2,
            "componentData": {"version": 1, "name": name, "type": ctype, "data": data},
            "handle remapping": {"version": 1, "map": remap or []},
            "bounds": {"version": 1, "acceptsHWFocus": focus, "showWhenDataModelInvalid": "Show",
                       "whenVisible": "Always", "boundsType": "Absolute", "bounds": bounds}}


def bounds_of(c):
    return [int(v) for v in c["bounds"]["bounds"].split()]


def set_bounds(c, b):
    c["bounds"]["bounds"] = " ".join(str(int(v)) for v in b)


def column_of(x):
    return max(0, min(3, int(round((x - 23) / 320.0))))


def relayout(comps, qrects, eye=False):
    """Move the generated 4-column grid (x = 13 + 320 k) onto the wider-margin grid."""
    for c in comps:
        b = bounds_of(c)
        col = column_of(b[0])
        b[0] = b[0] - (13 + 320 * col) + MARGIN_X + PITCH * col - 10 + 10
        if eye:
            b[1] = EYE_ROW_Y + (b[1] - 45)
        set_bounds(c, b)
    out = []
    for q in qrects:
        x, y, w, h = [int(v) for v in q.split()]
        col = column_of(x + 10)
        x = MARGIN_X + 10 + PITCH * col - 5
        if eye:
            y, h = EYE_ROW_Y - 5, 117
        out.append("%d %d %d %d" % (x, y, 288, h))
    return out


def build(sdk, preview):
    params_json = os.path.join(PROJ, "build", "params.json")
    if not os.path.isfile(params_json):
        sys.exit("build/params.json missing: run bash tools/build.sh \"plugins/Katabasis\" once first")
    params = json.load(open(params_json))["params"]
    index = {p["name"]: i for i, p in enumerate(params)}
    pid = index

    tmp = tempfile.mkdtemp()
    subprocess.check_call([sys.executable, os.path.join(sdk, "tools", "gen_ui.py"), "--params", params_json,
                           "--ui", os.path.join(PROJ, "ui.json"), "--out", tmp,
                           "--kit-cache", os.path.join(PROJ, "build"), "--quiet"])
    tui = json.load(open(os.path.join(tmp, "TUI.json")))
    qlinks = json.load(open(os.path.join(tmp, "Q-Links.json")))

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    save = lambda im, name: im.save(os.path.join(OUT, name), optimize=True)

    # Control art (same file names and sizes as the SDK kit).
    save(knob_strip(False), "knob_uni.png")
    save(knob_strip(True), "knob_bi.png")
    save(fader_strip(False), "fader_h_uni.png")
    save(fader_strip(True), "fader_h_bi.png")
    save(chip("ON", True, 64, 32), "toggle_on.png")
    save(chip("OFF", False, 64, 32), "toggle_off.png")

    # Per-parameter switch components with baked captions; drop the caption labels.
    defs = tui["pageData"]["componentDefinitions"]["localComponentDefinitions"]
    by_key = {d["key"]: d for d in defs}
    for d in defs:   # the knob focus ring in our red
        for c in d["value"].get("componentsData", []):
            if c["componentData"]["type"] == "Focus":
                c["componentData"]["data"]["outlineColour"] = hexc(P["red"])
                c["componentData"]["data"]["backgroundColour"] = hexc(P["v"][3], 0x40)
    new_defs = []
    for tab in tui["pageData"]["tabs"]:
        comps = tab["componentDefinition"]["componentsData"]
        keep = []
        for c in comps:
            cd = c["componentData"]
            if cd["type"] == "Label" and " seg " in cd["name"]:
                continue   # captions are baked into the segment images
            if cd["type"].startswith("radio"):
                pname = cd["name"]
                n = int(cd["type"][5:])
                caps = SEG_CAPTIONS.get(pname)
                if caps is None:
                    sys.exit("no captions for switch %r" % pname)
                key = "%s_%d" % (cd["type"], index[pname])
                if key not in [k["key"] for k in new_defs]:
                    d = json.loads(json.dumps(by_key[cd["type"]]))
                    d["key"] = key
                    for s in d["value"]["componentsData"]:
                        sd = s["componentData"]
                        if sd["type"] == "Button":
                            k = sd["data"]["buttonId"]
                            w, h = [int(v) for v in s["bounds"]["bounds"].split()][2:]
                            on, off = "seg_%d_%d_on.png" % (index[pname], k), "seg_%d_%d_off.png" % (index[pname], k)
                            save(chip(caps[k], True, w, h), on)
                            save(chip(caps[k], False, w, h), off)
                            sd["data"]["onImage"], sd["data"]["offImage"] = on, off
                    new_defs.append(d)
                cd["type"] = key
            keep.append(c)
        tab["componentDefinition"]["componentsData"] = keep
    defs.extend(new_defs)
    tui["pageData"]["componentDefinitions"]["localComponentDefinitions"] = \
        [d for d in defs if not (d["key"].startswith("radio") and d["key"][5:].isdigit())]

    # Pages.
    rnd = random.Random(1)
    previews = []
    for tab in tui["pageData"]["tabs"]:
        name = tab["tabName"]
        comps = tab["componentDefinition"]["componentsData"]
        eye = name == "EYE"
        tab["qlinkBoundsData"] = relayout(comps, tab["qlinkBoundsData"], eye)
        if eye:
            bg = eye_background(rnd)
        else:
            bg = base_page(name, rnd)
            column_rules(bg, len(tab["qlinkBoundsData"]))
            motif(bg, name)
        big = scanlines(up(bg, PX))
        bg_name = "bg_%s.png" % name.lower()
        save(big.convert("RGB"), bg_name)
        tab["componentDefinition"]["backgroundData"] = {
            "version": 1, "focussed": {"version": 1, "colour": "ff000000", "image": ""},
            "unfocussed": {"version": 1, "colour": "ff000000", "image": ""}}
        layers = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": bg_name},
                        "0 0 %d %d" % (W, H))]
        if eye:
            layers += eye_layers(save, pid)
        tab["componentDefinition"]["componentsData"] = layers + comps
        popped = [(L, L.pop("_preview", None)) for L in layers[1:]]
        if preview:
            previews.append((name, big, popped, comps))

    json.dump(tui, open(os.path.join(OUT, "TUI.json"), "w"), indent=1)
    json.dump(qlinks, open(os.path.join(OUT, "Q-Links.json"), "w"), indent=4)
    shutil.rmtree(tmp, ignore_errors=True)
    if preview:
        write_previews(previews, params)
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print("skins/ written: %d files, %.1f MB" % (len(os.listdir(OUT)), total / 1e6))


def eye_layers(save, pid):
    layers = []

    def film(name, frames, origin, param):
        img = strip(frames)
        save(img, name)
        w, h = frames[0].size
        layers.append(entry(name[:-4], "Image",
                            {"version": 2, "imageType": "FilmStrip", "colour": "0", "image": name,
                             "numFrames": len(frames), "handleName": "Data"},
                            "%d %d %d %d" % (origin[0], origin[1], w, h),
                            remap=[{"key": "Data", "value": "Parameter %d" % pid[param]}]))
        layers[-1]["_preview"] = (frames, origin)

    f, o = wings_frames(); film("eye_wings.png", f, o, "Eye Width")
    f, o = wisp_frames(); film("eye_wisp.png", f, o, "Eye Pos")
    f, o = tears_frames(); film("eye_tears.png", f, o, "Eye Tail")
    f, o = eyes_frames(); film("eye_eyes.png", f, o, "Eye In L")
    xs = [FIG_CX - 70, FIG_CX - 40, FIG_CX - 13, FIG_CX + 14, FIG_CX + 44]
    for b in range(5):
        film("eye_flame%d.png" % (b + 1), flame_frames(b + 1), ((xs[b]) * PX, 98 * PX), "Eye Band %d" % (b + 1))
    off, lit = meter_images()
    save(off, "meter_off.png"); save(lit, "meter_lit.png")
    for (x, param) in ((17, "Eye In L"), (25, "Eye In R"), (LW - 29, "Eye Out L"), (LW - 21, "Eye Out R")):
        h = "Parameter %d" % pid[param]
        layers.append(entry("meter " + param.lower(), "Meter",
                            {"version": 3, "direction": "Up", "invert": False, "inactiveImage": "meter_off.png",
                             "peakImage": "meter_lit.png", "rmsImage": "meter_lit.png", "peakHandle": h, "rmsHandle": h,
                             "peakHoldHandle": "Hold/" + h, "peakHoldSize": 8, "peakHoldColour": hexc(P["bone"][3])},
                            "%d %d %d %d" % (x * PX, 28 * PX, off.width, off.height)))
        layers[-1]["_preview"] = ("meter", off, lit, (x * PX, 28 * PX))
    return layers


def write_previews(previews, params):
    """Approximate renders of each page for review (fonts differ from the MPC's)."""
    pdir = os.path.join(PROJ, "docs", "preview")
    os.makedirs(pdir, exist_ok=True)
    try:
        f_name = ImageFont.truetype("DejaVuSans.ttf", 22); f_val = ImageFont.truetype("DejaVuSans.ttf", 26)
    except OSError:
        f_name = f_val = ImageFont.load_default()
    sheet = []
    for name, big, layers, comps in previews:
        im = big.convert("RGBA").copy()
        demo = {"eye_wings": 0.55, "eye_wisp": 0.7, "eye_tears": 0.6, "eye_eyes": 0.8}
        for L, pv in layers:
            if pv is None:
                continue
            if pv[0] == "meter":
                _, off, lit, (x, y) = pv
                im.alpha_composite(off, (x, y))
                lvl = 0.62 if x < 640 else 0.74
                cut = int(off.height * (1 - lvl))
                im.alpha_composite(lit.crop((0, cut, lit.width, lit.height)), (x, y + cut))
                continue
            frames, origin = pv
            key = L["componentData"]["name"]
            t = demo.get(key, [0.45, 0.8, 0.95, 0.6, 0.35][int(key[-1]) - 1] if key.startswith("eye_flame") else 0.5)
            im.alpha_composite(frames[int(t * (len(frames) - 1))], origin)
        d = ImageDraw.Draw(im)
        for c in comps:
            cd = c["componentData"]
            x, y, w, h = bounds_of(c)
            p = int(c["handle remapping"]["map"][0]["value"].split()[1]) if c["handle remapping"]["map"] else None
            if p is None:
                continue
            prm = params[p]
            t = 0.5 if prm.get("kind") not in ("bool",) else 1.0
            if cd["type"] == "knobUni":
                k = Image.open(os.path.join(OUT, "knob_uni.png"))
                fi = int(t * 126); im.alpha_composite(k.crop((0, fi * 90, 90, fi * 90 + 90)), (x + 8, y + 8))
                d.text((x + 110, y + 12), prm["name"], font=f_name, fill=rgba(P["bone"][1]))
                d.text((x + 110, y + 52), str(prm.get("display", "")), font=f_val, fill=rgba(P["bone"][3]))
            elif cd["type"] == "faderUni":
                k = Image.open(os.path.join(OUT, "fader_h_uni.png"))
                fi = int(t * 126); im.alpha_composite(k.crop((0, fi * 36, 248, fi * 36 + 36)), (x + 15, y + 54))
                d.text((x + 15, y + 8), prm["name"], font=f_name, fill=rgba(P["bone"][1]))
            elif cd["type"] == "toggle":
                k = Image.open(os.path.join(OUT, "toggle_off.png"))
                im.alpha_composite(k.convert("RGBA"), (x + 196, y + 38))
                d.text((x + 15, y + 12), prm["name"], font=f_name, fill=rgba(P["bone"][1]))
            elif cd["type"].startswith("radio"):
                n = int(cd["type"][5]); segw = 80 if n == 3 else 58
                for k in range(n):
                    img = Image.open(os.path.join(OUT, "seg_%d_%d_%s.png" % (p, k, "on" if k == 0 else "off"))).convert("RGBA")
                    im.alpha_composite(img, (x + 15 + k * (segw + 4), y + 54))
                d.text((x + 15, y + 8), prm["name"], font=f_name, fill=rgba(P["bone"][1]))
        # MPC tab bar stand-in above the page
        full = Image.new("RGBA", (W, H + 40), rgba(P["void"]))
        ImageDraw.Draw(full).text((12, 8), "KATABASIS  /  " + name, font=f_name, fill=rgba(P["red"]))
        full.alpha_composite(im, (0, 40))
        full.convert("RGB").save(os.path.join(pdir, "%s.png" % name.lower()))
        sheet.append(full)
    cols = 2
    s = Image.new("RGB", (W * cols // 2, (H + 40) * ((len(sheet) + 1) // cols) // 2))
    for i, im in enumerate(sheet):
        s.paste(im.convert("RGB").resize((W // 2, (H + 40) // 2)), ((i % cols) * W // 2, (i // cols) * (H + 40) // 2))
    s.save(os.path.join(pdir, "all-pages.png"))
    print("previews in", pdir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdk", default=os.path.expanduser("~/mpc-sdk"))
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()
    build(a.sdk, a.preview)
