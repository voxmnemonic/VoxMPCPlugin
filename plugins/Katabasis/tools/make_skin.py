#!/usr/bin/env python3
"""Katabasis skin builder: turns the SDK-generated skin into the Velvet Static look.

    python3 plugins/Katabasis/tools/make_skin.py [--sdk ~/mpc-sdk] [--preview]

1. Runs the SDK's gen_ui.py on ui.json + build/params.json (run tools/build.sh once first).
2. Restyles it: page backgrounds (velvet curtains, valance, scanlines, static), pixel-ring
   knobs, pixel faders, ON/OFF chips, switch segments with their captions baked in
   (labels on top of buttons swallow taps on the MPC), and a wider-margin layout.
3. Builds the EYE page: a hooded figure on a stair into fire, whose eyes, tears, flames,
   wisp, static and level ladders are film strips that follow the plugin's read-only Eye
   parameters; six rare "omens" are frames of the Eye Omen parameter.
3b. Draws a picture strip for each effect page (Drive curve + route, Ghosts choir, Echo
   repeats, Crypt door, Haunt wisps) bound to the read-only View parameters. Frame
   layouts must match src/kb_views.h (checked at run time).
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
EYE_ROW_Y = 470           # the EYE page's single row of controls

FOOTERS = {   # original lines, one per page
    "EYE": "IT WATCHES WHAT YOU SING.",
    "DRIVE": "DISTORTION IS A CONFESSION.",
    "GHOSTS": "YOU WERE NEVER SINGING ALONE.",
    "ECHO": "EVERY WORD COMES BACK CHANGED.",
    "CRYPT": "THE ROOM GOES DOWN FURTHER THAN THE STAIRS.",
    "HAUNT": "IT MOVES WHEN YOU ARE NOT LOOKING.",
    "PAN": "THE VOICE WILL NOT STAY WHERE YOU LEFT IT.",
    "MAW": "IT DOES NOT ECHO. IT ANSWERS.",
}
SEG_CAPTIONS = {"Route": ["SER", "PAR", "SPLIT"], "Echo Mode": ["STR", "PING", "SCAT", "RISE"],
                "Throw To": ["ECHO", "CRYPT", "BOTH"], "Engine": ["CRYPT", "MAW"],
                "Node": ["CLEAN", "GRIT", "FALL", "RISE"], "Time Move": ["BLEND", "GLIDE", "JUMP"]}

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
FIG_TOP = 16
EYE_Y = 37                 # eye line (low-res)
EYE_DX = 5                 # eye offset from centre


def draw_stairs_and_fire(img):
    d = ImageDraw.Draw(img)
    # archway: a dark doorway in a velvet wall
    for i in range(36):
        t = i / 35
        half = int(70 - 40 * t)
        d.line([(FIG_CX - half, 8 + i * 3), (FIG_CX + half, 8 + i * 3)], fill=rgba(P["void"]), width=1)
    # stairs descending toward the viewer into the fire glow
    for k in range(9):
        y = 68 + k * 5
        half = 22 + k * 9
        col = P["static"][1] if k < 3 else P["bone"][0]
        d.rectangle([FIG_CX - half, y, FIG_CX + half, y], fill=rgba(col))
        d.rectangle([FIG_CX - half, y + 1, FIG_CX + half, y + 4], fill=rgba(P["static"][0]))
    # fire glow at the floor (static); the moving flames sit on top
    for y in range(90, 114):
        t = (y - 90) / 24
        col = P["v"][int(2 + t * 6)]
        d.line([(30, y), (LW - 30, y)], fill=rgba(col))


def draw_figure(img):
    """An original hooded figure: tall cowl, empty face, folded hands."""
    px = img.load()
    cx = FIG_CX
    for y in range(FIG_TOP, FIG_TOP + 70):
        t = (y - FIG_TOP) / 70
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
        px[x, 60] = rgba(P["bone"][1]); px[x, 61] = rgba(P["bone"][0])


def eye_background(rnd):
    img = base_page("EYE", rnd)
    draw_stairs_and_fire(img)
    draw_figure(img)
    # meter wells and captions
    d = ImageDraw.Draw(img)
    for x in (17, 25, LW - 29, LW - 21):
        d.rectangle([x - 1, 17, x + 5, 97], fill=rgba(P["void"]), outline=rgba(P["v"][2]))
    text_px(img, 16, 100, "IN", rgba(P["bone"][2]))
    text_px(img, LW - 33, 100, "OUT", rgba(P["bone"][2]))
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
    return frames, ((FIG_CX - w // 2) * PX, 9 * PX)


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
    return frames, ((FIG_CX - w // 2) * PX, 42 * PX)


# ---------------------------------------------------------------------------
# Page pictures: film strips bound to the read-only View parameters, plus the
# EYE page's omens. Frame layouts must match src/kb_views.h (checked below).
# ---------------------------------------------------------------------------
VIEW_FRAMES = {"View Drive": 36, "View Ghosts": 25, "View Echo": 32, "View Crypt": 36, "View Haunt": 30}
OMEN_FRAMES = 64
OMENS = [("moth", 1, 12), ("eyes", 13, 8), ("figure", 21, 10), ("whisper", 31, 12), ("hand", 43, 10), ("bird", 53, 11)]
STAGES = ["VELVET", "RUST", "WIRE"]
STAGE_COL = [(P["red"], P["v"][5]), (P["ember"], (110, 38, 10)), (P["tear"][2], P["tear"][0])]
MOUTHS = ["ONE MOUTH", "THREE MOUTHS", "FIVE MOUTHS", "SEVEN MOUTHS", "NINE MOUTHS"]
ECHO_MODES = ["STRAIGHT", "PING-PONG", "SCATTER", "RISE"]
DEPTHS = ["SHALLOW", "COLD", "COLDER", "DEEP", "DEEPER", "NO FLOOR"]
HAUNTS = ["STILL", "ORBIT", "SWARM", "BREATHE", "FLICKER"]
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def check_views_header():
    """Fail loudly if kb_views.h and this script disagree on frame layouts."""
    src = open(os.path.join(PROJ, "src", "kb_views.h")).read()
    import re
    c = {k: int(v) for k, v in re.findall(r"constexpr int (k\w+) = (\d+);", src)}
    want = {"View Drive": 3 * c["kDriveLevels"], "View Ghosts": c["kGhostSteps"] ** 2, "View Echo": 4 * c["kEchoFb"],
            "View Crypt": c["kCryptSteps"] ** 2, "View Haunt": 5 * c["kHauntDepth"]}
    omens = [tuple(map(int, m)) for m in re.findall(r"\{(\d+), (\d+)\}", src.split("kOmens[6]")[1].split(";")[0])]
    if want != VIEW_FRAMES or c["kOmenFrames"] != OMEN_FRAMES or omens != [(a, b) for _, a, b in OMENS]:
        sys.exit("make_skin.py and src/kb_views.h disagree on view frame layouts")


def dith(x, y, level):
    return level * 16 > BAYER[y % 4][x % 4]


def put(im, x, y, col, a=255):
    if 0 <= x < im.width and 0 <= y < im.height:
        im.putpixel((int(x), int(y)), rgba(col, a))


def plate(w, h):
    im = Image.new("RGBA", (w, h), rgba(P["void"]))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], outline=rgba(P["v"][2]))
    for (x, y, sx, sy) in ((0, 0, 1, 1), (w - 1, 0, -1, 1), (0, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
        for i in range(3):
            put(im, x + sx * i, y, P["red"]); put(im, x, y + sy * i, P["red"])
    return im


def finish(im):
    return scanlines(up(im, PX))


def fold(x):
    t = (x * 0.25 + 0.75) % 1.0
    return 4 * abs(t - 0.5) - 1


def stage_curve(s, x, d):
    g = 1 + 23 * d * d
    if s == 0:
        return math.tanh(x * g + 0.2) - math.tanh(0.2)
    if s == 1:
        v = x * g
        return 0.6 * (1.6 * v / (1 + abs(1.6 * v))) if v > 0 else math.tanh(v)
    return fold(0.7 * (1 + 7 * d * d) * x)   # fewer folds than the DSP so the picture stays readable


def drive_frames():
    frames = []
    w, h = 180, 28
    for s in range(3):
        hi, lo = STAGE_COL[s]
        for k in range(12):
            dv = k / 11
            im = plate(w, h)
            d = ImageDraw.Draw(im)
            xs = [i / 40 * 2 - 1 for i in range(41)]
            norm = max(1e-6, max(abs(stage_curve(s, x, dv)) for x in xs))
            # transfer box
            d.rectangle([2, 2, 25, 25], outline=rgba(P["v"][3]))
            for i in range(3, 25, 2):
                put(im, i, 13, P["v"][2]); put(im, 13, i, P["v"][2])
            for i in range(3, 25):
                put(im, i, 27 - i - 0, P["static"][0])
            prev = None
            for i in range(3, 25):
                x = (i - 13.5) / 10.5
                y = stage_curve(s, x, dv) / norm
                py = int(round(13.5 - y * 10.5))
                if prev is not None:
                    for yy in range(min(prev, py), max(prev, py) + 1):
                        put(im, i, yy, hi)
                put(im, i, py, hi)
                prev = py
            # name and drive pips
            text_px(im, 31, 2, STAGES[s], rgba(hi))
            for p in range(12):
                put(im, w - 52 + p * 4, 5, hi if p <= k and k > 0 else P["v"][2])
                put(im, w - 51 + p * 4, 5, hi if p <= k and k > 0 else P["v"][2])
            # input sine (dim) and what comes out (filled)
            x0, x1, cy, amp = 31, w - 4, 18, 7
            for x in range(x0, x1):
                ph = (x - x0) / (x1 - x0) * 4 * math.pi
                yi = int(round(cy - math.sin(ph) * amp * 0.9))
                put(im, x, yi, P["v"][3])
            prev = None
            for x in range(x0, x1):
                ph = (x - x0) / (x1 - x0) * 4 * math.pi
                yv = stage_curve(s, 0.9 * math.sin(ph), dv) / norm
                yo = int(round(cy - yv * amp))
                for yy in range(min(cy, yo), max(cy, yo) + 1):
                    if yy != yo and dith(x, yy, 0.45):
                        put(im, x, yy, lo)
                if prev is not None:
                    for yy in range(min(prev, yo), max(prev, yo) + 1):
                        put(im, x, yy, hi)
                put(im, x, yo, hi)
                prev = yo
            if s == 2 and k >= 8:   # Wire throws sparks when pushed
                rnd = random.Random(k)
                for _ in range(k - 6):
                    put(im, rnd.randrange(x0, x1), rnd.randrange(9, 27), P["flash"])
            frames.append(finish(im))
    return frames, (60, 476)


def route_frames():
    frames = []
    w, h = 104, 28
    for r in range(3):
        im = plate(w, h)
        d = ImageDraw.Draw(im)
        wire = rgba(P["bone"][0])

        def box(x, y0, s):
            d.rectangle([x, y0, x + 8, y0 + 8], fill=rgba(P["void"]), outline=rgba(STAGE_COL[s][0]))
            text_px(im, x + 2, y0 + 1, "VRW"[s], rgba(P["bone"][3]))

        def hl(x0, x1, y):
            d.line([(x0, y), (x1, y)], fill=wire)

        def vl(x, y0, y1):
            d.line([(x, y0), (x, y1)], fill=wire)
        text_px(im, 2, 10, "IN", rgba(P["bone"][1]))
        text_px(im, 84, 10, "OUT", rgba(P["bone"][1]))
        if r == 0:      # series
            hl(14, 21, 13); box(22, 9, 0); hl(31, 41, 13); box(42, 9, 1); hl(51, 61, 13); box(62, 9, 2); hl(71, 81, 13)
        elif r == 1:    # parallel
            hl(14, 24, 13); vl(24, 5, 23); vl(70, 5, 23); hl(70, 81, 13)
            for s, y0 in enumerate((1, 10, 19)):
                hl(24, 45, y0 + 4); box(46, y0, s); hl(55, 70, y0 + 4)
        else:           # split: Velvet, then Rust and Wire side by side
            hl(14, 21, 13); box(22, 9, 0); hl(31, 40, 13); vl(40, 8, 19); vl(70, 8, 19); hl(70, 81, 13)
            for s, y0 in ((1, 4), (2, 15)):
                hl(40, 47, y0 + 4); box(48, y0, s); hl(57, 70, y0 + 4)
        frames.append(finish(im))
    return frames, (810, 476)


def ghost_frames():
    frames = []
    w, h = 128, 80
    pairs = [(18, 0.8, 2), (33, 0.7, 1), (46, 0.6, 1), (57, 0.5, 0)]
    for a in range(5):
        for c in range(5):
            im = plate(w, h)
            d = ImageDraw.Draw(im)
            for x in range(4, w - 4, 2):            # the floor
                put(im, x, 66, P["v"][2])
            for i in range(c * 2):                  # chorus: shimmer in the air
                y0 = 16 + i * 6
                amp = 0.6 + c * 0.7
                for x in range(3, w - 3):
                    y = int(round(y0 + amp * math.sin(x * 0.22 + i * 1.7)))
                    if dith(x, y, 0.35 + 0.12 * c):
                        put(im, x, y, P["tear"][0] if (x + i) % 5 else P["tear"][1])
            for (off, sc, sh) in reversed(pairs[:a]):
                for side in (-1, 1):
                    cx = 64 + side * off
                    top = 66 - int(60 * sc)
                    if c:
                        hooded(im, cx + side * (1 + c // 2), top, sc, 0, 110)
                    hooded(im, cx, top, sc, sh)
            hooded(im, 64, 66 - int(60 * 0.9), 0.9, 4)
            if c >= 3:                              # glints in the shimmer
                rnd = random.Random(a * 10 + c)
                for _ in range(c * 3):
                    put(im, rnd.randrange(6, w - 6), rnd.randrange(12, 60), P["tear"][2])
            text_px(im, (w - text_w(MOUTHS[a])) // 2, 70, MOUTHS[a], rgba(P["bone"][1]))
            frames.append(finish(im))
    return frames, (684, 150)


def echo_frames():
    frames = []
    w, h = 112, 72
    for m in range(4):
        for f in range(8):
            im = plate(w, h)
            fbr = 0.2 + 0.75 * f / 7
            text_px(im, 12, 3, ECHO_MODES[m], rgba(P["red"]))
            lanes = (32, 56)
            text_px(im, 3, lanes[0] - 9, "L", rgba(P["bone"][0]))
            text_px(im, 3, lanes[1] - 9, "R", rgba(P["bone"][0]))
            for base in lanes:
                for x in range(12, w - 3, 2):
                    put(im, x, base, P["v"][2])

            def bar(x, base, amp, col):
                hh = int(round(amp * 16))
                for y in range(base - hh, base):
                    put(im, x, y, col); put(im, x + 1, y, col)
                if amp > 0.3:
                    put(im, x, base - hh, P["bone"][2]); put(im, x + 1, base - hh, P["bone"][2])
            for base in lanes:
                bar(13, base, 1.0, P["bone"][3])    # the voice itself
            rnd = random.Random(m * 31 + f)
            n, k, x = 0, 1, 20
            while x < w - 5:
                amp = fbr ** k
                if amp < 0.06:
                    break
                col = P["red"] if k <= 1 else P["v"][max(3, 9 - k // 2)]
                if m == 0:
                    bar(x, lanes[0], amp, col); bar(x, lanes[1], amp, col)
                elif m == 1:
                    bar(x, lanes[k % 2], amp, col)
                elif m == 2:
                    jx = x + rnd.randrange(-2, 3)
                    bar(jx, lanes[rnd.randrange(2)], amp * (0.6 + 0.4 * rnd.random()), col)
                else:
                    s = min(1.0, k / 6) * (1 if k % 2 else -1)
                    bar(x, lanes[0], amp * (0.5 + 0.5 * s), col); bar(x, lanes[1], amp * (0.5 - 0.5 * s), col)
                n += 1; k += 1; x += 6
            cap = "NO RETURN" if n == 0 else ("1 RETURN" if n == 1 else "%d RETURNS" % n)
            text_px(im, w - 4 - text_w(cap), 62, cap, rgba(P["bone"][1]))
            frames.append(finish(im))
    return frames, (714, 160)


def crypt_frames():
    frames = []
    w, h = 72, 78        # 36 frames x 312 px stays under the 11430 px strip height proven on the device
    cx = w // 2
    for s in range(6):
        for dk in range(6):
            im = plate(w, h)
            d = ImageDraw.Draw(im)
            for y in range(11, 51):                 # velvet brick wall
                for x in range(1, w - 1):
                    row = (y - 11) // 4
                    mortar = (y - 11) % 4 == 0 or (x + (row % 2) * 4) % 8 == 0
                    put(im, x, y, P["v"][0] if mortar else P["v"][1 + (x * 7 + row * 3) % 3 // 2])
            text_px(im, (w - text_w("DOWN")) // 2, 2, "DOWN", rgba(P["red"]))
            dw = 10 + s * 5
            x0, x1 = cx - dw // 2, cx + dw // 2
            rad = dw // 2
            yt = 30 + (5 - s) * 2
            d.rectangle([x0, yt, x1, 50], fill=rgba(P["void"]))
            d.pieslice([x0, yt - rad, x1, yt + rad], 180, 360, fill=rgba(P["void"]))
            d.arc([x0 - 1, yt - rad - 1, x1 + 1, yt + rad + 1], 180, 360, fill=rgba(P["bone"][0]))
            d.line([(x0 - 1, yt), (x0 - 1, 50)], fill=rgba(P["bone"][0]))
            d.line([(x1 + 1, yt), (x1 + 1, 50)], fill=rgba(P["bone"][0]))
            for k in range(3 + s * 2):              # stairs going away, getting darker
                y = 48 - k * 3
                half = dw // 2 - 1 - k
                if y < yt - rad // 2 or half < 1:
                    break
                col = P["static"][1] if k < 2 else P["v"][max(0, 5 - k // 2)]
                d.line([(cx - half, y), (cx + half, y)], fill=rgba(col))
            for y in range(51, 70):                 # a lit floor, so the dark can be seen spilling over it
                for x in range(1, w - 1):
                    lv = 1 - (y - 51) / 19
                    put(im, x, y, P["v"][3] if dith(x, y, lv) else P["v"][1])
            L = dk * 4                                 # the dark tail, pouring down
            for y in range(51, 51 + L):
                t = (y - 51) / max(1, L)
                half = dw // 2 + int(t * 12)
                for x in range(cx - half, cx + half + 1):
                    edge = abs(x - cx) / max(1, half)
                    if dith(x, y, (1 - t ** 1.5) * (1.0 - 0.6 * edge)):
                        put(im, x, y, P["void"])
                    elif dith(x + 1, y, 0.25 * (1 - t)):
                        put(im, x, y, P["v"][1])
            if dk >= 3:
                rnd = random.Random(s * 7 + dk)
                for _ in range(dk * 2):
                    put(im, rnd.randrange(cx - dw // 2, cx + dw // 2 + 1), rnd.randrange(52, 50 + L), P["tear"][0])
            if dk == 5 and s == 5:                  # something looks back up
                put(im, cx - 3, 62, P["red"]); put(im, cx + 3, 62, P["red"])
            cap = DEPTHS[dk]
            text_px(im, (w - text_w(cap)) // 2, 70, cap, rgba(P["bone"][1]))
            frames.append(finish(im))
    return frames, (948, 80)


def haunt_frames():
    frames = []
    w, h = 112, 60
    cx, cy = 56, 32
    for m in range(5):
        for k in range(6):
            r = k / 5
            im = plate(w, h)
            d = ImageDraw.Draw(im)
            text_px(im, 3, 2, HAUNTS[m], rgba(P["red"] if m else P["bone"][0]))
            text_px(im, 3, 30, "L", rgba(P["bone"][0])); text_px(im, w - 8, 30, "R", rgba(P["bone"][0]))
            for x in range(10, w - 10, 2):
                put(im, x, 52, P["v"][2])
            front = []

            def wisp(x, y, size=1):
                for dy in range(-size, size + 1):
                    for dx in range(-size, size + 1):
                        if abs(dx) + abs(dy) <= size:
                            put(im, x + dx, y + dy, P["tear"][2] if dx == dy == 0 else P["tear"][1])
            if m == 1:        # orbit
                rx, ry = 14 + r * 34, 5 + r * 10
                for a in range(0, 360, 12):
                    put(im, cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)), P["v"][3])
                for a0 in (30, 150, 270):
                    for t in range(6):
                        a = math.radians(a0 - t * 9)
                        pt = (int(cx + rx * math.cos(a)), int(cy + ry * math.sin(a)))
                        (front if pt[1] >= cy else []).append(pt) if t == 0 else put(im, pt[0], pt[1], P["tear"][0])
                        if t == 0 and pt[1] < cy:
                            wisp(*pt)
            elif m == 2:      # swarm
                rnd = random.Random(k + 40)
                for _ in range(3 + k * 3):
                    a = rnd.random() * 2 * math.pi
                    rr = (0.4 + 0.6 * rnd.random()) * (12 + r * 36)
                    x, y = int(cx + rr * math.cos(a)), int(cy + rr * 0.4 * math.sin(a))
                    put(im, x - 1, y, P["tear"][0]); put(im, x - 2, y + rnd.choice((-1, 0, 1)), P["tear"][0])
                    put(im, x, y, P["tear"][2] if rnd.random() < 0.3 else P["tear"][1])
            elif m == 3:      # breathe
                for i in range(1 + k // 2):
                    rr = 12 + i * 7 + r * 10
                    box = [cx - rr, cy - rr * 0.8, cx + rr, cy + rr * 0.8]
                    col = rgba(P["tear"][1] if i == 0 else P["tear"][0])
                    d.arc(box, 140, 220, fill=col); d.arc(box, 320, 400, fill=col)
            elif m == 4:      # flicker: it is here, then there
                off = int(16 + r * 30)
                for side in (-1, 1):
                    ghost = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                    hooded(ghost, cx + side * off, 18, 0.55, 3)
                    gp = ghost.load()
                    for y in range(h):
                        for x in range(w):
                            if gp[x, y][3] and dith(x, y, 0.8):
                                im.putpixel((x, y), gp[x, y])
                    for y in range(8, 52, 3):
                        if (y // 3 + side) % 3:
                            put(im, cx + side * off, y, P["static"][2])
            hooded(im, cx, 18, 0.55, 3 if m else 1)
            for pt in front:
                wisp(*pt)
            frames.append(finish(im))
    return frames, (716, 236)

# --- EYE omens (transparent; each strip draws only its own frames) ---------


def omen_strip(first, length, size, draw):
    w, h = size
    frames = []
    for i in range(OMEN_FRAMES):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        j = i - first
        if 0 <= j < length:
            draw(im, j)
        frames.append(up(im, PX))
    return frames


MOTH = [["..#...#..", ".###.###.", "#########", ".#.###.#.", "....#...."],
        [".........", "..##.##..", ".#######.", "#.#####.#", "....#...."]]
BIRD = [["##.....##", ".##...##.", "..#####..", "...###...", "....#...."],
        [".........", "....#....", "..#####..", ".##.#.##.", "##.....##"]]


def sprite(im, x, y, rows, col, level=1.0):
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch == "#" and dith(x + c, y + r, level):
                put(im, x + c, y + r, col)


def omen_layers():
    """(name, param, frames, origin) for each omen strip."""
    out = []
    first = {n: (a, b) for n, a, b in OMENS}

    def moth(im, j):
        x = 78 - j * 7
        y = 3 + int(j * 0.9 + math.sin(j * 1.7) * 2.5)
        sprite(im, x, y, MOTH[j % 2], P["bone"][2], 1.0 if j < 10 else 0.5)
    out.append(("omen_moth", omen_strip(*first["moth"], (90, 20), moth), (198 * PX, 10 * PX)))

    def eyes(im, j):
        lid = [0, 1, 2, 2, 2, 2, 1, 0][j]
        look = 1 if j == 4 else 0
        for ex in (4, 15):
            if lid == 0:
                put(im, ex, 4, P["v"][6]); put(im, ex + 1, 4, P["v"][6]); put(im, ex + 2, 4, P["v"][6])
            else:
                for dx in range(3):
                    put(im, ex + dx, 4, P["red"])
                    if lid == 2:
                        put(im, ex + dx, 3, P["red"])
                put(im, ex + 1 - look, 4 if lid == 1 else 3, P["flame"])
    out.append(("omen_eyes", omen_strip(*first["eyes"], (24, 8), eyes), (48 * PX, 56 * PX)))

    def figure(im, j):
        level = [0.2, 0.4, 0.7, 1, 1, 1, 1, 0.7, 0.4, 0.15][j]
        for y in range(30):
            t = y / 29
            half = int(1 + y * 0.8) if y < 5 else int(3 + 4 * t)
            for x in range(8 - half, 8 + half + 1):
                if dith(x, y, level):
                    put(im, x, y, P["bone"][0] if abs(x - 8) < half else P["static"][1])
        for y in range(5, 11):
            for x in range(6, 11):
                put(im, x, y, P["void"])
        eye = P["flash"] if j == 5 else P["tear"][1]
        if level >= 0.7:
            put(im, 6, 7, eye); put(im, 10, 7, eye)
    out.append(("omen_figure", omen_strip(*first["figure"], (16, 30), figure), (238 * PX, 34 * PX)))

    def whisper(text, show):
        def draw(im, j):
            lv = show[j]
            if lv:
                small = Image.new("RGBA", im.size, (0, 0, 0, 0))
                text_px(small, 0, 1, text, rgba(P["bone"][2] if lv > 1 else P["bone"][0]))
                sp = small.load()
                for y in range(im.height):
                    for x in range(im.width):
                        if sp[x, y][3] and dith(x, y, 1.0 if lv > 1 else 0.6):
                            im.putpixel((x, y), sp[x, y])
        return draw
    a, n = first["whisper"]
    out.append(("omen_whisper_l", omen_strip(a, n, (36, 9), whisper("DO NOT", [1, 2, 0, 2, 2, 1, 0, 1, 0, 0, 0, 0])), (38 * PX, 26 * PX)))
    out.append(("omen_whisper_r", omen_strip(a, n, (54, 9), whisper("LOOK BACK", [0, 0, 0, 0, 1, 2, 0, 2, 2, 2, 1, 0])), (228 * PX, 76 * PX)))

    HAND = ["..#.#.#.#...", "..#.#.#.#...", "..#.#.#.#.#.", "..#######.#.", "..#########.", "..########..",
            "..#######...", "...#####....", "...#####....", "...####.....", "...####.....", "...####.....",
            "...####.....", "...####.....", "...####.....", "...####.....", "...####.....", "...####.....",
            "...####.....", "...####.....", "...####.....", "...####....."]

    def hand(im, j):
        hgt = [3, 7, 11, 15, 18, 20, 20, 16, 9, 3][j]
        top = 22 - hgt
        for r in range(hgt):
            row = HAND[r]
            for c, ch in enumerate(row):
                if ch == "#":
                    edge = c == 0 or row[c - 1] != "#" or c == len(row) - 1 or row[c + 1] != "#" or r == 0
                    put(im, c, top + r, P["ember"] if edge else P["v"][0])
    out.append(("omen_hand", omen_strip(*first["hand"], (12, 22), hand), (68 * PX, 92 * PX)))

    def bird(im, j):
        sprite(im, 2 + j * 18, 2 + (j % 3 == 1), BIRD[j % 2], P["tear"][1])
        put(im, 2 + j * 18 + 6, 4 + (j % 3 == 1), P["tear"][2])
    out.append(("omen_bird", omen_strip(*first["bird"], (200, 10), bird), (60 * PX, 78 * PX)))
    return out


def meter_frames():
    """A 40-rung ladder, lit from the bottom (one film strip shared by all four meters)."""
    frames = []
    for f in range(N_FRAMES):
        t = f / (N_FRAMES - 1)
        lit_from = 79 - int(round(t * 79))
        im = Image.new("RGBA", (5, 79), (0, 0, 0, 0))
        for y in range(0, 79, 2):
            k = 1 - y / 78
            col = (P["flame"] if k > 0.9 else P["red"] if k > 0.7 else P["v"][8]) if y >= lit_from else P["v"][1]
            for x in range(5):
                im.putpixel((x, y), rgba(col))
        frames.append(up(im, PX))
    return frames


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
    check_views_header()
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
        big = scanlines(up(bg, PX))
        bg_name = "bg_%s.png" % name.lower()
        save(big.convert("RGB"), bg_name)
        tab["componentDefinition"]["backgroundData"] = {
            "version": 1, "focussed": {"version": 1, "colour": "ff000000", "image": ""},
            "unfocussed": {"version": 1, "colour": "ff000000", "image": ""}}
        layers = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": bg_name},
                        "0 0 %d %d" % (W, H))]
        layers += eye_layers(save, pid) if eye else page_layers(name, save, pid)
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
    decoded = 0
    for f in os.listdir(OUT):
        if f.endswith(".png"):
            with Image.open(os.path.join(OUT, f)) as im:
                decoded += im.width * im.height * 4
    print("skins/ written: %d files, %.1f MB on disk, %.0f MB decoded" % (len(os.listdir(OUT)), total / 1e6, decoded / 1e6))


def film_entry(save, pid, name, frames, origin, param, saved=None):
    """An Image FilmStrip layer bound to a parameter (frames laid out at their exact size)."""
    if saved is None or name not in saved:
        save(strip(frames), name)
        if saved is not None:
            saved.add(name)
    w, h = frames[0].size
    e = entry(name[:-4], "Image",
              {"version": 2, "imageType": "FilmStrip", "colour": "0", "image": name,
               "numFrames": len(frames), "handleName": "Data"},
              "%d %d %d %d" % (origin[0], origin[1], w, h),
              remap=[{"key": "Data", "value": "Parameter %d" % pid[param]}])
    e["_preview"] = (frames, origin)
    return e


def eye_layers(save, pid):
    layers = []
    film = lambda name, frames, origin, param: layers.append(film_entry(save, pid, name, frames, origin, param))
    f, o = wings_frames(); film("eye_wings.png", f, o, "Eye Width")
    f, o = wisp_frames(); film("eye_wisp.png", f, o, "Eye Pos")
    f, o = tears_frames(); film("eye_tears.png", f, o, "Eye Tail")
    f, o = eyes_frames(); film("eye_eyes.png", f, o, "Eye In L")
    xs = [FIG_CX - 70, FIG_CX - 40, FIG_CX - 13, FIG_CX + 14, FIG_CX + 44]
    for b in range(5):
        film("eye_flame%d.png" % (b + 1), flame_frames(b + 1), ((xs[b]) * PX, 88 * PX), "Eye Band %d" % (b + 1))
    # Level ladders (film strips: Meter widgets showed only their peak-hold marks on the device).
    mf = meter_frames()
    saved = set()
    for (x, param) in ((17, "Eye In L"), (25, "Eye In R"), (LW - 29, "Eye Out L"), (LW - 21, "Eye Out R")):
        e = film_entry(save, pid, "eye_meter.png", mf, (x * PX, 18 * PX), param, saved)
        e["componentData"]["name"] = "meter " + param.lower()
        layers.append(e)
    for name, frames, origin in omen_layers():
        e = film_entry(save, pid, name + ".png", frames, origin, "Eye Omen")
        e["_preview"] = ("omen",) + e["_preview"]
        layers.append(e)
    return layers


PAGE_VIEWS = {"DRIVE": [("view_drive.png", drive_frames, "View Drive"), ("view_route.png", route_frames, "Route")],
              "GHOSTS": [("view_ghosts.png", ghost_frames, "View Ghosts")],
              "ECHO": [("view_echo.png", echo_frames, "View Echo")],
              "CRYPT": [("view_crypt.png", crypt_frames, "View Crypt")],
              "HAUNT": [("view_haunt.png", haunt_frames, "View Haunt")]}


def page_layers(name, save, pid):
    out = []
    for fname, fn, param in PAGE_VIEWS.get(name, []):
        frames, origin = fn()
        if param in VIEW_FRAMES and len(frames) != VIEW_FRAMES[param]:
            sys.exit("%s: %d frames, expected %d" % (fname, len(frames), VIEW_FRAMES[param]))
        out.append(film_entry(save, pid, fname, frames, origin, param))
    return out


def write_previews(previews, params):
    """Approximate renders of each page for review (fonts differ from the MPC's)."""
    pdir = os.path.join(PROJ, "docs", "preview")
    os.makedirs(pdir, exist_ok=True)
    try:
        f_name = ImageFont.truetype("DejaVuSans.ttf", 22); f_val = ImageFont.truetype("DejaVuSans.ttf", 26)
    except OSError:
        f_name = f_val = ImageFont.load_default()
    sheet, omens, view_sheets, eye_page = [], [], [], None
    for name, big, layers, comps in previews:
        im = big.convert("RGBA").copy()
        demo = {"eye_wings": 0.55, "eye_wisp": 0.7, "eye_tears": 0.6, "eye_eyes": 0.8,
                "meter eye in l": 0.62, "meter eye in r": 0.58, "meter eye out l": 0.74, "meter eye out r": 0.7,
                "view_drive": 7 / 35, "view_route": 0.0, "view_ghosts": 13 / 24, "view_echo": 12 / 31,
                "view_crypt": 21 / 35, "view_haunt": 9 / 29}
        for L, pv in layers:
            if pv is None:
                continue
            if pv[0] == "omen":
                omens.append(pv[1:])
                continue
            frames, origin = pv
            key = L["componentData"]["name"]
            t = demo.get(key, [0.45, 0.8, 0.95, 0.6, 0.35][int(key[-1]) - 1] if key.startswith("eye_flame") else 0.5)
            im.alpha_composite(frames[int(round(t * (len(frames) - 1)))], origin)
            if key.startswith("view_"):
                view_sheets.append((key, frames))
        d = ImageDraw.Draw(im)
        for c in comps:
            cd = c["componentData"]
            x, y, w, h = bounds_of(c)
            p = int(c["handle remapping"]["map"][0]["value"].split()[1]) if c["handle remapping"]["map"] else None
            if p is None:
                continue
            prm = params[p]
            t = 0.5 if prm.get("kind") not in ("bool",) else 1.0
            if cd["type"] in ("knobUni", "knobBi"):
                k = Image.open(os.path.join(OUT, "knob_uni.png" if cd["type"] == "knobUni" else "knob_bi.png"))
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
                n = int(cd["type"][5])
                for k in range(n):
                    img = Image.open(os.path.join(OUT, "seg_%d_%d_%s.png" % (p, k, "on" if k == 0 else "off"))).convert("RGBA")
                    im.alpha_composite(img, (x + 15 + k * (img.width + 4), y + 54))
                d.text((x + 15, y + 8), prm["name"], font=f_name, fill=rgba(P["bone"][1]))
        # MPC tab bar stand-in above the page
        full = Image.new("RGBA", (W, H + 40), rgba(P["void"]))
        ImageDraw.Draw(full).text((12, 8), "KATABASIS  /  " + name, font=f_name, fill=rgba(P["red"]))
        full.alpha_composite(im, (0, 40))
        full.convert("RGB").save(os.path.join(pdir, "%s.png" % name.lower()))
        sheet.append(full)
        if name == "EYE":
            eye_page = im.copy()
    cols = 2
    s = Image.new("RGB", (W * cols // 2, (H + 40) * ((len(sheet) + 1) // cols) // 2))
    for i, im in enumerate(sheet):
        s.paste(im.convert("RGB").resize((W // 2, (H + 40) // 2)), ((i % cols) * W // 2, (i // cols) * (H + 40) // 2))
    s.save(os.path.join(pdir, "all-pages.png"))
    # The omens: every event at its middle frame, on one EYE page (they never all appear at once).
    if eye_page is not None:
        om = eye_page.copy()
        for frames, origin in omens:
            lit = [i for i, f in enumerate(frames) if f.getbbox()]
            om.alpha_composite(frames[lit[len(lit) // 2]], origin)
        om.convert("RGB").save(os.path.join(pdir, "eye-omens.png"))
    # Each page picture across its range: one row per view, up to 8 frames each.
    rows = []
    for key, frames in view_sheets:
        pick = sorted(set(int(round(i * (len(frames) - 1) / 7)) for i in range(8))) if len(frames) > 8 else range(len(frames))
        fw, fh = frames[0].size
        row = Image.new("RGBA", (len(pick) * (fw // 2 + 8), fh // 2 + 8), rgba(P["black"]))
        for n, i in enumerate(pick):
            row.alpha_composite(frames[i].resize((fw // 2, fh // 2), Image.NEAREST), (n * (fw // 2 + 8) + 4, 4))
        rows.append(row)
    if rows:
        vs = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)))
        y = 0
        for r in rows:
            vs.paste(r.convert("RGB"), (0, y)); y += r.height
        vs.save(os.path.join(pdir, "views.png"))
    print("previews in", pdir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdk", default=os.path.expanduser("~/mpc-sdk"))
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()
    build(a.sdk, a.preview)
