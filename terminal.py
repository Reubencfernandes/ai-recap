"""AI Recap in the terminal: the recap's cards, drawn with colored characters.

`ai-recap` (the default) builds the stats and saves the web page as usual, then calls run() here.
Everything is drawn into a grid of character cells. Most of it is drawn in pixels: the ▀
character splits a cell into a top and a bottom half (foreground color on top, background
below), so a pixel is about square, and borders, glows, big type and the pixel art line up.

It has every card and details sheet the web page has, and saves the same poster as a PNG.
Standard library only.
"""

import datetime as dt
import math
import os
import re
import shutil
import struct
import sys
import time
import unicodedata
import webbrowser
import zlib

# ---------- colors ----------
INK = (13, 12, 16)
WHITE = (255, 255, 255)


def hexrgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, k):
    return (round(a[0] + (b[0] - a[0]) * k), round(a[1] + (b[1] - a[1]) * k), round(a[2] + (b[2] - a[2]) * k))


# The page's palettes (story.js)
PAL = {
    "base": ["#f4f0dc", "#56c8f0", "#dff36e", "#bfe9ff"],
    "push": ["#3fc3f3", "#ff86a0", "#b7a6ff", "#f4f0dc"],
    "allout": ["#c8f562", "#ff6a1a", "#ff6f96", "#ffd84a"],
}
TIERS = [("Base", PAL["base"], .25), ("Push", PAL["push"], .6), ("All-Out", PAL["allout"], 1.0)]
HALO = [hexrgb(c) for c in ("#1f2bff", "#1f2bff", "#21c9e8", "#1f2bff", "#21c9e8", "#ff2fd0", "#1f2bff", "#33d35a")]
EMPTY_DAY = mix(WHITE, INK, .08)

# Terminals can't show the logos, so each tool gets a two-letter mark on its tile
MARK = {
    "claude": "Cl", "codex": "Cx", "cursor": "Cu", "copilot": "Gh", "opencode": "Oc", "kiro": "Ki",
    "gemini": "Ge", "antigravity": "Ag", "qwen": "Qw", "cline": "Cn", "roo": "Ro", "kilo": "Kl",
    "continue": "Co", "aider": "ai", "crush": "Cr", "windsurf": "Ws", "grok": "Gk", "goose": "Gs",
    "amp": "Am", "copilot_cli": "Cp", "trae": "Tr",
}


# ---------- text ----------
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def clean(s):
    """Text from your logs, minus control characters, so nothing in it can steer the terminal."""
    return _CTRL.sub("", str(s or ""))


def char_width(c):
    if c < "̀":
        return 1
    if unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1


def cells(s):
    return sum(char_width(c) for c in s)


def fit(s, n):
    """Cut `s` to `n` cells, ending in … when it's cut."""
    if cells(s) <= n:
        return s
    out, w = "", 0
    for c in s:
        cw = char_width(c)
        if w + cw > n - 1:
            break
        out += c
        w += cw
    return out + "…"


def _trim(s):
    return s[:-2] if s.endswith(".0") else s


def full(n):
    return f"{round(n):,}"


def compact(n):
    a = abs(n)

    def f(v, suffix):
        return _trim(f"{v:.0f}" if v >= 100 else f"{v:.1f}") + suffix
    if a >= 1e9:
        return f(n / 1e9, "B")
    if a >= 1e6:
        return f(n / 1e6, "M")
    if a >= 1e4:
        return f(n / 1e3, "K")
    return full(n)


def hours(n):
    return full(n) if n >= 100 else _trim(f"{n:.1f}")


def plural(n, word):
    return f"{full(n)} {word if n == 1 else word + 's'}"


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def parse_day(s):
    y, m, d = (int(v) for v in s.split("-"))
    return dt.date(y, m, d)


def nice_date(s):
    d = parse_day(s)
    return f"{MONTHS[d.month - 1]} {d.day}"


def long_date(s):
    d = parse_day(s)
    return f"{DAYS[d.weekday()]}, {MONTHS[d.month - 1]} {d.day}"


def hour_label(h):
    return f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"


def pretty_model(m):
    s = re.sub(r"-(\d+)-(\d+)(?=$|-)", r" \1.\2", m)
    s = re.sub(r"-\d{8}$", "", s)
    gpt = s.lower().startswith("gpt-")
    if gpt:
        s = s[4:]
    s = " ".join(w if re.match(r"o\d", w) else w[:1].upper() + w[1:] for w in re.split(r"[-_ ]+", s) if w)
    return "GPT-" + s if gpt else s


def num1(n):
    """About one decimal place, like the page's num1: 1,234 · 12.5 · 3.4 · 0.25."""
    if n >= 100:
        return full(n)
    if n >= 10:
        return _trim(f"{n:.1f}")
    return re.sub(r"\.?0+$", "", f"{n:.1f}" if n >= 1 else f"{n:.2f}") or "0"


def many(n):
    return full(n) if n >= 10 else num1(n)


def energy_parts(wh):
    return (wh / 1e6, "MWh") if wh >= 1e6 else (wh / 1000, "kWh") if wh >= 1000 else (wh, "Wh")


def energy_str(wh):
    v, u = energy_parts(wh)
    return f"{num1(v)} {u}"


def energy_range(lo, hi):
    (a, ua), (b, ub) = energy_parts(lo), energy_parts(hi)
    return f"{many(a)}–{many(b)} {ub}" if ua == ub else f"{many(a)} {ua} – {many(b)} {ub}"


# Energy in things you know (story.js): Wh for one of each, and the per-kWh figures
EQUIV = {"phone": 15, "ev": 170, "kettle": 100, "query": .3}
GPU_KW, CO2_KG_PER_KWH, WATER_L_PER_KWH = 1, .47, 1.1


def as_span(h):
    return f"{num1(h / 24 / 30.4)} months" if h >= 24 * 60 else f"{full(h / 24)} days" if h >= 48 else f"{num1(h)} hours"


def kg(x):
    return f"{many(x / 1000)} t" if x >= 1000 else f"{many(x)} kg" if x >= 1 else f"{full(x * 1000)} g"


def liters(x):
    return f"{many(x / 1000)} m³" if x >= 1000 else f"{many(x)} L"


def clamp01(p):
    return 0.0 if p < 0 else 1.0 if p > 1 else p


NB = " "  # a space that doesn't break a line: pads highlighted words


def wrap(parts, width):
    """Word-wrap [(text, style), ...] into lines of the same shape, each at most `width` cells.
    A style is True for bold, False for plain, or "hl" for a highlighted word."""
    words, cur = [], []
    for text, b in parts:
        for chunk in re.split(r"([ \t]+)", text):
            if not chunk:
                continue
            if chunk[0] in " \t":
                if cur:
                    words.append(cur)
                    cur = []
            else:
                cur.append((chunk, b))
    if cur:
        words.append(cur)
    lines, line, lw = [], [], 0
    for word in words:
        ww = sum(cells(s) for s, _ in word)
        if line and lw + 1 + ww > width:
            lines.append(line)
            line, lw = [], 0
        if line:
            line.append((" ", False))
            lw += 1
        line.extend(word)
        lw += ww
    if line:
        lines.append(line)
    return lines


def line_cells(line):
    return sum(cells(s) for s, _ in line)


# ---------- big type: a heavy 7-pixel font, and a light 5-pixel one for small labels ----------
_BOLD = {
    "A": ".####./##..##/##..##/######/##..##/##..##/##..##", "B": "#####./##..##/##..##/#####./##..##/##..##/#####.",
    "C": ".#####/##..../##..../##..../##..../##..../.#####", "D": "#####./##..##/##..##/##..##/##..##/##..##/#####.",
    "E": "######/##..../##..../#####./##..../##..../######", "F": "######/##..../##..../#####./##..../##..../##....",
    "G": ".#####/##..../##..../##.###/##..##/##..##/.#####", "H": "##..##/##..##/##..##/######/##..##/##..##/##..##",
    "I": "####/.##./.##./.##./.##./.##./####", "J": "....##/....##/....##/....##/....##/##..##/.####.",
    "K": "##..##/##.##./####../###.../####../##.##./##..##", "L": "##..../##..../##..../##..../##..../##..../######",
    "M": "##....##/###..###/########/##.##.##/##....##/##....##/##....##",
    "N": "##...##/###..##/####.##/##.####/##..###/##...##/##...##",
    "O": ".####./##..##/##..##/##..##/##..##/##..##/.####.", "P": "#####./##..##/##..##/#####./##..../##..../##....",
    "Q": ".####./##..##/##..##/##..##/##.###/##.##./.##.##", "R": "#####./##..##/##..##/#####./####../##.##./##..##",
    "S": ".#####/##..../##..../.####./....##/....##/#####.", "T": "######/..##../..##../..##../..##../..##../..##..",
    "U": "##..##/##..##/##..##/##..##/##..##/##..##/.####.", "V": "##..##/##..##/##..##/##..##/.####./.####./..##..",
    "W": "##....##/##....##/##....##/##.##.##/########/###..###/##....##",
    "X": "##..##/##..##/.####./..##../.####./##..##/##..##", "Y": "##..##/##..##/.####./..##../..##../..##../..##..",
    "Z": "######/....##/...##./..##../.##.../##..../######",
    "0": ".####./##..##/##..##/##..##/##..##/##..##/.####.", "1": ".##/###/.##/.##/.##/.##/.##",
    "2": ".####./##..##/....##/..###./.##.../##..../######", "3": ".####./##..##/....##/..###./....##/##..##/.####.",
    "4": "...##./..###./.####./##.##./######/...##./...##.", "5": "######/##..../#####./....##/....##/##..##/.####.",
    "6": ".####./##..../#####./##..##/##..##/##..##/.####.", "7": "######/....##/...##./..##../.##.../.##.../.##...",
    "8": ".####./##..##/##..##/.####./##..##/##..##/.####.", "9": ".####./##..##/##..##/##..##/.#####/....##/.####.",
    " ": ".../.../.../.../.../.../...", ".": "../../../../../##/##", ",": "../../../../##/##/#.",
    ":": "../##/##/../##/##/..", "-": "..../..../..../####/..../..../....", "+": "....../..##../..##../######/..##../..##../......",
    "%": "##...#/##..##/...##./..##../.##.../##..##/#...##", "/": "....##/....##/...##./..##../.##.../##..../##....",
    "!": "##/##/##/##/##/../##", "?": ".####./##..##/....##/...##./..##../....../..##..", "'": "##/##/../../../../..",
    "·": "../../../##/##/../..", "✦": "...#.../..###../.#####./#######/.#####./..###../...#...",
    "(": ".##/##./##./##./##./##./.##", ")": "##./.##/.##/.##/.##/.##/##.",
    "&": ".###.../##.##../.###.../.###.##/##.###./##..##./.###.##",
}
_FONT = {
    "A": ".###./#...#/#####/#...#/#...#", "B": "####./#...#/####./#...#/####.", "C": ".####/#..../#..../#..../.####",
    "D": "####./#...#/#...#/#...#/####.", "E": "#####/#..../####./#..../#####", "F": "#####/#..../####./#..../#....",
    "G": ".####/#..../#..##/#...#/.####", "H": "#...#/#...#/#####/#...#/#...#", "I": "###/.#./.#./.#./###",
    "J": "....#/....#/....#/#...#/.###.", "K": "#...#/#..#./###../#..#./#...#", "L": "#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#...#/#...#", "N": "#...#/##..#/#.#.#/#..##/#...#", "O": ".###./#...#/#...#/#...#/.###.",
    "P": "####./#...#/####./#..../#....", "Q": ".###./#...#/#.#.#/#..#./.##.#", "R": "####./#...#/####./#..#./#...#",
    "S": ".####/#..../.###./....#/####.", "T": "#####/..#../..#../..#../..#..", "U": "#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/.#.#./..#..", "W": "#...#/#...#/#.#.#/##.##/#...#", "X": "#...#/.#.#./..#../.#.#./#...#",
    "Y": "#...#/.#.#./..#../..#../..#..", "Z": "#####/...#./..#../.#.../#####",
    "0": ".###./#..##/#.#.#/##..#/.###.", "1": ".#./##./.#./.#./###", "2": "####./....#/.###./#..../#####",
    "3": "####./....#/.###./....#/####.", "4": "#..#./#..#./#####/...#./...#.", "5": "#####/#..../####./....#/####.",
    "6": ".###./#..../####./#...#/.###.", "7": "#####/....#/...#./..#../..#..", "8": ".###./#...#/.###./#...#/.###.",
    "9": ".###./#...#/.####/....#/.###.", " ": ".../.../.../.../...", ".": "././././#", ",": "./././#/#",
    ":": "./#/./#/.", "-": ".../.../###/.../...", "+": ".../.#./###/.#./...", "%": "##..#/##.#./..#../.#.##/#..##",
    "/": "....#/...#./..#../.#.../#....", "!": "#/#/#/./#", "?": "###./...#/.##./..../.#..", "'": "#/#/././.",
    "·": "././#/./.", "✦": "..#../.###./#####/.###./..#..", "(": ".#/#./#./#./.#", ")": "#./.#/.#/.#/#.",
    "&": ".##../#..#./.##.#/#..#./.##.#",
}
GLYPH = {c: [[p == "#" for p in row] for row in rows.split("/")] for c, rows in _BOLD.items()}  # big type
THIN = {c: [[p == "#" for p in row] for row in rows.split("/")] for c, rows in _FONT.items()}    # the poster's labels
for _f in (GLYPH, THIN):
    _f["–"] = _f["—"] = _f["-"]
FH = len(GLYPH["A"])  # big type's height in pixels
assert all(len(g) == FH and len({len(r) for r in g}) == 1 for g in GLYPH.values())


def big_width(s, scale=1, font=None):
    s, font = s.upper(), font or GLYPH
    return (sum(len((font.get(c) or font["?"])[0]) for c in s) + max(0, len(s) - 1)) * scale


# ---------- the screen: a grid of cells ----------
HALVES = ("▀", "▄", "█")


class Canvas:
    """A grid of character cells, each with a character, two colors and bold.

    Pixels: a cell's top half is pixel row 2*y and its bottom half 2*y + 1. A cell showing two
    colors holds ▀, with the top color as its foreground and the bottom one as its background.
    """

    def __init__(self, w, h, bg=WHITE):
        self.w, self.h = w, h
        n = w * h
        self.ch = [" "] * n
        self.fg = [INK] * n
        self.bg = [bg] * n
        self.bold = [False] * n

    def paste(self, other):
        self.ch[:], self.fg[:], self.bg[:], self.bold[:] = other.ch, other.fg, other.bg, other.bold

    def _unwide(self, i):  # about to overwrite cell i: don't leave half a wide character behind
        ch = self.ch
        if ch[i] == "":
            if i % self.w:
                ch[i - 1] = " "
        elif i + 1 < len(ch) and (i + 1) % self.w and ch[i + 1] == "":
            ch[i + 1] = " "

    def halves(self, i):
        c = self.ch[i]
        if c == "▀":
            return self.fg[i], self.bg[i]
        if c == "▄":
            return self.bg[i], self.fg[i]
        if c == "█":
            return self.fg[i], self.fg[i]
        return self.bg[i], self.bg[i]

    def under(self, i):  # the background text in this cell sits on
        top, bot = self.halves(i)
        return top if top == bot else mix(top, bot, .5)

    def getpx(self, x, py):
        top, bot = self.halves((py >> 1) * self.w + x)
        return bot if py & 1 else top

    def setpx(self, x, py, color):
        if x < 0 or py < 0 or x >= self.w or py >= 2 * self.h:
            return
        i = (py >> 1) * self.w + x
        top, bot = self.halves(i)
        if py & 1:
            bot = color
        else:
            top = color
        self._unwide(i)
        if top == bot:
            self.ch[i] = " "
            self.bg[i] = top
        else:
            self.ch[i] = "▀"
            self.fg[i] = top
            self.bg[i] = bot
        self.bold[i] = False

    def blendpx(self, x, py, color, k):
        if 0 <= x < self.w and 0 <= py < 2 * self.h:
            i = (py >> 1) * self.w + x
            if self.ch[i] not in HALVES and self.ch[i] not in (" ", ""):  # text: tint behind it, keep the letter
                self.bg[i] = mix(self.bg[i], color, k / 2)
                return
            self.setpx(x, py, mix(self.getpx(x, py), color, k))

    def fill(self, x, y, w, h, bg):
        x0, x1 = max(0, x), min(self.w, x + w)
        if x0 >= x1:
            return
        n = x1 - x0
        for yy in range(max(0, y), min(self.h, y + h)):
            a = yy * self.w + x0
            self._unwide(a)
            self._unwide(a + n - 1)
            self.ch[a:a + n] = [" "] * n
            self.bg[a:a + n] = [bg] * n
            self.bold[a:a + n] = [False] * n

    def text(self, x, y, s, fg=INK, bg=None, bold=False, right=None, fade=1.0):
        """Write `s` from cell (x, y). With no `bg` it keeps what's underneath. `fade` below 1
        blends the text toward its background (for entrances and quieter text). Returns the end x."""
        if not 0 <= y < self.h:
            return x
        right = self.w if right is None else min(self.w, right)
        row = y * self.w
        for c in s:
            cw = char_width(c)
            if cw == 0:
                continue
            if x + cw > right:
                break
            if x >= 0:
                i = row + x
                self._unwide(i)
                if cw == 2:
                    self._unwide(i + 1)
                b = self.under(i) if bg is None else bg
                f = fg if fade >= 1 else mix(b, fg, max(0.0, fade))
                self.ch[i], self.fg[i], self.bg[i], self.bold[i] = c, f, b, bold
                if cw == 2:
                    self.ch[i + 1], self.fg[i + 1], self.bg[i + 1], self.bold[i + 1] = "", f, b, bold
            x += cw
        return x

    def rich(self, x, y, line, fg=INK, bg=None, fade=1.0, right=None):
        for s, b in line:
            if b == "hl":  # a block of the text color with the word cut out of it, like the page's .hl
                under = (bg or self.under(y * self.w + x)) if 0 <= x < self.w and 0 <= y < self.h else WHITE
                back = mix(under, fg, fade)
                x = self.text(x, y, s, fg=mix(back, WHITE if fg == INK else INK, fade), bg=back, bold=True, right=right)
            else:
                x = self.text(x, y, s, fg=fg, bg=bg, bold=b, fade=fade, right=right)
        return x

    @classmethod
    def from_pixels(cls, w, h, px):
        """A canvas from rows of pixel colors (2 * h rows of w colors each)."""
        cv = cls(w, h)
        ch, fg, bg = cv.ch, cv.fg, cv.bg
        for y in range(h):
            top, bot, a = px[2 * y], px[2 * y + 1], y * w
            for x in range(w):
                t, b = top[x], bot[x]
                if t == b:
                    bg[a + x] = t
                else:
                    ch[a + x], fg[a + x], bg[a + x] = "▀", t, b
        return cv

    def hband(self, xa, xb, p0, p1, color):
        """Fill pixel rows p0 to p1 (inclusive) between x = xa and xb: whole cells where it can."""
        xa, xb = max(0, xa), min(self.w, xb)
        if xa >= xb or p1 < p0:
            return
        if p0 & 1:
            for x in range(xa, xb):
                self.setpx(x, p0, color)
            p0 += 1
        if not p1 & 1 and p1 >= p0:
            for x in range(xa, xb):
                self.setpx(x, p1, color)
            p1 -= 1
        if p1 > p0:
            self.fill(xa, p0 // 2, xb - xa, (p1 - p0 + 1) // 2, color)

    def tint(self, x, y, w, h, color, k):
        """Blend the cells (x, y, w, h) toward `color`: a see-through box."""
        for yy in range(max(0, y), min(self.h, y + h)):
            for i in range(yy * self.w + max(0, x), yy * self.w + min(self.w, x + w)):
                self.fg[i] = mix(self.fg[i], color, k)
                self.bg[i] = mix(self.bg[i], color, k)

    def outline(self, x, y, w, h, color, k=1.0):
        """A one-pixel border around the cells (x, y, w, h), corners notched, blended in by `k`."""
        py0, py1 = 2 * y, 2 * (y + h) - 1
        for cx in range(x + 1, x + w - 1):
            self.blendpx(cx, py0, color, k)
            self.blendpx(cx, py1, color, k)
        for p in range(py0 + 1, py1):
            self.blendpx(x, p, color, k)
            self.blendpx(x + w - 1, p, color, k)

    def pill(self, x, y, s, fill=WHITE, fg=INK, border=INK, shadow=INK, bold=True, fade=1.0):
        """A 3-row button or tag with `s` on it, like the page's pills. Returns its width."""
        w = cells(s) + 4
        self.panel(x, y, w, 3, fill=fill, border=border, shadow=shadow)
        self.text(x + 2, y + 1, s, fg=fg, bg=fill, bold=bold, fade=fade)
        return w

    def center(self, y, s, **kw):
        return self.text((self.w - cells(s)) // 2, y, s, **kw)

    def big(self, x, py, s, color, clip=None, rows=None, scale=1, font=None, halo=None):
        """Big type at pixel row `py`: FH pixels tall (5 in the light font), times `scale`. `rows`
        limits which of the glyph rows draw. `halo` outlines it a pixel wide in that color, to keep
        it clear of a busy background."""
        font = font or GLYPH
        if halo:
            for dx, dy in ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)):
                self.big(x + dx, py + dy, s, halo, clip, rows, scale, font)
        for c in s.upper():
            g = font.get(c) or font["?"]
            for dy, line in enumerate(g):
                if rows is not None and dy not in rows:
                    continue
                for dx, on in enumerate(line):
                    if not on:
                        continue
                    for sy in range(scale):
                        for sx in range(scale):
                            X = x + dx * scale + sx
                            if clip is None or clip(X):
                                self.setpx(X, py + dy * scale + sy, color)
            x += (len(g[0]) + 1) * scale
        return x - scale

    def panel(self, x, y, w, h, fill=WHITE, border=INK, shadow=INK):
        """A box over cells (x, y, w, h): a one-pixel border with notched corners, and a hard
        shadow one pixel down and to the right, like the page's white boxes."""
        py0, py1 = 2 * y, 2 * (y + h) - 1
        corners = [(x, py0), (x + w - 1, py0), (x, py1), (x + w - 1, py1)]
        inside = lambda cx, cp: 0 <= cx < self.w and 0 <= cp < 2 * self.h
        under = [self.getpx(cx, cp) if inside(cx, cp) else None for cx, cp in corners]
        if shadow:  # the box's shape again, one pixel down and right, corners notched too
            for p in range(py0 + 2, py1 + 1):
                self.setpx(x + w, p, shadow)
            for cx in range(x + 2, x + w):
                self.setpx(cx, py1 + 1, shadow)
            under[3] = shadow  # the box's bottom-right notch shows the shadow behind it
        self.fill(x, y, w, h, fill)
        if border:
            for cx in range(x, x + w):
                self.setpx(cx, py0, border)
                self.setpx(cx, py1, border)
            for p in range(py0, py1 + 1):
                self.setpx(x, p, border)
                self.setpx(x + w - 1, p, border)
            for (cx, cp), u in zip(corners, under):
                if u is not None:
                    self.setpx(cx, cp, u)

    def dim(self, k, color=INK):
        seen = {}

        def m(c):
            r = seen.get(c)
            if r is None:
                r = seen[c] = mix(c, color, k)
            return r
        self.fg = [m(c) for c in self.fg]
        self.bg = [m(c) for c in self.bg]

    def blit(self, src, dx, dy, sy=0, rows=None):
        """Copy whole rows of `src` (from row `sy`) onto this canvas at (dx, dy)."""
        rows = src.h - sy if rows is None else rows
        x0, x1 = max(0, dx), min(self.w, dx + src.w)
        if x0 >= x1:
            return
        for r in range(rows):
            y, s = dy + r, sy + r
            if not (0 <= y < self.h and 0 <= s < src.h):
                continue
            a, b = y * self.w + x0, s * src.w + (x0 - dx)
            n = x1 - x0
            self._unwide(a)
            self._unwide(a + n - 1)
            for arr, sarr in ((self.ch, src.ch), (self.fg, src.fg), (self.bg, src.bg), (self.bold, src.bold)):
                arr[a:a + n] = sarr[b:b + n]

    def frame(self, prev, palette):
        """The escape codes that turn the screen from `prev` (None: unknown) into this canvas.
        Only changed cells are written, so a mostly still screen costs little."""
        W, H = self.w, self.h
        ch, fg, bg, bold = self.ch, self.fg, self.bg, self.bold
        same = prev is not None and prev.w == W and prev.h == H
        if same:
            pch, pfg, pbg, pbold = prev.ch, prev.fg, prev.bg, prev.bold
        out = []
        cur = [None, None, None]  # the terminal's current foreground, background and bold
        for y in range(H):
            a, b = y * W, y * W + W
            if same:
                if ch[a:b] == pch[a:b] and fg[a:b] == pfg[a:b] and bg[a:b] == pbg[a:b] and bold[a:b] == pbold[a:b]:
                    continue
                diff = [x for x in range(W) if ch[a + x] != pch[a + x] or bg[a + x] != pbg[a + x]
                        or fg[a + x] != pfg[a + x] or bold[a + x] != pbold[a + x]]
            else:
                diff = range(W)
            runs = []
            for x in diff:  # write short unchanged gaps too: cheaper than moving the cursor
                if runs and x - runs[-1][1] <= 5:
                    runs[-1][1] = x + 1
                else:
                    runs.append([x, x + 1])
            for x0, x1 in runs:
                if x0 > 0 and ch[a + x0] == "":
                    x0 -= 1  # start on the left half of a wide character
                if x1 < W and ch[a + x1] == "":
                    x1 += 1
                out.append(f"\x1b[{y + 1};{x0 + 1}H")
                for i in range(a + x0, a + x1):
                    c = ch[i]
                    if c == "":
                        continue
                    codes = []
                    if c != " ":  # a space shows only its background
                        if bold[i] != cur[2]:
                            codes.append("1" if bold[i] else "22")
                            cur[2] = bold[i]
                        if fg[i] != cur[0]:
                            codes.append(palette.fg(fg[i]))
                            cur[0] = fg[i]
                    if bg[i] != cur[1]:
                        codes.append(palette.bg(bg[i]))
                        cur[1] = bg[i]
                    if codes:
                        out.append("\x1b[" + ";".join(codes) + "m")
                    out.append(c)
        if out:
            out.append("\x1b[0m")
        return "".join(out)


def to256(c):
    """The nearest xterm-256 color, for terminals without 24-bit color."""
    r, g, b = c
    q = lambda v: 0 if v < 48 else 1 if v < 115 else (v - 35) // 40
    levels = (0, 95, 135, 175, 215, 255)
    qr, qg, qb = q(r), q(g), q(b)
    gi = max(0, min(23, (round((r + g + b) / 3) - 8) // 10))
    gv = 8 + 10 * gi
    d_cube = (levels[qr] - r) ** 2 + (levels[qg] - g) ** 2 + (levels[qb] - b) ** 2
    d_gray = (gv - r) ** 2 + (gv - g) ** 2 + (gv - b) ** 2
    return 232 + gi if d_gray < d_cube else 16 + 36 * qr + 6 * qg + qb


class Palette:
    def __init__(self, truecolor=True):
        self.truecolor = truecolor
        self._fg, self._bg = {}, {}

    def fg(self, c):
        s = self._fg.get(c)
        if s is None:
            s = self._fg[c] = f"38;2;{c[0]};{c[1]};{c[2]}" if self.truecolor else f"38;5;{to256(c)}"
        return s

    def bg(self, c):
        s = self._bg.get(c)
        if s is None:
            s = self._bg[c] = f"48;2;{c[0]};{c[1]};{c[2]}" if self.truecolor else f"48;5;{to256(c)}"
        return s


# ---------- backgrounds ----------
def _hash(ix, iy):
    n = (ix * 374761393 + iy * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return (n ^ (n >> 16)) / 4294967296.0


def _noise(x, y):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b, c, d = _hash(ix, iy), _hash(ix + 1, iy), _hash(ix, iy + 1), _hash(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def _fbm(x, y, octaves=3):  # the page uses 5; at terminal size the finer ones only add speckle
    v, a = 0.0, .5
    for _ in range(octaves):
        v += a * _noise(x, y)
        x, y, a = x * 2.02 + 17.3, y * 2.02 + 17.3, a * .5
    return v


def _ss(a, b, x):
    t = (x - a) / (b - a)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return t * t * (3 - 2 * t)


def _fmix(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def liquid(w, h, pal, amp, t=8.0, step=2):
    """The page's "liquid" gradient (domain-warped noise) for a w x h-cell screen, in pixels.
    It's worked out on a coarse grid and smoothed in between, since Python isn't a GPU."""
    ph = 2 * h
    c = [hexrgb(x) for x in pal]
    tt, warp, e = t * (.03 + .05 * amp), 1.5 + 3 * amp, .2 - .08 * amp
    grid = []
    for gy in range(ph // step + 2):
        uy = gy * step / ph * 1.15  # the page uses 1.6; bigger shapes read better in big pixels
        row = []
        for gx in range(w // step + 2):
            ux = gx * step / ph * 1.15
            qx, qy = _fbm(ux + tt, uy + tt), _fbm(ux + 5.2 - tt, uy + 1.3 - tt)
            rx = _fbm(ux + warp * qx + 1.7 + tt * 1.4, uy + warp * qy + 9.2 + tt * 1.4)
            ry = _fbm(ux + warp * qx + 8.3 - tt * 1.1, uy + warp * qy + 2.8 - tt * 1.1)
            f = _fbm(ux + warp * rx, uy + warp * ry)
            col = _fmix(c[0], c[1], _ss(.35 - e, .35 + e, f))
            col = _fmix(col, c[2], _ss(.55 - e, .55 + e, f + .3 * (ry - .5)))
            row.append(_fmix(col, c[3], _ss(.72 - e, .72 + e, f * (.6 + qx))))
        grid.append(row)
    cv = Canvas(w, h)
    for py in range(ph):
        gyf = py / step
        g0 = int(gyf)
        fy = gyf - g0
        r0, r1 = grid[g0], grid[g0 + 1]
        for x in range(w):
            gxf = x / step
            g = int(gxf)
            fx = gxf - g
            a, b, cc, d = r0[g], r0[g + 1], r1[g], r1[g + 1]
            cv.setpx(x, py, tuple(round((a[k] * (1 - fx) + b[k] * fx) * (1 - fy) + (cc[k] * (1 - fx) + d[k] * fx) * fy)
                                  for k in range(3)))
    return cv


def glow(cv, x, y, w, h, color, radius=3.0, strength=.55):
    """A soft halo of `color` around the cells (x, y, w, h), like the page's colored box-shadows."""
    if strength <= 0:
        return
    py0, py1 = 2 * y, 2 * (y + h) - 1
    r = int(math.ceil(radius))
    for p in range(py0 - r, py1 + r + 1):
        dy = py0 - p if p < py0 else p - py1 if p > py1 else 0
        for cx in range(x - r, x + w + r):
            dx = x - cx if cx < x else cx - (x + w - 1) if cx > x + w - 1 else 0
            d = math.hypot(dx, dy)
            if 0 < d < radius:
                cv.blendpx(cx, p, color, strength * (1 - d / radius) ** 2)


# The page's other palettes and backgrounds (story.js). Like the liquid gradient, each is worked
# out once per screen size and then held still; only the stars twinkle.
SUN = ["#ffe45c", "#ff8a3d", "#fff3d6", "#ff7aa8"]
HEAT = ["#ffd9ef", "#ff7ab8", "#ff4d2e", "#ffd23f"]       # thermal: cool pink to hot yellow
NIGHT = ["#07071a", "#2a1450", "#ff5fa2", "#fff7d6"]      # stars: sky, horizon, glow, starlight
NIGHT_TEAL = ["#050b16", "#10314a", "#38e1c6", "#fff7d6"]
VOLT = ["#04050e", "#1a1158", "#36d4ff", "#fff4b8"]       # electric: night, indigo glow, arc halo, arc core
LIGHT = hexrgb("#f7f3ec")                                 # the ink on dark cards


def _rgb(c):
    return (min(255, max(0, round(c[0]))), min(255, max(0, round(c[1]))), min(255, max(0, round(c[2]))))


def _grid(w, ph, step, fn):
    """fn(x, y) every `step` pixels, then smoothed in between: ph rows of w values."""
    g = [[fn(gx * step, gy * step) for gx in range(w // step + 2)] for gy in range(ph // step + 2)]
    rows = []
    for py in range(ph):
        g0, fy = py // step, py % step / step
        r0, r1 = g[g0], g[g0 + 1]
        row = []
        for x in range(w):
            k, fx = x // step, x % step / step
            row.append((r0[k] * (1 - fx) + r0[k + 1] * fx) * (1 - fy) + (r1[k] * (1 - fx) + r1[k + 1] * fx) * fy)
        rows.append(row)
    return rows


def thermal(w, h, pal, t=8.0):
    """Drifting heat blobs through a heat-map palette, banded like a thermal camera."""
    ph, c = 2 * h, [hexrgb(x) for x in pal]
    tt = t * .16
    blobs = [(math.sin(tt * (.7 + k * .13) + k * 1.7) * .6, math.cos(tt * (.5 + k * .11) + k * 2.3) * .4,
              (.26 + .07 * math.sin(tt * 1.3 + k)) ** 2) for k in range(5)]

    def heat(x, y):
        px, py = (x - w / 2) / ph, (y - ph / 2) / ph
        v = sum(math.exp(-((px - bx) ** 2 + (py - by) ** 2) / r2) for bx, by, r2 in blobs)
        return clamp01(v * .5 + (_fbm(px * 2.2 + tt * .6, py * 2.2 + tt * .6) - .5) * .5 + .12)

    lut = []
    for i in range(257):
        v = i / 256
        v += (math.floor(v * 8) / 8 - v) * .45  # the banding
        col = _fmix(c[0], c[1], _ss(0, .35, v))
        col = _fmix(col, c[2], _ss(.3, .68, v))
        lut.append(_rgb(_fmix(col, c[3], _ss(.62, .95, v))))
    return Canvas.from_pixels(w, h, [[lut[round(v * 256)] for v in row] for row in _grid(w, ph, 2, heat)])


def pixel_frame(w, h, pal, t=3.0, flow=None):
    """Stepped "staircase" frames around a solid middle, after Wrapped 2024. `flow` moves the stairs
    outward without moving the middle, so frames along one stair's worth of flow loop seamlessly."""
    ph, c = 2 * h, [hexrgb(x) for x in pal]
    blk, hw, hh = ph / 28, w / 2, ph / 2
    edge = .8 + .025 * math.sin(t * .9)
    rows = []
    for py in range(ph):
        ey = (math.floor(abs(py + .5 - hh) / blk) + .5) * blk / hh
        row = []
        for x in range(w):
            ex = (math.floor(abs(x + .5 - hw) / blk) + .5) * blk / hw
            r = (ex ** 2.4 + ey ** 2.4) ** (1 / 2.4)
            if r < edge:
                row.append(c[0])
                continue
            k = (r - edge) * 10 - (t if flow is None else flow) * .55
            g = clamp01((r - edge) / .6)
            col = _fmix(_fmix(c[1], c[2], _ss(0, .45, g)), c[3], _ss(.4, 1, g))
            lit = .58 + .6 * (k - math.floor(k))  # each step lit like a stair
            row.append(_rgb((col[0] * lit, col[1] * lit, col[2] * lit)))
        rows.append(row)
    return Canvas.from_pixels(w, h, rows)


def drifting(app, key, w, h, make, t, speed=1.0):
    """A background that never sits still: worked out once a little bigger than the screen, then
    panned slowly back and forth (the page's gradients flow; working them out every frame is too
    slow in Python). Returns the canvas for this moment and how soon it moves."""
    mx, my = max(3, w // 14), max(3, h // 4)  # spare cells across, spare rows (2 pixels each) down
    rows = app.cached(("drift",) + key + (w, h), lambda: pixel_rows(make(w + 2 * mx, h + my)))
    ox = round(mx * (1 + math.sin(t * speed * 2 * math.pi / 41)))
    oy = round(my * (1 + math.sin(t * speed * 2 * math.pi / 29 + 1.3)))
    last = app._cache.get(("drift-now",) + key)
    if not last or last[0] != (w, h, ox, oy):
        last = app._cache[("drift-now",) + key] = ((w, h, ox, oy), Canvas.from_pixels(w, h, [r[ox:ox + w] for r in rows[oy:oy + 2 * h]]))
    return last[1], .2


def pixel_rows(cv):
    return [[cv.getpx(x, py) for x in range(cv.w)] for py in range(2 * cv.h)]


def night_sky(w, h, pal, seed):
    """A night sky with a glowing horizon (a canvas), and its stars to twinkle over it."""
    ph, c = 2 * h, [hexrgb(x) for x in pal]
    rows = []
    for py in range(ph):
        y = (ph - py - .5) / ph  # from the bottom, like the shader
        col = _fmix(c[1], c[0], _ss(0, .6, y))
        fade = 1 - _ss(0, .22, y)
        row = []
        for x in range(w):
            g = fade * (.6 + .4 * _fbm(x / ph * 3, 1.3)) if fade > 0 else 0
            row.append(_rgb(_fmix(col, c[2], g)))
        rows.append(row)
    rnd = rng(seed)
    stars = [(int(rnd() * w), int(rnd() * ph * .85), rnd(), 0) for _ in range(int(w * ph * .012))]
    stars += [(int(rnd() * w), int(rnd() * ph * .8), rnd(), 1) for _ in range(max(3, int(w * ph / (ph / 6) ** 2 * .28)))]
    return Canvas.from_pixels(w, h, rows), stars


def draw_stars(cv, stars, t, color):
    """Small stars that twinkle, and four-point sparkles that flare and fade."""
    for x, py, r, big in stars:
        if big:
            tw = (.5 + .5 * math.sin(t * (.7 + r) + r * 30)) ** 3
            if tw < .04:
                continue
            cv.blendpx(x, py, color, min(1.0, tw * 1.2))
            for d, k in ((1, .75), (2, .35)):
                for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
                    cv.blendpx(x + dx, py + dy, color, tw * k)
        else:
            cv.blendpx(x, py, color, max(0.0, .45 + .55 * math.sin(t * (1 + r * 3) + r * 40)))


def volt(w, h, pal, seed):
    """Electric arcs crawling across the dark, quieter behind the text."""
    ph, c = 2 * h, [hexrgb(x) for x in pal]
    rnd = rng(seed)
    halo, core = [0.0] * (w * ph), [0.0] * (w * ph)

    def calm(x, y):
        return .32 + .68 * max(_ss(.2, .6, abs(x - w / 2) / ph), _ss(.36, .5, abs(y - ph / 2) / ph))

    def bolt(ax, ay, bx, by, rough, depth):  # midpoint displacement: a jagged path from a to b
        pts = [(ax, ay), (bx, by)]
        for _ in range(depth):
            out = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                n = math.hypot(x1 - x0, y1 - y0)
                off = (rnd() - .5) * rough * n
                out += [(x0, y0), ((x0 + x1) / 2 - (y1 - y0) / (n or 1) * off, (y0 + y1) / 2 + (x1 - x0) / (n or 1) * off)]
            pts = out + [pts[-1]]
        return pts

    paths = []
    for layer in range(3):
        for _ in range(2):
            ya, yb = rnd() * ph, rnd() * ph
            pts = bolt(-4, ya, w + 4, yb, .55, 6)
            paths.append((pts, .55 + .3 * math.sin(layer * 2.1 + rnd() * 6)))
            k = int(rnd() * (len(pts) - 8))  # a branch splitting off
            bx, by = pts[k]
            paths.append((bolt(bx, by, bx + (rnd() - .3) * w * .3, by + (rnd() - .5) * ph * .5, .6, 4), .4))
    R = 3
    for pts, pulse in paths:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) * 2))
            for s in range(n):
                x, y = x0 + (x1 - x0) * s / n, y0 + (y1 - y0) * s / n
                ix, iy = round(x), round(y)
                if not (-R <= ix < w + R and -R <= iy < ph + R):
                    continue
                k = pulse * calm(x, y)
                for dy in range(-R, R + 1):
                    yy = iy + dy
                    if not 0 <= yy < ph:
                        continue
                    for dx in range(-R, R + 1):
                        xx = ix + dx
                        if 0 <= xx < w:
                            d = math.hypot(dx, dy)
                            i = yy * w + xx
                            v = .3 * k * (1 - d / (R + 1)) ** 2 if d <= R else 0
                            if v > halo[i]:
                                halo[i] = v
                            if d < .5 and k > core[i]:
                                core[i] = k
    rows = []
    for py in range(ph):
        row = []
        for x in range(w):
            d = math.hypot((x - w / 2) / ph * .75, (py - ph / 2) / ph)
            col = _fmix(c[0], c[1], .6 * (1 - _ss(0, .95, d)))
            i = py * w + x
            hl, co = halo[i], core[i]
            row.append(_rgb((col[0] + c[2][0] * hl + c[3][0] * co, col[1] + c[2][1] * hl + c[3][1] * co,
                             col[2] + c[2][2] * hl + c[3][2] * co)))
        rows.append(row)
    return Canvas.from_pixels(w, h, rows)


# Spiky starbursts poking in from the top and bottom edges (after Wrapped 2022):
# (edge, x %, size in % of the height, spikes, color, inner radius %)
BURSTS = [("top", 12, 60, 14, "#ffd84a", 62), ("top", 36, 46, 11, "#0d0c10", 58), ("top", 63, 70, 16, "#8b5cf6", 66),
          ("top", 89, 54, 12, "#ffd84a", 60), ("bottom", 9, 56, 12, "#0d0c10", 60), ("bottom", 37, 72, 15, "#8b5cf6", 64),
          ("bottom", 66, 50, 11, "#ffd84a", 58), ("bottom", 91, 64, 14, "#0d0c10", 62)]


def bursts(w, h, bg, spin=0.0):
    ph = 2 * h
    cv = Canvas(w, h, bg)
    for k, (edge, xp, size, n, color, inner) in enumerate(BURSTS):
        R = size / 100 * ph / 2
        r, th, rot = R * inner / 100, math.pi / n, k * .7 + spin
        cx = xp / 100 * w
        cy = -.1 * size / 100 * ph if edge == "top" else ph + .1 * size / 100 * ph
        ex, ey = r * math.cos(th) - R, r * math.sin(th)  # one spike's edge, from its tip inward
        color = hexrgb(color)
        for py in range(max(0, int(cy - R)), min(ph, int(cy + R) + 1)):
            for x in range(max(0, int(cx - R)), min(w, int(cx + R) + 1)):
                dx, dy = x + .5 - cx, py + .5 - cy
                d = math.hypot(dx, dy)
                if d > R:
                    continue
                a = (math.atan2(dy, dx) - rot) % (2 * th)
                if a > th:
                    a = 2 * th - a
                if d <= R * r * math.sin(th) / (math.cos(a) * ey - math.sin(a) * ex):
                    cv.setpx(x, py, color)
    return cv


def squiggle_paths(w, h, seed):
    """Four neon curves along the top and bottom of the screen: for each, a list of
    (pixel, how far along the curve it is, 0 to 1) for its ink outline and its colored core."""
    ph = 2 * h
    rnd = rng(seed)
    s = max(w / 1600, ph / 1000)
    ox, oy = (w - 1600 * s) / 2, (ph - 1000 * s) / 2
    ro, rc = max(1.6, 11 * s), max(.8, 6 * s)
    out = []
    for k, color in enumerate(("#c8f562", "#5fd3ff", "#ffe45c", "#ff8fb1")):
        lo, hi = (40, 230) if k < 2 else (770, 960)
        pts = [(x, lo + rnd() * (hi - lo)) for x in range(-100, 1701, 180)]
        line = []
        for i in range(1, len(pts)):  # the page's smooth curve through the points, as cubic Béziers
            p0, p1, p = pts[i - 2] if i >= 2 else pts[i - 1], pts[i - 1], pts[i]
            p3 = pts[i + 1] if i + 1 < len(pts) else p
            c1 = (p1[0] + (p[0] - p0[0]) / 6, p1[1] + (p[1] - p0[1]) / 6)
            c2 = (p[0] - (p3[0] - p1[0]) / 6, p[1] - (p3[1] - p1[1]) / 6)
            for j in range(40):
                u = j / 40
                a, b, cc, d = (1 - u) ** 3, 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3
                line.append((ox + s * (a * p1[0] + b * c1[0] + cc * c2[0] + d * p[0]),
                             oy + s * (a * p1[1] + b * c1[1] + cc * c2[1] + d * p[1])))
        total, along = 0.0, [0.0]
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            total += math.hypot(x1 - x0, y1 - y0)
            along.append(total)
        layers = []
        for rad in (ro, rc):
            first = {}
            R = int(math.ceil(rad))
            for (x, y), a in zip(line, along):
                for dy in range(-R, R + 1):
                    for dx in range(-R, R + 1):
                        if dx * dx + dy * dy <= rad * rad:
                            px = (round(x) + dx, round(y) + dy)
                            if 0 <= px[0] < w and 0 <= px[1] < ph and px not in first:
                                first[px] = a / (total or 1)
            layers.append(sorted(first.items(), key=lambda kv: kv[1]))
        out.append((hexrgb(color), layers[0], layers[1]))
    return out


STACK_COLORS = [hexrgb(c) for c in ("#c8f562", "#ff8fb1", "#ff8a3d", "#a98bff", "#5fd3ff")]


def draw_stack(cv, t, text):
    """Your count repeated in colored bands that slide in from alternate sides and drift (after Wrapped 2022)."""
    W, PH = cv.w, 2 * cv.h
    bh = max(7, round(PH * .17))
    top = (PH - (5 * bh - 4)) // 2
    s, font = (2, GLYPH) if bh - 4 >= 2 * FH else (1, GLYPH) if bh - 3 >= FH else (1, THIN)
    unit = text + "  "
    uw = big_width(unit, s, font) + s
    for i, color in enumerate(STACK_COLORS):
        y0 = top + i * (bh - 1)
        p = ease_out((t - i * .09) / 1.0)
        off = round((1 - p) * 1.05 * W) * (-1 if i % 2 == 0 else 1)
        xa, xb = max(0, off), min(W, W + off)
        if xa >= xb:
            continue
        cv.hband(xa, xb, y0, y0 + bh - 1, color)
        cv.hband(xa, xb, y0, y0, INK)
        cv.hband(xa, xb, y0 + bh - 1, y0 + bh - 1, INK)
        shift = (t * uw / (12 + 3 * i)) % uw
        x = off - (shift if i % 2 == 0 else uw - shift)
        clip = lambda X: xa <= X < xb
        ty = y0 + (bh - len(font["A"]) * s) // 2
        while x < xb:
            cv.big(round(x), ty, unit, INK, clip=clip, scale=s, font=font)
            x += uw


# ---------- the pixel art (a port of pixelArt() in story.js) ----------
def _bayer():
    m = [[0]]
    for _ in range(3):
        s = len(m)
        m = [[4 * m[y % s][x % s] + [[0, 2], [3, 1]][0 if y < s else 1][0 if x < s else 1] for x in range(2 * s)]
             for y in range(2 * s)]
    return [[(v + .5) / 64 for v in row] for row in m]


BAYER = _bayer()
_M32 = 0xFFFFFFFF


def hash_str(s):
    h = 2166136261
    for c in s:
        h = ((h ^ ord(c)) * 16777619) & _M32
    return h


def rng(seed):
    state = [seed & _M32]

    def nxt():  # mulberry32, the same numbers as the page's rng()
        state[0] = (state[0] + 0x6D2B79F5) & _M32
        s = state[0]
        t = ((s ^ (s >> 15)) * (1 | s)) & _M32
        t = (((t + (((t ^ (t >> 7)) * (61 | t)) & _M32)) & _M32) ^ t) & _M32
        return ((t ^ (t >> 14)) & _M32) / 4294967296
    return nxt


def activity(t):
    return t["sessions"] if t.get("sessions_only") else t["prompts"]


class PixelArt:
    """One dithered stroke per tool, drawn from how you used it, on a w x h pixel grid:
    thicker for more use, longer the longer it stayed in your rotation, left to right by when
    you used it, top to bottom by time of day, tilted up if your use grew, curlier at all hours."""

    def __init__(self, recap, w, h, yspan=(.18, .82), grow=1.5):
        D, tot = recap.D, recap.tot
        self.w, self.h = w, h
        keys = ",".join(t["key"] for t in D["tools"])
        rnd = rng(hash_str(f"{D['label']}|{tot['prompts']}|{tot['sessions']}|{keys}|{w}x{h}"))
        tools = D["tools"][:6]
        total = sum(activity(t) for t in tools) or 1
        unit = min(w, h)
        start = parse_day(D["range"][0])
        span = max(1, (parse_day(D["range"][1]) - start).days)

        def profile(t):
            days, n, sx, first, last = [], 0, 0.0, 1.0, 0.0
            for day, by in D["daily"].items():
                c = by.get(t["key"])
                if not c:
                    continue
                x = min(1.0, max(0.0, (parse_day(day) - start).days / span))
                days.append((x, c))
                n += c
                sx += c * x
                first, last = min(first, x), max(last, x)
            early = sum(c for x, c in days if x < (first + last) / 2)
            late = sum(c for x, c in days if x >= (first + last) / 2)
            hx = hy = hn = 0.0
            for hr, c in enumerate(D["hours"].get(t["key"]) or []):
                a = hr / 12 * math.pi
                hx += c * math.cos(a)
                hy += c * math.sin(a)
                hn += c
            return {"when": sx / n if n else .5, "stay": last - first if n else .3,
                    "trend": (late - early) / (late + early) if n and last > first else 0,
                    "hour": (math.atan2(hy, hx) / math.pi * 12 + 24) % 24 if hn else 12,
                    "focus": math.hypot(hx, hy) / hn if hn else 0}

        paths = []
        for t in tools:
            pf, wt = profile(t), math.sqrt(activity(t) / total)
            length, th = unit * (.25 + .7 * wt + .4 * pf["stay"]), unit * (.045 + .11 * wt)
            cx0 = w * (.15 + .7 * pf["when"]) + (rnd() - .5) * unit * .08
            cy0 = h * (yspan[0] + (yspan[1] - yspan[0]) * ((pf["hour"] + 19) % 24) / 24) + (rnd() - .5) * unit * .08
            ang0 = -pf["trend"] * .8 + (rnd() - .5) * .5
            bend = (1 if pf["hour"] < 12 else -1) * (.06 + .34 * (1 - pf["focus"]))
            pts = []
            for d in (1, -1):
                x, y, ang = cx0, cy0, ang0 + (math.pi if d < 0 else 0)
                for k in range(9):
                    pts.append((x, y, th * (1 - .45 * k / 8) * (.85 if d < 0 else 1)))
                    x += math.cos(ang) * length / 16
                    y += math.sin(ang) * length / 16
                    ang += bend * d
            paths.append(pts)

        # fit the whole composition (thickness included) into the frame
        allp, reach = [p for pts in paths for p in pts], 2.2
        min_x, max_x = min(p[0] - p[2] * reach for p in allp), max(p[0] + p[2] * reach for p in allp)
        min_y, max_y = min(p[1] - p[2] * reach for p in allp), max(p[1] + p[2] * reach for p in allp)
        box = (w * .05, h * max(.07, yspan[0] - .12), w * .95, h * min(.95, yspan[1] + .12))
        k = min(grow, (box[2] - box[0]) / (max_x - min_x), (box[3] - box[1]) / (max_y - min_y))
        fx0, fy0 = (min_x + max_x) / 2, (min_y + max_y) / 2
        tx, ty = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2

        n = w * h
        self.th = [BAYER[i // w & 7][i % w & 7] for i in range(n)]
        self.strokes = []
        for idx, t in enumerate(tools):
            pts = [(tx + (x - fx0) * k, ty + (y - fy0) * k, r * k) for x, y, r in paths[idx]]
            bmin, hmin = [99.0] * n, [99.0] * n

            def reach_min(arr, ox, oy, r, sigma, cut):  # arr[i] = min over points of d²/(2σ²), near each point
                inv, rad = 1 / (2 * sigma * sigma), cut * r
                for cy in range(max(0, int(oy - rad)), min(h - 1, int(oy + rad) + 1) + 1):
                    dy2, row = (cy - oy) ** 2, cy * w
                    for cx in range(max(0, int(ox - rad)), min(w - 1, int(ox + rad) + 1) + 1):
                        v = ((cx - ox) ** 2 + dy2) * inv
                        if v < arr[row + cx]:
                            arr[row + cx] = v
            for px, py, r in pts:
                reach_min(bmin, px, py, r, r, 2.1)  # the body: beyond 2.1r it can't light a pixel
                reach_min(hmin, px + 2, py + 1.5, r, 1.7 * r, 3.1)  # the halo, nudged down-right
            live = [(i, math.exp(-bmin[i]) if bmin[i] < 99 else 0.0, math.exp(-hmin[i]) if hmin[i] < 99 else 0.0)
                    for i in range(n) if bmin[i] < 99 or hmin[i] < 99]
            self.strokes.append({"color": hexrgb(t["color"]), "cells": live, "core": idx < 2, "seed": idx * 5})
        self.sparkle = (.4, .55, .72)[recap.tier]  # the more you used AI, the more the halos glitter
        self.final = self._paint(1.0)

    def _paint(self, p):
        out, th, w = {}, self.th, self.w
        for s in reversed(self.strokes):  # smallest first, so your top tool paints on top
            color, core, seed = s["color"], s["core"], s["seed"]
            for i, b, hl in s["cells"]:
                f = b * p
                if core and f * 1.5 - .62 > th[i]:
                    out[i] = INK
                elif f * 1.2 - .14 > th[i]:
                    out[i] = color
                elif i not in out and hl > .2 and b < .5 and hl * p * self.sparkle > th[i]:
                    out[i] = HALO[(i % w * 7 + i // w * 13 + seed) % 8]
        return out

    def paint(self, p=1.0):
        """{pixel index: color} with the strokes `p` of the way in (they build up from their cores)."""
        return self.final if p >= 1 else self._paint(p)


# ---------- shared pieces ----------
def ease_out(p):
    p = 0.0 if p < 0 else 1.0 if p > 1 else p
    return 1 - (1 - p) ** 3


def ease_in_out(p):
    return 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2


def appear(t, delay, dur=.5):
    """How far an entrance has come, 0 to 1."""
    return ease_out((t - delay) / dur)


def column(w):
    """The content column: x and width. Like the page, it stays narrow on wide screens."""
    cw = min(w, 76) - 4
    return (w - cw) // 2, cw


def mark(t):
    return MARK.get(t["key"]) or clean(t["name"])[:2]


def draw_tile(cv, x, y, t, selected=False, glow_k=1.0):
    """A tool's tile: 6 x 3 cells, white with an ink border, a hard shadow and a glow in its color."""
    color = hexrgb(t["color"])
    glow(cv, x, y, 6, 3, color, 4.2, .8 * glow_k * (1.15 if selected else 1))
    fill = INK if selected else WHITE
    cv.panel(x, y, 6, 3, fill=fill, shadow=color if selected else INK)
    cv.text(x + 2, y + 1, mark(t), fg=WHITE if selected else INK, bg=fill, bold=True)


def draw_marquee(cv, t, words, lo, hi, bg):
    """Giant words drifting past beside the column (between x < lo and x >= hi), like the page's
    outlined words on wide screens. Returns False when there's no room for them."""
    if lo < 10 and cv.w - hi < 10:
        return False
    color = mix(bg, INK, .12)
    run = " ✦ ".join([words.upper()] * 4) + " ✦ "
    rw = big_width(run) + 4
    clip = lambda x: x < lo or x >= hi
    for row, secs, way in ((3, 80, 1), (cv.h // 2 - 1, 100, -1), (cv.h - 5, 64, 1)):
        off = (t / secs * rw) % rw
        x = -off if way > 0 else off - rw
        while x < cv.w:
            cv.big(round(x), 2 * row, run, color, clip=clip)
            x += rw
    return True


class Recap:
    """The stats, plus the derived numbers the cards share (after template.html and story.js)."""

    def __init__(self, D):
        self.D = D
        self.tools = D["tools"]
        self.T = {t["key"]: t for t in self.tools}
        self.tot = tot = D["totals"]
        self.label = clean(D["label"])
        self.is_year = bool(re.fullmatch(r"\d{4}", self.label))
        self.per_day = (tot["prompts"] or tot["sessions"]) / max(1, tot["active_days"])
        self.tier = 2 if self.per_day >= 20 else 1 if self.per_day >= 8 else 0
        self.amp = TIERS[self.tier][2]
        self.all_activity = sum(activity(t) for t in self.tools) or 1
        self.period = self.label if self.is_year else self.label.lower()
        self.hours = {t["key"]: (D.get("hours") or {}).get(t["key"]) or [0] * 24 for t in self.tools}
        week = {t["key"]: (D.get("weekdays") or {}).get(t["key"]) or [0] * 7 for t in self.tools}
        self.sum_hours = [sum(v[h] for v in self.hours.values()) for h in range(24)]
        self.sum_week = [sum(v[d] for v in week.values()) for d in range(7)]
        self.peak_hour = self.sum_hours.index(max(self.sum_hours))
        self.peak_day = self.sum_week.index(max(self.sum_week))
        self.energy = D.get("energy") or {"wh": 0, "mix": {}, "rates": {}}
        self.life_tokens = tot.get("lifetime_tokens") or tot.get("tokens") or 0  # every token logged, from any date
        self.kwh = self.energy["wh"] / 1000
        self.gpu_hours = self.kwh / GPU_KW

    def color(self, key):
        t = self.T.get(key)
        return hexrgb(t["color"]) if t else (136, 136, 136)

    def tool_name(self, key):
        return clean((self.T.get(key) or {}).get("name") or key)


# ---------- laying out a card's column ----------
class Piece:
    """One piece of a card's column: its height in rows (or several heights, largest first, for a
    piece that can shrink to fit a short window), and draw(y, variant) to draw it."""

    def __init__(self, hs, draw=None, opt=0, gap=False):
        self.hs = list(hs) if isinstance(hs, (list, tuple)) else [hs]
        self.draw, self.opt, self.gap = draw, opt, gap
        self.v, self.on = 0, True

    @property
    def h(self):
        return self.hs[self.v]


def gap():
    return Piece(1, gap=True)


def shown(pieces):
    """The pieces that will draw: no gaps at the ends, none twice in a row."""
    out = []
    for p in pieces:
        if p.on and p.hs[p.v] > 0 and not (p.gap and (not out or out[-1].gap)):
            out.append(p)
    while out and out[-1].gap:
        out.pop()
    return out


def fit_pieces(pieces, avail):
    """Make the pieces fit `avail` rows: shrink them, then lose the gaps, then shrink them all the
    way, then leave out the optional ones (the highest `opt` first). Returns the height used."""
    total = lambda: sum(p.h for p in shown(pieces))

    def shrink(spare):
        while total() > avail:
            can = [p for p in pieces if p.on and p.v < len(p.hs) - spare]
            if not can:
                return
            max(can, key=lambda p: p.h).v += 1
    shrink(2)
    gaps = [p for p in pieces if p.gap]
    for p in reversed(gaps):
        if total() <= avail:
            break
        p.on = False
    shrink(1)
    for level in sorted({p.opt for p in pieces if p.opt}, reverse=True):
        if total() <= avail:
            break
        for p in pieces:
            if p.opt == level:
                p.on = False
    for p in gaps:  # leaving a piece out can make room for gaps again
        if not p.on:
            p.on = True
            if total() > avail:
                p.on = False
    return total()


class Col:
    """Draws the pieces of a card's column (kicker, headline, big number, boxes, bars...) in the
    card's colors, with the page's entrances: text fades in, big type wipes up, bars grow."""

    def __init__(self, cv, t, card):
        self.cv, self.t, self.card = cv, t, card
        self.x0, self.cw = column(cv.w)
        self.dark, self.center = card.dark, card.center
        self.ink = LIGHT if card.dark else INK
        self.halo = (4, 5, 14) if card.dark else None  # a dark outline for big type, clear of the arcs and stars
        self.busy = False

    def at(self, width):  # where a piece `width` cells wide starts
        return self.x0 + max(0, (self.cw - width) // 2) if self.center else self.x0

    def lines(self, lines, d, fade=1.0, opt=0):
        def draw(y, v):
            f = appear(self.t, d) * fade
            for k, ln in enumerate(lines):
                self.cv.rich(self.at(line_cells(ln)), y + k, ln, fg=self.ink, bg=self.card.textbg, fade=f)
        return Piece(len(lines), draw, opt)

    def kick(self, s, d=0):
        return self.lines([[(s.upper(), False)]], d)

    def head(self, parts, d=.1, opt=0):
        return self.lines(wrap([(s, True if b is False else b) for s, b in parts], self.cw), d, opt=opt)

    def para(self, parts, d=.25, opt=0):
        return self.lines(wrap(parts, min(self.cw, 64)), d, opt=opt)

    def note(self, s, d=.5, opt=1):
        return self.lines(wrap([(s, False)], self.cw), d, .72, opt)

    def big(self, final, small=None, d=.1, scales=(3, 2, 1), count=None):
        """A big number in the pixel font, wiping up into view. `count` = (to, format) makes it
        count up from zero like the page's numbers. `small` is a unit after it (hrs, PM, kWh)."""
        def width(s):
            return big_width(final, s) + ((s + big_width(small) if s >= 2 else 2 + cells(small)) if small else 0)
        ok = [s for s in scales if width(s) <= self.cw] or [1]

        def draw(y, v):
            s = ok[v]
            p = appear(self.t, d, .8)
            if p <= 0:
                self.busy = True
                return
            txt = final
            if count:
                q = clamp01((self.t - d) / 1.4)
                txt = count[1](count[0] * (1 - (1 - q) ** 4))
                self.busy |= q < 1
            rows = set(range(FH - math.ceil(p * FH), FH))
            end = self.cv.big(self.at(width(s)), 2 * y, txt, self.ink, rows=rows, scale=s, halo=self.halo)
            if small and s >= 2:
                self.cv.big(end + s + 1, 2 * y + FH * s - FH, small, self.ink, rows=rows, halo=self.halo)
            elif small:
                self.cv.text(end + 2, y + 2, small, fg=self.ink, bold=True, fade=p)
        return Piece([math.ceil(FH * s / 2) for s in ok], draw)

    def title(self, text, d=.1, scales=(2, 1)):
        """A big title in the pixel font, wrapped onto as many lines as it needs."""
        variants = []
        for s in scales:
            words, lines = text.upper().split(), []
            for word in words:
                if lines and big_width(lines[-1] + " " + word, s) <= self.cw:
                    lines[-1] += " " + word
                else:
                    lines.append(word)
            if all(big_width(ln, s) <= self.cw for ln in lines) and all(c in GLYPH for c in text.upper()):
                variants.append((s, lines, len(lines) * (FH * s + 1) // 2 + (len(lines) - 1), GLYPH))
        lines = [text.upper()]  # too wide for the heavy font: the light one, on one line
        if big_width(lines[0], 1, THIN) <= self.cw and all(c in THIN for c in lines[0]):
            variants.append((1, lines, 3, THIN))
        plain = wrap([(text, True)], self.cw)

        def draw(y, v):
            p = appear(self.t, d, .8)
            if v >= len(variants):
                for k, ln in enumerate(plain):
                    self.cv.rich(self.at(line_cells(ln)), y + k, ln, fg=self.ink, fade=p)
                return
            s, lines, _, font = variants[v]
            fh = len(font["A"])
            rows = set(range(fh - math.ceil(p * fh), fh))
            for k, ln in enumerate(lines):
                self.cv.big(self.at(big_width(ln, s, font)), 2 * y + k * (fh * s + 3), ln, self.ink, rows=rows, scale=s,
                            font=font, halo=self.halo)
        return Piece([h for _, _, h, _ in variants] + [len(plain)], draw)

    def panel(self, x, y, w, h):
        """A white box with a hard shadow; a see-through dark one on dark cards. Returns the color
        to write on (None: whatever is underneath)."""
        if self.dark:
            self.cv.tint(x, y, w, h, (4, 5, 14), .72)
            self.cv.outline(x, y, w, h, LIGHT, .6)
            return None
        self.cv.panel(x, y, w, h)
        return WHITE

    def box(self, kick, parts, d=.4, opt=0):
        lines = wrap(parts, self.cw - 4)
        n = len(lines) + (1 if kick else 0)

        def draw(y, v):
            p = appear(self.t, d)
            if p < .1:
                return
            fill = self.panel(self.x0, y, self.cw, n + 2)
            yy = y + 1
            if kick:
                self.cv.text(self.x0 + 2, yy, kick.upper(), fg=self.ink, bg=fill, fade=p * .8)
                yy += 1
            for ln in lines:
                self.cv.rich(self.x0 + 2, yy, ln, fg=self.ink, bg=fill, fade=p)
                yy += 1
        return Piece(n + 3, draw, opt)

    def grid(self, items, cols, d=.4, opt=0):
        """Boxes side by side, each a big value over its label, like the page's .s-grid."""
        g = 2
        bw = (self.cw - g * (cols - 1)) // cols
        labels = [wrap([(lab, False)], bw - 4) for _, lab in items]
        nrows = math.ceil(len(items) / cols)
        lh = [max(len(labels[k]) for k in range(r * cols, min(len(items), (r + 1) * cols))) for r in range(nrows)]
        big_ok = all(big_width(v) <= bw - 4 for v, _ in items)
        hs = ([sum(h + 7 for h in lh), sum(h + 6 for h in lh)] if big_ok else []) + [sum(h + 4 for h in lh)]

        def draw(y, v):
            big = big_ok and v < 2
            pad = 1 if big and v == 0 else 0
            yy = y
            for r in range(nrows):
                bh = lh[r] + (5 + pad if big else 3)
                for k in range(r * cols, min(len(items), (r + 1) * cols)):
                    p = appear(self.t, d + k * .05)
                    if p < .1:
                        continue
                    x = self.x0 + (k % cols) * (bw + g)
                    fill = self.panel(x, yy, bw, bh)
                    value = items[k][0]
                    if big:
                        self.cv.big(x + 2, 2 * yy + 1 + pad, value, mix(fill or self.cv.under(yy * self.cv.w + x + 2), self.ink, p))
                    else:
                        self.cv.text(x + 2, yy + 1, fit(value, bw - 4), fg=self.ink, bg=fill, bold=True, fade=p)
                    for j, ln in enumerate(labels[k]):
                        self.cv.rich(x + 2, yy + (4 + pad if big else 2) + j, ln, fg=self.ink, bg=fill, fade=p * .75)
                yy += bh + 1
        return Piece(hs, draw, opt)

    def tok(self, rows, fmt=compact, d=.25, opt=0):
        """Rows of name, value and a bar that grows: [(name, sub, n, color)], like the page's .tok."""
        top = max([r[2] for r in rows] + [1])

        def draw(y, v):
            cv, x0, cw = self.cv, self.x0, self.cw
            for i, (name, sub, n, color) in enumerate(rows):
                dd = d + i * .06
                p = appear(self.t, dd)
                if p < .05:
                    self.busy = True
                    continue
                row = y + i * (2 - v)
                vs = fmt(n)
                room = x0 + cw - cells(vs) - 2
                x = cv.text(x0, row, fit(name, room - x0), fg=self.ink, bold=True, fade=p)
                if sub and x + 2 < room:
                    x = cv.text(x + 1, row, fit(sub, room - x - 1), fg=self.ink, fade=p * .6)
                cv.text(x0 + cw - cells(vs), row, vs, fg=self.ink, fade=p)
                g = ease_out((self.t - dd - .2) / 1.2)
                self.busy |= g < 1
                if v == 0:  # a bar under the name, on a pale track
                    bx, bw, py = x0, cw, 2 * (row + 1)
                else:       # a thin bar between the name and the value
                    bx, bw, py = x + 2, room - x - 2, 2 * row + 1
                fill = max(1, round(n / top * bw * g)) if bw > 0 else 0
                for k in range(max(0, bw)):
                    under = cv.getpx(bx + k, py)
                    cv.setpx(bx + k, py, color if k < fill else mix(under, WHITE if not self.dark else LIGHT, .45 if not self.dark else .15))
        return Piece([2 * len(rows), len(rows)], draw, opt)

    def link(self, text, key="enter", d=.5, opt=1):
        """The page's "See more →" pill, with the key that opens it."""
        s = text + " →"

        def draw(y, v):
            p = appear(self.t, d)
            if p < .1:
                return
            x = self.at(cells(s) + 4 + 2 + cells(key))
            if self.dark:
                self.cv.pill(x, y, s, fill=LIGHT, fg=INK, border=None, shadow=None)
            else:
                self.cv.pill(x, y, s)
            self.cv.text(x + cells(s) + 6, y + 1, key, fg=self.ink, fade=.6 * p)
        return Piece(4, draw, opt)

    def chips(self, texts, d=.45, opt=1):
        """Little outlined tags, wrapped onto rows."""
        rows, cur, cw = [], [], 0
        for s in texts:
            w = cells(s) + 4
            if cur and cw + 2 + w > self.cw:
                rows.append((cur, cw))
                cur, cw = [], 0
            cw += (2 if cur else 0) + w
            cur.append(s)
        if cur:
            rows.append((cur, cw))

        def draw(y, v):
            p = appear(self.t, d)
            if p < .1:
                return
            for k, (row, width) in enumerate(rows):
                x = self.at(width)
                for s in row:
                    w = cells(s) + 4
                    self.cv.tint(x, y + 4 * k, w, 3, WHITE, .08 if self.dark else .6)
                    self.cv.outline(x, y + 4 * k, w, 3, self.ink)
                    self.cv.text(x + 2, y + 4 * k + 1, s, fg=self.ink, bold=True, fade=p)
                    x += w + 2
        return Piece(4 * len(rows) - 1, draw, opt)


# ---------- the cards ----------
class Card:
    flat = None    # a solid background, or None for a gradient
    dark = False   # a dark card: light text, and the progress bar and hints follow
    center = False
    picks = 0      # how many things ← → can pick on this card
    pick = 0       # the one picked
    keys = ()      # this card's own key hints
    web = "w web page"
    textbg = None  # a solid color behind text, for busy backgrounds

    def prepare(self, app):  # the slow parts, worked out ahead for the current screen size
        pass

    def move(self, app, step, w):
        self.pick = max(0, min(self.picks - 1, self.pick + step))

    def enter(self, app):
        pass


class StoryCard(Card):
    """A card whose column is a stack of pieces, centered in the height, like the page's cards."""
    mq = None      # words drifting past in the side margins (flat cards)
    settle = 1.8   # how long the entrances take, in seconds

    def __init__(self, recap):
        self.R = recap

    def background(self, cv, t, app):
        """Paint the background. Returns how soon it changes (None: it doesn't)."""
        cv.fill(0, 0, cv.w, cv.h, self.flat)
        if self.mq:
            x0, cw = column(cv.w)
            return .1 if draw_marquee(cv, t, self.mq, x0 - 3, x0 + cw + 3, self.flat) else None
        return None

    def pieces(self, c, app):
        return []

    def draw(self, cv, t, app):
        wait = self.background(cv, t, app)
        c = Col(cv, t, self)
        ps = self.pieces(c, app)
        avail = cv.h - 4
        y = 3 + max(0, (avail - fit_pieces(ps, avail)) // 2)
        for p in shown(ps):
            if p.draw and y < cv.h - 1:
                p.draw(y, p.v)
            y += p.h
        if t < self.settle or c.busy:
            return 1 / 30
        return wait


class IntroCard(Card):
    """The opening card: the title on your tier's gradient. ↓ or Enter starts the recap."""
    keys = ("enter start",)

    def __init__(self, recap):
        self.R = recap

    def layout(self, w, h):
        """The title's lines, scale and font (scale 0: plain text), the paragraph, and the top row."""
        R, tot = self.R, self.R.tot
        para = [(plural(len(R.tools), "tool"), True), (", ", False),
                (f"{full(tot['prompts'] or tot['sessions'])} {'prompts' if tot['prompts'] else 'sessions'}", True),
                (" and ", False), (plural(tot["active_days"], "active day"), True)]
        if R.D.get("devices"):
            para.append((f" on {len(R.D['devices'])} devices", False))
        para.append((".", False))
        plines = wrap(para, min(w - 8, 64))
        room = h - 4 - (2 + 1 + len(plines) + 2)  # rows left for the title
        words, pick = f"AI RECAP {R.label.upper()}".split(), None
        for s in (3, 2, 1):  # the biggest heavy type that fits, on as few lines as it needs
            lines = []
            for word in words:
                if lines and big_width(lines[-1] + " " + word, s) <= w - 6:
                    lines[-1] += " " + word
                else:
                    lines.append(word)
            th = len(lines) * math.ceil(FH * s / 2) + len(lines) - 1
            if all(big_width(ln, s) <= w - 6 for ln in lines) and th <= room:
                pick = (lines, s, GLYPH, th)
                break
        if pick is None:
            line = " ".join(words)
            pick = ([line], 1, THIN, 3) if big_width(line, 1, THIN) <= w - 6 else ([line], 0, GLYPH, 1)
        lines, scale, font, th = pick
        top = 3 + max(0, (h - 4 - (2 + th + 1 + len(plines) + 2)) // 2)
        return lines, scale, font, plines, top

    def backdrop(self, app, w, h, t):
        R = self.R
        return drifting(app, ("tier",), w, h, lambda ww, hh: liquid(ww, hh, TIERS[R.tier][1], R.amp, step=3), t, .7 + R.amp)

    def draw(self, cv, t, app):
        R, W, H = self.R, cv.w, cv.h
        bg, wait = self.backdrop(app, W, H, t)
        cv.paste(bg)
        lines, scale, font, plines, y = self.layout(W, H)
        cv.center(y, "YOUR YEAR WITH AI" if R.is_year else "YOUR AI RECAP", fade=appear(t, 0))
        y += 2
        if scale:
            fh = len(font["A"])
            rows = set(range(fh - math.ceil(appear(t, .1, .6) * fh), fh))  # the title wipes up into view
            for ln in lines:
                cv.big((W - big_width(ln, scale, font)) // 2, 2 * y, ln, INK, rows=rows, scale=scale, font=font)
                y += math.ceil(fh * scale / 2) + 1
        else:
            cv.center(y, lines[0], bold=True, fade=appear(t, .1))
            y += 2
        for line in plines:
            cv.rich((W - line_cells(line)) // 2, y, line, fade=appear(t, .25))
            y += 1
        cv.center(y + 1, "↓ OR ENTER TO START", fade=appear(t, .6) * .85)
        return 1 / 30 if t < 1.2 else wait

    def prepare(self, app):
        self.backdrop(app, *app.size, 0)

    def enter(self, app):
        app.go(app.idx + 1)


class CalendarCard(Card):
    """Your year, day by day: twelve months of days, each colored by its top tool."""
    flat = hexrgb("#fff3d6")

    def __init__(self, recap):
        R = self.R = recap
        D = R.D
        end = parse_day(D["range"][1])
        first = dt.date(int(R.label), 1, 1) if R.is_year else dt.date(end.year, end.month, 1)
        if not R.is_year:
            for _ in range(11):
                first = (first - dt.timedelta(days=1)).replace(day=1)
        top = max([sum(v.values()) for v in D["daily"].values()] or [1]) or 1
        self.months = []
        ms = first
        for _ in range(12):
            nxt = (ms.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            days = []
            for day in range(1, 32):
                if day > (nxt - ms).days:
                    days.append(None)
                    continue
                v = D["daily"].get(ms.replace(day=day).isoformat()) or {}
                n = sum(v.values())
                if not n:
                    days.append(EMPTY_DAY)
                    continue
                top_tool = max(v.items(), key=lambda kv: kv[1])[0]
                days.append(mix(WHITE, R.color(top_tool), .45 + .55 * math.sqrt(n / top)))
            self.months.append((MONTHS[ms.month - 1], days))
            ms = nxt

    def draw(self, cv, t, app):
        R, W, H = self.R, cv.w, cv.h
        tot, bg = R.tot, self.flat
        cv.fill(0, 0, W, H, bg)
        x0, cw = column(W)
        ambient = draw_marquee(cv, t, f"{tot['active_days']} days", x0 - 3, x0 + cw + 3, bg)

        head = wrap([(f"You showed up on {plural(tot['active_days'], 'day')}.", True)], cw)
        legend, line, lw = [], [], 0
        for tool in R.tools[:6]:
            iw = 2 + cells(clean(tool["name"]))
            if line and lw + 3 + iw > cw:
                legend.append(line)
                line, lw = [], 0
            lw += (3 if line else 0) + iw
            line.append(tool)
        if line:
            legend.append(line)
        bd = R.D.get("busiest_day") or {}
        best = wrap([("Biggest day: ", False), (long_date(bd["date"]), True), (", with ", False), (full(bd["count"]), True),
                     (f" {'prompts' if tot['prompts'] else 'sessions'}.", False)], cw) if bd.get("date") else []

        # fit the blocks into the height: gaps go first, then the smaller pieces
        blocks = {"kick": 1, "g1": 1, "head": len(head), "g2": 1, "cal": 14, "g3": 1, "legend": len(legend), "g4": 1, "best": len(best)}
        avail = H - 4
        for drop in ("g4", "g1", "g2", "g3", "best", "legend", "kick"):
            if sum(blocks.values()) <= avail:
                break
            blocks[drop] = 0
        y = 3 + max(0, (avail - sum(blocks.values())) // 2)
        busy = False
        if blocks["kick"]:
            cv.text(x0, y, "YOUR YEAR, DAY BY DAY", fade=appear(t, 0))
        y += blocks["kick"] + blocks["g1"]
        for ln in head:
            cv.rich(x0, y, ln, fade=appear(t, .1))
            y += 1
        y += blocks["g2"]

        dw = 2 if cw >= 4 + 31 * 2 + 4 else 1
        grid_w = 4 + 31 * dw - (dw - 1)
        cv.panel(x0, y, cw, 14)
        gx = x0 + (cw - grid_w) // 2
        for m, (name, days) in enumerate(self.months):
            row = y + 1 + m
            cv.text(gx, row, name, bg=WHITE, fade=.75)
            for d, color in enumerate(days):
                if color is None:
                    continue
                p = (t - (.3 + (m * 2 + d + 1) * .009)) / .45  # the days pop in as a diagonal wave
                if p < 1:
                    busy = True
                if p < 0:
                    continue
                cv.text(gx + 4 + d * dw, row, "·" if p < .35 else "▪" if p < .7 else "■", fg=color, bg=WHITE)
        y += 14 + blocks["g3"]

        if blocks["legend"]:
            for line in legend:
                x = x0
                for tool in line:
                    cv.text(x, y, "■", fg=hexrgb(tool["color"]), fade=appear(t, .35))
                    x = cv.text(x + 2, y, clean(tool["name"]), fade=appear(t, .35) * .8) + 3
                y += 1
        y += blocks["g4"]
        if blocks["best"]:
            for ln in best:
                cv.rich(x0, y, ln, fade=appear(t, .45))
                y += 1
        return 1 / 30 if busy or t < 1 else (.1 if ambient else None)


PIXEL_TEXT = ("Each stroke is one of your tools. Thicker means more use, left to right is when you used it, higher is "
              "earlier in the day, and it tilts up if your use grew. Nobody else gets this picture.")
PIXEL_SHORT = "Each stroke is one of your tools: thicker for more use, left to right by when, higher for earlier in the day."


class PixelCard(Card):
    """Your year in pixels: the art fills the screen, with a caption box at the bottom."""
    flat = WHITE
    keys = ("s save poster",)

    def __init__(self, recap):
        self.R = recap

    def caption(self, w, h):
        _, cw = column(w)
        para = wrap([(PIXEL_TEXT if h >= 40 else PIXEL_SHORT, False)], cw - 4)
        legend, line, lw = [], [], 0
        for tool in self.R.tools[:6]:
            iw = 2 + cells(clean(tool["name"]))
            if line and lw + 3 + iw > cw - 4:
                legend.append(line)
                line, lw = [], 0
            lw += (3 if line else 0) + iw
            line.append(tool)
        if line:
            legend.append(line)
        return para, legend, len(para) + len(legend) + 4

    def art(self, app, w, h):
        _, _, cap_h = self.caption(w, h)
        ph = 2 * (h - 3)  # rows 2 to h - 2: below the progress bar, above the key hints
        cap_top = (h - 2 - cap_h - 2) * 2  # the caption's top, in art pixels
        y1 = max(.34, min(.62, cap_top / ph - .1))  # keep the strokes above the caption
        return app.cached(("art", w, h), lambda: PixelArt(self.R, w, ph, (.1, y1)))

    def prepare(self, app):
        self.art(app, *app.size)

    def draw(self, cv, t, app):
        W, H = cv.w, cv.h
        cv.fill(0, 0, W, H, WHITE)
        art = self.art(app, W, H)
        p = ease_out((t - .05) / 1.6)
        for i, color in art.paint(p).items():
            cv.setpx(i % W, 4 + i // W, color)

        x0, cw = column(W)
        para, legend, cap_h = self.caption(W, H)
        y = H - 2 - cap_h
        f = appear(t, .6)
        cv.panel(x0, y, cw, cap_h)
        cv.text(x0 + 2, y + 1, "YOUR YEAR IN PIXELS", bg=WHITE, fade=f)
        for k, line in enumerate(para):
            cv.rich(x0 + 2, y + 2 + k, line, bg=WHITE, fade=f)
        yy = y + 3 + len(para)
        for line in legend:
            x = x0 + 2
            for tool in line:
                cv.text(x, yy, "■", fg=hexrgb(tool["color"]), bg=WHITE, fade=f)
                x = cv.text(x + 2, yy, clean(tool["name"]), bg=WHITE, fade=f * .8) + 3
            yy += 1
        return 1 / 30 if p < 1 or t < 1.2 else None


class PromptsCard(StoryCard):
    """How many prompts you sent, over your count repeated in sliding colored bands."""
    flat = hexrgb("#ffe45c")

    def draw(self, cv, t, app):
        R, W, H = self.R, cv.w, cv.h
        cv.fill(0, 0, W, H, self.flat)
        draw_stack(cv, t, full(R.tot["prompts"]))
        x0, cw = column(W)
        tag = f"IN {R.label.upper()} YOU SENT" if R.is_year else f"OVER THE {R.period.upper()} YOU SENT"
        if appear(t, 0) > .1:
            cv.pill(x0, 3, fit(tag, cw - 4), bold=False)
        q = clamp01((t - .35) / 1.4)
        head = wrap([(f"{full(R.tot['prompts'] * (1 - (1 - q) ** 4))} prompts to your AI tools.", True)], cw - 4)
        para = wrap([("About ", False), (f"{full(R.per_day)} a day", True), (" whenever you showed up, across ", False),
                     (plural(R.tot["sessions"], "session"), True), (".", False)], cw - 4)
        space = 1 if H >= 26 else 0
        bh = len(head) + space + len(para) + 2
        y = max(7, H - 3 - bh)
        p = appear(t, .35)
        if p > .1:
            cv.panel(x0, y, cw, bh)
            for k, ln in enumerate(head):
                cv.rich(x0 + 2, y + 1 + k, ln, bg=WHITE, fade=p)
            for k, ln in enumerate(para):
                cv.rich(x0 + 2, y + 1 + len(head) + space + k, ln, bg=WHITE, fade=p)
        return 1 / 30 if t < 2 else 1 / 8


class HoursCard(StoryCard):
    """Your hours with AI, on the drifting heat map."""
    keys = ("enter details",)

    def background(self, cv, t, app):
        bg, wait = drifting(app, ("heat",), cv.w, cv.h, lambda w, h: thermal(w, h, HEAT), t)
        cv.paste(bg)
        return wait

    def prepare(self, app):
        self.background(Canvas(*app.size), 0, app)

    def pieces(self, c, app):
        tot, ls = self.R.tot, self.R.D.get("longest_session")
        days = _trim(f"{tot['hours'] / 8:.1f}")
        ps = [c.kick("Time spent pairing with AI"), gap(),
              c.big(hours(tot["hours"]), small="hrs", count=(tot["hours"], hours)), gap(),
              c.para([("That's ", False), (f"{days} full workdays", True),
                      (" of back-and-forth. Only stretches where you or an agent were busy count.", False)])]
        if ls and ls.get("hours", 0) >= .5:
            what = fit(clean(ls.get("title") or ls.get("project") or "Untitled"), 90)
            ps += [gap(), c.box("Longest session", [(what, True), (f" in {self.R.tool_name(ls['tool'])}: ", False),
                                                    (f"{ls['hours']:.1f} hours on {nice_date(ls['date'])}.", False)], opt=2)]
        return ps + [gap(), c.link("See your time in detail")]

    def enter(self, app):
        app.open_sheet("time")


class LineupCard(StoryCard):
    """Your tools, ranked by how much you used them."""
    flat = hexrgb("#c9e4ff")
    keys = ("←→ pick", "enter open")

    def __init__(self, recap):
        self.R = recap
        self.picks = min(7, len(recap.tools))
        self.mq = " ✦ ".join(clean(t["name"]) for t in recap.tools)

    def pieces(self, c, app):
        n = self.picks
        return [c.kick("Your AI lineup"), gap(), c.head([(f"{len(self.R.tools)} tools in rotation.", True)]), gap(),
                Piece([4 * n, 2 * n - 1, n], lambda y, v: self.rank(c, y, v)), gap(),
                c.note("← → picks a tool · enter opens its details", .6)]

    def rank(self, c, y, v):
        cv, R = c.cv, self.R
        for i, tool in enumerate(R.tools[:self.picks]):
            p = appear(c.t, .2 + i * .06)
            if p < .1:
                c.busy = True
                continue
            row = y + i * (4, 2, 1)[v]
            mid = row + 1 if v == 0 else row
            sel = i == self.pick
            cv.text(c.x0, mid, str(i + 1), bold=True, fade=p)
            if v == 0:
                draw_tile(cv, c.x0 + 4, row, tool, selected=sel, glow_k=p)
                nx = c.x0 + 13
            else:
                cv.text(c.x0 + 4, mid, "██", fg=INK if sel else hexrgb(tool["color"]))
                nx = c.x0 + 8
            pct = f"{round(activity(tool) / R.all_activity * 100)}%"
            name = fit(clean(tool["name"]), c.cw - (nx - c.x0) - len(pct) - 3)
            if sel:
                cv.rich(nx - 1, mid, [(NB + name + NB, "hl")])
            else:
                cv.text(nx, mid, name, bold=True, fade=p)
            cv.text(c.x0 + c.cw - len(pct), mid, pct, fade=p)

    def enter(self, app):
        app.open_sheet("tool", self.R.tools[self.pick])


class TopToolCard(StoryCard):
    """Your #1 tool, big, inside stepped frames of its color."""
    center = True
    keys = ("enter details",)

    def __init__(self, recap):
        self.R, self.top = recap, recap.tools[0]
        c = hexrgb(self.top["color"])
        self.pal = ["#%02x%02x%02x" % x for x in (mix(c, WHITE, .82), mix(c, WHITE, .12), c, mix(c, hexrgb("#140a33"), .65))]

    FRAMES, STAIR = 12, 1 / .55  # frames in the loop; seconds for the stairs to move out one step

    def background(self, cv, t, app):
        i = int(t / (self.STAIR / self.FRAMES)) % self.FRAMES
        cv.paste(app.cached(("frame", cv.w, cv.h, i),
                            lambda: pixel_frame(cv.w, cv.h, self.pal, flow=3.0 + i * self.STAIR / self.FRAMES)))
        return self.STAIR / self.FRAMES

    def prepare(self, app):
        self.background(Canvas(*app.size), 0, app)

    def pieces(self, c, app):
        top = self.top
        stats = ([(plural(top["sessions"], "session"), True)] if top.get("sessions_only") else
                 [(full(top["prompts"]), True), (" prompts · ", False), (full(top["sessions"]), True), (" sessions", False)])
        if top["hours"] >= 1:
            stats += [(" · ", False), (hours(top["hours"]), True), (" hours", False)]
        ps = [c.kick("Your #1 AI tool"), gap(), Piece([14, 10, 4], lambda y, v: self.tile(c, y, v)), gap(),
              c.title(clean(top["name"]), .2), gap(), c.para(stats, .3)]
        m, pr = top.get("top_model"), clean(top.get("top_project"))
        if m or pr:
            more = ([("Mostly ", False), (pretty_model(clean(m)), True)] if m else []) + \
                   ([(", on " if m else "Mostly on ", False), (pr, True)] if pr else []) + [(".", False)]
            ps += [c.para(more, .4, opt=1)]
        return ps

    def tile(self, c, y, v):
        """The big app tile: white, outlined, a hard shadow and a glow of the tool's color."""
        p = appear(c.t, .1, .7)
        if p < .1:
            return
        if v == 2:
            draw_tile(c.cv, c.at(6), y, self.top, glow_k=p)
            return
        m = mark(self.top)
        h, s = ((13, 2), (9, 1))[v]
        w = max((28, 18)[v], big_width(m, s) + 6)
        x = c.at(w)
        glow(c.cv, x, y, w, h, hexrgb(self.top["color"]), 7, .85 * p)
        c.cv.panel(x, y, w, h)
        c.cv.big(x + (w - big_width(m, s)) // 2, 2 * y + h - FH * s // 2, m, INK, scale=s)

    def enter(self, app):
        app.open_sheet("tool", self.top)


class PeakHourCard(StoryCard):
    """When in the day you use AI the most, with the hour bars to explore."""
    flat = hexrgb("#ffe14d")
    keys = ("←→ hour", "enter details")

    def __init__(self, recap):
        self.R = recap
        self.picks, self.pick = 24, recap.peak_hour
        self.mq = hour_label(recap.peak_hour)

    def caption(self, h):
        R = self.R
        if not R.sum_hours[h]:
            return [(hour_label(h), True), (": nothing at this hour.", False)]
        parts = sorted(((t, R.hours[t["key"]][h]) for t in R.tools if R.hours[t["key"]][h]), key=lambda x: -x[1])
        return [(hour_label(h), True), (f": {full(R.sum_hours[h])} prompts. ", False),
                (" · ".join(f"{clean(t['name'])} {full(n)}" for t, n in parts[:3]), False)]

    def pieces(self, c, app):
        R = self.R
        ph, sh = R.peak_hour, R.sum_hours
        night = sum(sh[h] for h in (22, 23, 0, 1, 2, 3)) / (sum(sh) or 1)
        if night > .25:
            lead = [(f"{round(night * 100)}%", True), (" of your activity came after 10 PM.", False)]
        else:
            lead = [("You do your best work before lunch." if ph < 12 else "Afternoons are when you hit your stride."
                     if ph < 18 else "Evenings are when things click.", False)]
        lead += [(" ", False), (DAYS[R.peak_day], True), (" was your busiest day of the week.", False)]
        cap = wrap(self.caption(self.pick), c.cw)[:2]

        def caption(y, v):
            for k, ln in enumerate(cap):
                c.cv.rich(c.x0, y + k, ln, fade=appear(c.t, .3) * .78)
        return [c.kick("Your peak hour"), gap(),
                c.big(str(ph % 12 or 12), small="AM" if ph < 12 else "PM"), gap(),
                Piece([9, 7, 5], lambda y, v: self.bars(c, y, (8, 6, 4)[v])),
                Piece(2, caption), gap(), c.para(lead, .35), gap(), c.link("See your time in detail", d=.45)]

    def bars(self, c, y, rows):
        """24 bars, one an hour: your peak in ink, the picked hour white and outlined."""
        cv, sh = c.cv, self.R.sum_hours
        top = max(sh) or 1
        bw, g = (2, 1) if c.cw >= 71 else (1, 1) if c.cw >= 47 else (1, 0)
        span, base, idle = 24 * bw + 23 * g, 2 * (y + rows), mix(self.flat, INK, .22)
        for i, v in enumerate(sh):
            p = ease_out((c.t - .3 - i * .025) / .8)
            if p <= 0:
                c.busy = True
                continue
            c.busy |= p < 1
            hp = max(1, round(max(.03, v / top) * 2 * rows * p))
            x = c.x0 + i * (bw + g)
            sel = i == self.pick
            color = WHITE if sel else INK if i == self.R.peak_hour else idle
            cv.hband(x, x + bw, base - hp, base - 1, color)
            if sel:
                for py in range(base - hp - 1, base):
                    cv.setpx(x - 1, py, INK)
                    cv.setpx(x + bw, py, INK)
                cv.hband(x - 1, x + bw + 1, base - hp - 1, base - hp - 1, INK)
        f = appear(c.t, .2) * .7
        for k, lab in enumerate(("12a", "6a", "12p", "6p")):
            cv.text(c.x0 + round(k * span / 4) - (0 if k == 0 else len(lab) // 2), y + rows, lab, fade=f)
        cv.text(c.x0 + span - 3, y + rows, "12a", fade=f)

    def enter(self, app):
        app.open_sheet("time")


class NightCard(StoryCard):
    """A dark card on a night sky whose stars twinkle."""
    dark = True
    pal = NIGHT

    def sky(self, app, w, h):
        return app.cached(("sky", self.pal[1], w, h), lambda: night_sky(w, h, self.pal, hash_str(self.pal[1])))

    def prepare(self, app):
        self.sky(app, *app.size)

    def background(self, cv, t, app):
        base, stars = self.sky(app, cv.w, cv.h)
        cv.paste(base)
        draw_stars(cv, stars, t, hexrgb(self.pal[3]))
        return 1 / 8


class StreakCard(NightCard):
    """Your longest run of days in a row."""

    def pieces(self, c, app):
        st = self.R.D["streak"]
        para = [(f"{nice_date(st['start'])} to {nice_date(st['end'])}, without missing a day.", False)]
        if st.get("current", 0) > 1:
            para += [(" You're on a ", False), (f"{st['current']}-day streak", True), (" right now.", False)]
        return [c.kick("Longest streak"), gap(),
                c.big(full(st["longest"]), count=(st["longest"], full), scales=(4, 3, 2, 1)), gap(),
                c.head([("days in a row.", True)], .2), gap(), c.para(para, .35)]


class TokensCard(StoryCard):
    """How many tokens you went through, and which models read them."""

    def background(self, cv, t, app):
        bg, wait = drifting(app, ("sun",), cv.w, cv.h, lambda w, h: liquid(w, h, SUN, self.R.amp, step=3), t, .7 + self.R.amp)
        cv.paste(bg)
        return wait

    def prepare(self, app):
        self.background(Canvas(*app.size), 0, app)

    def pieces(self, c, app):
        R, tot = self.R, self.R.tot
        D, life = R.D, R.life_tokens
        listed = D.get("lifetime_model_tokens") or D.get("model_tokens") or []  # all time, when the stats have it
        rest = D.get("lifetime_unattributed_tokens" if D.get("lifetime_model_tokens") else "unattributed_tokens", 0)
        rows = [(pretty_model(clean(m["name"])), R.tool_name(m["tool"]), m["tokens"], R.color(m["tool"])) for m in listed[:4]]
        if rest > 0:
            rows.append(("Model not recorded", None, rest, hexrgb("#b9b4a6")))
        when = "in " + R.label if R.is_year else "over the " + R.period
        para = [("About ", False), (f"{compact(life / 780000)}×", True), (" the length of War and Peace. ", False)]
        if R.label != "All time":
            same = compact(tot.get("tokens", 0)) == compact(life)
            para += [("All" if same else compact(tot.get("tokens", 0)), not same),
                     (f" of them {'in' if R.is_year else 'in the'} {R.period}. ", False)]
        if rows:
            para += [("Here's which models read them:", False)]
        ps = [c.kick("Tokens processed, all time"), gap(), c.big(compact(life), count=(life, compact)), gap(), c.para(para, .2)]
        if rows:
            ps += [gap(), c.tok(rows)]
        if tot.get("cost", 0) >= 1:
            ps += [gap(), c.note(f"At API prices, Claude Code alone would have cost ${full(tot['cost'])} {when}.", .6)]
        return ps


class EnergyCard(StoryCard):
    """The electricity behind your tokens, in things you know, over electric arcs."""
    dark = True
    keys = ("enter how",)

    def background(self, cv, t, app):
        v = int(t / 1.1) % 3  # the arcs jump to a new path every 1.1 seconds
        cv.paste(app.cached(("volt", cv.w, cv.h, v), lambda: volt(cv.w, cv.h, VOLT, hash_str(self.R.label) + v)))
        return 1.1 - t % 1.1 + .01

    def prepare(self, app):
        for t in (0, 1.2, 2.3):  # all three sets of arcs, so the flicker never waits on one
            self.background(Canvas(*app.size), t, app)

    def pieces(self, c, app):
        R = self.R
        wh = R.energy["wh"]
        v, unit = energy_parts(wh)
        return [c.kick("The energy behind it"), gap(),
                c.big(num1(v), small=unit, count=(v, num1)), gap(),
                c.head([("of electricity, give or take.", True)], .2), gap(),
                c.para([(f"Your {compact(R.tot['tokens'])} tokens {'in ' + R.label if R.is_year else 'over the ' + R.period} kept about ", False),
                        (f"{many(R.gpu_hours)} GPU-hours", True),
                        (f" of datacenter compute busy: one GPU flat out for {as_span(R.gpu_hours)}.", False)], .3), gap(),
                c.grid([(many(wh / EQUIV["phone"]), "phone charges"), (many(wh / EQUIV["ev"]), "km in an electric car"),
                        (many(wh / EQUIV["kettle"]), "kettles boiled")], 3, .4, opt=2), gap(),
                c.link("How this is estimated", d=.6)]

    def enter(self, app):
        app.open_sheet("energy")


ACTION_ORDER = ["edit", "read", "shell", "search", "web", "mcp", "agents", "plan"]


class ActionsCard(StoryCard):
    """What your agents did: lines written, files read, commands run."""
    flat = hexrgb("#c8f36a")

    def __init__(self, recap):
        self.R = recap
        acts = recap.tot.get("actions") or {}
        self.acts = [k for k in ACTION_ORDER if acts.get(k)][:5 if recap.tot.get("lines") else 6]
        self.total = sum(acts.values())
        self.mq = f"{compact(self.total)} actions"

    def pieces(self, c, app):
        R, tot = self.R, self.R.tot
        labels = R.D.get("action_labels") or {}
        items = ([(compact(tot["lines"]), "Lines of code written")] if tot.get("lines") else []) + \
                [(compact(tot["actions"][k]), labels.get(k, k)) for k in self.acts]
        ps = [c.kick("What your agents did"), gap(), c.head([(f"{compact(self.total)} actions, zero complaints.", True)]), gap(),
              c.grid(items, 2, .2)]
        cmds = R.D.get("commands") or []
        if cmds:
            ps += [gap(), c.para([("Go-to command: ", False), (clean(cmds[0][0]), True), (f", run {full(cmds[0][1])} times.", False)],
                                 .55, opt=1)]
        return ps


class WordsCard(StoryCard):
    """The words you use most in your prompts, between neon squiggles."""
    flat = textbg = hexrgb("#ff7058")

    def lines(self, cw, big):
        """The word cloud laid out in rows: [(height, [(word, size, x)])], words in A to Z order."""
        words = (self.R.D.get("words") or [])[:20]
        hi, lo = words[0][1], words[-1][1]
        items = []
        for w, n in sorted(words, key=lambda x: x[0]):
            k = (n - lo) / max(1, hi - lo)
            w = clean(w)
            size = 2 if big and k >= .55 and all(ch in GLYPH for ch in w.upper()) else 1 if k >= .25 else 0
            items.append((w, size, k))
        rows, cur, x = [], [], 0
        for w, size, k in items:
            ww = big_width(w) if size == 2 else cells(w)
            if cur and x + 3 + ww > cw:
                rows.append(cur)
                cur, x = [], 0
            cur.append((w, size, k, x + (3 if cur else 0)))
            x += (3 if len(cur) > 1 else 0) + ww
        if cur:
            rows.append(cur)
        return [(math.ceil(FH / 2) if any(s == 2 for _, s, _, _ in row) else 1, row) for row in rows]

    def background(self, cv, t, app):
        cv.fill(0, 0, cv.w, cv.h, self.flat)
        paths = app.cached(("squiggles", cv.w, cv.h),
                           lambda: squiggle_paths(cv.w, cv.h, hash_str(f"squiggle|{self.R.label}|{self.R.tot['prompts']}")))
        busy = False
        for k, (color, outline, core) in enumerate(paths):
            p = ease_in_out(clamp01((t - k * .22) / 2.6))
            busy |= p < 1
            sway = (1 - math.cos(math.pi * t / (8 if k % 2 == 0 else 11))) / 2
            dx, dy = round(-4 * sway), round(2 * sway)
            for layer, c in ((outline, INK), (core, color)):
                for (x, py), a in layer:
                    if a > p:
                        break
                    cv.setpx(x + dx, py + dy, c)
        return 1 / 30 if busy else .25

    def prepare(self, app):
        self.background(Canvas(*app.size), 9, app)

    def pieces(self, c, app):
        D = self.R.D
        words, tk = D["words"], D.get("talk") or {}
        variants = [self.lines(c.cw, True), self.lines(c.cw, False)]

        def cloud(y, v):
            yy = y
            for h, row in variants[v]:
                for i, (w, size, k, x) in enumerate(row):
                    p = appear(c.t, .2 + (i + yy - y) * .03)
                    if p < .05:
                        c.busy = True
                        continue
                    color = mix(self.flat, INK, (.5 + .5 * k) * p)
                    if size == 2:
                        c.cv.big(c.x0 + x, 2 * yy, w, color)
                    else:
                        c.cv.text(c.x0 + x, yy + h - 1, w, fg=color, bg=self.flat, bold=size == 1)
                yy += h
        boxes = [(full(tk[key]), label) for key, label in (("avg_chars", "Characters in a typical prompt"),
                 ("please", "Times you said please"), ("continue", "Prompts that just said “continue”")) if tk.get(key)]
        ps = [c.kick("In your own words"), gap(),
              c.head([(f"You said “{clean(words[0][0])}” {full(words[0][1])} times.", True)]), gap(),
              Piece([sum(h for h, _ in v) for v in variants], cloud)]
        if boxes:
            ps += [gap(), c.grid(boxes, 3, .4, opt=2)]
        return ps


class DevicesCard(StoryCard):
    """Your recap across the computers you use."""
    flat = hexrgb("#e3d8ff")

    def __init__(self, recap):
        self.R = recap
        self.mq = " ✦ ".join(clean(d["name"]) for d in recap.D["devices"])

    def pieces(self, c, app):
        devs = self.R.D["devices"]
        n = len(devs)

        def rank(y, v):
            for i, dv in enumerate(devs):
                p = appear(c.t, .2 + i * .08)
                if p < .1:
                    c.busy = True
                    continue
                row = y + i * (3, 2, 1)[v]
                val = compact(dv.get("prompts") or dv.get("sessions") or 0)
                c.cv.text(c.x0, row, str(i + 1), bold=True, fade=p)
                c.cv.text(c.x0 + 4, row, fit(clean(dv["name"]), c.cw - 6 - len(val)), bold=True, fade=p)
                c.cv.text(c.x0 + c.cw - len(val), row, val, fade=p)
                if v < 2:
                    tools = ", ".join(self.R.tool_name(k) for k in dv.get("tools", []))
                    c.cv.text(c.x0 + 4, row + 1, fit(tools, c.cw - 4), fade=p * .65)
        return [c.kick("Across your devices"), gap(), c.head([(f"{n} computers, one recap.", True)]), gap(),
                Piece([3 * n - 1, 2 * n, n], rank)]


class PersonalityCard(NightCard):
    """Your AI coding personality, under a teal night sky."""
    center = True
    pal = NIGHT_TEAL

    def pieces(self, c, app):
        a = self.R.D.get("archetype") or {}
        traits = [f"also {re.sub(r'^The ', 'the ', clean(t))}" for t in a.get("traits", [])]
        ps = [c.kick("Your AI coding personality"), gap(), c.title(clean(a.get("title", "")), .1), gap(),
              c.para([(clean(a.get("blurb", "")), False)], .3)]
        if traits:
            ps += [gap(), c.chips(traits)]
        return ps


class SummaryCard(StoryCard):
    """The shareable summary: your art, top tools and models, and the headline numbers."""
    flat = hexrgb("#ff8a3d")
    picks = 2  # Save poster, Back to top

    @property
    def keys(self):
        return ("←→ pick", "enter save poster" if self.pick == 0 else "enter back to top")
    LAYOUTS = [(18, 1), (15, 1), (12, 1), (10, 1), (9, 1), (8, 0), (7, 0), (6, 0), (5, 0), (4, 0), (0, 0)]  # art rows, spacing

    def background(self, cv, t, app):
        deg = int(t * 4) % 360  # a full turn every 90 seconds
        key = ("bursts-now", cv.w, cv.h)
        last = app._cache.get(key)
        if not last or last[0] != deg:
            last = app._cache[key] = (deg, bursts(cv.w, cv.h, self.flat, math.radians(deg)))
        cv.paste(last[1])
        return .25

    def prepare(self, app):
        self.background(Canvas(*app.size), 0, app)

    def stats(self, cw):
        tot = self.R.tot
        stats = (("PROMPTS" if tot["prompts"] else "SESSIONS", compact(tot["prompts"] or tot["sessions"])),
                 ("HOURS", hours(tot["hours"])), ("ALL-TIME TOKENS", compact(self.R.life_tokens) if self.R.life_tokens else "–"))
        third = (cw - 4 - 4) // 3
        return stats, third, all(big_width(v) <= third for _, v in stats)

    def pieces(self, c, app):
        sh = 5 if self.stats(c.cw)[2] else 2
        hs = [ar + (sp if ar else 0) + 6 + sp + sh + sp + 1 + 3 for ar, sp in self.LAYOUTS]
        return [Piece(hs, lambda y, v: self.box(c, app, y, *self.LAYOUTS[v])), gap(), Piece(4, lambda y, v: self.buttons(c, y))]

    def box(self, c, app, y, ar, sp):
        cv, R = c.cv, self.R
        p = appear(c.t, 0, .6)
        if p < .1:
            return
        x0, cw = c.x0, c.cw
        stats, third, big = self.stats(cw)
        h = ar + (sp if ar else 0) + 6 + sp + (5 if big else 2) + sp + 1 + 2
        cv.panel(x0, y, cw, h)
        ix, iw, yy = x0 + 2, cw - 4, y + 1
        if ar:  # the art, no wider than about 16:9 so it fills its frame
            aw = min(iw, round(2 * ar * 16 / 9) + 2)
            ax = ix + (iw - aw) // 2
            art = app.cached(("sumart", aw - 2, 2 * ar - 2), lambda: PixelArt(R, aw - 2, 2 * ar - 2, (.12, .88), 4))
            cv.hband(ax, ax + aw, 2 * yy, 2 * (yy + ar) - 1, INK)
            cv.hband(ax + 1, ax + aw - 1, 2 * yy + 1, 2 * (yy + ar) - 2, WHITE)
            for i, color in art.paint(1).items():
                cv.setpx(ax + 1 + i % (aw - 2), 2 * yy + 1 + i // (aw - 2), color)
            yy += ar + sp
        half = (iw - 3) // 2
        cols = (("TOP TOOLS", [clean(t["name"]) for t in R.tools[:5]]),
                ("TOP MODELS", [pretty_model(clean(m["name"])) for m in R.D.get("models", [])[:5]] or ["–"]))
        for k, (kick, names) in enumerate(cols):
            x = ix + k * (half + 3)
            cv.text(x, yy, kick, bg=WHITE, fade=.75)
            for j, name in enumerate(names):
                cv.text(x, yy + 1 + j, str(j + 1), bg=WHITE, fade=.45)
                cv.text(x + 3, yy + 1 + j, fit(name, half - 3), bg=WHITE, bold=True)
        yy += 6 + sp
        for k, (kick, value) in enumerate(stats):
            x = ix + k * (third + 2)
            cv.text(x, yy, fit(kick, third), bg=WHITE, fade=.75)
            if big:
                cv.big(x, 2 * (yy + 1), value, INK)
            else:
                cv.text(x, yy + 1, value, bg=WHITE, bold=True)
        yy += (5 if big else 2) + sp
        cv.text(ix, yy, "AI RECAP", bg=WHITE, fade=.8)
        cv.text(ix + iw - len(R.label), yy, R.label.upper(), bg=WHITE, fade=.8)

    def buttons(self, c, y):
        p = appear(c.t, .3)
        if p < .1:
            return
        a, b = "Save poster", "Back to top"
        x = c.at(cells(a) + 4 + 2 + cells(b) + 4 + 7)
        for k, label in enumerate((a, b)):  # the picked one is filled in
            x += c.cv.pill(x, y, label, **({"fill": INK, "fg": WHITE} if self.pick == k else {})) + 2
        c.cv.text(x + 1, y + 1, "enter", fade=.7)

    def enter(self, app):
        if self.pick == 0:
            app.save_poster()
        else:
            app.go(0)


def build_cards(R):
    """The cards, in the page's order, leaving out those with nothing to show (storyCards in story.js)."""
    D, tot = R.D, R.tot
    cards = [IntroCard(R)]
    if tot.get("prompts"):
        cards.append(PromptsCard(R))
    if tot.get("hours", 0) >= 1:
        cards.append(HoursCard(R))
    if len(R.tools) > 1:
        cards.append(LineupCard(R))
    cards += [TopToolCard(R), CalendarCard(R)]
    if sum(R.sum_hours):
        cards.append(PeakHourCard(R))
    if (D.get("streak") or {}).get("longest", 0) > 1:
        cards.append(StreakCard(R))
    if R.life_tokens:
        cards.append(TokensCard(R))
    if R.energy.get("wh", 0) >= 1:
        cards.append(EnergyCard(R))
    acts = ActionsCard(R)
    if acts.acts or tot.get("lines"):
        cards.append(acts)
    if len(D.get("words") or []) > 5:
        cards.append(WordsCard(R))
    if D.get("devices"):
        cards.append(DevicesCard(R))
    return cards + [PixelCard(R), PersonalityCard(R), SummaryCard(R)]


# ---------- a tool's details, over the card (sheetHTML in story.js) ----------
class Pad:
    """A details sheet being written: a tall white canvas, filled from the top down."""

    def __init__(self, w):
        self.w, self.y = w, 2
        self.cv = Canvas(w, 400, WHITE)

    def head(self, kick, title, tool=None):
        cv, w = self.cv, self.w
        x = 3
        if tool:
            draw_tile(cv, 3, 2, tool)
            x = 11
        cv.text(x, 2, kick.upper(), fade=.7)
        if big_width(title) <= w - x - 3:
            cv.big(x, 7, title, INK)  # half a row below the line above
            self.y = 8
        else:
            cv.text(x, 3, fit(title, w - x - 3), bold=True)
            self.y = 6 if tool else 5
        cv.text(w - 9, 1, "esc ×", fade=.55)

    def stats(self, items):
        """Four boxes in a row, each a value over its label."""
        gap = 2
        bw = (self.w - 6 - 3 * gap) // 4
        labels = [wrap([(label, False)], bw - 3)[:2] for label, _ in items]
        bh = 2 + 1 + max(len(ln) for ln in labels)
        for k, (label, value) in enumerate(items):
            bx = 3 + k * (bw + gap)
            self.cv.panel(bx, self.y, bw, bh, shadow=None)
            self.cv.text(bx + 2, self.y + 1, fit(value, bw - 3), bg=WHITE, bold=True)
            for j, ln in enumerate(labels[k]):
                self.cv.rich(bx + 2, self.y + 2 + j, ln, bg=WHITE, fade=.7)
        self.y += bh + 1

    def facts(self, items):
        """Label ···· value rows."""
        w = self.w
        for key, value in items:
            if not value:
                continue
            value = fit(value, w - 10 - cells(key))
            self.cv.text(3, self.y, key, bg=WHITE, fade=.7)
            vx = w - 3 - cells(value)
            self.cv.text(4 + cells(key), self.y, "·" * max(0, vx - 5 - cells(key)), bg=WHITE, fade=.2)
            self.cv.text(vx, self.y, value, bg=WHITE)
            self.y += 1

    def sub(self, kick):
        self.y += 1
        self.cv.text(3, self.y, kick.upper(), bg=WHITE, fade=.7)
        self.y += 2

    def tok(self, rows, fmt=compact):
        """[(name, sub, n, color)]: name, value, and a thin bar under them."""
        w, top = self.w, max([r[2] for r in rows] + [1])
        track = mix(WHITE, INK, .08)
        for name, sub, n, color in rows:
            v = fmt(n)
            x = self.cv.text(3, self.y, fit(name, w - 10 - cells(v)), bg=WHITE, bold=True)
            if sub and x + 3 < w - 5 - cells(v):
                self.cv.text(x + 1, self.y, fit(sub, w - 6 - cells(v) - x), bg=WHITE, fade=.55)
            self.cv.text(w - 3 - cells(v), self.y, v, bg=WHITE)
            filled = max(1, round(n / top * (w - 6)))
            for k in range(w - 6):
                self.cv.setpx(3 + k, 2 * (self.y + 1), color if k < filled else track)
            self.y += 2

    def para(self, parts, fade=.85):
        for ln in wrap(parts, self.w - 6):
            self.cv.rich(3, self.y, ln, bg=WHITE, fade=fade)
            self.y += 1
        self.y += 1

    def labels(self, x0, span, labels):
        n = len(labels) - 1
        for k, lab in enumerate(labels):
            x = x0 + round(k * span / n) - (0 if k == 0 else len(lab) if k == n else len(lab) // 2)
            self.cv.text(x, self.y, lab, bg=WHITE, fade=.6)
        self.y += 1

    def finish(self):
        h, w = self.y + 1, self.w
        out = Canvas(w, h, WHITE)
        out.blit(self.cv, 0, 0, 0, h)
        for x in range(w):
            out.setpx(x, 0, INK)
        for p in range(2 * h):
            out.setpx(0, p, INK)
            out.setpx(w - 1, p, INK)
        return out


def tool_sheet(R, t, w):
    """A tool's details (sheetHTML in story.js)."""
    pad = Pad(w)
    pad.head(f"{round(activity(t) / R.all_activity * 100)}% of your activity", clean(t["name"]), tool=t)
    so = t.get("sessions_only")
    pad.stats([("Sessions" if so else "Prompts", full(activity(t))), ("Days" if so else "Sessions", full(t["active_days"] if so else t["sessions"])),
               ("Hours", hours(t["hours"])), ("Tokens", compact(t["tokens"]) if t.get("tokens") else "–")])
    hrs = R.hours[t["key"]]
    bd, first, last = t.get("busiest_day"), t.get("first"), t.get("last")
    pad.facts([("Go-to model", t.get("top_model") and pretty_model(clean(t["top_model"]))),
               ("Top project", clean(t.get("top_project"))),
               ("Peak hour", hour_label(hrs.index(max(hrs))) if max(hrs) else None),
               ("Busiest day", bd and f"{nice_date(bd[0])} ({bd[1]})"),
               ("Go-to command", clean(t.get("top_command"))),
               ("Lines written", full(t["lines"]) if t.get("lines") else None),
               ("Active", first and (nice_date(first) if first == last else f"{nice_date(first)} – {nice_date(last)}"))])
    rows = [(pretty_model(clean(m)), None, n, hexrgb(t["color"])) for m, n in (t.get("model_tokens") or [])[:6]]
    if rows:
        pad.sub("Tokens by model")
        pad.tok(rows)
    return pad.finish()


def time_sheet(R, w):
    """Your usage time in detail (timeSheetHTML in story.js)."""
    pad, tot = Pad(w), R.tot
    cv = pad.cv
    pad.head("Your time with AI", f"{hours(tot['hours'])} active hours")
    pad.stats([("Active days", full(tot["active_days"])), ("Per active day", f"{tot['hours'] / max(1, tot['active_days']):.1f}h"),
               ("Peak hour", hour_label(R.peak_hour)), ("Busiest day", DAYS[R.peak_day][:3])])
    rows = [(clean(t["name"]), None, t["hours"], hexrgb(t["color"])) for t in sorted(R.tools, key=lambda t: -t["hours"]) if t["hours"] >= .1]
    if rows:
        pad.sub("Hours by tool")
        pad.tok(rows, lambda n: hours(n) + "h")

    pad.sub("Through the day")  # each hour's bar split by the tools behind it
    span = w - 6
    bw, g = (2, 1) if span >= 71 else (1, 1) if span >= 47 else (1, 0)
    total, rows_h, top = 24 * bw + 23 * g, 7, max(R.sum_hours) or 1
    base = 2 * (pad.y + rows_h)
    for h in range(24):
        v, x = R.sum_hours[h], 3 + h * (bw + g)
        hp = max(1, round(v / top * 2 * rows_h))
        if not v:
            cv.hband(x, x + bw, base - 1, base - 1, mix(WHITE, INK, .1))
            continue
        done = 0
        for t in R.tools:  # the first tool at the bottom
            n = R.hours[t["key"]][h]
            if n:
                a, b = round(done / v * hp), round((done + n) / v * hp)
                cv.hband(x, x + bw, base - b, base - a - 1, hexrgb(t["color"]))
                done += n
    cv.hband(3, 3 + total, base, base, INK)
    pad.y += rows_h + 1
    pad.labels(3, total, ["12a", "6a", "12p", "6p", "12a"])

    pad.sub("Through the week")
    gw = 2
    ww = (span - 6 * gw) // 7
    top, rows_h = max(R.sum_week) or 1, 5
    base = 2 * (pad.y + rows_h)
    for d, v in enumerate(R.sum_week):
        x = 3 + d * (ww + gw)
        hp = max(2, round(v / top * 2 * rows_h))
        cv.hband(x, x + ww, base - hp, base - 1, INK if d == R.peak_day else mix(WHITE, INK, .22))
        cv.text(x + (ww - 2) // 2, pad.y + rows_h, DAYS[d][:2], bg=WHITE, fade=.75)
    pad.y += rows_h + 1

    ls = R.D.get("longest_session")
    if ls and ls.get("hours", 0) >= .5:
        pad.y += 1
        pad.facts([("Longest session", f"{ls['hours']:.1f} hours"), ("What", clean(ls.get("title") or ls.get("project") or "Untitled")),
                   ("Where", f"{R.tool_name(ls['tool'])}, {nice_date(ls['date'])}")])
    return pad.finish()


ENERGY_MIX = [("output", "Generated", "#ff5fa2"), ("cache_write", "Cache writes", "#ffd84a"), ("input", "Fresh input", "#56c8f0"),
              ("cache_read", "Cache reads", "#8b5cf6"), ("unsplit", "Logged as one total", "#b9b4a6")]


def energy_sheet(R, w):
    """How the energy figure is worked out (energySheetHTML in story.js)."""
    pad, EN = Pad(w), R.energy
    wh, r, mixed = EN["wh"], EN.get("rates") or {}, EN.get("mix") or {}
    pad.head("Estimated from your tokens", f"About {energy_str(wh)}")
    pad.stats([("GPU-hours", many(R.gpu_hours)), ("CO₂", kg(R.kwh * CO2_KG_PER_KWH)),
               ("Cooling water", liters(R.kwh * WATER_L_PER_KWH)), ("Chatbot questions", compact(wh / EQUIV["query"]))])
    kinds = sorted(((name, f"{compact(mixed[k])} × {full(r.get(k, 0))} Wh/M", mixed[k] * r.get(k, 0) / 1e6, hexrgb(c))
                    for k, name, c in ENERGY_MIX if mixed.get(k)), key=lambda x: -x[2])
    if kinds:
        pad.sub("By kind of token")
        pad.tok(kinds, energy_str)
    by_tool = [(clean(t["name"]), f"{compact(t['tokens'])} tokens", t["wh"], hexrgb(t["color"]))
               for t in sorted(R.tools, key=lambda t: -(t.get("wh") or 0)) if (t.get("wh") or 0) >= 1]
    if len(by_tool) > 1:
        pad.sub("By tool")
        pad.tok(by_tool, energy_str)
    unsplit = [clean(t["name"]) for t in R.tools if t.get("tokens") and (t.get("unsplit_tokens") or 0) >= t["tokens"] / 2]
    pad.sub("How it's estimated")
    pad.para([("Every kind of token gets a rate. Writing a token costs about 5× reading one, and re-reading a cached token "
               "about a tenth, the same ratios as API prices. Agents re-read your whole context on every step, so cache "
               "reads add up even though each one is cheap.", False)])
    more = ""
    if unsplit:
        many_ = len(unsplit) > 1
        more = (f"{' and '.join(unsplit)} {'don' if many_ else 'doesn'}'t log which tokens were cached, so "
                f"{'they get' if many_ else 'it gets'} a typical agent mix of {r.get('unsplit', 60)} Wh per million. ")
    pad.para([("The rates follow Simon P. Couch's estimate for coding agents, built on Epoch AI's figures for long "
               "prompts. " + more + "With shorter contexts the rates are about half, so call it ", False),
              (energy_range(wh * .51, wh), True), (".", False)])
    pad.para([("GPU-hours assume a busy datacenter GPU draws about 1 kW with its share of the server. CO₂ uses the "
               "world-average grid, about 470 g per kWh (Ember). Water is on-site cooling, about 1.1 L per kWh (Google's "
               "Gemini figures). Training the models, your own computer and the network aren't counted.", False)])
    pad.para([("Sources: simonpcouch.com/blog/2026-01-20-cc-impact · epoch.ai/gradient-updates/how-much-energy-does-chatgpt-use", False)], .55)
    pad.para([("Labs don't publish per-token energy, so treat this as a ballpark.", False)], .7)
    pad.y -= 1
    return pad.finish()


SHEETS = {"tool": lambda R, sh, w: tool_sheet(R, sh["tool"], w), "time": lambda R, sh, w: time_sheet(R, w),
          "energy": lambda R, sh, w: energy_sheet(R, w)}


# ---------- the poster: the page's 1080 x 1920 image, drawn here and saved as a PNG ----------
POSTER_BG = hexrgb("#a7e5ee")


def glyph(c, font=GLYPH):
    return font.get(c) or font.get(unicodedata.normalize("NFKD", c)[:1]) or font["?"]


def glyph_width(s, scale, font=GLYPH):
    return (sum(len(glyph(c, font)[0]) + 1 for c in s) - 1) * scale if s else 0


class Bitmap:
    """An RGB picture to draw the poster on: rectangles, smooth rounded shapes and the pixel font."""

    def __init__(self, w, h, color):
        self.w, self.h = w, h
        self.px = bytearray(bytes(color) * (w * h))

    def rect(self, x, y, w, h, color):
        x0, x1, y0, y1 = max(0, x), min(self.w, x + w), max(0, y), min(self.h, y + h)
        if x1 > x0:
            row = bytes(color) * (x1 - x0)
            for yy in range(y0, y1):
                o = (yy * self.w + x0) * 3
                self.px[o:o + len(row)] = row

    def blend(self, x, y, color, k):
        if k > 0 and 0 <= x < self.w and 0 <= y < self.h:
            o = (y * self.w + x) * 3
            self.px[o:o + 3] = bytes(mix(tuple(self.px[o:o + 3]), color, min(1.0, k)))

    def shape(self, x, y, w, h, r, color):
        """A filled rounded rectangle (r = h / 2: a pill; w = h = 2r: a disc). Each row's edge
        pixels get the share of them it covers, over four sub-rows, so curves come out smooth."""
        r = min(r, w / 2, h / 2)
        for yy in range(max(0, y), min(self.h, y + h)):
            spans = []
            for s in (.125, .375, .625, .875):
                d = max(y + r - (yy + s), (yy + s) - (y + h - r), 0.0)
                inset = r - math.sqrt(max(0.0, r * r - d * d)) if d > 0 else 0.0
                spans.append((x + inset, x + w - inset))
            lo, hi = math.floor(min(a for a, _ in spans)), math.ceil(max(b for _, b in spans))
            a, b = math.ceil(max(a for a, _ in spans)), math.floor(min(b for _, b in spans))
            if b > a:
                self.rect(a, yy, b - a, 1, color)
                edge = [*range(lo, a), *range(b, hi)]
            else:
                edge = range(lo, hi)
            for xx in edge:
                self.blend(xx, yy, color, sum(max(0.0, min(xx + 1, s1) - max(xx, s0)) for s0, s1 in spans) / 4)

    def text(self, s, x, base, scale, color, align="left", max_w=None, dry=False, font=GLYPH):
        """The pixel font, `scale` px a dot, standing on `base`. Too wide for max_w, it gets smaller
        (to half size at most), then cut short. Returns its width and scale."""
        s = clean(s).upper()
        least = max(2, scale // 2)
        while max_w and scale > least and glyph_width(s, scale, font) > max_w:
            scale -= 1
        if max_w and glyph_width(s, scale, font) > max_w:
            while len(s) > 1 and glyph_width(s + "...", scale, font) > max_w:
                s = s[:-1]
            s = s.rstrip() + "..."
        w = glyph_width(s, scale, font)
        if dry:
            return w, scale
        x = round(x - (w / 2 if align == "center" else w if align == "right" else 0))
        top = base - len(font["A"]) * scale
        for c in s:
            g = glyph(c, font)
            for dy, line in enumerate(g):
                for dx, on in enumerate(line):
                    if on:
                        self.rect(x + dx * scale, top + dy * scale, scale, scale, color)
            x += (len(g[0]) + 1) * scale
        return w, scale

    def png(self):
        w = 3 * self.w
        raw = b"".join(b"\x00" + bytes(self.px[y * w:(y + 1) * w]) for y in range(self.h))

        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def poster(R):
    """The page's poster (poster() in story.js): the same layout, sizes and colors, lettered in
    the pixel font. Returns a Bitmap."""
    D, tot = R.D, R.tot
    W, H, M = 1080, 1920, 64
    bm = Bitmap(W, H, POSTER_BG)

    def panel(x, y, w, h, r=28, sh=10):  # a white box with a hard shadow and a 6 px ink outline
        bm.shape(x + sh, y + sh, w, h, r, INK)
        bm.shape(x - 3, y - 3, w + 6, h + 6, r + 3, INK)
        bm.shape(x + 3, y + 3, w - 6, h - 6, r - 3, WHITE)

    bm.text(f"AI RECAP · {R.label}", M, 96, 4, INK, font=THIN)
    bm.text(f"Your {R.label if R.is_year else R.period} in AI", M, 210, 10, INK, max_w=W - 2 * M)
    tag = (D.get("archetype") or {}).get("title")
    if tag:
        tw, k = bm.text(tag, 0, 0, 4, WHITE, max_w=W - 2 * M - 44, dry=True)
        bm.shape(M, 240, tw + 44, 62, 31, INK)
        bm.text(tag, M + 22, 271 + FH * k // 2, k, WHITE, max_w=W - 2 * M - 44)

    # the pixel art across the full width, 8 px per art pixel, like the page's
    y, PX, pad = 336, 8, 18
    gw, gh = (W - 2 * M - 2 * pad) // PX, 84
    panel(M, y, W - 2 * M, gh * PX + 2 * pad)
    ax = round((W - gw * PX) / 2)
    for i, color in PixelArt(R, gw, gh, (.12, .88), 4).paint(1).items():
        bm.rect(ax + i % gw * PX, y + pad + i // gw * PX, PX, PX, color)

    # the headline numbers, two by two
    y += gh * PX + 2 * pad + 36
    wh = R.energy["wh"]
    ev, eu = energy_parts(wh)
    stats = [("PROMPTS" if tot["prompts"] else "SESSIONS", full(tot["prompts"] or tot["sessions"]), ""),
             ("ACTIVE HOURS", hours(tot["hours"]), ""), ("ALL-TIME TOKENS", compact(R.life_tokens) if R.life_tokens else "–", ""),
             ("ENERGY", num1(ev) if wh >= 1 else "–", eu if wh >= 1 else "")]
    g, sw, sh = 24, (W - 2 * M - 24) // 2, 176
    for i, (label, value, unit) in enumerate(stats):
        x, ty = M + i % 2 * (sw + g), y + i // 2 * (sh + g)
        panel(x, ty, sw, sh, 24, 8)
        bm.text(label, x + 30, ty + 52, 4, INK, font=THIN)
        uw = glyph_width(unit.upper(), 4) + 16 if unit else 0
        vw, _ = bm.text(value, x + 30, ty + 146, 9, INK, max_w=sw - 60 - uw)
        if unit:
            bm.text(unit, x + 30 + vw + 16, ty + 146, 4, INK)
    y += 2 * sh + g + 36

    # the model that did the most: by all-time tokens when tools report them (like the tokens box), else by prompts answered
    life = bool(D.get("lifetime_model_tokens"))
    mt, mp = (D.get("lifetime_model_tokens" if life else "model_tokens") or [None])[0], (D.get("models") or [None])[0]
    top = ((mt["name"], mt["tool"], mt["tokens"], R.life_tokens if life else tot["tokens"], "tokens") if R.life_tokens and mt
           else (mp["name"], mp["tool"], mp["count"], tot["prompts"] or 1, "prompts") if mp else None)
    if top:
        name, tool, n, of, what = top
        pw, share = W - 2 * M, min(1.0, n / max(1, of))
        panel(M, y, pw, 262)
        bm.text("TOP MODEL BY TOKENS" if what == "tokens" else "TOP MODEL", M + 34, y + 58, 4, INK, font=THIN)
        bm.shape(M + 33, y + 99, 42, 42, 21, INK)
        bm.shape(M + 38, y + 104, 32, 32, 16, R.color(tool))
        bm.text(pretty_model(clean(name)), M + 90, y + 142, 6, INK, max_w=pw - 124)
        bm.text(f"{R.tool_name(tool)} · {compact(n)} {what} · {round(share * 100)}% of all", M + 34, y + 196, 4,
                mix(WHITE, INK, .65), max_w=pw - 68, font=THIN)
        bx, bw = M + 34, pw - 68
        bm.shape(bx - 2, y + 216, bw + 4, 20, 10, INK)
        bm.shape(bx + 1, y + 219, bw - 2, 14, 7, mix(WHITE, INK, .08))
        bm.shape(bx + 1, y + 219, max(14, round((bw - 2) * share)), 14, 7, R.color(tool))
    bm.text("Made with AI Recap", W // 2, H - 56, 4, mix(POSTER_BG, INK, .6), align="center", font=THIN)
    return bm


def save_poster(R, page):
    """Draw the poster and save it in your Downloads folder (beside the web page if there's no
    Downloads folder), named like the page's download. Returns where it went."""
    folder = os.path.join(os.path.expanduser("~"), "Downloads")
    if not os.path.isdir(folder):
        folder = os.path.dirname(str(page))
    slug = re.sub(r"\W+", "-", R.label, flags=re.ASCII).strip("-").lower()
    path = os.path.join(folder, f"ai-recap-{slug}-poster.png")
    data = poster(R).png()
    with open(path, "wb") as f:
        f.write(data)
    return path


# ---------- the app ----------
SLIDE = .34          # seconds to glide between cards
NAV = {"down": 1, "pagedown": 1, "space": 1, "j": 1, "up": -1, "pageup": -1, "k": -1, "backtab": -1}


class App:
    def __init__(self, stats, page, term):
        self.R = Recap(stats)
        self.page, self.term = page, term
        self.cards = build_cards(self.R)
        self.idx, self.t0 = 0, time.monotonic()
        self.trans = None    # the glide between two cards, while it runs
        self.sheet = None    # the details sheet that's open: {"kind", "tool", "start", "scroll"}
        self.toast = None    # (text, until)
        self.prev, self.size, self.warm, self.todo = None, None, False, []
        self.after = None    # work to do once the next frame is on screen
        self.saved = None    # where the poster went, once saved
        self._cache = {}
        truecolor = not (os.environ.get("TERM_PROGRAM") == "Apple_Terminal" and not os.environ.get("COLORTERM"))
        self.palette = Palette(truecolor and os.environ.get("AI_RECAP_COLORS") != "256")

    def cached(self, key, make):
        v = self._cache.get(key)
        if v is None:
            v = self._cache[key] = make()
        return v

    def go(self, j):
        j = max(0, min(len(self.cards) - 1, j))
        if j == self.idx:
            return
        now = time.monotonic()
        self.trans = {"from": self.idx, "from_t0": self.t0, "start": now, "dir": 1 if j > self.idx else -1}
        self.idx, self.t0 = j, now

    def open_sheet(self, kind, tool=None):
        self.sheet = {"kind": kind, "tool": tool, "start": time.monotonic(), "scroll": 0}

    def open_page(self):
        try:
            webbrowser.open(self.page.as_uri())
            self.toast = ("Opened the web page in your browser", time.monotonic() + 2.5)
        except Exception:
            self.toast = (f"Couldn't open a browser. The page is at {self.page}", time.monotonic() + 5)

    def save_poster(self):
        self.toast = ("Drawing your poster…", time.monotonic() + 60)
        self.after = self._save_poster

    def _save_poster(self):
        try:
            path = save_poster(self.R, self.page)
        except Exception as e:
            self.toast = (f"Couldn't save the poster: {e}", time.monotonic() + 6)
            return
        self.saved = path
        note = f"Poster saved to {path}"
        if cells(note) > self.size[0] - 8:
            note = f"Saved {os.path.basename(path)} in {os.path.basename(os.path.dirname(path))}"
        self.toast = (note, time.monotonic() + 6)

    def press(self, key):
        """Handle one key. Returns False to quit."""
        card = self.cards[self.idx]
        if key in ("q", "Q", "quit"):
            return False
        if key in ("w", "W"):
            self.open_page()
            return True
        if key in ("s", "S"):
            self.save_poster()
            return True
        if self.sheet:
            if key in ("esc", "enter", "backspace", "left", "right"):
                self.sheet = None
            elif key in ("down", "j", "pagedown", "space"):
                self.sheet["scroll"] += 1 if key in ("down", "j") else 8
            elif key in ("up", "k", "pageup"):
                self.sheet["scroll"] = max(0, self.sheet["scroll"] - (1 if key in ("up", "k") else 8))
            return True
        if key in NAV:
            self.go(self.idx + NAV[key])  # mid-glide this is the card it's heading to, so presses chain
        elif key in ("home", "g"):
            self.go(0)
        elif key in ("end", "G"):
            self.go(len(self.cards) - 1)
        elif key in ("left", "right", "h", "l", "tab"):
            step = -1 if key in ("left", "h") else 1
            if card.picks:
                card.move(self, step, self.size[0])
            elif key != "tab":
                self.go(self.idx + step)
        elif key == "enter":
            card.enter(self)
        return True

    def compose(self, now):
        """The whole screen for this moment, and how soon it needs drawing again (None: when a key comes)."""
        W, H = self.size
        if W < 50 or H < 16:
            cv = Canvas(W, H, mix(WHITE, INK, .04))
            cv.center(H // 2 - 1, fit("Make the window a little bigger", W))
            cv.center(H // 2, fit("(at least 50 x 16) · q quits", W), fade=.6)
            return cv, None
        card = self.cards[self.idx]
        cv = Canvas(W, H)
        wait = card.draw(cv, now - self.t0, self)
        if self.trans:
            p = (now - self.trans["start"]) / SLIDE
            if p >= 1:
                self.trans = None
            else:  # glide: the cards move up (or down) together, like the page's scroll
                old = Canvas(W, H)
                self.cards[self.trans["from"]].draw(old, now - self.trans["from_t0"], self)
                s = round(ease_in_out(p) * H) * W
                a, b = (old, cv) if self.trans["dir"] > 0 else (cv, old)
                cut = s if self.trans["dir"] > 0 else H * W - s
                for name in ("ch", "fg", "bg", "bold"):
                    setattr(cv, name, getattr(a, name)[cut:] + getattr(b, name)[:cut])
                wait = 1 / 60
        self.chrome(cv, card)
        if self.sheet:
            sheet_wait = self.draw_sheet(cv, now)
            wait = min(x for x in (wait, sheet_wait) if x) if wait or sheet_wait else None
        if self.toast:
            if now > self.toast[1]:
                self.toast = None
            wait = min(wait or .5, .5)
        self.hints(cv, card)
        return cv, wait

    def chrome(self, cv, card):
        """The progress bar and the corner labels, over every card (light ones on dark cards)."""
        W, ink = cv.w, LIGHT if card.dark else INK
        n = len(self.cards)
        span = W - 4 + 1
        for k in range(n):
            a, b = 2 + round(k * span / n), 2 + round((k + 1) * span / n) - 1
            for x in range(a, b):
                if k <= self.idx:
                    cv.setpx(x, 1, ink)
                else:
                    cv.blendpx(x, 1, ink, .22 if card.dark else .18)
        bg = card.textbg or (hexrgb(VOLT[0]) if isinstance(card, EnergyCard) else None)  # busy backgrounds: a solid backing
        cv.text(2, 1, f"AI RECAP · {self.R.label.upper()}", fg=ink, bg=bg)
        count = f"{self.idx + 1:02d} / {n:02d}"
        cv.text(W - 2 - len(count), 1, count, fg=ink, bg=bg)

    def hints(self, cv, card):
        """The key hints along the bottom row, over everything else."""
        W, H = cv.w, cv.h
        if self.toast:
            parts = [self.toast[0]]
        elif self.sheet:
            sh = self.sheet
            parts = (["↓ more"] if sh.get("more") else ["↑ back up"] if sh["scroll"] else []) + ["esc close", "w web page", "q quit"]
        else:
            parts = ["↑↓ move", *card.keys, card.web, "q quit"]
        while len(parts) > 2 and cells(" · ".join(parts)) > W - 6:
            parts.pop(len(parts) // 2)
        hint = f" {fit(' · '.join(parts), W - 6)} "
        under = cv.under((H - 1) * W + W // 2)
        if card.dark and not self.sheet:
            pill = mix(under, (0, 0, 0), .3)
            fg = mix(pill, LIGHT, .75)
        else:
            pill = mix(under, WHITE, .55)
            fg = mix(pill, INK, .78)
        cv.text((W - cells(hint)) // 2, H - 1, hint, fg=fg, bg=pill)

    def draw_sheet(self, cv, now):
        sh = self.sheet
        p = ease_out((now - sh["start"]) / .38)  # it slides up from the bottom
        W, H = cv.w, cv.h
        cv.dim(.4 * p)
        sw = min(W, 80)
        key = ("sheet", sh["kind"], sh["tool"]["key"] if sh["tool"] else "", sw)
        panel = self.cached(key, lambda: SHEETS[sh["kind"]](self.R, sh, sw))
        rows = min(panel.h, H - 3)  # the last of these holds the key hints
        sh["scroll"] = max(0, min(sh["scroll"], panel.h - rows))
        top = H - rows + round(rows * (1 - p))
        x0 = (W - sw) // 2
        cv.blit(panel, x0, top, sh["scroll"], H - top)
        if top < H:
            cv.fill(x0 + 1, H - 1, sw - 2, 1, WHITE)
        sh["more"] = sh["scroll"] + rows < panel.h
        return 1 / 60 if p < 1 else None

    def loop(self):
        while True:
            size = self.term.size()
            if size != self.size:
                self.size, self.prev, self.warm, self.todo = size, None, False, []
                self._cache.clear()
                self.term.write("\x1b[2J")
            cv, wait = self.compose(time.monotonic())
            self.term.write("\x1b[?2026h" + cv.frame(self.prev, self.palette) + "\x1b[?2026l")
            self.prev = cv
            if self.after:
                job, self.after = self.after, None
                job()
                continue
            if not self.warm:  # work out the slow parts while you read, the nearest cards first
                self.warm = True
                if size[0] >= 50 and size[1] >= 16:
                    self.todo = sorted(range(len(self.cards)), key=lambda k: abs(k - self.idx))
            if self.todo and (wait is None or wait >= .1):
                self.cards[self.todo.pop(0)].prepare(self)
                keys = self.term.keys(0)
            else:
                keys = self.term.keys(wait if wait else .5)
            last = None
            for key in keys:
                if key == last and key in NAV:  # a mouse wheel sends a burst of arrows: one card per burst
                    continue
                last = key
                if not self.press(key):
                    return


# ---------- the terminal ----------
CHAR_KEYS = {"\r": "enter", "\n": "enter", "\x1b": "esc", " ": "space", "\t": "tab", "\x03": "quit",
             "\x08": "backspace", "\x7f": "backspace"}
WIN_KEYS = {"H": "up", "P": "down", "K": "left", "M": "right", "I": "pageup", "Q": "pagedown", "G": "home", "O": "end"}
SEQ_KEYS = {"[A": "up", "[B": "down", "[C": "right", "[D": "left", "OA": "up", "OB": "down", "OC": "right", "OD": "left",
            "[5~": "pageup", "[6~": "pagedown", "[H": "home", "[F": "end", "OH": "home", "OF": "end",
            "[1~": "home", "[4~": "end", "[7~": "home", "[8~": "end", "[Z": "backtab"}
_SEQ = re.compile(r"\x1b(\[[0-9;<]*[A-Za-z~]|O[A-Za-z])")


def parse_keys(s):
    """Turn what a terminal sends into key names: up, down, enter, esc, a letter..."""
    out, i = [], 0
    while i < len(s):
        if s[i] == "\x1b":
            m = _SEQ.match(s, i)
            if m:
                seq = m.group(1)
                wheel = re.fullmatch(r"\[<(\d+);\d+;\d+[Mm]", seq)
                if wheel:
                    out.append({"64": "up", "65": "down"}.get(wheel.group(1), ""))
                else:
                    out.append(SEQ_KEYS.get(re.sub(r"^\[1;\d+([A-Z])$", r"[\1", seq), ""))
                i = m.end()
                continue
        out.append(CHAR_KEYS.get(s[i], s[i]))
        i += 1
    return [k for k in out if k]


class Terminal:
    """Full-screen mode: its own screen, no cursor, keys one at a time. restore() undoes it all."""

    def __init__(self):
        self.win = os.name == "nt"
        self.saved = None
        if self.win:
            import ctypes
            import msvcrt
            self.msvcrt, self.k32 = msvcrt, ctypes.windll.kernel32
            self.hout = self.k32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if self.k32.GetConsoleMode(self.hout, ctypes.byref(mode)):
                self.saved = mode.value  # turn on escape codes (older consoles have them off)
                self.k32.SetConsoleMode(self.hout, mode.value | 0x0001 | 0x0004)
            # throw away keys pressed while your tools were being read, so none of them opens anything
            self.k32.FlushConsoleInputBuffer(self.k32.GetStdHandle(-10))
            while msvcrt.kbhit():
                msvcrt.getwch()
        else:
            import termios
            import tty
            self.fd = sys.stdin.fileno()
            self.saved = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            termios.tcflush(self.fd, termios.TCIFLUSH)
        # its own screen, no cursor, no line wrap, and the mouse wheel sends ↑ ↓
        self.write("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[?1007h\x1b[2J")

    def restore(self):
        self.write("\x1b[0m\x1b[?1007l\x1b[?7h\x1b[?25h\x1b[?1049l")
        if self.win:
            if self.saved is not None:
                self.k32.SetConsoleMode(self.hout, self.saved)
        elif self.saved is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)

    def size(self):
        try:
            s = os.get_terminal_size(sys.stdout.fileno())
        except (OSError, ValueError):
            s = shutil.get_terminal_size((80, 24))
        return s.columns, s.lines

    def write(self, s):
        if s:
            sys.stdout.write(s)
            sys.stdout.flush()

    def keys(self, timeout):
        """The keys pressed within `timeout` seconds (an empty list if none)."""
        if self.win:
            m, end = self.msvcrt, time.monotonic() + timeout
            while not m.kbhit():
                if time.monotonic() >= end:
                    return []
                time.sleep(.008)
            out = []
            while m.kbhit():
                c = m.getwch()
                out.append(WIN_KEYS.get(m.getwch(), "") if c in ("\x00", "\xe0") else CHAR_KEYS.get(c, c))
            return [k for k in out if k]
        import select
        if not select.select([self.fd], [], [], timeout)[0]:
            return []
        data = os.read(self.fd, 4096)
        if data == b"\x1b" and select.select([self.fd], [], [], .03)[0]:
            data += os.read(self.fd, 4096)  # the rest of an escape sequence, if one is coming
        return parse_keys(data.decode("utf-8", "ignore"))


def run(stats, page):
    """Show the recap in this terminal until you quit. Returns False when there's no interactive
    terminal to show it in (output piped to a file, for example)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    term, app = Terminal(), None
    try:
        app = App(stats, page, term)
        app.loop()
    except KeyboardInterrupt:
        pass
    finally:
        term.restore()
    if app and app.saved:
        print("Your poster:", app.saved)
    return True
