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
    "CRYPT": "THE MAGIC MAKER FEEDS IT WHAT YOU SING.",
    "HAUNT": "IT MOVES WHEN YOU ARE NOT LOOKING.",
    "PAN": "THE VOICE WILL NOT STAY WHERE YOU LEFT IT.",
}
SEG_CAPTIONS = {"Route": ["SER", "PAR", "SPLIT"], "Echo Mode": ["STR", "PING", "SCAT", "RISE"],
                "Throw To": ["ECHO", "CRYPT", "BOTH"], "Engine": ["CRYPT", "MAW"],
                "Node": ["CLEAN", "GRIT", "FALL", "RISE"], "Time Move": ["BLEND", "GLIDE", "JUMP"]}

# ---------------------------------------------------------------------------
# An original 5x7 pixel font (capitals, digits, a little punctuation).
# ---------------------------------------------------------------------------
_F = {'A': ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'], 'B': ['####.', '#...#', '#...#', '####.', '#...#', '#...#', '####.'], 'C': ['.####', '#....', '#....', '#....', '#....', '#....', '.####'], 'D': ['####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'], 'E': ['#####', '#....', '#....', '####.', '#....', '#....', '#####'], 'F': ['#####', '#....', '#....', '####.', '#....', '#....', '#....'], 'G': ['.####', '#....', '#....', '#.###', '#...#', '#...#', '.####'], 'H': ['#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'], 'I': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '#####'], 'J': ['....#', '....#', '....#', '....#', '#...#', '#...#', '.###.'], 'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'], 'L': ['#....', '#....', '#....', '#....', '#....', '#....', '#####'], 'M': ['#...#', '##.##', '#.#.#', '#...#', '#...#', '#...#', '#...#'], 'N': ['#...#', '##..#', '#.#.#', '#..##', '#...#', '#...#', '#...#'], 'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'P': ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'], 'Q': ['.###.', '#...#', '#...#', '#...#', '#.#.#', '#..#.', '.##.#'], 'R': ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'], 'S': ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'], 'T': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'], 'U': ['#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'], 'V': ['#...#', '#...#', '#...#', '#...#', '#...#', '.#.#.', '..#..'], 'W': ['#...#', '#...#', '#...#', '#.#.#', '#.#.#', '##.##', '#...#'], 'X': ['#...#', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '#...#'], 'Y': ['#...#', '#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..'], 'Z': ['#####', '....#', '...#.', '..#..', '.#...', '#....', '#####'], '0': ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'], '1': ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'], '2': ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'], '3': ['####.', '....#', '....#', '.###.', '....#', '....#', '####.'], '4': ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'], '5': ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'], '6': ['.###.', '#....', '#....', '####.', '#...#', '#...#', '.###.'], '7': ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'], '8': ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'], '9': ['.###.', '#...#', '#...#', '.####', '....#', '....#', '.###.'], '.': ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..'], ',': ['.....', '.....', '.....', '.....', '.##..', '..#..', '.#...'], '-': ['.....', '.....', '.....', '.###.', '.....', '.....', '.....'], "'": ['..#..', '..#..', '.....', '.....', '.....', '.....', '.....'], '?': ['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..'], '!': ['..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..'], '/': ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'], ':': ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.....'], ' ': ['.....', '.....', '.....', '.....', '.....', '.....', '.....']}
FONT = _F


def text_px(img, x, y, s, col, scale=1, adv=None):
    """Draw pixel text on a low-res canvas (one font pixel = `scale` canvas pixels; `adv` = advance per letter)."""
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
        x += adv or 6 * scale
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
# 0.5.3: 16 frames (was 32) for the EYE readouts; the plugin sends them in 16 steps (kb::kEyeFrames).
N_FRAMES = 16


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
# SDK 1.2 warns about strips over ~12 MB decoded: Ghosts (8 x 4), Echo (4 x 5) and Haunt (5 x 5) were cut from
# 10 x 4, 4 x 6 and 5 x 6 frames in Katabasis 0.5.2 (and film_entry trims transparent borders).
#
# 0.5.3, skin diet: the MPC unpacks every skin picture into a RAM disk each time it loads the skin and
# never frees it until a power-off (Open MPC, Live III, 2026-10). At ~170 MB a load, Katabasis filled a
# Live III's RAM in a session and the whole MPC crackled. Now: fewer frames (Drive 3 x 6, Ghosts 8 x 2,
# Echo 4 x 3, Haunt 5 x 3, EYE readouts 16, omens 33 at half the frame rate): 173 -> 132 MB.
# STRIP_SCALE = 2 would store every film strip at half size (64 MB in all) for the MPC to stretch back to
# the layer's bounds (SDK ui-reference 6.6); the art is 4x pixel art, so no art pixel is lost, but how the
# MPC filters the stretch is not verified on a device yet, so it stays off.
# 0.5.4: on. Vox's Live III still crackled across the whole MPC with Katabasis installed, even after it
# was taken off every track: the filmstrip RAM disk only empties at power-off, so every skin load adds to
# it. The SDK documents that a FilmStrip frame is stretched to the entry's bounds (ui-reference 6.6), so
# half-size strips cost a quarter of the RAM per load. If the stretched art looks soft on the device,
# that is the price; set this back to 1 only together with a bigger frame cut.
DRIVE_LEVELS, ECHO_FB, HAUNT_DEPTH, GHOST_DOUBLE, GHOST_DETUNE = 6, 3, 3, 8, 2
VIEW_FRAMES = {"View Drive": 3 * DRIVE_LEVELS, "View Ghosts": GHOST_DOUBLE * GHOST_DETUNE, "View Echo": 4 * ECHO_FB,
               "View Crypt": 32, "View Haunt": 5 * HAUNT_DEPTH}
# Omens: (name, first frame, frames). Each is drawn from every OMEN_STEP-th step of its original animation
# (moth 12, eyes 8, figure 10, whisper 12, hand 10, bird 11 steps), and the plugin holds a frame twice as long.
OMEN_FRAMES, OMEN_STEP = 33, 2
OMENS = [("moth", 1, 6), ("eyes", 7, 4), ("figure", 11, 5), ("whisper", 16, 6), ("hand", 22, 5), ("bird", 27, 6)]
STRIP_SCALE = 2
STAGES = ["VELVET", "RUST", "FUZZ"]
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
    want = {"View Drive": 3 * c["kDriveLevels"], "View Ghosts": c["kGhostDouble"] * c["kGhostDetune"], "View Echo": 4 * c["kEchoFb"],
            "View Crypt": c["kCryptPre"] * c["kCryptDecay"], "View Haunt": 5 * c["kHauntDepth"]}
    omens = [tuple(map(int, m)) for m in re.findall(r"\{(\d+), (\d+)\}", src.split("kOmens[6]")[1].split(";")[0])]
    if c["kEyeFrames"] != N_FRAMES:
        sys.exit("make_skin.py and src/kb_views.h disagree on the EYE readout frames")
    if c["kAugFrames"] != AUG_FRAMES or c["kAugPanFrames"] != AUG_PAN_FRAMES:
        sys.exit("make_skin.py and src/kb_views.h disagree on the EYE augment frames")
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


def stage_curve(s, x, d):
    g = 1 + 23 * d * d
    if s == 0:
        return math.tanh(x * g + 0.2) - math.tanh(0.2)
    if s == 1:
        v = x * g
        return 0.6 * (1.6 * v / (1 + abs(1.6 * v))) if v > 0 else math.tanh(v)
    v = x * (1 + 40 * d * d)                  # Fuzz: soft clip into a biased tanh (kb_drive.h)
    return math.tanh(2.5 * v / (1 + abs(v)) + 0.12) - math.tanh(0.12)


def drive_frames():
    frames = []
    w, h = 180, 28
    for s in range(3):
        hi, lo = STAGE_COL[s]
        for k in range(DRIVE_LEVELS):
            dv = k / (DRIVE_LEVELS - 1)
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
            pitch = 48 // DRIVE_LEVELS
            for p in range(DRIVE_LEVELS):
                put(im, w - 52 + p * pitch, 5, hi if p <= k and k > 0 else P["v"][2])
                put(im, w - 51 + p * pitch, 5, hi if p <= k and k > 0 else P["v"][2])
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
            k12 = int(round(dv * 11))   # sparks as on the old 12-step scale
            if s == 2 and k12 >= 8:   # Fuzz throws sparks when pushed
                rnd = random.Random(k12)
                for _ in range(k12 - 6):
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
            text_px(im, x + 2, y0 + 1, "VRF"[s], rgba(P["bone"][3]))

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
        else:           # split: Velvet, then Rust and Fuzz side by side
            hl(14, 21, 13); box(22, 9, 0); hl(31, 40, 13); vl(40, 8, 19); vl(70, 8, 19); hl(70, 81, 13)
            for s, y0 in ((1, 4), (2, 15)):
                hl(40, 47, y0 + 4); box(48, y0, s); hl(57, 70, y0 + 4)
        frames.append(finish(im))
    return frames, (810, 476)


def haunt_frames():
    frames = []
    w, h = 112, 60
    cx, cy = 56, 32
    for m in range(5):
        for k in range(HAUNT_DEPTH):
            r = k / (HAUNT_DEPTH - 1)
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
            big = finish(im)
            fine_text(big, 12, 42, HAUNT_SAYS[m], P["bone"][2] if m else P["bone"][1])
            frames.append(big)
    return frames, (716, 236)

# --- shared helpers for layered pictures ------------------------------------


def clamp01(v):
    return max(0.0, min(1.0, v))


def blank(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def blit_dither(dst, src, level, ox=0, oy=0):
    """Composite src onto dst through an ordered-dither mask (level 0..1): a pixel-art fade."""
    if level <= 0:
        return
    sp = src.load()
    for y in range(src.height):
        for x in range(src.width):
            p = sp[x, y]
            if p[3] and (level >= 1 or dith(x + ox, y + oy, level)):
                X, Y = x + ox, y + oy
                if 0 <= X < dst.width and 0 <= Y < dst.height:
                    dst.putpixel((X, Y), p)


def ellipse_fill(im, cx, cy, rx, ry, col, level=1.0):
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            if rx > 0 and ry > 0 and ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0 and dith(x, y, level):
                put(im, x, y, col)


def candle(im, x, y, lit=1.0):
    """A small candle whose flame sits at (x, y)."""
    for k in range(1, 6):
        put(im, x, y + k, P["bone"][1] if k < 5 else P["bone"][0])
    put(im, x, y, P["flame"]); put(im, x, y - 1, P["ember"])
    if lit > 0.5:
        for (dx, dy) in ((-1, 0), (1, 0), (0, -2)):
            put(im, x + dx, y + dy, P["red"], 150)

# --- GHOSTS: faces that open up as Double rises ------------------------------
GHOST_ORIGIN = (174, 24)      # low-res page coords
GHOST_SIZE = (120, 92)
DOUBLE_FRAMES = 16
CHORUS_SIZE = (120, 40)


def face(im, cx, cy, s, o, seed=0, robe_to=None):
    """A hooded face. o = 0 (calm: slit eyes, closed mouth) .. 1 (eyes wide, jaw hanging, teeth)."""
    rnd = random.Random(seed)
    fw, fh = 15 * s, 20 * s
    jaw = fh * (1 + 0.35 * o)
    # hood and robe
    top = cy - fh - 6 * s
    bottom = robe_to if robe_to is not None else cy + jaw + 6 * s
    for y in range(int(top), int(bottom) + 1):
        if y < cy - fh * 0.2:
            t = (y - top) / max(1, (cy - fh * 0.2 - top))
            half = (fw + 5 * s) * math.sqrt(max(0.0, t * (2 - t))) if t < 1 else fw + 5 * s
        else:
            half = fw + 5 * s + max(0, y - (cy + jaw * 0.6)) * 0.8
        for x in range(int(cx - half), int(cx + half) + 1):
            edge = abs(x - cx) / max(1, half)
            sh = 2 + int(2 * (1 - edge)) + (1 if edge > 0.9 else 0)
            put(im, x, y, P["v"][min(9, sh)])
    # the face
    for y in range(int(cy - fh), int(cy + jaw) + 1):
        ry = fh if y < cy else jaw
        for x in range(int(cx - fw), int(cx + fw) + 1):
            e = ((x - cx) / fw) ** 2 + ((y - cy) / ry) ** 2
            if e <= 1.0:
                col = P["bone"][2] if e < 0.45 else P["bone"][1]
                if y < cy - fh * 0.45:              # shadow of the hood
                    col = P["bone"][0] if dith(x, y, 0.6) else P["static"][1]
                if e > 0.82:
                    col = P["bone"][0]
                put(im, x, y, col)
    # eyes
    ey = cy - fh * 0.15
    ew, eh = 1.6 + 2.6 * o * s + 0.6 * s, 0.35 + 2.8 * o * s
    for side in (-1, 1):
        ex = cx + side * fw * 0.42
        ellipse_fill(im, ex, ey, ew + 1.5 * s, eh + 1.2 * s + 0.6, P["v"][0])      # socket
        if eh < 0.9:
            for x in range(int(ex - ew), int(ex + ew) + 1):
                put(im, x, ey, P["v"][6])
            put(im, ex, ey, P["red"])
        else:
            ellipse_fill(im, ex, ey, ew, eh, P["bone"][3])
            if o > 0.8:                               # bloodshot
                for _ in range(int(6 * s)):
                    a = rnd.random() * 2 * math.pi
                    put(im, ex + math.cos(a) * ew * 0.8, ey + math.sin(a) * eh * 0.8, P["red"])
            pr = max(0.5, 1.4 * s * (1 - 0.6 * o))   # pupils shrink as it stares
            ellipse_fill(im, ex, ey + 0.3, pr, pr, P["red"] if o > 0.5 else P["void"])
            put(im, ex, ey, P["void"] if o > 0.5 else P["red"])
        if o > 0.7:                                   # black tears
            for k in range(int((o - 0.7) * 50 * s)):
                put(im, ex + (1 if k % 7 > 4 else 0) * side, ey + eh + 1 + k, P["void"])
    # mouth
    mw = fw * (0.26 + 0.24 * o)
    mh = 0.5 + o * jaw * 0.62
    my = cy + jaw * 0.42
    if mh < 1.5:
        for x in range(int(cx - mw), int(cx + mw) + 1):
            put(im, x, my + (1 if abs(x - cx) > mw * 0.6 else 0), P["v"][0])
    else:
        mt, mb = my - mh * 0.3, my + mh * 0.7
        ellipse_fill(im, cx, (mt + mb) / 2, mw, (mb - mt) / 2, P["void"])
        ellipse_fill(im, cx, mb - (mb - mt) * 0.22, mw * 0.5, (mb - mt) * 0.14, P["v"][4])   # throat
        t = clamp01((o - 0.2) / 0.8)
        if t > 0:
            gum = P["v"][6]
            for x in range(int(cx - mw * 0.9), int(cx + mw * 0.9) + 1):
                rows = math.sqrt(max(0.0, 1 - ((x - cx) / mw) ** 2))
                yt = (mt + mb) / 2 - (mb - mt) / 2 * rows
                yb = (mt + mb) / 2 + (mb - mt) / 2 * rows
                if t > 0.3:
                    put(im, x, yt, gum); put(im, x, yb, gum)
                if (x - int(cx)) % 2 == 0:
                    L = 1 + t * (mb - mt) * 0.3 + rnd.choice((0, 0, 1)) * t * 2
                    if abs(abs(x - cx) - mw * 0.5) < 1 and t > 0.55:
                        L += 2 + 2 * t * s                    # fangs
                    for k in range(int(L)):
                        put(im, x, yt + 1 + k, P["bone"][3] if k < L - 1 else P["bone"][2])
                    for k in range(int(L * 0.7)):
                        put(im, x, yb - 1 - k, P["bone"][3] if k < L * 0.7 - 1 else P["bone"][2])
    if o > 0.85:                                      # the face starts to crack
        for side in (-1, 1):
            x, y = cx + side * fw * 0.6, ey + eh
            for k in range(int(6 * s)):
                put(im, x, y, P["static"][1])
                x += side * rnd.choice((0, 1)); y += 1


def hooded_maw(img, cx, top, scale, shade_shift, o, seed=0, gore=0.0):
    """The GHOSTS figure: the cowl and empty face with two small blue eyes. As o rises the head
    tips back (face and eyes ride up and flatten) and a mouth tears open below the chin, ringed with teeth.
    gore (Detune, 0..1): the eyes burn brighter, the teeth bleed and small bloody tongues hang out."""
    rnd = random.Random(seed)
    px = img.load()
    W_, H_ = img.width, img.height

    def P_(x, y, c):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W_ and 0 <= y < H_:
            px[x, y] = rgba(c)
    h = int(60 * scale)
    lift = 5 * o * scale                     # the hood's peak tips back
    for y in range(top, top + h):
        t = (y - top) / h
        half = int((3 + 14 * t ** 0.8) * scale) if t > 0.1 else int(1 + 30 * t * scale)
        if y < top + lift:                   # a flatter crown as it tips back
            half = int(half + (top + lift - y) * 0.9)
        for x in range(cx - half, cx + half + 1):
            edge = abs(x - cx) / max(1, half)
            sh = max(0, min(9, shade_shift + int(2 * (1 - edge))))
            P_(x, y, P["v"][sh])
    # the face: a void that rides up and flattens as the head goes back
    fy = top + 15 * scale - 4 * o * scale
    fh = 7 * scale * (1 - 0.45 * o)
    for y in range(int(fy - fh), int(fy + fh) + 1):
        d = abs(y - fy) / max(0.5, fh)
        half = max(1, int((5 - d * 7 / 3) * scale))
        for x in range(cx - half, cx + half + 1):
            P_(x, y, P["void"])
    ey = fy - fh * 0.25
    for ex in (cx - int(4 * scale * (1 - 0.2 * o)), cx + int(4 * scale * (1 - 0.2 * o))):
        if gore > 0:                          # the glow around each eye
            r = 1 + gore * 2.2 * scale
            for dy in range(-int(r) - 1, int(r) + 2):
                for dx in range(-int(r) - 1, int(r) + 2):
                    dist = abs(dx) + abs(dy)
                    if 0 < dist <= r and dith(int(ex + dx), int(ey + dy), gore * 0.9 * (1 - dist / (r + 1))):
                        P_(ex + dx, ey + dy, P["tear"][1] if dist <= r / 2 else P["tear"][0])
        eye = P["tear"][1] if shade_shift > 2 else P["tear"][0]
        if gore > 0.3:
            eye = P["flash"] if gore > 0.8 else P["tear"][2]
        P_(ex, ey, eye)

    def tongue(x0, y0, L, wd):
        """A small bloody tongue hanging from (x0, y0)."""
        for k in range(int(L)):
            sway = math.sin(k * 0.6 + seed) * 0.6
            for dx in range(-int(wd), int(wd) + 1):
                col = (196, 72, 84) if abs(dx) < wd or wd == 0 else (128, 30, 44)   # flesh
                if k == int(L) - 1:
                    col = P["red"]
                P_(x0 + dx + sway, y0 + k, col)
        if gore > 0.6:
            for k in range(int(2 + 3 * gore)):
                P_(x0 + math.sin(int(L) * 0.6 + seed) * 0.6, y0 + L + k, P["red"])
    if o < 0.06:
        if gore > 0.5:
            tongue(cx, fy + fh * 0.9, 1 + gore * 2 * scale, 0)
        return
    # the mouth, under the chin, down the throat
    yt = fy + fh * 0.7
    mh = 2 + o * 26 * scale
    mw = (1.5 + 5.5 * o) * scale
    cy = yt + mh / 2
    if o < 0.18:                             # first a seam
        for y in range(int(yt), int(yt + mh)):
            P_(cx + (1 if (y // 2) % 2 else 0), y, P["v"][0])
        if gore > 0.3:
            tongue(cx, yt + mh, 1 + gore * 3 * scale, 0)
        return
    ry = mh / 2
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - mw) - 1, int(cx + mw) + 2):
            e = ((x - cx) / mw) ** 2 + ((y - cy) / ry) ** 2
            if e <= 1.0:
                throat = ((x - cx) / mw) ** 2 + ((y - cy - ry * 0.35) / (ry * 0.5)) ** 2 < 0.5 * o
                P_(x, y, P["v"][8] if e > 0.8 else (P["v"][3] if throat else P["void"]))
    tl = 1 + o * 4.5 * scale                 # crooked fangs all the way round, pointing in
    for a in range(0, 360, 24):
        if rnd.random() < 0.25:
            continue
        r = math.radians(a + rnd.uniform(-6, 6))
        L = tl * (0.5 + 0.8 * rnd.random())
        for k in range(int(L)):
            f = 1 - (k + 0.8) / max(mw, ry)
            x = cx + math.cos(r) * mw * f
            y = cy + math.sin(r) * ry * (1 - (k + 0.8) / ry)
            bloody = gore > 0 and rnd.random() < gore * 0.7 and k >= L - 2
            P_(x, y, P["red"] if bloody else (P["bone"][3] if k < L - 1 else P["bone"][2]))
    if o > 0.6:                              # drool (blood, once Detune is up)
        for _ in range(int(3 * o * scale)):
            x = cx + rnd.uniform(-mw * 0.6, mw * 0.6)
            for k in range(rnd.randrange(2, int(4 + 6 * o))):
                if gore > 0.5:
                    P_(x, cy + ry + k, P["red"] if k < 3 else P["v"][6])
                else:
                    P_(x, cy + ry + k, P["bone"][1] if k < 2 else P["v"][1])
    if gore > 0:                             # tongues lolling over the lower teeth
        tongue(cx + rnd.choice((-1, 0, 1)) * mw * 0.25, cy + ry * 0.55, ry * 0.45 + gore * (3 + 6 * o) * scale,
               max(0, int(0.6 * scale + 0.5 * o)))
        if gore > 0.5:                       # blood running from the lips
            for _ in range(int(2 + 4 * gore)):
                a = rnd.uniform(0.15, 0.85) * math.pi
                x, y = cx + math.cos(a) * mw, cy + math.sin(a) * ry
                for k in range(rnd.randrange(1, int(3 + 5 * gore))):
                    P_(x, y + k, P["red"] if k < 2 else P["v"][6])
    if o > 0.85:                             # it opens past the hood
        for side in (-1, 1):
            for k in range(int(4 * scale)):
                P_(cx + side * (mw + k), cy + rnd.choice((-1, 0, 1)), P["v"][0])


GHOST_MAW_PAIRS = [(30, 14, 0.95, 1, 1), (48, 10, 0.8, 5, 1), (16, 2, 0.7, 9, 0)]   # (x offset, top, scale, first frame, shade)


_GHOST_CACHE = []


def ghost_face_frames():
    """View Ghosts: Double (GHOST_DOUBLE steps) x Detune (GHOST_DETUNE steps). Returns whole frames (cached)."""
    if _GHOST_CACHE:
        return _GHOST_CACHE[0]
    frames = []
    w, h = GHOST_SIZE
    nd, ng = GHOST_DOUBLE, GHOST_DETUNE
    for fi in range(nd):
        o = fi / (nd - 1)
        f = int(round(o * (DOUBLE_FRAMES - 1)))   # pair fade-ins keep their old 16-step timing
        for g in range(ng):
            gore = g / (ng - 1)
            im = blank(w, h)
            ImageDraw.Draw(im).rectangle([0, 0, w - 1, h - 1], fill=rgba(P["void"]))
            for x in range(4, w - 4, 2):
                put(im, x, 82, P["v"][2])
            shown = 0
            for (dx, top, sc, first, sh) in (GHOST_MAW_PAIRS[2], GHOST_MAW_PAIRS[1], GHOST_MAW_PAIRS[0]):
                lv = clamp01((f - first + 1) / 3)
                if lv <= 0:
                    continue
                shown += 1 if lv > 0.5 else 0
                for side in (-1, 1):
                    tmp = blank(w, h)
                    hooded_maw(tmp, 60 + side * dx, top, sc, sh, clamp01(o * 1.1), seed=first * 3 + side, gore=gore)
                    blit_dither(im, tmp, lv)
            hooded_maw(im, 60, 8, 1.25, 4, o, seed=1, gore=gore)
            d = ImageDraw.Draw(im)
            d.rectangle([0, 83, w - 1, h - 1], fill=rgba(P["void"]))
            cap = "THEY ARE ALL SINGING" if fi == nd - 1 else MOUTHS[min(4, shown)]
            if g == ng - 1 and fi < nd - 1:
                cap = "THEY ARE HUNGRY"
            text_px(im, (w - text_w(cap)) // 2, 84, cap, rgba(P["red"] if (fi == nd - 1 or g == ng - 1) else P["bone"][1]))
            frm = plate(w, h)
            frm.alpha_composite(im.crop((1, 1, w - 1, h - 1)), (1, 1))
            frames.append(finish(frm))
    _GHOST_CACHE.append((frames, (GHOST_ORIGIN[0] * PX, GHOST_ORIGIN[1] * PX)))
    return _GHOST_CACHE[0]


def ghost_face_band(top_half):
    """The faces strip in two bands, so 40 frames stay well under the device's strip-height limit."""
    frames, (ox, oy) = ghost_face_frames()
    hh = frames[0].height // 2
    y0, y1 = (0, hh) if top_half else (hh, frames[0].height)
    return [f.crop((0, y0, f.width, y1)) for f in frames], (ox, oy + y0)


def ghost_shimmer_frames():
    """Chorus (8 steps): blue breath drifting over the heads."""
    frames = []
    w, h = CHORUS_SIZE
    for i in range(8):
        c = i * 3 / 7
        im = blank(w, h)
        for k in range(int(round(c * 2))):
            y0 = 6 + k * 5
            for x in range(2, w - 2):
                y = int(round(y0 + 3.3 * math.sin(x * 0.22 + k * 1.9)))
                if dith(x + k, y, 0.3 + 0.1 * c):
                    put(im, x, y, P["tear"][0] if (x + k) % 5 else P["tear"][1])
        rnd = random.Random(i)
        for _ in range(int(c * 4)):
            put(im, rnd.randrange(3, w - 3), rnd.randrange(2, h - 2), P["tear"][2])
        frames.append(scanlines(up(im, PX)))
    return frames, ((GHOST_ORIGIN[0]) * PX, (GHOST_ORIGIN[1] + 2) * PX)


# --- ECHO: a corridor where your voice comes back ----------------------------
COR = (168, 14, 302, 140)          # corridor box (low-res page coords)
VP_BACK = (225, 48, 245, 72)       # the far doorway


def corridor_ring(d):
    """The corridor's cross-section rectangle at depth d (0 = front, 1 = far door)."""
    return tuple(a + (b - a) * d for a, b in zip(COR, VP_BACK))


def draw_corridor(img):
    """Static: a velvet hallway with a checker floor, drawn into the ECHO page background."""
    x0, y0, x1, y1 = COR
    bx0, by0, bx1, by1 = VP_BACK
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            ds = {"floor": (y1 - y) / (y1 - by1), "ceil": (y - y0) / (by0 - y0),
                  "left": (x - x0) / (bx0 - x0), "right": (x1 - x) / (x1 - bx1)}
            side = min(ds, key=ds.get)
            d = ds[side]
            if d >= 1:
                put(img, x, y, P["void"]); continue
            z = 1 / (1 - d * 0.93)
            band = int(z * 2.2)
            fade = (1 - d) ** 0.8
            if side == "floor":
                rx0, _, rx1, _ = corridor_ring(d)
                u = (x - (rx0 + rx1) / 2) / max(1, (rx1 - rx0) / 2)
                on = (band + int((u + 1) * 4)) % 2 == 0
                col = P["bone"][1] if on else P["static"][0]
            elif side == "ceil":
                col = P["v"][1] if band % 3 else P["v"][2]
            else:
                col = P["v"][4] if band % 2 else P["v"][2]
            col = tuple(int(c * fade) for c in col)
            if side in ("left", "right") and band % 4 == 3:
                col = tuple(int(c * fade) for c in P["bone"][0])   # door frames along the walls
            put(img, x, y, col)
    d = ImageDraw.Draw(img)
    d.rectangle(list(COR), outline=rgba(P["v"][3]))


ECHO_FIG = (168, 40, 135, 101)     # figures layer: x, y, w, h (low-res)


def echo_figure_frames():
    """View Echo: mode (4) x feedback (ECHO_FB). Each repeat is a figure further down the corridor."""
    frames = []
    fx, fy, w, h = ECHO_FIG
    for m in range(4):
        for f in range(ECHO_FB):
            im = blank(w, h)
            fbr = 0.25 + 0.7 * f / (ECHO_FB - 1)
            rnd = random.Random(m * 17 + f)
            n, k = 0, 1
            figs = []
            while True:
                amp = fbr ** k
                d = 1 - 0.85 * 0.75 ** (k - 1)      # each return further down the hall
                if amp < 0.08 or d > 0.93:
                    break
                rx0, ry0, rx1, ry1 = corridor_ring(d)
                half = (rx1 - rx0) / 2
                lat = 0.14 * (1 if k % 2 else -1)   # straight: in single file, peeking past each other
                lift = 0
                if m == 1:
                    lat = 0.45 if k % 2 else -0.45
                elif m == 2:
                    lat = rnd.uniform(-0.6, 0.6)
                elif m == 3:
                    lat = (0.12 * k) * (1 if k % 2 else -1); lift = k * 2.5 * (1 - d)
                figs.append(((rx0 + rx1) / 2 + lat * half, ry1 - lift, 1 - d, amp))
                n += 1; k += 1
            for (cx, feet, sc, amp) in reversed(figs):     # far ones first
                hgt = 60 * sc * 0.65
                tmp = blank(w, h)
                hooded(tmp, int(cx - fx), int(feet - hgt - fy), sc * 0.65, 2)
                blit_dither(im, tmp, min(1.0, amp * 1.3))
            d = ImageDraw.Draw(im)
            cap = "NO RETURN" if n == 0 else ("1 RETURN" if n == 1 else "%d RETURNS" % n)
            d.rectangle([1, h - 9, w - 2, h - 2], fill=rgba(P["void"]))
            text_px(im, 3, h - 8, ECHO_MODES[m], rgba(P["red"]))
            text_px(im, w - 3 - text_w(cap), h - 8, cap, rgba(P["bone"][1]))
            frames.append(scanlines(up(im, PX)))
    return frames, (fx * PX, fy * PX)


def echo_veil_frames():
    """Echo (mix): the less echo, the darker the corridor."""
    frames = []
    x0, y0, x1, y1 = COR
    w, h = x1 - x0 + 1, y1 - y0 + 1
    for i in range(6):
        im = blank(w, h)
        lv = (1 - i / 5) * 0.9
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                if dith(x, y, lv):
                    put(im, x, y, P["void"])
        frames.append(up(im, PX))
    return frames, (x0 * PX, y0 * PX)


def echo_glow_frames():
    """Echo Tone: the colour of the light on the floor (dark = dying red, bright = cold white)."""
    frames = []
    w, h = 90, 34
    for i in range(6):
        t = i / 5
        col = tuple(int(a + (b - a) * t) for a, b in zip(P["v"][6], (176, 226, 255)))
        im = blank(w, h)
        for y in range(h):
            for x in range(w):
                e = ((x - w / 2) / (w / 2)) ** 2 + ((y - h * 0.55) / (h * 0.45)) ** 2
                if e < 1 and dith(x, y, (1 - e) * (0.35 + 0.25 * t)):
                    put(im, x, y, col)
        frames.append(scanlines(up(im, PX)))
    return frames, (190 * PX, 104 * PX)


def echo_bulb_frames():
    """Wobble: the bulb hanging over the corridor swings (ghost positions show the arc)."""
    frames = []
    w, h = 40, 26
    px0, py0, L = 20, 0, 15
    for i in range(6):
        im = blank(w, h)
        amp = math.radians(38 * i / 5)
        for g, a in enumerate((-amp, -amp * 0.5, amp * 0.5, amp)):
            if amp == 0:
                break
            bx, by = px0 + math.sin(a) * L, py0 + math.cos(a) * L
            put(im, bx, by, P["bone"][0])
        bx, by = px0 + math.sin(amp) * L, py0 + math.cos(amp) * L
        for k in range(L):
            put(im, px0 + math.sin(amp) * k, py0 + math.cos(amp) * k, P["static"][1])
        ellipse_fill(im, bx, by + 1, 1.6, 1.6, P["bone"][3])
        put(im, bx, by + 1, P["flash"])
        for (dx, dy) in ((-2, 1), (2, 1), (0, 3)):
            put(im, bx + dx, by + dy, P["flame"], 120)
        frames.append(scanlines(up(im, PX)))
    return frames, (215 * PX, 15 * PX)


def echo_clock_frames():
    """Echo Time: a clock on the wall; the longer the echo, the longer the pendulum."""
    frames = []
    w, h = 22, 40
    for i in range(12):
        t = i / 11
        im = blank(w, h)
        d = ImageDraw.Draw(im)
        d.rectangle([3, 0, w - 4, h - 1], fill=rgba(P["v"][1]), outline=rgba(P["bone"][0]))
        cx, cy, r = w // 2, 9, 6
        ellipse_fill(im, cx, cy, r, r, P["bone"][2])
        for a in range(0, 360, 30):
            put(im, cx + math.cos(math.radians(a)) * (r - 1), cy + math.sin(math.radians(a)) * (r - 1), P["bone"][0])
        a = math.radians(-90 + 330 * t)
        for k in range(r - 1):
            put(im, cx + math.cos(a) * k, cy + math.sin(a) * k, P["void"])
        for k in range(3):
            put(im, cx, cy - k, P["red"])
        L = 4 + int(t * 20)
        d.line([(cx, 16), (cx, 16 + L)], fill=rgba(P["bone"][0]))
        ellipse_fill(im, cx, 17 + L, 1.5, 1.5, P["flame"] if t > 0.5 else P["bone"][1])
        frames.append(scanlines(up(im, PX)))
    return frames, (172 * PX, 56 * PX)


def echo_sync_frames(names):
    """Echo Sync: a brass plate over the clock face with the division; nothing when Free."""
    frames = []
    w, h = 32, 11
    for i, nm in enumerate(names):
        im = blank(w, h)
        if i > 0:
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, w - 1, h - 1], fill=rgba(P["v"][0]), outline=rgba(P["bone"][2]))
            text_px(im, (w - text_w(nm)) // 2, 2, nm, rgba(P["flame"]))
        frames.append(scanlines(up(im, PX)))
    return frames, (167 * PX, 59 * PX)


def echo_hush_frames():
    """Duck: something at the front puts a finger to its lips."""
    frames = []
    w, h = 24, 44
    for i in range(6):
        im = blank(w, h)
        if i:
            tmp = blank(w, h)
            hooded(tmp, 12, 4, 0.55, 2)
            for y in range(20, 30):                        # pale finger over the mouth
                put(tmp, 12, y, P["bone"][3]); put(tmp, 13, y, P["bone"][2])
            for y in range(28, 33):
                for x in range(10, 16):
                    put(tmp, x, y, P["bone"][1])
            blit_dither(im, tmp, i / 5)
        frames.append(scanlines(up(im, PX)))
    return frames, (276 * PX, 96 * PX)

# --- CRYPT: a vaulted chamber where the sound rings ---------------------------
CH = (238, 12, 68, 128)            # chamber: x, y, w, h (low-res page coords)
SINGER = (24, 116)                 # inside the chamber
MOUTH = (24, 104)


def crypt_room_frames():
    """Size: from a cell to a cathedral. Stone, a vault, pillars when it is big, the singer."""
    frames = []
    _, _, w, h = CH
    for s in range(6):
        im = plate(w, h)
        for y in range(1, h - 1):                           # stone blocks
            for x in range(1, w - 1):
                row = y // 5
                mortar = y % 5 == 0 or (x + (row % 2) * 5) % 10 == 0
                put(im, x, y, P["static"][0] if mortar else (P["static"][1] if (x * 3 + row * 7) % 11 else P["static"][2]))
        aw = 26 + s * 8
        x0, x1 = w // 2 - aw // 2, w // 2 + aw // 2
        yt = 64 - s * 9
        d = ImageDraw.Draw(im)
        d.rectangle([x0, yt, x1, 116], fill=rgba(P["v"][0]))
        d.pieslice([x0, yt - aw // 2, x1, yt + aw // 2], 180, 360, fill=rgba(P["v"][0]))
        for k in range(0, 3):                               # vault ribs
            d.arc([x0 + k * 4, yt - aw // 2 + k * 4, x1 - k * 4, yt + aw // 2 - k * 4], 180, 360, fill=rgba(P["v"][2 + k]))
        if s >= 3:
            for px_ in (x0 + 4, x1 - 6):
                d.rectangle([px_, yt, px_ + 2, 115], fill=rgba(P["static"][1]))
        for y in range(116, h - 1):                         # floor
            for x in range(1, w - 1):
                put(im, x, y, P["bone"][0] if (x // 4 + y // 2) % 2 else P["static"][0])
        hooded(im, SINGER[0], SINGER[1] - 17, 0.28, 3)
        text_px(im, (w - text_w("REVERB")) // 2, 3, "REVERB", rgba(P["red"]))
        frames.append(finish(im))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_wave_frames():
    """Decay: rings of sound rising from the singer; the longer the decay, the more rings."""
    frames = []
    _, _, w, h = CH
    for k in range(8):
        im = blank(w, h)
        n = 2 + k
        for i in range(n):
            r = 6 + i * 7
            lv = 1 - i / (n + 1)
            col = P["bone"][3] if i < 2 else P["bone"][2] if i < 4 else P["bone"][1] if i < 7 else P["bone"][0]
            for a in range(180, 361, 2):
                x = MOUTH[0] + r * math.cos(math.radians(a)) * 1.2
                y = MOUTH[1] + r * math.sin(math.radians(a))
                if 1 <= x < w - 1 and 12 <= y < h - 1 and dith(int(x), int(y), lv):
                    put(im, x, y, col)
        frames.append(scanlines(up(im, PX)))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_drape_frames():
    """Damping: heavy velvet hangs from the walls and soaks up the bright end."""
    frames = []
    _, _, w, h = CH
    for i in range(6):
        im = blank(w, h)
        L = 4 + i * 16
        for side in (0, 1):
            for y in range(12, 12 + L):
                hem = (12 + L - y)
                wd = 9 if hem > 4 else 9 - (4 - hem) * 2
                for k in range(max(1, wd)):
                    x = 1 + k if side == 0 else w - 2 - k
                    put(im, x, y, P["v"][4 + int(2 * (1 + math.sin((k + y * 0.2) * 1.3)))])
        frames.append(scanlines(up(im, PX)))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_dark_frames():
    """Dark Tail: darkness climbs the walls, and at the top of the knob, pale hands reach out of it."""
    frames = []
    _, _, w, h = CH
    for i in range(6):
        im = blank(w, h)
        H = i * 18
        for y in range(h - 2, h - 2 - H, -1):
            t = (h - 2 - y) / max(1, H)
            for x in range(1, w - 1):
                if dith(x, y, (1 - t) * 0.95):
                    put(im, x, y, P["void"])
        if i >= 3:
            rnd = random.Random(i)
            for _ in range(i - 1):
                x = rnd.randrange(6, w - 6)
                top = h - 2 - int(H * (0.5 + 0.3 * rnd.random()))
                for y in range(top, h - 2):
                    put(im, x, y, P["bone"][0])
                for f in (-2, -1, 1, 2):
                    for k in range(3 - abs(f) // 2):
                        put(im, x + f, top - k, P["bone"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_pit_frames():
    """Abyss: the floor opens; something an octave down glows at the bottom."""
    frames = []
    w, h = 30, 14
    for i in range(6):
        im = blank(w, h)
        hw = i * 2.6
        for y in range(1, h):
            for x in range(w):
                if abs(x - w / 2) <= hw * (1 - y / (h * 1.6)):
                    put(im, x, y, P["v"][min(9, 2 + y // 2)] if y > h - 4 and i > 2 else P["void"])
        frames.append(scanlines(up(im, PX)))
    return frames, ((CH[0] + 30) * PX, (CH[1] + 114) * PX)


def crypt_censer_frames():
    """Crypt Mod: a censer on a chain swings from the vault and trails smoke."""
    frames = []
    w, h = 30, 40
    for i in range(6):
        im = blank(w, h)
        a = math.radians(30 * i / 5)
        L = 26
        for g in (-1, 1):
            if i:
                put(im, 15 + math.sin(g * a) * L, math.cos(a) * L, P["static"][1])
        for k in range(L):
            put(im, 15 + math.sin(a) * k, math.cos(a) * k, P["static"][2] if k % 2 else P["static"][1])
        bx, by = 15 + math.sin(a) * L, math.cos(a) * L
        ellipse_fill(im, bx, by + 2, 2.2, 2, P["bone"][1])
        put(im, bx, by + 2, P["ember"])
        for k in range(i * 2):
            put(im, bx - math.sin(a) * k * 0.8 + (k % 2), by - 1 - k, P["static"][2] if k < 4 else P["static"][1])
        frames.append(scanlines(up(im, PX)))
    return frames, ((CH[0] + 19) * PX, (CH[1] + 12) * PX)


def crypt_candle_frames():
    """Crypt Width: two candles on the floor, further apart as the tail gets wider."""
    frames = []
    _, _, w, _ = CH
    for i in range(6):
        im = blank(w, 10)
        off = 6 + i * 5
        for x in (w // 2 - off, w // 2 + off):
            candle(im, min(w - 2, max(1, x)), 2)
        frames.append(scanlines(up(im, PX)))
    return frames, (CH[0] * PX, (CH[1] + 106) * PX)


def crypt_freeze_frames():
    """Freeze: frost over everything and the word FROZEN."""
    frames = []
    _, _, w, h = CH
    for i in range(2):
        im = blank(w, h)
        if i:
            rnd = random.Random(3)
            for y in range(1, h - 1):
                for x in range(1, w - 1):
                    e = min(x, y, w - 1 - x, h - 1 - y)
                    if e < 9 and rnd.random() < (9 - e) / 14:
                        put(im, x, y, P["tear"][2] if rnd.random() < 0.4 else P["tear"][1])
            ImageDraw.Draw(im).rectangle([w // 2 - 20, 54, w // 2 + 20, 64], fill=rgba(P["void"]))
            text_px(im, (w - text_w("FROZEN")) // 2, 56, "FROZEN", rgba(P["tear"][2]))
        frames.append(scanlines(up(im, PX)))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_veil_frames():
    """Crypt (mix): with less reverb, the chamber fades into the dark."""
    frames = []
    _, _, w, h = CH
    for i in range(6):
        im = blank(w, h)
        lv = (1 - i / 5) * 0.85
        for y in range(12, h - 1):
            for x in range(1, w - 1):
                if dith(x, y, lv):
                    put(im, x, y, P["void"])
        frames.append(up(im, PX))
    return frames, (CH[0] * PX, CH[1] * PX)


def crypt_graph_frames():
    """View Crypt: predelay (4) x decay (8) as an envelope: the voice, a gap, then the tail."""
    frames = []
    w, h = 68, 58
    for p in range(4):
        for k in range(8):
            im = plate(w, h)
            text_px(im, (w - text_w("REVERB TAIL")) // 2, 2, "REVERB TAIL", rgba(P["bone"][1]))
            base = 48
            d = ImageDraw.Draw(im)
            d.line([(3, base), (w - 4, base)], fill=rgba(P["v"][3]))
            d.rectangle([4, base - 34, 5, base - 1], fill=rgba(P["bone"][3]))       # the voice
            gap = 2 + p * 5
            x0 = 6 + gap
            for e in range(4):                                                     # early reflections
                put(im, x0 + e * 2, base - 1 - (18 - e * 3), P["bone"][2])
                for y in range(base - 1 - (18 - e * 3), base):
                    put(im, x0 + e * 2, y, P["bone"][0])
            L = 8 + k * 7
            prev = None
            for x in range(x0, min(w - 3, x0 + L + 1)):
                t = (x - x0) / L
                y = base - 1 - int(24 * math.exp(-4.6 * t))
                for yy in range(y + 1, base):
                    if dith(x, yy, 0.45):
                        put(im, x, yy, P["v"][6])
                put(im, x, y, P["red"])
                if prev is not None and abs(prev - y) > 1:
                    for yy in range(min(prev, y), max(prev, y)):
                        put(im, x, yy, P["red"])
                prev = y
            if gap >= 7:
                text_px(im, 6, base + 2, "PRE", rgba(P["bone"][0]))
            text_px(im, w - 4 - text_w("DECAY"), base + 2, "DECAY", rgba(P["bone"][0]))
            frames.append(finish(im))
    return frames, (165 * PX, 88 * PX)

# --- HAUNT extras -------------------------------------------------------------
HAUNT_SCENE = (179, 59, 112, 60)


def haunt_rate_frames():
    """Haunt Rate: a spirit trace; faster motion, more cycles."""
    frames = []
    w, h = 112, 22
    for i in range(10):
        im = plate(w, h)
        text_px(im, 3, 2, "RATE", rgba(P["bone"][0]))
        cyc = 0.6 * 1.5 ** i
        prev = None
        for x in range(30, w - 3):
            y = int(round(12 + 6 * math.sin((x - 30) / (w - 33) * cyc * 2 * math.pi)))
            if prev is not None:
                for yy in range(min(prev, y), max(prev, y) + 1):
                    put(im, x, yy, P["tear"][1])
            put(im, x, y, P["tear"][2])
            prev = y
        frames.append(finish(im))
    return frames, (HAUNT_SCENE[0] * PX, (HAUNT_SCENE[1] + 63) * PX)


def haunt_spread_frames():
    """Spread: two candles mark how far apart the wisps may roam."""
    frames = []
    _, _, w, h = HAUNT_SCENE
    for i in range(8):
        im = blank(w, h)
        off = 12 + i * 5.5
        for x in (w / 2 - off, w / 2 + off):
            candle(im, int(x), 45)
            for y in range(12, 44, 3):
                put(im, x, y, P["v"][4])
        frames.append(scanlines(up(im, PX)))
    return frames, (HAUNT_SCENE[0] * PX, HAUNT_SCENE[1] * PX)


def haunt_throw_frames():
    """Throw: the figure flings the voice out in a burst of blue fire."""
    frames = []
    _, _, w, h = HAUNT_SCENE
    cx, cy = w // 2, 30
    for i in range(2):
        im = blank(w, h)
        if i:
            for a in range(0, 360, 15):
                for r in range(16, 30, 2):
                    if dith(r, a, 1 - (r - 16) / 16):
                        put(im, cx + math.cos(math.radians(a)) * r * 1.6, cy + math.sin(math.radians(a)) * r * 0.7,
                            P["tear"][2] if r < 20 else P["tear"][1])
            text_px(im, w - 4 - text_w("THROW"), 2, "THROW", rgba(P["red"]))
        frames.append(scanlines(up(im, PX)))
    return frames, (HAUNT_SCENE[0] * PX, HAUNT_SCENE[1] * PX)


def haunt_dest_frames():
    """Throw To: where the voice goes: a corridor, a door, or both."""
    frames = []
    w, h = 64, 44
    for dsel in range(3):
        im = plate(w, h)
        d = ImageDraw.Draw(im)

        def corridor(x0):
            for k in range(4):
                d.rectangle([x0 + k * 3, 4 + k * 3, x0 + 22 - k * 3, 30 - k * 3], outline=rgba(P["v"][7 - k]))

        def door(x0):
            d.rectangle([x0 + 4, 12, x0 + 18, 30], fill=rgba(P["void"]), outline=rgba(P["bone"][0]))
            d.arc([x0 + 4, 5, x0 + 18, 19], 180, 360, fill=rgba(P["bone"][0]))
            for k in range(3):
                d.line([(x0 + 6 + k, 28 - k * 4), (x0 + 16 - k, 28 - k * 4)], fill=rgba(P["static"][1]))
        if dsel == 0:
            corridor(20)
        elif dsel == 1:
            door(20)
        else:
            corridor(6); door(34)
        cap = ["ECHOES", "THE CRYPT", "BOTH"][dsel]
        text_px(im, (w - text_w(cap)) // 2, 34, cap, rgba(P["bone"][1]))
        frames.append(finish(im))
    return frames, (92 * PX, 88 * PX)


def haunt_eye_frames():
    """Eye: open and watching, or sewn shut."""
    frames = []
    w, h = 40, 20
    for i in range(2):
        im = blank(w, h)
        cx, cy = w // 2, h // 2
        if i:
            ellipse_fill(im, cx, cy, 14, 6, P["bone"][3])
            ellipse_fill(im, cx, cy, 5, 5, P["red"])
            ellipse_fill(im, cx, cy, 2, 3, P["void"])
            put(im, cx - 2, cy - 2, P["flash"])
        else:
            for x in range(cx - 14, cx + 15):
                put(im, x, cy + int(2 * (1 - ((x - cx) / 14) ** 2)), P["bone"][1])
            for x in range(cx - 12, cx + 13, 4):
                put(im, x, cy, P["red"]); put(im, x + 1, cy + 3, P["red"])
        frames.append(scanlines(up(im, PX)))
    return frames, (250 * PX, 16 * PX)


# --- PAN: the pendulum (compact; cols 2-3) -----------------------------------
PAN_BOX = (190, 30, 96, 64)        # low-res x, y, w, h
PIVOT = (48, 3)
ROD = 40


def draw_pendulum_room(img):
    """Static: a stone frame, the pivot and the pit (on the PAN background)."""
    x0, y0, w, h = PAN_BOX
    d = ImageDraw.Draw(img)
    d.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], fill=rgba(P["void"]), outline=rgba(P["v"][3]))
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x0 + w - 1, y0, -1, 1), (x0, y0 + h - 1, 1, -1), (x0 + w - 1, y0 + h - 1, -1, -1)):
        for i in range(3):
            put(img, x + sx * i, y, P["red"]); put(img, x, y + sy * i, P["red"])
    for x in range(x0 + 1, x0 + w - 1):                       # ceiling beam
        for y in range(y0 + 1, y0 + 4):
            put(img, x, y, P["v"][1] if (x // 6) % 2 else P["v"][2])
    ellipse_fill(img, x0 + PIVOT[0], y0 + PIVOT[1], 2, 2, P["bone"][0])
    for y in range(y0 + 50, y0 + h - 1):                        # the pit
        t = (y - y0 - 50) / 13
        half = 40 - t * 6
        for x in range(int(x0 + 48 - half), int(x0 + 48 + half) + 1):
            put(img, x, y, P["v"][1] if dith(x, y, 0.5 - t * 0.4) else P["void"])
    for x in range(x0 + 6, x0 + w - 6, 2):
        put(img, x, y0 + 49, P["v"][3])
    text_px(img, x0 + 3, y0 + 26, "L", rgba(P["bone"][0])); text_px(img, x0 + w - 8, y0 + 26, "R", rgba(P["bone"][0]))


def pan_arc_frames():
    """Pan Depth: how far the blade may swing, marked by two candles."""
    frames = []
    _, _, w, h = PAN_BOX
    for i in range(8):
        im = blank(w, h)
        amax = 62 * (i / 7)
        for a10 in range(int(-amax * 10), int(amax * 10) + 1, 40):
            a = math.radians(a10 / 10)
            put(im, PIVOT[0] + math.sin(a) * (ROD + 3), PIVOT[1] + math.cos(a) * (ROD + 3), P["v"][4])
        for sgn in (-1, 1):
            a = math.radians(sgn * amax)
            candle(im, int(PIVOT[0] + math.sin(a) * (ROD + 5)), int(min(h - 8, PIVOT[1] + math.cos(a) * (ROD + 5))) - 5)
        frames.append(scanlines(up(im, PX)))
    return frames, (PAN_BOX[0] * PX, PAN_BOX[1] * PX)


def pan_shape_frames():
    """Auto Pan: the shape scratched into the floor of the pit."""
    frames = []
    w, h = 34, 9
    for m in range(5):
        im = blank(w, h)
        rnd = random.Random(5)
        prev = None
        for x in range(1, w - 1):
            t = (x - 1) / (w - 3) * 2
            if m == 0:
                y = 4
            elif m == 1:
                y = 4 - 3.4 * math.sin(t * math.pi)
            elif m == 2:
                ph = t % 1
                y = 4 - 3.4 * (4 * abs(ph - 0.5) - 1)
            elif m == 3:
                y = 1 if (t % 1) < 0.5 else 7
            else:
                y = 4 + (rnd.randrange(-3, 4) if x % 4 == 1 else 0) if prev is None or x % 4 == 1 else prev
            y = int(round(y))
            if prev is not None:
                for yy in range(min(prev, y), max(prev, y) + 1):
                    put(im, x, yy, P["red"] if m else P["v"][4])
            put(im, x, y, P["red"] if m else P["v"][4])
            prev = y
        frames.append(scanlines(up(im, PX)))
    return frames, ((PAN_BOX[0] + 31) * PX, (PAN_BOX[1] + 53) * PX)


def pan_blade_frames():
    """Pan Phase: where the blade starts its swing (12 steps around the cycle)."""
    frames = []
    _, _, w, h = PAN_BOX
    for i in range(12):
        im = blank(w, h)
        a = math.radians(55 * math.sin(2 * math.pi * i / 12))
        for k in range(3, ROD - 3):
            put(im, PIVOT[0] + math.sin(a) * k, PIVOT[1] + math.cos(a) * k, P["static"][2] if k % 3 else P["static"][1])
        bx, by = PIVOT[0] + math.sin(a) * ROD, PIVOT[1] + math.cos(a) * ROD
        # a crescent blade across the rod
        for t in range(-9, 10):
            cx_ = bx + math.cos(a) * t
            cy_ = by - math.sin(a) * t
            bow = 3.5 * (1 - (t / 9.5) ** 2)
            for k in range(int(bow) + 1):
                x = cx_ + math.sin(a) * k
                y = cy_ + math.cos(a) * k
                put(im, x, y, P["bone"][3] if k == int(bow) else P["static"][2])
        put(im, bx + math.sin(a) * 4, by + math.cos(a) * 4 + 1, P["red"])
        put(im, bx + math.sin(a) * 4, by + math.cos(a) * 4 + 2, P["red"])
        frames.append(scanlines(up(im, PX)))
    return frames, (PAN_BOX[0] * PX, PAN_BOX[1] * PX)


def tally(im, x0, y0, n, col):
    """Prisoner's tally marks: groups of four strokes crossed by a fifth."""
    x = x0
    while n > 0:
        g = min(5, n)
        for k in range(min(4, g)):
            for y in range(6):
                put(im, x + k * 2, y0 + y, col)
        if g == 5:
            for k in range(8):
                put(im, x - 1 + k, y0 + 4 - k * 4 // 8, col)
        x += 11
        n -= g


def pan_rate_frames():
    """Pan Rate: scratches on the wall, more of them the faster it swings."""
    frames = []
    w, h = 30, 9
    for i in range(8):
        im = blank(w, h)
        tally(im, 2, 1, 1 + i * 2, P["bone"][1])
        frames.append(scanlines(up(im, PX)))
    return frames, ((PAN_BOX[0] + 2) * PX, (PAN_BOX[1] + 6) * PX)


def plate_sync_frames(names, origin):
    frames = []
    w, h = 32, 11
    for i, nm in enumerate(names):
        im = blank(w, h)
        if i > 0:
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, w - 1, h - 1], fill=rgba(P["v"][0]), outline=rgba(P["bone"][2]))
            text_px(im, (w - text_w(nm)) // 2, 2, nm, rgba(P["flame"]))
        frames.append(scanlines(up(im, PX)))
    return frames, origin

# --- CRYPT (0.4.0, Crypt and Maw on one page): the Magic Maker over the Maw ------
# Column 4 below the Crypt fader and the Engine/Freeze chips. The mouth is a pit in the
# floor (seen at an angle: MA squashes it), the Magic Maker stands at its far edge.
CB = (237, 53, 70, 96)             # the whole picture: low-res x, y, w, h
MAW_BOX = (238, 89, 68, 58)
MC = (34, 30)                      # centre of the mouth inside MAW_BOX
LIP_R = 18
MA = 1.6                           # vertical squash of the pit
MM_CX, MM_TOP, MM_S = CB[0] + 35, 57, 0.62   # the Magic Maker: centre, top, scale
MM_EYE_Y = MM_TOP + int(21 * MM_S)


def draw_maw_flesh(img):
    """Static: wrinkled flesh around a hole in the floor."""
    x0, y0, w, h = MAW_BOX
    cx, cy = x0 + MC[0], y0 + MC[1]
    for y in range(y0 + 1, y0 + h - 1):
        for x in range(x0 + 1, x0 + w - 1):
            r = math.hypot(x - cx, (y - cy) * MA)
            ang = math.atan2(y - cy, x - cx)
            if r < 27:
                wr = math.sin(ang * 14 + r * 0.5)            # wrinkles running into the hole
                put(img, x, y, P["void"] if r < LIP_R else P["v"][3 + int(2 * (wr > 0.3)) + (1 if r < 22 else 0)])


def maw_ring(im, r0, r1, col):
    for y in range(im.height):
        for x in range(im.width):
            r = math.hypot(x - MC[0], (y - MC[1]) * MA)
            if r0 <= r < r1:
                put(im, x, y, col)


def maw_lip_frames():
    """Maw Tone (bipolar): the lips go dark and bruised to the left, raw and pale to the right."""
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(9):
        t = (i - 4) / 4
        if t < 0:
            col = tuple(int(a + (b - a) * -t) for a, b in zip(P["v"][7], (40, 30, 70)))
        else:
            col = tuple(int(a + (b - a) * t) for a, b in zip(P["v"][7], P["bone"][2]))
        im = blank(w, h)
        maw_ring(im, LIP_R, LIP_R + 2.5, col)
        maw_ring(im, LIP_R + 2.5, LIP_R + 3.2, tuple(c * 2 // 3 for c in col))
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_throat_frames():
    """Maw Time: a longer time, a deeper throat (more turns of the spiral)."""
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(8):
        turns = 1 + i * 0.6
        im = blank(w, h)
        for k in range(600):
            t = k / 600
            r = (LIP_R - 2) * (1 - t)
            a = t * turns * 2 * math.pi
            if dith(k, int(t * 16), 1 - t * 0.7):
                put(im, MC[0] + math.cos(a) * r, MC[1] + math.sin(a) * r / MA, P["v"][2 + int(3 * (1 - t))])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_glow_frames():
    """Regen: a coal in the throat; held at the top it glows steady; past that it spills over the lips."""
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(8):
        g = i / 7
        im = blank(w, h)
        rc = 2 + g * 8
        for y in range(h):
            for x in range(w):
                r = math.hypot(x - MC[0], (y - MC[1]) * MA)
                if r < rc and dith(x, y, 1 - r / (rc + 0.5)):
                    put(im, x, y, P["flame"] if r < rc * 0.3 and g > 0.5 else (P["ember"] if r < rc * 0.6 else P["red"]))
                if g > 0.8 and LIP_R + 3 < r < LIP_R + 3 + (g - 0.8) * 50 and dith(x, y, 0.35):
                    put(im, x, y, P["red"])                  # blooming past the lips
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_teeth_frames():
    """Dense: ring after ring of teeth, further down the throat."""
    frames = []
    _, _, w, h = MAW_BOX
    radii = [LIP_R - 0.5, 13.5, 10, 7]
    for i in range(8):
        im = blank(w, h)
        rings = 1 + i // 2
        for ri in range(rings):
            r = radii[ri]
            n = 14 - ri * 2
            L = 3.2 - ri * 0.5
            for k in range(n):
                a = 2 * math.pi * (k + 0.5 * ri) / n
                for s in range(int(L * 3)):
                    rr = r - s / 3
                    put(im, MC[0] + math.cos(a) * rr, MC[1] + math.sin(a) * rr / MA,
                        P["bone"][3] if s < L * 2 else P["bone"][2])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_node_frames():
    """Node: Clean nothing; Grit sparks on the lips; Fall drips; Rise motes floating up."""
    frames = []
    _, _, w, h = MAW_BOX
    for m in range(4):
        im = blank(w, h)
        rnd = random.Random(m)
        if m == 1:
            for _ in range(18):
                a = rnd.random() * 2 * math.pi
                r = LIP_R + rnd.uniform(-1, 4)
                put(im, MC[0] + math.cos(a) * r, MC[1] + math.sin(a) * r / MA, P["flash"] if rnd.random() < 0.4 else P["ember"])
        elif m == 2:
            for _ in range(5):
                x = MC[0] + rnd.randrange(-10, 11)
                y0 = MC[1] + int(math.sqrt(max(0, (LIP_R + 2) ** 2 - (x - MC[0]) ** 2)) / MA)
                for k in range(rnd.randrange(4, 11)):
                    put(im, x, y0 + k, P["red"] if k < 3 else P["v"][6])
        elif m == 3:
            for _ in range(10):
                x = MC[0] + rnd.randrange(-14, 15)
                y = rnd.randrange(1, MC[1] - 12)
                put(im, x, y, P["tear"][2] if rnd.random() < 0.3 else P["tear"][1])
                put(im, x, y + 2, P["tear"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_lfo_frames():
    """Maw LFO (bipolar): left a ragged wandering ring, right a smooth ripple."""
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(9):
        t = (i - 4) / 4
        im = blank(w, h)
        if t != 0:
            rnd = random.Random(9)
            jit = [rnd.uniform(-1, 1) for _ in range(24)]
            for k in range(240):
                a = 2 * math.pi * k / 240
                if t < 0:
                    j = jit[int(k / 10) % 24]
                    r = LIP_R + 5 + abs(t) * 3.5 * j
                else:
                    r = LIP_R + 5 + t * 2.5 * math.sin(a * 9)
                if k % 2 == 0:
                    put(im, MC[0] + math.cos(a) * r, MC[1] + math.sin(a) * r / MA, P["v"][8] if abs(t) > 0.5 else P["v"][6])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_freeze_frames():
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(2):
        im = blank(w, h)
        if i:
            rnd = random.Random(4)
            for y in range(h):
                for x in range(w):
                    r = math.hypot(x - MC[0], (y - MC[1]) * MA)
                    if LIP_R - 1 < r < LIP_R + 5 and rnd.random() < 0.45:
                        put(im, x, y, P["tear"][2] if rnd.random() < 0.4 else P["tear"][1])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def maw_sleep_frames():
    """Engine: while the Crypt engine is on, the maw is stitched shut and sleeps."""
    frames = []
    _, _, w, h = MAW_BOX
    for i in range(2):
        im = blank(w, h)
        if i == 0:
            maw_ring(im, 0, LIP_R + 3, P["v"][2])
            for x in range(MC[0] - LIP_R + 2, MC[0] + LIP_R - 1):
                put(im, x, MC[1], P["v"][0])
            for x in range(MC[0] - LIP_R + 5, MC[0] + LIP_R - 4, 4):
                for k in range(-2, 3):
                    put(im, x + (k if k > 0 else 0), MC[1] + k, P["bone"][1])
            ImageDraw.Draw(im).rectangle([MC[0] - 19, h - 10, MC[0] + 19, h - 2], fill=rgba(P["void"]))
            text_px(im, MC[0] - text_w("ASLEEP") // 2, h - 9, "ASLEEP", rgba(P["bone"][1]))
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def robe_half(y, cx=None, top=None, s=None):
    """Half-width of the Magic Maker's cowl/robe on row y (None outside him)."""
    top = MM_TOP if top is None else top
    s = MM_S if s is None else s
    hgt = int(70 * s)
    if not top <= y < top + hgt:
        return None
    t = (y - top) / hgt
    return max(1, int((7 + 16 * t ** 0.8) * s)) if y > top + 6 * s else max(1, int((3 + (y - top)) * s) + 1)


def magic_maker(img, cx=None, top=None, s=None):
    """The Magic Maker, the EYE page's hooded figure, drawn small: cowl, void face, eye slits."""
    cx = MM_CX if cx is None else cx
    top = MM_TOP if top is None else top
    s = MM_S if s is None else s
    for y in range(top, top + int(70 * s)):
        half = robe_half(y, cx, top, s)
        t = (y - top) / (70 * s)
        for x in range(cx - half, cx + half + 1):
            edge = abs(x - cx) / max(1, half)
            fold = math.sin((x - cx) * 1.4) * 0.5 + 0.5
            shade = 2 + int(4 * (1 - edge) * fold) + (2 if edge > 0.85 else 0) - (1 if t > 0.85 else 0)
            put(img, x, y, P["v"][max(0, min(9, shade))])
    fy = top + int(21 * s)
    for y in range(top + int(10 * s), top + int(32 * s)):
        half = int((6 - abs(y - fy) / 3) * s + 0.5)
        for x in range(cx - half, cx + half + 1):
            put(img, x, y, P["void"])
    for ex in (cx - 3, cx + 2):
        put(img, ex, fy, P["v"][4]); put(img, ex + 1, fy, P["v"][4])


def draw_crypt_scene(img):
    """Static part of the CRYPT picture: plate, crypt wall, the Magic Maker, the pit."""
    x0, y0, w, h = CB
    d = ImageDraw.Draw(img)
    d.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], fill=rgba(P["void"]), outline=rgba(P["v"][3]))
    for yy in range(y0 + 1, y0 + 46):                 # the crypt wall: dark bricks
        for xx in range(x0 + 1, x0 + w - 1):
            row = (yy - y0) // 4
            if (yy - y0) % 4 == 0 or (xx - x0 + (row % 2) * 4) % 8 == 0:
                put(img, xx, yy, P["static"][0])
            elif dith(xx, yy, 0.15):
                put(img, xx, yy, P["v"][1])
    for i in range(30):                                # an arch behind him
        half = int(16 * math.sqrt(max(0.0, 1 - ((29 - i) / 29) ** 2)))
        d.line([(MM_CX - half, y0 + 4 + i), (MM_CX + half, y0 + 4 + i)], fill=rgba(P["void"]))
    d.rectangle([MM_CX - 16, y0 + 34, MM_CX + 16, y0 + 46], fill=rgba(P["void"]))
    for yy in range(y0 + 46, y0 + h - 1):             # floor
        for xx in range(x0 + 1, x0 + w - 1):
            put(img, xx, yy, P["v"][1] if dith(xx, yy, 0.5 + 0.4 * (yy - y0 - 46) / 50) else P["void"])
    for yy in range(MM_TOP - 3, MM_TOP + int(70 * MM_S)):      # a red backlight around him
        for xx in range(MM_CX - 22, MM_CX + 23):
            half = robe_half(yy) if yy >= MM_TOP else None
            dd = abs(xx - MM_CX) - (half if half is not None else 0)
            if half is None:
                dd = math.hypot(xx - MM_CX, yy - MM_TOP)
            if 0 < dd < 5 and dith(xx, yy, 0.9 - dd * 0.17):
                put(img, xx, yy, P["v"][4] if dd < 2 else P["v"][2])
    magic_maker(img)
    draw_maw_flesh(img)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x0 + w - 1, y0, -1, 1), (x0, y0 + h - 1, 1, -1), (x0 + w - 1, y0 + h - 1, -1, -1)):
        for i in range(3):
            put(img, x + sx * i, y, P["red"]); put(img, x, y + sy * i, P["red"])


def mm_shadow_frames():
    """Dark Tail: smoke spreads from behind the Magic Maker; deep in it, eyes."""
    frames = []
    w, h = CB[2] - 2, 46
    ox, oy = CB[0] + 1, CB[1] + 1
    rnd = random.Random(31)
    ragged = [rnd.uniform(-3, 3) for _ in range(w)]
    for i in range(8):
        t = i / 7
        im = blank(w, h)
        rs = random.Random(5)
        if t > 0:
            for y in range(h):
                gy = oy + y
                half = robe_half(gy)
                if half is None:
                    continue
                reach = half + 1 + t * 26 * min(1.0, (gy - MM_TOP) / 12.0)
                for x in range(w):
                    gx = ox + x
                    dx = abs(gx - MM_CX)
                    if dx <= half:
                        continue
                    edge = reach + ragged[x] * t
                    if dx < edge:
                        f = 1 - (dx - half) / max(1.0, edge - half)
                        if dith(x, y, 0.35 + 0.6 * f):
                            put(im, x, y, P["v"][2] if f > 0.5 else P["v"][1])
                        elif t > 0.5 and rs.random() < 0.03 * t:
                            put(im, x, y, P["v"][5])
            if t > 0.6:                                 # things watching from the smoke
                for (ex, ey) in ((10, 26), (55, 22), (6, 37), (60, 34))[:1 + int((t - 0.6) * 9)]:
                    put(im, ex, ey, P["red"]); put(im, ex + 2, ey, P["red"])
        frames.append(scanlines(up(im, PX)))
    return frames, (ox * PX, oy * PX)


def mm_eye_frames():
    """Regen: the Magic Maker's eyes, embers at first, burning white past the top."""
    frames = []
    w, h = 16, 9
    cx, cy = 8, 4
    for i in range(8):
        g = i / 7
        im = blank(w, h)
        for ex in (cx - 3, cx + 2):
            if g > 0.25:
                r = 1 + g * 3
                for dy in range(-3, 4):
                    for dx in range(-4, 5):
                        dd = abs(dy) + abs(dx) / 2
                        if 0 < dd <= r and dith(ex + dx, cy + dy, 0.7 * (1 - dd / (r + 1))):
                            put(im, ex + dx, cy + dy, P["red"])
            core = P["v"][6] if g < 0.15 else P["red"] if g < 0.5 else P["ember"] if g < 0.85 else P["flame"]
            put(im, ex, cy, core); put(im, ex + 1, cy, core)
            if g > 0.9:
                put(im, ex, cy, P["flash"])
        frames.append(scanlines(up(im, PX)))
    return frames, ((MM_CX - cx) * PX, (MM_EYE_Y - cy) * PX)


def mm_tear_frames():
    """Decay: his tears run longer the longer the tail rings."""
    frames = []
    w, h = 12, 34
    cx = 6
    for i in range(8):
        t = i / 7
        im = blank(w, h)
        length = int(2 + t * (h - 4))
        for ex in (cx - 3, cx + 3):
            for y in range(1, 1 + length):
                col = P["tear"][2] if y < 3 else (P["tear"][1] if y < length * 0.7 else P["tear"][0])
                put(im, ex, y, col)
                if t > 0.6 and y % 5 == 0:
                    put(im, ex + (1 if ex > cx else -1), y, P["tear"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, ((MM_CX - cx) * PX, (MM_EYE_Y + 1) * PX)


def mm_hand_frames():
    """LFO Rate: his bone hands over the pit; the faster the LFO, the more they blur."""
    frames = []
    w, h = 50, 12
    cx, hy = 25, 5
    for i in range(8):
        im = blank(w, h)
        n = 1 + i // 2
        for side in (-1, 1):
            for k in range(n - 1, -1, -1):
                off = k * 2 * side
                lv = 1.0 if k == 0 else 0.55 - 0.1 * k
                bx = cx + side * 15 + off
                for x in range(cx + side * 9, bx + side, side):      # sleeve
                    if dith(x, hy - 1, lv):
                        put(im, x, hy - 1, P["v"][4]); put(im, x, hy, P["v"][3])
                for (dx, dy) in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 1), (0, 2), (2, 2), (1, 3), (3, 2)):
                    xx = bx + dx * side
                    if dith(xx, hy + dy, lv):
                        put(im, xx, hy + dy, P["bone"][2] if k == 0 else P["bone"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, ((MM_CX - cx) * PX, (MAW_BOX[1] - 4) * PX)


def maw_abyss_frames():
    """Abyss: something an octave down opens its eyes at the bottom of the throat."""
    frames = []
    _, _, w, h = MAW_BOX
    for j in range(6):
        im = blank(w, h)
        if j:
            sz = (j + 1) // 2
            for ex in (MC[0] - 4, MC[0] + 3):
                for dx in range(-sz + 1, sz + 1):
                    put(im, ex + dx, MC[1], P["red"] if j < 4 else P["ember"])
                if j >= 3:
                    put(im, ex, MC[1] - 1, P["red"]); put(im, ex, MC[1] + 1, P["v"][6])
                if j >= 5:
                    put(im, ex, MC[1], P["flash"])
            if j >= 4:                                  # a second, smaller pair below
                for ex in (MC[0] - 2, MC[0] + 2):
                    put(im, ex, MC[1] + 3, P["red"])
        frames.append(scanlines(up(im, PX)))
    return frames, (MAW_BOX[0] * PX, MAW_BOX[1] * PX)


def mm_veil_frames():
    """Crypt (send/return level): at 0 the whole crypt sinks into the dark."""
    frames = []
    w, h = CB[2] - 2, CB[3] - 2
    for i in range(8):
        lv = 0.9 * (1 - i / 7) ** 1.4
        im = blank(w, h)
        for y in range(h):
            for x in range(w):
                if dith(x, y, lv):
                    put(im, x, y, P["void"])
        frames.append(scanlines(up(im, PX)))
    return frames, ((CB[0] + 1) * PX, (CB[1] + 1) * PX)

# --- 0.4.0: Summoned / Unsummoned ----------------------------------------------
SUMMON_PARAM = {"DRIVE": "Drive On", "GHOSTS": "Ghosts On", "ECHO": "Echo On", "CRYPT": "Crypt On",
                "HAUNT": "Haunt On", "PAN": "Pan On"}
SUMMON_CHIP = (1050, 2, 176, 32)    # hi-res bounds, top right of every effect page
# Pages whose column-4 Q-Link rectangle starts right under the header: the chip's 48 px tap area (SDK 1.2) would
# cut into it, so there it sits in the free band under the controls (DRIVE) or over the top of the picture (CRYPT).
SUMMON_AT = {"DRIVE": (1050, 466), "CRYPT": (1050, 216)}   # padded below, not above
EYE_CHIPS = [("DRIVE", "Drive On", 136, 96), ("GHOSTS", "Ghosts On", 136, 142), ("ECHO", "Echo On", 136, 188),
             ("CRYPT", "Crypt On", 964, 96), ("HAUNT", "Haunt On", 964, 142), ("PAN", "Pan On", 964, 188)]
EYE_CHIP_SIZE = (180, 40)
VEIL_FROM = {"HAUNT": ("view_haunt", "haunt_rate")}   # pages whose veil covers only some layers


def candle_chip(text, on, w, h):
    """A chip with a candle: lit and red when on, snuffed and grey when off (2x pixels)."""
    lw, lh = w // 2, h // 2
    im = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, lw - 1, lh - 1], fill=rgba(P["v"][3] if on else P["void"]),
                outline=rgba(P["red"] if on else P["v"][2]))
    if on:
        d.line([(1, 1), (lw - 2, 1)], fill=rgba(P["v"][5]))
    cx, cy = 5, lh // 2 - 2
    for k in range(1, 6):
        put(im, cx, cy + k, P["bone"][2] if on else P["static"][1])
        put(im, cx + 1, cy + k, P["bone"][1] if on else P["static"][0])
    if on:
        put(im, cx, cy, P["flame"]); put(im, cx + 1, cy, P["flame"]); put(im, cx, cy - 1, P["ember"])
        put(im, cx + 1, cy - 2, P["ember"]); put(im, cx - 1, cy, P["red"], 160); put(im, cx + 2, cy, P["red"], 160)
    else:
        put(im, cx, cy - 1, P["static"][1]); put(im, cx + 1, cy - 3, P["static"][1]); put(im, cx, cy - 5, P["static"][0])
    tx = 11 + (lw - 12 - text_w(text)) // 2
    text_px(im, tx, (lh - 7) // 2, text, rgba(P["bone"][3] if on else P["bone"][0]))
    return up(im, 2)


def plain_chip(text, w, h, fill, outline, tcol):
    lw, lh = w // 2, h // 2
    im = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle([0, 0, lw - 1, lh - 1], fill=rgba(fill), outline=rgba(outline))
    text_px(im, (lw - text_w(text)) // 2, (lh - 7) // 2, text, rgba(tcol))
    return up(im, 2)


def veil_frames(box):
    """Two frames over a page picture: 0 = Unsummoned (dark, a snuffed candle), 1 = nothing."""
    x, y, w, h = box
    lw, lh = (w + PX - 1) // PX, (h + PX - 1) // PX
    im = blank(lw, lh)
    for yy in range(lh):
        for xx in range(lw):
            if dith(xx, yy, 0.8):
                put(im, xx, yy, P["void"])
    text = "UNSUMMONED" if lw >= text_w("UNSUMMONED") + 4 else "ASLEEP"
    ty = lh // 2 - 1
    ImageDraw.Draw(im).rectangle([(lw - text_w(text)) // 2 - 2, ty - 9, (lw + text_w(text)) // 2 + 1, ty + 8],
                                 fill=rgba(P["void"]))
    cx = lw // 2
    for k in range(1, 6):
        put(im, cx, ty - 7 + k, P["bone"][1] if k < 5 else P["bone"][0])
    put(im, cx, ty - 7, P["static"][1]); put(im, cx + 1, ty - 9, P["static"][0])
    text_px(im, (lw - text_w(text)) // 2, ty, text, rgba(P["bone"][1]))
    return [scanlines(up(im, PX)), up(blank(lw, lh), PX)], (x, y)


def fine_text(img, x, y, text, col, k=2):
    """Pixel text at k x k screen pixels (finer than the page art), straight onto a full-size image."""
    small = Image.new("RGBA", (max(1, text_w(text)) + 1, 7), (0, 0, 0, 0))
    text_px(small, 0, 0, text, rgba(col))
    img.alpha_composite(up(small, k), (x, y))


HAUNT_LEGEND = ["IT TAKES THE GHOSTS, THE ECHOES AND THE CRYPT",
                "AND WALKS THEM AROUND YOUR HEAD.",
                "YOUR OWN VOICE STAYS WHERE YOU LEFT IT."]
HAUNT_SAYS = ["NOTHING MOVES. THEY WAIT.", "THEY CIRCLE YOUR HEAD.", "THEY DART FROM EAR TO EAR.",
              "THEY SWELL WHEN YOU SING.", "HERE. THEN THERE. NEVER BOTH."]


def haunt_legend(big):
    for i, line in enumerate(HAUNT_LEGEND):
        if text_w(line) * 2 > 1226 - 664:
            sys.exit("HAUNT legend line too long: %r" % line)
        fine_text(big, 664, 172 + i * 20, line, P["bone"][2] if i < 2 else P["bone"][1])


# --- 0.5.0: EYE augments, one small layer per effect --------------------------
# Each follows a read-only param (90-95) = how much of that effect is heard right now
# (its level x how far it is dialled in). Frame 0 is always empty.
AUG_FRAMES, AUG_PAN_FRAMES = 8, 20


def figure_half(y):
    """Half-width of the EYE figure on row y (draw_figure's shape), or -1 above it."""
    if y < FIG_TOP or y >= FIG_TOP + 70:
        return -1
    t = (y - FIG_TOP) / 70
    return int(7 + 16 * t ** 0.8) if y > FIG_TOP + 6 else int(3 + (y - FIG_TOP))


def aug_drive_frames():
    """DRIVE: cracks in the stairs glow, more of them and hotter the more drive you hear."""
    x0, y0, w, h = 112, 64, 96, 28
    rnd = random.Random(77)
    cracks = []
    for _ in range(20):
        k = rnd.randrange(0, 5)
        sy = 68 + k * 5 + 2 - y0
        half = 22 + k * 9
        cx = rnd.randrange(160 - half + 3, 160 + half - 3) - x0
        pts, x, y = [], cx, sy
        for _ in range(rnd.randrange(3, 7)):
            pts.append((x, y)); x += rnd.choice((-1, 1)); y += rnd.choice((-1, 0, 1)); y = max(sy - 2, min(sy + 2, y))
        cracks.append(pts)
    frames = []
    for f in range(AUG_FRAMES):
        im = blank(w, h)
        n = f * 2
        col = P["v"][6] if f < 3 else P["red"] if f < 6 else P["ember"]
        for i, pts in enumerate(cracks[:n]):
            for j, (x, y) in enumerate(pts):
                if abs(x0 + x - 160) > figure_half(y0 + y):          # on the stone, not on his robe
                    put(im, x, y, P["flame"] if f == 7 and j == len(pts) // 2 else col)
        if f >= 5:                                     # a few sparks lifting off
            for i in range((f - 4) * 3):
                put(im, rnd.randrange(8, w - 8), rnd.randrange(0, 8), P["ember"] if i % 2 else P["flame"])
        frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


def aug_ghost_frames():
    """GHOSTS: two pale doubles stand behind the figure, clearer as the doubles get louder."""
    x0, y0, w, h = 112, 22, 96, 50
    frames = []
    for f in range(AUG_FRAMES):
        im = blank(w, h)
        if f:
            src = blank(w, h)
            for side in (-1, 1):
                hooded(src, 48 + side * 32, 2, 0.75, 1)
            sp = src.load()
            lv = 0.12 + 0.6 * f / 7
            for y in range(h):
                fh = figure_half(y0 + y)
                for x in range(w):
                    if sp[x, y][3] and abs(x0 + x - 160) > fh and dith(x, y, lv):
                        put(im, x, y, sp[x, y][:3])
            if f >= 4:                                 # their eyes catch the light
                for side in (-1, 1):
                    ex, ey = 48 + side * 32, 2 + int(15 * 0.75)
                    put(im, ex - 3, ey, P["tear"][1 if f < 7 else 2]); put(im, ex + 3, ey, P["tear"][1 if f < 7 else 2])
        frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


def aug_echo_frames():
    """ECHO: rings go out from the figure's head, one more ring for each step of echo."""
    x0, y0, w, h = 100, 6, 120, 24
    cx, cy = 60, 18
    frames = []
    for f in range(AUG_FRAMES):
        im = blank(w, h)
        for k in range(f):
            r = 14 + k * 6
            col = P["tear"][1] if k < 2 else P["tear"][0] if k < 5 else P["v"][4]
            for a in range(196, 345, 3 + k):
                x = cx + r * math.cos(math.radians(a)); y = cy + r * 0.45 * math.sin(math.radians(a))
                if dith(int(x), int(y), 1.0 - k * 0.1):
                    put(im, x, y, col)
        frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


def aug_crypt_frames():
    """CRYPT: cold mist climbs the stairs as the reverb tail grows."""
    x0, y0, w, h = 104, 58, 112, 34
    frames = []
    for f in range(AUG_FRAMES):
        im = blank(w, h)
        top = h - f * 4
        rnd = random.Random(12)
        for y in range(max(0, top), h):
            depth = (y - top) / max(1, h - top)
            for x in range(w):
                wave = math.sin(x * 0.21 + y * 0.5) * 0.5 + 0.5
                edge = min(1.0, min(x, w - 1 - x) / 14.0)        # thins out at the sides
                if rnd.random() < (0.06 + 0.3 * depth) * (0.4 + 0.6 * wave) * edge:
                    put(im, x, y, P["static"][1] if depth < 0.5 else P["tear"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


def aug_haunt_frames():
    """HAUNT: motes circle the figure's head, more of them as the motion deepens."""
    x0, y0, w, h = 138, 22, 44, 18
    cx, cy = 22, 9
    frames = []
    for f in range(AUG_FRAMES):
        im = blank(w, h)
        for k in range(f):
            a = 2 * math.pi * k / 7 + 0.4
            x, y = cx + 17 * math.cos(a), cy + 6 * math.sin(a)
            put(im, x, y, P["tear"][2] if f > 5 else P["tear"][1])
            put(im, x - math.copysign(1, math.sin(a)), y, P["tear"][0])
        frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


def aug_pan_frames():
    """PAN: two candles on the top step; the flame on the side the voice swings to burns up."""
    x0, y0, w, h = 120, 52, 80, 17
    cl, cr, base = 10, 70, 15
    frames = []
    for place in range(5):
        for strength in range(4):
            im = blank(w, h)
            if strength:
                lean = place - 2                      # -2 hard left .. +2 hard right
                for side, cx in ((-1, cl), (1, cr)):
                    for k in range(1, 4):
                        put(im, cx, base - 3 + k, P["bone"][1])
                    near = 1.0 - abs(side * 2 - lean) / 4.0     # 1 on the side it leans to
                    size = int(round(strength * (0.4 + 1.2 * near)))
                    for k in range(size + 1):
                        put(im, cx + (lean // 2 if k else 0), base - 4 - k, P["flame"] if k == 0 else P["ember"] if k < 2 else P["red"])
                    if size >= 3:
                        put(im, cx - 1, base - 5, P["red"], 150); put(im, cx + 1, base - 5, P["red"], 150)
            frames.append(scanlines(up(im, PX)))
    return frames, (x0 * PX, y0 * PX)


AUG_LAYERS = [("aug_crypt.png", aug_crypt_frames, "Eye Crypt"), ("aug_drive.png", aug_drive_frames, "Eye Drive"),
              ("aug_ghosts.png", aug_ghost_frames, "Eye Ghosts"), ("aug_echo.png", aug_echo_frames, "Eye Echo"),
              ("aug_haunt.png", aug_haunt_frames, "Eye Haunt"), ("aug_pan.png", aug_pan_frames, "Eye Pan")]


# --- EYE omens (transparent; each strip draws only its own frames) ---------


def omen_strip(first, length, size, draw):
    w, h = size
    frames = []
    for i in range(OMEN_FRAMES):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        j = i - first
        if 0 <= j < length:
            draw(im, j * OMEN_STEP)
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
    out.append(("omen_eyes", omen_strip(*first["eyes"], (24, 8), eyes), (48 * PX, 64 * PX)))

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
    out.append(("omen_figure", omen_strip(*first["figure"], (16, 30), figure), (224 * PX, 34 * PX)))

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
    out.append(("omen_whisper_l", omen_strip(a, n, (36, 9), whisper("DO NOT", [1, 2, 0, 2, 2, 1, 0, 1, 0, 0, 0, 0])), (38 * PX, 76 * PX)))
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
    col = rgba(P["bone"][3] if on else P["bone"][1])
    if text_w(text) <= lw - 2:
        text_px(im, (lw - text_w(text)) // 2, (lh - 7) // 2, text, col)
        return up(im, 2)
    # Too wide for the segment (SDK 1.2's 56 px segments, "CLEAN"): draw at full resolution with the letters
    # 1 px closer together, so the caption fits without clipping.
    big = up(im, 2)
    tw = len(text) * 11 - 1
    text_px(big, (w - tw) // 2, (h - 14) // 2, text, col, scale=2, adv=11)
    return big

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
    chip_defs = {}
    chip_defs["_toggle"] = by_key["toggle"]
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
            if name == "ECHO":
                draw_corridor(bg)
            elif name == "PAN":
                draw_pendulum_room(bg)
            elif name == "CRYPT":
                draw_crypt_scene(bg)
        big = up(bg, PX)
        if name == "HAUNT":
            haunt_legend(big)
        big = scanlines(big)
        bg_name = "bg_%s.png" % name.lower()
        save(big.convert("RGB"), bg_name)
        tab["componentDefinition"]["backgroundData"] = {
            "version": 1, "focussed": {"version": 1, "colour": "ff000000", "image": ""},
            "unfocussed": {"version": 1, "colour": "ff000000", "image": ""}}
        layers = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": bg_name},
                        "0 0 %d %d" % (W, H))]
        layers += eye_layers(save, pid) if eye else page_layers(name, save, pid)
        chips = page_chips(name, save, pid, chip_defs)
        chip_pv = [c.pop("_chip") for c in chips]
        tab["componentDefinition"]["componentsData"] = layers + comps + chips
        popped = [(L, L.pop("_preview", None)) for L in layers[1:]]
        if preview:
            previews.append((name, big, popped, comps, chip_pv))

    chip_defs.pop("_toggle")
    tui["pageData"]["componentDefinitions"]["localComponentDefinitions"].extend(chip_defs.values())
    # Kit pictures that gen_ui's components still name (SDK 1.2: hit_area.png, the transparent picture of
    # invisible buttons) are copied from its output.
    named = set()
    def walk(v):
        if isinstance(v, dict):
            for x in v.values(): walk(x)
        elif isinstance(v, list):
            for x in v: walk(x)
        elif isinstance(v, str) and v.endswith(".png"):
            named.add(v)
    walk(tui)
    for f in sorted(named):
        if not os.path.exists(os.path.join(OUT, f)) and os.path.exists(os.path.join(tmp, f)):
            shutil.copy(os.path.join(tmp, f), os.path.join(OUT, f))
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
    """An Image FilmStrip layer bound to a parameter (frames laid out at their exact size). Transparent borders
    common to every frame are trimmed off (and the layer moved to match): the MPC keeps strips decoded in memory."""
    box = None
    for f in frames:
        b = f.getbbox() if f.mode == "RGBA" else (0, 0) + f.size
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box and STRIP_SCALE > 1:   # whole art pixels only, so the half-size strip is exact
        box = (box[0] // PX * PX, box[1] // PX * PX, -(-box[2] // PX) * PX, -(-box[3] // PX) * PX)
        box = (box[0], box[1], min(box[2], frames[0].width), min(box[3], frames[0].height))
    if box and box != (0, 0) + frames[0].size:
        frames = [f.crop(box) for f in frames]
        origin = (origin[0] + box[0], origin[1] + box[1])
    w, h = frames[0].size
    if saved is None or name not in saved:
        stored = frames
        if STRIP_SCALE > 1 and w % STRIP_SCALE == 0 and h % STRIP_SCALE == 0:
            # Every other row and column: each 4x4 art pixel becomes 2x2 (its scanline row kept).
            stored = [f.resize((w // STRIP_SCALE, h // STRIP_SCALE), Image.NEAREST) for f in frames]
        save(strip(stored), name)
        if saved is not None:
            saved.add(name)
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
    for name, fn, param in AUG_LAYERS:
        f, o = fn()
        n = AUG_PAN_FRAMES if param == "Eye Pan" else AUG_FRAMES
        if len(f) != n:
            sys.exit("%s: %d frames, expected %d" % (name, len(f), n))
        film(name, f, o, param)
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


SYNC_NAMES = ["FREE", "1/64", "1/32T", "1/32", "1/16T", "1/16", "1/8T", "1/16D", "1/8", "1/4T", "1/8D", "1/4",
              "1/2T", "1/4D", "1/2", "1/2D", "1/1", "2/1"]
# Layers per page, bottom to top: (file, frame function, parameter it follows).
PAGE_VIEWS = {"DRIVE": [("view_drive.png", drive_frames, "View Drive"), ("view_route.png", route_frames, "Route")],
              "GHOSTS": [("ghost_faces_top.png", lambda: ghost_face_band(True), "View Ghosts"),
                         ("ghost_faces_bottom.png", lambda: ghost_face_band(False), "View Ghosts"),
                         ("ghost_shimmer.png", ghost_shimmer_frames, "Chorus")],
              "ECHO": [("echo_glow.png", echo_glow_frames, "Echo Tone"),
                       ("echo_figures.png", echo_figure_frames, "View Echo"),
                       ("echo_veil.png", echo_veil_frames, "Echo"),
                       ("echo_bulb.png", echo_bulb_frames, "Wobble"),
                       ("echo_clock.png", echo_clock_frames, "Echo Time"),
                       ("echo_sync.png", lambda: echo_sync_frames(SYNC_NAMES), "Echo Sync"),
                       ("echo_hush.png", echo_hush_frames, "Duck")],
              "CRYPT": [("mm_shadow.png", mm_shadow_frames, "Dark Tail"),
                        ("maw_lips.png", maw_lip_frames, "Maw Tone"),
                        ("maw_throat.png", maw_throat_frames, "Maw Time"),
                        ("maw_glow.png", maw_glow_frames, "Regen"),
                        ("maw_abyss.png", maw_abyss_frames, "Abyss"),
                        ("maw_teeth.png", maw_teeth_frames, "Dense"),
                        ("maw_node.png", maw_node_frames, "Node"),
                        ("maw_lfo.png", maw_lfo_frames, "Maw LFO"),
                        ("maw_freeze.png", maw_freeze_frames, "Freeze"),
                        ("maw_sleep.png", maw_sleep_frames, "Engine"),
                        ("mm_eyes.png", mm_eye_frames, "Regen"),
                        ("mm_tears.png", mm_tear_frames, "Decay"),
                        ("mm_hands.png", mm_hand_frames, "LFO Rate"),
                        ("mm_veil.png", mm_veil_frames, "Crypt"),
                        ("maw_sync.png", lambda: plate_sync_frames(SYNC_NAMES, ((MAW_BOX[0] + 35) * PX, (MAW_BOX[1] + 44) * PX)), "Maw Sync")],
              "PAN": [("pan_arc.png", pan_arc_frames, "Pan Depth"),
                      ("pan_shape.png", pan_shape_frames, "Auto Pan"),
                      ("pan_blade.png", pan_blade_frames, "Pan Phase"),
                      ("pan_rate.png", pan_rate_frames, "Pan Rate"),
                      ("pan_sync.png", lambda: plate_sync_frames(SYNC_NAMES, ((PAN_BOX[0] + 1) * PX, (PAN_BOX[1] + 5) * PX)), "Pan Sync")],
              "HAUNT": [("view_haunt.png", haunt_frames, "View Haunt"),
                        ("haunt_spread.png", haunt_spread_frames, "Spread"),
                        ("haunt_throw.png", haunt_throw_frames, "Throw"),
                        ("haunt_rate.png", haunt_rate_frames, "Haunt Rate"),
                        ("haunt_dest.png", haunt_dest_frames, "Throw To"),
                        ("haunt_eye.png", haunt_eye_frames, "Eye")]}


def page_layers(name, save, pid):
    out = []
    boxes = []
    for fname, fn, param in PAGE_VIEWS.get(name, []):
        frames, origin = fn()
        if param in VIEW_FRAMES and len(frames) != VIEW_FRAMES[param]:
            sys.exit("%s: %d frames, expected %d" % (fname, len(frames), VIEW_FRAMES[param]))
        out.append(film_entry(save, pid, fname, frames, origin, param))
        if name not in VEIL_FROM or fname[:-4] in VEIL_FROM[name]:
            boxes.append((origin[0], origin[1], origin[0] + frames[0].width, origin[1] + frames[0].height))
    if name in SUMMON_PARAM and boxes:
        # Unsummoned: the page picture goes dark (frame 0); summoned, nothing (frame 1).
        if name == "CRYPT":
            box = (CB[0] * PX, CB[1] * PX, CB[2] * PX, CB[3] * PX)
        else:
            x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            box = (x0, y0, max(b[2] for b in boxes) - x0, max(b[3] for b in boxes) - y0)
        frames, origin = veil_frames(box)
        out.append(film_entry(save, pid, "veil_%s.png" % name.lower(), frames, origin, SUMMON_PARAM[name]))
    return out


MIN_TAP = 48   # SDK 1.2 design rule: every touch control at least 48 x 48 px (docs/ui-design.md)


def tap_area(im, y, below=False):
    """Pad a chip picture with transparent rows to MIN_TAP high, so the button (sized to its picture)
    is easy to hit while the drawn chip keeps its size. Padding goes above as far as the page allows."""
    if im.height >= MIN_TAP:
        return im, y
    extra = MIN_TAP - im.height
    top = 0 if below else min(extra // 2, y)
    out = Image.new("RGBA", (im.width, MIN_TAP), (0, 0, 0, 0))
    out.alpha_composite(im.convert("RGBA"), (0, top))
    return out, y - top


def chip_instance(name, key, param_index, bounds):
    return {"version": 2,
            "componentData": {"version": 1, "name": name, "type": key, "data": {"version": 1, "handleName": "Data"}},
            "handle remapping": {"version": 1, "map": [{"key": "Data", "value": "Parameter %d" % param_index}]},
            "bounds": {"version": 1, "acceptsHWFocus": "No", "showWhenDataModelInvalid": "Hide",
                       "whenVisible": "Always", "boundsType": "Absolute", "bounds": "%d %d %d %d" % tuple(bounds)}}


def chip_definition(toggle_def, key, on_file, off_file, w, h):
    """A Button-only copy of gen_ui's toggle (same actions), sized to its baked images."""
    d = json.loads(json.dumps(toggle_def))
    d["key"] = key
    btn = [c for c in d["value"]["componentsData"] if c["componentData"]["type"] == "Button"][0]
    btn["componentData"]["data"]["onImage"] = on_file
    btn["componentData"]["data"]["offImage"] = off_file
    btn["bounds"]["bounds"] = "0 0 %d %d" % (w, h)
    d["value"]["componentsData"] = [btn]
    return d


def page_chips(name, save, pid, defs):
    """Summoned / Unsummoned on each effect page, the six switches on EYE, stage switches on
    DRIVE, Engine and Freeze on CRYPT. Placed last so they sit on top of everything."""
    out = []

    def add(key, on_im, off_im, param, x, y, below=False):
        on_im, y2 = tap_area(on_im, y, below)
        off_im, _ = tap_area(off_im, y, below)
        y = y2
        w, h = on_im.size
        if key not in defs:
            on_f, off_f = "chip_%s_on.png" % key, "chip_%s_off.png" % key
            save(on_im, on_f); save(off_im, off_f)
            defs[key] = chip_definition(defs["_toggle"], "chip_" + key, on_f, off_f, w, h)
        e = chip_instance("%s chip" % param, "chip_" + key, pid[param], (x, y, w, h))
        e["_chip"] = (on_im, (x, y))
        out.append(e)

    if name == "EYE":
        w, h = EYE_CHIP_SIZE
        for text, param, x, y in EYE_CHIPS:
            add("eye_" + text.lower(), candle_chip(text, True, w, h), candle_chip(text, False, w, h), param, x, y)
    elif name in SUMMON_PARAM:
        x, y, w, h = SUMMON_CHIP
        x, y = SUMMON_AT.get(name, (x, y))
        add("summon", candle_chip("SUMMONED", True, w, h), candle_chip("UNSUMMONED", False, w, h), SUMMON_PARAM[name], x, y, below=True)
    if name == "DRIVE":
        for k, param in enumerate(("Velvet On", "Rust On", "Fuzz On")):
            add("stage", chip("ON", True, 64, 32), chip("OFF", False, 64, 32), param, MARGIN_X + 10 + PITCH * k + 196, 98)
    if name == "CRYPT":
        add("engine", plain_chip("ENGINE MAW", 156, 36, P["red"], P["red"], P["bone"][3]),
            plain_chip("ENGINE CRYPT", 156, 36, P["v"][2], P["v"][5], P["bone"][2]), "Engine", 948, 170)
        add("freeze", plain_chip("FREEZE", 112, 36, P["tear"][0], P["tear"][2], P["tear"][2]),
            plain_chip("FREEZE", 112, 36, P["v"][0], P["v"][3], P["bone"][1]), "Freeze", 1112, 170)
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
    for name, big, layers, comps, chip_pv in previews:
        im = big.convert("RGBA").copy()
        demo = {"eye_wings": 0.55, "eye_wisp": 0.7, "eye_tears": 0.6, "eye_eyes": 0.8,
                "meter eye in l": 0.62, "meter eye in r": 0.58, "meter eye out l": 0.74, "meter eye out r": 0.7,
                "view_drive": 7 / 35, "view_route": 0.0, "view_ghosts": 13 / 24, 
                "view_haunt": 9 / 29, "ghost_faces_top": 30 / 39, "ghost_faces_bottom": 30 / 39, "ghost_shimmer": 5 / 7, "echo_figures": 9 / 23,
                "echo_veil": 1.0, "echo_glow": 0.4, "echo_bulb": 0.4, "echo_clock": 5 / 11, "echo_sync": 10 / 17,
                "echo_hush": 0.6, "crypt_room": 0.6, "crypt_drapes": 0.4, "crypt_waves": 4 / 7, "crypt_dark": 0.4,
                "crypt_pit": 0.0, "crypt_candles": 1.0, "crypt_censer": 0.4, "crypt_freeze": 0.0, "crypt_veil": 1.0,
                "crypt_graph": 12 / 31, "haunt_spread": 5 / 7, "haunt_throw": 0.0, "haunt_rate": 3 / 9,
                "haunt_dest": 1.0, "haunt_eye": 1.0,
                "pan_arc": 6 / 7, "pan_shape": 0.25, "pan_blade": 2 / 11, "pan_rate": 3 / 7, "pan_sync": 0.0,
                "maw_lips": 0.5, "maw_throat": 4 / 7, "maw_glow": 5 / 7, "maw_teeth": 5 / 7, "maw_node": 2 / 3,
                "maw_lfo": 6 / 8, "maw_freeze": 0.0, "maw_sleep": 1.0, "maw_sync": 0.0,
                "aug_drive": 5 / 7, "aug_ghosts": 4 / 7, "aug_echo": 4 / 7, "aug_crypt": 4 / 7, "aug_haunt": 5 / 7,
                "aug_pan": 3 / 19,
                "mm_shadow": 5 / 7, "mm_eyes": 5 / 7, "mm_tears": 3 / 7, "mm_hands": 3 / 7, "mm_veil": 1.0, "maw_abyss": 0.6}
        for L, pv in layers:
            if pv is None:
                continue
            if pv[0] == "omen":
                omens.append(pv[1:])
                continue
            frames, origin = pv
            key = L["componentData"]["name"]
            t = demo.get(key, [0.45, 0.8, 0.95, 0.6, 0.35][int(key[-1]) - 1] if key.startswith("eye_flame") else 0.5)
            if key.startswith("veil_"):
                t = 1.0
            im.alpha_composite(frames[int(round(t * (len(frames) - 1)))], origin)
            if not key.startswith(("eye_", "meter")):
                view_sheets.append((key, frames))
        d = ImageDraw.Draw(im)
        for chip_im, at in chip_pv:
            im.alpha_composite(chip_im.convert("RGBA"), at)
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
