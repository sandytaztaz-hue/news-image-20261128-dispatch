#!/usr/bin/env python3
"""Saturday's World in One Broadsheet -- 28 November 2026.

A single-file program (Python 3 standard library only, no network) that
draws a 1024x1024 broadsheet image summing up the world's news of
Saturday 28 November 2026 and writes it as entry.png.

Rendering technique, designed here from scratch:
  * an in-memory RGB pixel buffer,
  * filled rectangles / borders / lines / circles / triangles / ellipses
    for the drawn scenes and the layout,
  * text from a small 5-by-7 bitmap glyph set defined below, stamped at
    integer scales (2 for body, 3 for numbers, 5 for the masthead),
    with a bold pass that stamps each glyph twice, 1 pixel apart,
  * PNG encoding with zlib only, written atomically (temp file + rename),
  * fully deterministic: two runs write byte-identical files.
"""

import os
import struct
import sys
import zlib

# ---------------------------------------------------------------- font ----
# Each glyph is 7 rows of '.' (off) and '#' (on). Glyphs are drawn with a
# tight bounding box: leading/trailing empty columns are trimmed, and the
# advance is (tight width + 1) units, which makes the face proportional.
_GLYPHS_RAW = {
    "A": ".###./#...#/#...#/#####/#...#/#...#/#...#",
    "B": "####./#...#/#...#/####./#...#/#...#/####.",
    "C": ".####/#..../#..../#..../#..../#..../.####",
    "D": "####./#...#/#...#/#...#/#...#/#...#/####.",
    "E": "#####/#..../#..../####./#..../#..../#####",
    "F": "#####/#..../#..../####./#..../#..../#....",
    "G": ".####/#..../#..../#..##/#...#/#...#/.###.",
    "H": "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    "I": ".###./..#../..#../..#../..#../..#../.###.",
    "J": "..###/...#./...#./...#./...#./#..#./.##..",
    "K": "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    "L": "#..../#..../#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    "N": "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    "O": ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    "P": "####./#...#/#...#/####./#..../#..../#....",
    "Q": ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    "R": "####./#...#/#...#/####./#.#../#..#./#...#",
    "S": ".####/#..../#..../.###./....#/....#/####.",
    "T": "#####/..#../..#../..#../..#../..#../..#..",
    "U": "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    "W": "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    "X": "#...#/#...#/.#.#./..#../.#.#./#...#/#...#",
    "Y": "#...#/#...#/.#.#./..#../..#../..#../..#..",
    "Z": "#####/....#/..#../..#../.#.../#..../#####",
    "a": "...../...../.####/....#/.####/#...#/.####",
    "b": "#..../#..../####./#...#/#...#/#...#/####.",
    "c": "...../...../.####/#..../#..../#..../.####",
    "d": "....#/....#/..###/#...#/#...#/#...#/.####",
    "e": "...../...../.###./#...#/#####/#..../.###.",
    "f": "..##./.#..#/.#.../####./.#.../.#.../.#...",
    "g": "...../.####/#...#/#...#/.####/....#/.###.",
    "h": "#..../#..../####./#...#/#...#/#...#/#...#",
    "i": "..#../...../.##../..#../..#../..#../.###.",
    "j": "...#./...../..##./...#./...#./#..#./.##..",
    "k": "#..../#..../#..#./#.#../##.../#.#../#..#.",
    "l": ".##../..#../..#../..#../..#../..#../.###.",
    "m": "...../...../##.#./#.#.#/#.#.#/#.#.#/#.#.#",
    "n": "...../...../####./#...#/#...#/#...#/#...#",
    "o": "...../...../.###./#...#/#...#/#...#/.###.",
    "p": "...../####./#...#/#...#/####./#..../#....",
    "q": "...../..###/#...#/#...#/.####/....#/....#",
    "r": "...../...../#.##./##..#/#..../#..../#....",
    "s": "...../...../.####/#..../.###./....#/####.",
    "t": ".#.../.#.../####./.#.../.#.../.#.../..##.",
    "u": "...../...../#...#/#...#/#...#/#...#/.####",
    "v": "...../...../#...#/#...#/#...#/.#.#./..#..",
    "w": "...../...../#...#/#.#.#/#.#.#/#.#.#/.#.#.",
    "x": "...../...../#...#/.#.#./..#../.#.#./#...#",
    "y": "...../#...#/#...#/#...#/.####/....#/####.",
    "z": "...../...../#####/...#./..#../.#.../#####",
    "0": ".###./#...#/#..##/#.#.#/##..#/#...#/.###.",
    "1": "..#../.##../..#../..#../..#../..#../.###.",
    "2": ".###./#...#/....#/..##./.#.../#..../#####",
    "3": "####./....#/....#/.###./....#/....#/####.",
    "4": "...#./..##./.#.#./#..#./#####/...#./...#.",
    "5": "#####/#..../####./....#/....#/#...#/.###.",
    "6": "..##./.#.../#..../####./#...#/#...#/.###.",
    "7": "#####/....#/...#./..#../..#../..#../..#..",
    "8": ".###./#...#/#...#/.###./#...#/#...#/.###.",
    "9": ".###./#...#/#...#/.####/....#/...#./.##..",
    " ": "...../...../...../...../...../...../.....",
    ".": "...../...../...../...../...../.##../.##..",
    ",": "...../...../...../...../...../.##../.#...",
    ";": "...../.##../...../...../.##../.##../.#...",
    ":": "...../.##../.##../...../.##../.##../.....",
    "!": "..#../..#../..#../..#../..#../...../..#..",
    "?": ".###./#...#/....#/..##./..#../...../..#..",
    "-": "...../...../...../.####/...../...../.....",
    "\u2013": "...../...../...../.####/...../...../.....",
    "\u2014": "...../...../...../#####/...../...../.....",
    "\u00b7": "...../...../...../.##../.##../...../.....",
    "'": "..#../..#../.#.../...../...../...../.....",
    "\u2019": "..#../..#../.#.../...../...../...../.....",
    '"': ".#.#./.#.#./...../...../...../...../.....",
    "(": "...#./..#../.#.../.#.../.#.../..#../...#.",
    ")": ".#.../..#../...#./...#./...#./..#../.#...",
    "/": "....#/...#./...#./..#../.#.../.#.../#....",
    "%": "##..#/##.#./...#./..#../.#.../#.##./#.##.",
    "$": "..#../.####/#.#../.###./..#.#/####./..#..",
    "&": ".##../#..#./#.#../.#.../#.#.#/#..#./.##.#",
    "+": "...../..#../..#../.#####/..#../..#../.....",
    "=": "...../...../#####/...../#####/...../.....",
    "*": "...../..#../#.#.#/.###./#.#.#/..#../.....",
    "#": ".#.#./.#.#./#####/.#.#./#####/.#.#./.#.#.",
    "@": ".###./#...#/#.###/#.#.#/#.##./#..../.###.",
    "~": "...../...../.##.#/#.#.#/...../...../.....",
    "_": "...../...../...../...../...../...../#####",
    "[": ".###./.#.../.#.../.#.../.#.../.#.../.###.",
    "]": ".###./...#./...#./...#./...#./...#./.###.",
    "<": "...#./..#../.#.../#..../.#.../..#../...#.",
    ">": ".#.../..#../...#./....#/....#/..#../.#...",
    "^": "..#../.#.#./#...#/...../...../...../.....",
    "\u00d7": "...../#...#/.#.#./..#../.#.#./#...#/.....",
    "\u00b0": "..#../.#.#./..#../...../...../...../.....",
    "\u2022": "...../...../.##../.##../.##../...../.....",
    "\u2026": "...../...../...../...../...../#.#.#/#.#.#",
    "\u20ac": ".####/#..../#####/#..../#####/#..../.####",
}


def _tighten(rows):
    """Trim empty columns; return (rows, width). Space keeps width 3."""
    cols = [any(r[c] == "#" for r in rows) for c in range(5)]
    if not any(cols):
        return rows, 3
    lo = cols.index(True)
    hi = 5 - cols[::-1].index(True)
    return [r[lo:hi] for r in rows], hi - lo


GLYPHS = {}
for _ch, _raw in _GLYPHS_RAW.items():
    _rows = _raw.split("/")
    assert len(_rows) == 7, _ch
    GLYPHS[_ch] = _tighten(_rows)


def text_width(s, scale, bold=False):
    """Pixel width of s at the given integer scale."""
    w = 0
    for ch in s:
        if ch not in GLYPHS:
            raise ValueError("no glyph for %r" % ch)
        gw = GLYPHS[ch][1]
        w += gw * scale + 1  # 1px gap whatever the scale
    if w:
        w -= 1  # no trailing gap
    if bold:
        w += 1
    return w


def wrap_text(s, max_w, scale, bold=False, max_lines=2):
    """Word wrap; returns a list of lines or None if it cannot fit in
    max_lines (or a single word is wider than max_w). For two lines the
    split is balanced: among all two-line splits that fit, the one whose
    longest line is shortest wins, so no line is left with a lone word."""
    words = s.split(" ")
    if len(words) == 1:
        return [s] if text_width(s, scale, bold) <= max_w else None
    if max_lines == 1:
        return [s] if text_width(s, scale, bold) <= max_w else None
    if max_lines == 2:
        best = None
        for i in range(1, len(words)):
            l1 = " ".join(words[:i])
            l2 = " ".join(words[i:])
            w1 = text_width(l1, scale, bold)
            w2 = text_width(l2, scale, bold)
            if w1 <= max_w and w2 <= max_w:
                key = (max(w1, w2), abs(w1 - w2))
                if best is None or key < best[0]:
                    best = (key, [l1, l2])
        if best is not None:
            return best[1]
        if text_width(s, scale, bold) <= max_w:
            return [s]
        return None
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(trial, scale, bold) <= max_w:
            cur = trial
        else:
            if not cur:
                return None
            lines.append(cur)
            cur = word
            if text_width(cur, scale, bold) > max_w:
                return None
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        return None
    return lines


# --------------------------------------------------------------- canvas ---
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bg * (w * h))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = c

    def fill_rect(self, x0, y0, x1, y1, c):
        x0 = max(0, x0); y0 = max(0, y0)
        x1 = min(self.w, x1); y1 = min(self.h, y1)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            row = c * (x1 - x0)
            self.px[i:i + (x1 - x0) * 3] = row

    def border(self, x0, y0, x1, y1, c, t=1):
        self.fill_rect(x0, y0, x1, y0 + t, c)
        self.fill_rect(x0, y1 - t, x1, y1, c)
        self.fill_rect(x0, y0, x0 + t, y1, c)
        self.fill_rect(x1 - t, y0, x1, y1, c)

    def hline(self, x0, x1, y, c, t=1):
        self.fill_rect(x0, y, x1, y + t, c)

    def vline(self, x, y0, y1, c, t=1):
        self.fill_rect(x, y0, x + t, y1, c)

    def line(self, x0, y0, x1, y1, c):
        dx = abs(x1 - x0); dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy; x0 += sx
            if e2 <= dx:
                err += dx; y0 += sy

    def disc(self, cx, cy, r, c):
        for y in range(cy - r, cy + r + 1):
            dy = y - cy
            dx = int((r * r - dy * dy) ** 0.5)
            self.fill_rect(cx - dx, y, cx + dx + 1, y + 1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / float(ry)
            dx = int(rx * (1 - dy * dy) ** 0.5)
            self.fill_rect(cx - dx, y, cx + dx + 1, y + 1, c)

    def triangle(self, pts, c):
        (x0, y0), (x1, y1), (x2, y2) = pts
        ymin, ymax = min(y0, y1, y2), max(y0, y1, y2)
        for y in range(ymin, ymax + 1):
            xs = []
            for (ax, ay), (bx, by) in (((x0, y0), (x1, y1)),
                                       ((x1, y1), (x2, y2)),
                                       ((x2, y2), (x0, y0))):
                if ay == by:
                    continue
                if min(ay, by) <= y < max(ay, by):
                    xs.append(ax + (y - ay) * (bx - ax) / float(by - ay))
            if len(xs) >= 2:
                self.fill_rect(int(min(xs)), y, int(max(xs)) + 1, y + 1, c)

    def draw_text(self, x, y, s, scale, c, bold=False, align="left"):
        if align == "center":
            x -= text_width(s, scale, bold) // 2
        elif align == "right":
            x -= text_width(s, scale, bold)
        for ch in s:
            rows, gw = GLYPHS[ch]
            for ry, row in enumerate(rows):
                for rx, bit in enumerate(row):
                    if bit == "#":
                        bx = x + rx * scale
                        by = y + ry * scale
                        self.fill_rect(bx, by, bx + scale, by + scale, c)
                        if bold:
                            self.fill_rect(bx + 1, by, bx + scale + 1,
                                           by + scale, c)
            x += gw * scale + 1
        return x

    def polygon(self, pts, c):
        """Scanline-filled polygon from a list of (x, y) vertices."""
        if len(pts) < 3:
            return
        ymin = min(p[1] for p in pts)
        ymax = max(p[1] for p in pts)
        n = len(pts)
        for y in range(ymin, ymax + 1):
            xs = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if ay == by:
                    continue
                if min(ay, by) <= y < max(ay, by):
                    xs.append(ax + (y - ay) * (bx - ax) / float(by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_rect(int(xs[i]), y, int(xs[i + 1]) + 1, y + 1, c)

    def polyline(self, pts, c):
        for i in range(len(pts)):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % len(pts)]
            self.line(ax, ay, bx, by, c)

    def burst(self, cx, cy, r0, r1, n, c):
        """Star burst: n spikes from radius r0 to r1."""
        import math
        pts = []
        for i in range(n * 2):
            ang = math.pi * i / n
            r = r1 if i % 2 == 0 else r0
            pts.append((int(cx + r * math.cos(ang)),
                        int(cy + r * math.sin(ang))))
        for i in range(len(pts)):
            self.triangle([ (cx, cy), pts[i], pts[(i + 1) % len(pts)] ], c)


# ------------------------------------------------------------------ png ----
def encode_png(cv):
    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        return out + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))

# --------------------------------------------------------------- palette --
PAPER = bytes((247, 241, 227))   # warm cream
CARD = bytes((255, 253, 246))    # near-white card
INK = bytes((27, 42, 74))        # dark navy ink
RED = bytes((179, 64, 46))       # brick red accent
RED_DK = bytes((140, 44, 30))
GOLD = bytes((200, 155, 74))     # ochre
SAGE = bytes((138, 155, 122))
SLATE = bytes((107, 124, 140))
SKY = bytes((127, 163, 184))
SEA = bytes((84, 130, 160))
SAND = bytes((214, 196, 160))
LINE = bytes((203, 190, 164))    # hairline
CREAM_TXT = bytes((247, 241, 227))
MUTED = bytes((90, 96, 110))     # small grey-navy text
WHITE = bytes((255, 255, 255))
DUSK = bytes((226, 164, 110))    # dusk orange
NIGHT = bytes((38, 52, 84))      # night sky
GREEN = bytes((74, 120, 74))
BROWN = bytes((122, 94, 66))

W, H = 1024, 1024
M = 14  # outer margin

# ------------------------------------------------------------ the stories --
# Heroes: (pin, place, category, headline, deck, badge, sources, status)
HEROES = [
    (1, "KUNAR, AFGHANISTAN", "DISASTER",
     "Blast beside a school kills 10 students",
     "Blast beside a school; 110 hurt, mostly children.",
     "10 DEAD \u00b7 110 HURT", "AP \u00b7 NPR \u00b7 BBC", "REPORTED"),
    (2, "TAIPEI, TAIWAN", "ELECTION",
     "DPP doubles its wins; KMT holds Taipei",
     "DPP takes 10 of 22 posts, up from 5; KMT keeps Taipei.",
     "DPP 10 OF 22", "FOCUS TAIWAN \u00b7 GUARDIAN", "CONFIRMED"),
    (3, "MELBOURNE, AUSTRALIA", "ELECTION",
     "Labor loses Victoria after 12 years",
     "Coalition wins; Wilson is the first elected woman premier.",
     "LABOR OUT \u00b7 12 YRS", "ABC \u00b7 REUTERS", "CONFIRMED"),
    (4, "MAGWAY, MYANMAR", "WAR",
     "Airstrikes kill 30 as wedding is hit",
     "Wedding, market hit; 30+ dead.",
     "30+ DEAD", "REUTERS", "REPORTED"),
    (5, "KYIV, UKRAINE", "WAR",
     "Russia claims 1,246 downed",
     "Moscow claims 1,246 downed.",
     "1,246 DOWNED \u2014 CLAIM", "AP \u00b7 REUTERS", "CLAIM"),
    (6, "GAZA CITY", "WAR",
     "MSF guards killed at marked clinic",
     "MSF clinic hit; two killed.",
     "MSF CLINIC HIT", "AP", "REPORTED"),
    (7, "RIYADH, SAUDI ARABIA", "WAR",
     "Saudi intercepts Houthi missile",
     "Saudi downs a Houthi missile.",
     "MISSILE INTERCEPTED", "AP", "REPORTED"),
    (8, "NEW YORK, USA", "BUSINESS",
     "Black Friday hits $13.1bn",
     "Online spend hits a record $13.1bn.",
     "$13.1BN", "REUTERS \u00b7 ADOBE", "CONFIRMED"),
    (9, "CRETE, GREECE", "MIGRATION",
     "Greece rescues ~1,000 off Crete",
     "Some 1,000 rescued off Crete.",
     "~1,000 RESCUED", "REUTERS", "OFFICIAL"),
    (10, "NEW YORK, USA", "CULTURE",
     "100th Macy's parade marches",
     "Centenary parade, two days late.",
     "100TH PARADE", "AP", "CONFIRMED"),
    (11, "PERU", "DISASTER",
     "Helicopter crash kills 8",
     "Helicopter crash; 8 dead.",
     "8 DEAD", "BBC", "REPORTED"),
    (12, "FALKLAND ISLANDS", "LAW",
     "Tribunal rejects Argentina bid",
     "Court clears Sea Lion oil.",
     "TRIBUNAL 18\u20133", "REUTERS", "OFFICIAL"),
    (13, "ENTEBBE, UGANDA", "HEALTH",
     "Uganda's first mRNA Ebola trial",
     "First mRNA Ebola trial starts.",
     "FIRST mRNA TRIAL", "AL JAZEERA", "OFFICIAL"),
]

# Also-on items 14-44: one complete line each (place, then the news).
ALSO = [
    "Algeria \u2014 Councils elected.",
    "Tirana \u2014 Protests turn violent.",
    "Los Angeles \u2014 M5.0 quake.",
    "Lusail \u2014 Russell takes pole.",
    "Madrid \u2014 Spain pauses to vote.",
    "Kyiv \u2014 Refinery hit claimed.",
    "Kyiv \u2014 141 of 162 drones down.",
    "Bryansk \u2014 Bus hit; nine hurt.",
    "Jerusalem \u2014 PM turn offered.",
    "Baghdad \u2014 Iran: shun the US.",
    "Eight nations urge 2027 polls.",
    "Sanaa \u2014 Strikes wound 15.",
    "Gulf of Aden \u2014 Ship boarded.",
    "Davis Cup \u2014 Spain into final.",
    "Football \u2014 Brentford wins 4-0.",
    "Rugby \u2014 Wales 40-10 Japan.",
    "England beaten \u2014 NZ wins.",
    "Skating \u2014 Malinin wins Tokyo.",
    "Skating \u2014 Shin Jia wins title.",
    "Christchurch \u2014 India 116-6.",
    "Taiwan \u2014 Nuclear power backed.",
    "Taiwan \u2014 33 China sorties.",
    "Taiwan \u2014 KMT vows full review.",
    "Victoria \u2014 One Nation in.",
    "Myanmar \u2014 Market strike kills 9.",
    "Nigeria \u2014 Mock voter checks.",
    "South Africa \u2014 Deputy mourned.",
    "Somali pirates board and leave.",
    "Colombia \u2014 Workshop raided.",
    "France \u2014 Budget urged.",
    "Hormuz \u2014 Iran claims breakout.",
]

NUMBERS = [
    ("1,246", "drones Russia claims downed overnight"),
    ("$13.1bn", "US Black Friday online spend, a record"),
    ("110", "hurt in the Kunar school blast"),
    ("~1,000", "rescued off Crete in a day"),
    ("10 of 22", "DPP wins in Taiwan local polls"),
    ("12 years", "Labor rule in Victoria ends"),
]

TIMELINE = ("05:30 KUNAR BLAST \u00b7 08:00 TAIWAN POLLS \u00b7 "
            "13:30 MACY'S \u00b7 15:27 TALLY \u00b7 "
            "17:30 CA QUAKE \u00b7 18:00 QATAR GP")

DATE_CHECK = [
    # Two explicit lines: the repeated "Fri 27 Nov" is factored into the
    # header (all five dated items are 27 Nov) so no date phrase can ever
    # split across a line break. The two exceptions keep their own dates.
    "DATE CHECK \u2014 LEFT OUT 27 NOV: US disables Pacific Archer \u00b7 "
    "Kenya cult ruling \u00b7 German \u20ac556bn budget",
    "ICJ Rohingya ruling 21 Nov \u00b7 Norse Atlantic filing \u00b7 "
    "Mercury sunk, Libya, earlier Nov \u00b7 Niger attack",
]

REGIONS = [("EUROPE", 10), ("MIDDLE EAST", 8), ("AFRICA", 5), ("ASIA", 9),
           ("AMERICAS", 6), ("OCEANIA", 3), ("WORLD", 3)]

MAP_PINS = [  # (pin number, short label, lon, lat)
    (1, "Kunar", 70.9, 34.9), (2, "Taipei", 121.6, 25.0),
    (3, "Melbourne", 145.0, -37.8), (4, "Magway", 94.9, 20.1),
    (5, "Kyiv", 30.5, 50.4), (6, "Gaza City", 34.5, 31.5),
    (7, "Riyadh", 46.7, 24.6), (8, "New York", -74.0, 40.7),
    (9, "Crete", 25.0, 35.2), (10, "New York", -74.0, 40.7),
    (11, "Peru", -78.0, -9.2), (12, "Falklands", -59.0, -51.7),
    (13, "Entebbe", 32.5, 0.0),
]

# ---------------------------------------------------------------- scenes ---
# Each scene draws into a box (x, y, w, h) with simple flat shapes.


def scene_kunar(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    cv.triangle([(x, y + h), (x + w // 3, y + 12), (x + 2 * w // 3, y + h)], SLATE)
    cv.triangle([(x + w // 3, y + h), (x + 2 * w // 3, y + 8), (x + w, y + h)], SAGE)
    cv.fill_rect(x, y + h - 18, x + w, y + h, SAND)
    # school: white walls, red roof
    cv.fill_rect(x + 18, y + h - 46, x + 88, y + h - 18, WHITE)
    cv.triangle([(x + 12, y + h - 46), (x + 53, y + h - 62),
                 (x + 94, y + h - 46)], RED)
    cv.fill_rect(x + 48, y + h - 32, x + 60, y + h - 18, INK)
    cv.fill_rect(x + 26, y + h - 40, x + 34, y + h - 32, INK)
    cv.fill_rect(x + 72, y + h - 40, x + 80, y + h - 32, INK)
    # explosion burst
    cx, cy = x + w - 52, y + 30
    cv.burst(cx, cy, 12, 26, 8, GOLD)
    cv.disc(cx, cy, 11, RED)
    cv.disc(cx, cy, 6, WHITE)
    cv.disc(x + w - 88, y + 52, 5, GOLD)
    cv.disc(x + w - 24, y + 58, 4, GOLD)


def scene_taipei(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    cv.fill_rect(x, y + h - 14, x + w, y + h, SAND)
    for bx, bw, bh in ((8, 22, 34), (36, 16, 48), (58, 26, 30), (90, 18, 56)):
        cv.fill_rect(x + bx, y + h - 14 - bh, x + bx + bw, y + h - 14, SLATE)
    cv.fill_rect(x + 116, y + 8, x + 118, y + h - 14, INK)  # tower
    cv.fill_rect(x + 112, y + 4, x + 122, y + 10, INK)
    # ballot box with ticked ballot
    cv.fill_rect(x + 150, y + 22, x + 196, y + 60, WHITE)
    cv.fill_rect(x + 156, y + 18, x + 190, y + 24, INK)
    cv.fill_rect(x + 160, y + 30, x + 186, y + 52, PAPER)
    cv.line(x + 164, y + 42, x + 170, y + 48, GREEN)
    cv.line(x + 170, y + 48, x + 182, y + 34, GREEN)
    cv.fill_rect(x + 150, y + 60, x + 196, y + h - 14, RED)
    # two small flags
    cv.vline(x + 212, y + 16, y + 44, INK)
    cv.fill_rect(x + 212, y + 16, x + 230, y + 26, GREEN)
    cv.vline(x + 238, y + 16, y + 44, INK)
    cv.fill_rect(x + 238, y + 16, x + 256, y + 26, RED)


def scene_victoria(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, DUSK)
    cv.disc(x + w - 46, y + h - 26, 16, GOLD)  # setting sun
    cv.fill_rect(x, y + h - 14, x + w, y + h, SAND)
    # parliament: pediment + columns
    cv.fill_rect(x + 20, y + 26, x + 120, y + h - 14, WHITE)
    cv.triangle([(x + 14, y + 26), (x + 70, y + 10), (x + 126, y + 26)], RED)
    for cx in (34, 54, 74, 94, 112):
        cv.fill_rect(x + cx, y + 30, x + cx + 6, y + h - 14, INK)
    # ballot box with tick
    cv.fill_rect(x + 150, y + 34, x + 190, y + 62, WHITE)
    cv.fill_rect(x + 156, y + 30, x + 184, y + 36, INK)
    cv.line(x + 160, y + 50, x + 166, y + 56, GREEN)
    cv.line(x + 166, y + 56, x + 178, y + 40, GREEN)
    cv.fill_rect(x + 150, y + 62, x + 190, y + h - 14, INK)
    cv.fill_rect(x + 210, y + 20, x + 214, y + h - 14, INK)
    cv.fill_rect(x + 214, y + 20, x + 236, y + 30, RED)  # flag


def scene_myanmar(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, NIGHT)
    cv.disc(x + 40, y + 14, 6, GOLD)  # moon
    cv.fill_rect(x, y + h - 16, x + w, y + h, BROWN)
    # village hall + monastery, tiered roof
    cv.fill_rect(x + 16, y + h - 44, x + 90, y + h - 16, SAND)
    cv.triangle([(x + 10, y + h - 44), (x + 53, y + h - 58),
                 (x + 96, y + h - 44)], RED_DK)
    cv.fill_rect(x + 110, y + h - 40, x + 160, y + h - 16, WHITE)
    cv.triangle([(x + 104, y + h - 40), (x + 135, y + h - 56),
                 (x + 166, y + h - 40)], GOLD)
    cv.fill_rect(x + 126, y + h - 68, x + 144, y + h - 56, GOLD)
    # aircraft silhouettes
    for ax, ay in ((200, 18), (236, 30)):
        cv.triangle([(ax, ay), (ax + 22, ay + 4), (ax, ay + 8)], WHITE)
        cv.fill_rect(ax + 4, ay + 2, ax + 18, ay + 6, WHITE)
    cv.disc(x + 210, y + 52, 3, GOLD)
    cv.disc(x + 60, y + 20, 2, WHITE)
    cv.disc(x + 150, y + 12, 2, WHITE)


def scene_kyiv(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, NIGHT)
    cv.fill_rect(x, y + h - 16, x + w, y + h, INK)
    for bx, bw, bh in ((6, 18, 22), (28, 14, 32), (46, 22, 18), (72, 16, 28)):
        cv.fill_rect(x + bx, y + h - 16 - bh, x + bx + bw, y + h - 16, SLATE)
    # drone lights
    import random
    rnd = random.Random(28)
    for _ in range(26):
        dx = x + rnd.randint(4, w - 4)
        dy = y + rnd.randint(4, h - 30)
        cv.disc(dx, dy, 2, GOLD if rnd.random() < 0.5 else WHITE)
    # interception burst
    cx, cy = x + w - 60, y + 22
    cv.burst(cx, cy, 8, 20, 8, GOLD)
    cv.disc(cx, cy, 7, WHITE)
    cv.line(x + 120, y + h - 16, cx, cy, GOLD)


def scene_gaza(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, DUSK)
    cv.fill_rect(x, y + h - 12, x + w, y + h, SAND)
    # white clinic with red cross marker
    cv.fill_rect(x + 24, y + 20, x + 120, y + h - 12, WHITE)
    cv.fill_rect(x + 66, y + 26, x + 78, y + 50, RED)
    cv.fill_rect(x + 58, y + 34, x + 86, y + 42, RED)
    cv.fill_rect(x + 64, y + h - 34, x + 80, y + h - 12, INK)
    for wx in (34, 94):
        cv.fill_rect(x + wx, y + 56, x + wx + 12, y + 66, INK)
    # two figures on rounds
    for fx in (150, 176):
        cv.disc(x + fx, y + h - 34, 5, INK)
        cv.fill_rect(x + fx - 4, y + h - 28, x + fx + 4, y + h - 12, INK)
    cv.fill_rect(x + 140, y + h - 40, x + 200, y + h - 36, GOLD)  # dusk light


def scene_riyadh(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, NIGHT)
    cv.fill_rect(x, y + h - 12, x + w, y + h, INK)
    for bx, bw, bh in ((8, 18, 40), (30, 14, 56), (48, 22, 34), (70, 16, 48)):
        cv.fill_rect(x + bx, y + h - 12 - bh, x + bx + bw, y + h - 12, SLATE)
    cv.fill_rect(x + 96, y + 6, x + 100, y + h - 12, SLATE)  # spire
    # missile trail + interception flash
    cv.line(x + 130, y + 10, x + 190, y + 46, GOLD)
    cv.disc(x + 130, y + 10, 3, WHITE)
    cv.disc(x + 150, y + 22, 2, GOLD)
    cv.disc(x + 170, y + 34, 2, GOLD)
    cx, cy = x + 200, y + 50
    cv.burst(cx, cy, 8, 20, 8, GOLD)
    cv.disc(cx, cy, 7, WHITE)
    cv.disc(x + 240, y + 16, 2, WHITE)
    cv.disc(x + 60, y + 14, 2, WHITE)


def scene_blackfriday(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, PAPER)
    cv.fill_rect(x, y + h - 12, x + w, y + h, SAND)
    # storefront with sale banner
    cv.fill_rect(x + 12, y + 14, x + 130, y + h - 12, SLATE)
    cv.fill_rect(x + 12, y + 14, x + 130, y + 26, RED)
    cv.draw_text(x + 20, y + 15, "SALE", 1, WHITE, bold=True)
    cv.fill_rect(x + 24, y + 40, x + 60, y + h - 12, INK)
    cv.fill_rect(x + 72, y + 40, x + 118, y + 66, SKY)
    # shopping bags
    for bx, col in ((140, RED), (168, GOLD), (196, GREEN)):
        cv.triangle([(x + bx, y + h - 34), (x + bx + 24, y + h - 34),
                     (x + bx + 20, y + h - 12)], col)
        cv.triangle([(x + bx, y + h - 34), (x + bx + 20, y + h - 12),
                     (x + bx + 4, y + h - 12)], col)
        cv.line(x + bx + 6, y + h - 34, x + bx + 12, y + h - 42, INK)
        cv.line(x + bx + 18, y + h - 34, x + bx + 12, y + h - 42, INK)
    # parcels + van
    cv.fill_rect(x + 232, y + h - 30, x + 248, y + h - 12, GOLD)
    cv.fill_rect(x + 252, y + h - 26, x + 266, y + h - 12, RED)
    cv.fill_rect(x + 150, y + 16, x + 210, y + 40, WHITE)
    cv.fill_rect(x + 210, y + 22, x + 228, y + 40, WHITE)
    cv.disc(x + 166, y + 42, 4, INK)
    cv.disc(x + 214, y + 42, 4, INK)


def scene_crete(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    cv.fill_rect(x, y + 34, x + w, y + h, SEA)
    cv.fill_rect(x, y + 34, x + 60, y + 52, BROWN)  # cliffs
    cv.fill_rect(x + 8, y + 20, x + 52, y + 36, BROWN)
    # coast-guard boat
    cv.triangle([(x + 70, y + 52), (x + 150, y + 52), (x + 140, y + 66)], WHITE)
    cv.triangle([(x + 70, y + 52), (x + 140, y + 66), (x + 80, y + 66)], WHITE)
    cv.fill_rect(x + 96, y + 38, x + 124, y + 52, RED)
    cv.fill_rect(x + 104, y + 42, x + 116, y + 48, WHITE)
    # crowded small boat
    cv.triangle([(x + 170, y + 58), (x + 250, y + 58), (x + 240, y + 70)], BROWN)
    cv.triangle([(x + 170, y + 58), (x + 240, y + 70), (x + 180, y + 70)], BROWN)
    for hx in range(178, 246, 10):
        cv.disc(x + hx, y + 54, 3, INK)
    cv.fill_rect(x + 150, y + 30, x + 154, y + 52, INK)  # mast
    cv.fill_rect(x, y + h - 4, x + w, y + h, WHITE)


def scene_macys(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    for bx, bw, bh in ((4, 26, 44), (34, 20, 58), (58, 24, 38)):
        cv.fill_rect(x + bx, y + h - 16 - bh, x + bx + bw, y + h - 16, SLATE)
    for bx, bw, bh in ((220, 24, 52), (248, 20, 40)):
        cv.fill_rect(x + bx, y + h - 16 - bh, x + bx + bw, y + h - 16, SLATE)
    cv.fill_rect(x, y + h - 16, x + w, y + h, SAND)  # street
    # giant balloon + strings
    cv.ellipse(x + 150, y + 26, 42, 18, RED)
    cv.disc(x + 118, y + 26, 4, WHITE)
    cv.line(x + 130, y + 42, x + 126, y + h - 16, INK)
    cv.line(x + 150, y + 44, x + 150, y + h - 16, INK)
    cv.line(x + 170, y + 42, x + 174, y + h - 16, INK)
    # marching band dots + confetti
    for bx in range(100, 210, 14):
        cv.disc(x + bx, y + h - 8, 3, INK)
    import random
    rnd = random.Random(10)
    for _ in range(24):
        cv.disc(x + rnd.randint(80, 220), y + rnd.randint(2, 40), 1,
                (RED, GOLD, GREEN, WHITE)[rnd.randint(0, 3)])


def scene_peru(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    cv.triangle([(x, y + h), (x + w // 3, y + 14), (x + 2 * w // 3, y + h)], GREEN)
    cv.triangle([(x + w // 3, y + h), (x + 2 * w // 3, y + 10),
                 (x + w, y + h)], SAGE)
    cv.fill_rect(x, y + h - 12, x + w, y + h, GREEN)
    # helicopter + smoke
    hx, hy = x + 150, y + 22
    cv.line(hx - 26, hy - 6, hx + 26, hy - 6, INK)  # rotor
    cv.ellipse(hx, hy + 4, 18, 8, RED)
    cv.line(hx + 16, hy + 2, hx + 34, hy - 4, RED)  # tail
    cv.fill_rect(hx + 30, hy - 10, hx + 36, hy - 2, RED)
    cv.disc(hx - 8, hy + 12, 3, INK)
    cv.disc(hx + 8, hy + 12, 3, INK)
    cv.disc(x + 200, y + 44, 8, WHITE)
    cv.disc(x + 214, y + 36, 6, WHITE)
    cv.disc(x + 226, y + 48, 5, WHITE)


def scene_falklands(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, SKY)
    cv.fill_rect(x, y + 44, x + w, y + h, SEA)
    cv.fill_rect(x, y + h - 10, x + w, y + h, SAND)
    # court building
    cv.fill_rect(x + 14, y + 18, x + 110, y + h - 10, WHITE)
    cv.triangle([(x + 8, y + 18), (x + 62, y + 6), (x + 116, y + 18)], RED)
    for cx in (26, 46, 66, 86):
        cv.fill_rect(x + cx, y + 22, x + cx + 6, y + h - 10, INK)
    # oil platform on the horizon
    px, py = x + 190, y + 40
    cv.fill_rect(px, py, px + 56, py + 6, INK)
    cv.line(px + 8, py + 6, px + 4, y + 52, INK)
    cv.line(px + 48, py + 6, px + 52, y + 52, INK)
    cv.fill_rect(px + 18, py - 12, px + 38, py, INK)
    cv.vline(px + 26, py - 22, py - 12, INK)
    cv.disc(x + 150, y + 56, 2, WHITE)
    cv.disc(x + 230, y + 60, 2, WHITE)


def scene_uganda(cv, x, y, w, h):
    cv.fill_rect(x, y, x + w, y + h, PAPER)
    cv.fill_rect(x, y + h - 10, x + w, y + h, SAND)
    # laboratory flask
    fx, fy = x + 40, y + 14
    cv.fill_rect(fx + 10, fy, fx + 18, fy + 18, SLATE)
    cv.triangle([(fx + 10, fy + 18), (fx + 18, fy + 18),
                 (fx + 28, fy + 46)], SKY)
    cv.triangle([(fx + 10, fy + 18), (fx + 28, fy + 46),
                 (fx, fy + 46)], SKY)
    cv.fill_rect(fx + 4, fy + 34, fx + 24, fy + 46, GREEN)
    # vaccine vial
    vx, vy = x + 96, y + 26
    cv.fill_rect(vx, vy, vx + 16, vy + 34, WHITE)
    cv.fill_rect(vx, vy, vx + 16, vy + 6, RED)
    cv.fill_rect(vx + 3, vy + 12, vx + 13, vy + 28, SKY)
    # map pin
    px, py = x + 150, y + 20
    cv.disc(px, py, 12, RED)
    cv.triangle([(px - 11, py + 6), (px + 11, py + 6), (px, py + 26)], RED)
    cv.disc(px, py, 5, WHITE)
    cv.fill_rect(x + 190, y + 30, x + 250, y + 34, SLATE)
    cv.fill_rect(x + 190, y + 40, x + 236, y + 44, SLATE)


SCENES = [scene_kunar, scene_taipei, scene_victoria, scene_myanmar,
          scene_kyiv, scene_gaza, scene_riyadh, scene_blackfriday,
          scene_crete, scene_macys, scene_peru, scene_falklands,
          scene_uganda]

# ------------------------------------------------------------- map data ---
# Simplified but recognisable continent outlines in (lon, lat). Drawn with
# an equirectangular projection; the shapes keep the features a reader
# uses to identify a continent: the Americas' taper, Africa's bulge and
# horn, Eurasia's mass, Australia, and the islands (UK, Japan, Madagascar,
# New Zealand).
CONTINENTS = [
    # North America
    [(-168, 66), (-162, 60), (-155, 58), (-148, 60), (-140, 60), (-135, 58),
     (-130, 54), (-126, 49), (-124, 42), (-121, 35), (-116, 30), (-112, 28),
     (-109, 24), (-105, 20), (-100, 18), (-96, 16), (-93, 15), (-89, 14),
     (-86, 12), (-83, 9), (-80, 8), (-78, 8), (-80, 10), (-83, 11),
     (-86, 14), (-88, 16), (-90, 21), (-91, 19), (-95, 19), (-97, 22),
     (-97, 26), (-94, 29), (-90, 29), (-86, 30), (-82, 28), (-81, 26),
     (-80, 31), (-78, 34), (-76, 36), (-74, 39), (-71, 41), (-69, 43),
     (-66, 44), (-62, 46), (-59, 47), (-56, 48), (-60, 50), (-64, 50),
     (-59, 51), (-55, 52), (-60, 55), (-65, 58), (-68, 56), (-72, 58),
     (-78, 62), (-84, 65), (-90, 66), (-95, 69), (-105, 68), (-115, 69),
     (-125, 70), (-135, 69), (-145, 70), (-155, 71), (-162, 70)],
    # Greenland
    [(-58, 64), (-53, 60), (-46, 60), (-42, 62), (-38, 65), (-32, 68),
     (-26, 70), (-22, 72), (-25, 76), (-35, 77), (-48, 76), (-56, 74),
     (-60, 71)],
    # South America
    [(-80, 9), (-77, 5), (-79, 1), (-81, -4), (-79, -8), (-76, -13),
     (-72, -18), (-70, -22), (-70, -28), (-72, -34), (-73, -40),
     (-73, -46), (-74, -51), (-70, -54), (-66, -55), (-68, -51),
     (-66, -46), (-64, -41), (-61, -37), (-58, -34), (-54, -34),
     (-50, -30), (-47, -26), (-42, -23), (-38, -20), (-35, -17),
     (-35, -12), (-35, -8), (-38, -5), (-43, -3), (-47, -1), (-50, 0),
     (-54, 4), (-58, 7), (-62, 9), (-66, 10), (-70, 11), (-75, 10),
     (-78, 8)],
    # Europe
    [(-10, 37), (-9, 38), (-9, 43), (-4, 44), (-2, 44), (-1, 46),
     (-4, 48), (-1, 49), (1, 51), (3, 52), (6, 53), (8, 55), (8, 57),
     (10, 58), (12, 56), (16, 56), (18, 56), (20, 55), (21, 55), (23, 58),
     (22, 60), (20, 62), (16, 62), (12, 64), (10, 62), (6, 60), (5, 58),
     (7, 57), (10, 57), (13, 55), (18, 54), (22, 54), (26, 54), (28, 55),
     (28, 59), (26, 60), (24, 60), (22, 63), (24, 66), (27, 69), (30, 70),
     (33, 68), (36, 66), (40, 67), (44, 68), (45, 65), (43, 62), (40, 60),
     (38, 57), (36, 54), (35, 51), (34, 48), (32, 46), (30, 46), (29, 45),
     (27, 43), (26, 41), (24, 40), (23, 38), (22, 37), (24, 36), (26, 36),
     (27, 38), (28, 40), (29, 41), (28, 43), (26, 44), (24, 44), (22, 42),
     (20, 41), (19, 42), (17, 40), (16, 39), (15, 38), (13, 41), (11, 42),
     (9, 44), (7, 44), (4, 43), (2, 42), (0, 40), (-1, 38), (-3, 37),
     (-6, 36), (-9, 37)],
    # Italy boot (drawn over Europe's south edge)
    [(7, 44), (10, 44), (12, 44), (14, 42), (16, 40), (18, 40), (16, 38),
     (15, 40), (13, 42), (11, 44)],
    # Africa
    [(-6, 35), (-9, 32), (-13, 28), (-16, 24), (-17, 20), (-17, 15),
     (-16, 12), (-13, 9), (-11, 7), (-8, 5), (-5, 5), (-1, 5), (3, 6),
     (6, 4), (9, 4), (9, 1), (11, -1), (12, -5), (13, -9), (12, -13),
     (13, -17), (14, -21), (13, -25), (15, -28), (17, -31), (19, -34),
     (24, -34), (28, -33), (32, -29), (35, -24), (38, -19), (40, -15),
     (40, -11), (41, -6), (42, -2), (46, 0), (51, 2), (51, 8), (48, 11),
     (45, 11), (43, 12), (41, 14), (39, 17), (37, 20), (35, 23), (34, 27),
     (33, 29), (31, 31), (28, 31), (24, 32), (20, 32), (16, 32), (12, 33),
     (10, 34), (6, 36), (2, 36), (-2, 35)],
    # Asia (mainland: north coast east, Pacific coast down, SE Asia, India,
    # Arabia, back along the Mediterranean shore)
    [(28, 41), (30, 44), (32, 46), (35, 47), (38, 47), (42, 47), (45, 48),
     (48, 50), (52, 51), (55, 52), (58, 54), (60, 56), (63, 58), (66, 61),
     (68, 64), (70, 67), (73, 69), (76, 71), (80, 72), (85, 73), (90, 74),
     (95, 75), (100, 76), (105, 76), (110, 74), (115, 73), (120, 72),
     (125, 71), (130, 71), (135, 71), (140, 72), (145, 72), (150, 70),
     (155, 69), (160, 67), (162, 65), (160, 62), (158, 60), (156, 59),
     (152, 58), (150, 60), (147, 59), (144, 59), (142, 57), (140, 54),
     (138, 51), (136, 49), (134, 47), (132, 45), (130, 43), (128, 41),
     (126, 40), (124, 39), (122, 38), (120, 36), (118, 34), (116, 32),
     (114, 30), (112, 28), (110, 26), (108, 24), (106, 22), (104, 20),
     (102, 18), (100, 16), (98, 14), (96, 13), (94, 17), (92, 20),
     (90, 22), (88, 22), (86, 20), (84, 19), (82, 17), (80, 15), (79, 12),
     (77, 8), (76, 10), (75, 13), (74, 16), (73, 19), (72, 20), (70, 21),
     (68, 22), (66, 24), (64, 25), (62, 25), (60, 25), (58, 25), (56, 26),
     (54, 26), (52, 27), (50, 29), (48, 30), (44, 29), (40, 27), (38, 22),
     (36, 16), (35, 12), (39, 12), (43, 13), (47, 14), (51, 14), (55, 17),
     (58, 20), (59, 23), (57, 25), (54, 26), (52, 27), (50, 29), (48, 30),
     (46, 29), (44, 29), (42, 30), (40, 31), (38, 31), (36, 33), (36, 36),
     (33, 36), (30, 36), (28, 38)],
    # Australia
    [(114, -22), (114, -30), (115, -34), (118, -35), (124, -33), (129, -32),
     (132, -32), (136, -35), (138, -35), (140, -38), (145, -38), (150, -37),
     (153, -32), (153, -27), (150, -23), (146, -19), (142, -15), (142, -11),
     (137, -12), (135, -12), (132, -12), (130, -13), (127, -14), (124, -15),
     (122, -17), (119, -20), (116, -21)],
    # United Kingdom
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (1, 51), (-1, 50)],
    # Japan
    [(130, 31), (132, 33), (134, 34), (137, 35), (139, 36), (140, 38),
     (141, 41), (143, 42), (145, 44), (143, 44), (141, 42), (140, 39),
     (138, 37), (136, 35), (134, 34), (132, 32)],
    # Madagascar
    [(44, -16), (47, -15), (50, -16), (50, -20), (48, -24), (45, -25),
     (43, -22), (43, -18)],
    # New Zealand
    [(167, -45), (170, -43), (173, -41), (175, -38), (177, -38),
     (175, -40), (172, -42), (169, -44)],
]

SEA_COL = bytes((176, 203, 218))
LAND_COL = bytes((139, 156, 122))
LAND_LINE = bytes((90, 105, 80))


PIN_OFFSETS = {5: (-18, -12), 9: (-20, 6), 6: (2, 16), 7: (16, 2),
               1: (6, -12), 13: (-16, 8), 8: (-14, -10), 10: (-5, 13)}


def project(lon, lat, x0, y0, mw, mh):
    """Equirectangular: lon -170..190, lat 75..-60."""
    return (x0 + int((lon + 170) / 360.0 * mw),
            y0 + int((75 - lat) / 135.0 * mh))


def draw_map(cv, x0, y0, mw, mh):
    cv.fill_rect(x0, y0, x0 + mw, y0 + mh, SEA_COL)
    cv.border(x0, y0, x0 + mw, y0 + mh, LINE)
    for poly in CONTINENTS:
        pts = [project(lon, lat, x0, y0, mw, mh) for lon, lat in poly]
        cv.polygon(pts, LAND_COL)
        cv.polyline(pts, LAND_LINE)
    for pin, _label, lon, lat in MAP_PINS:
        px, py = project(lon, lat, x0, y0, mw, mh)
        # The Middle East / New York pins would sit on top of each other
        # at this scale, so crowded pins are nudged apart and joined to
        # their true spot by a short leader line.
        dx, dy = PIN_OFFSETS.get(pin, (0, 0))
        qx, qy = px + dx, py + dy
        if (dx, dy) != (0, 0):
            cv.line(px, py, qx, qy, INK)
            cv.disc(px, py, 2, INK)
        cv.disc(qx, qy, 8, RED)
        cv.border(qx - 8, qy - 8, qx + 9, qy + 9, WHITE)
        num = str(pin)
        cv.draw_text(qx - text_width(num, 1) // 2, qy - 3, num, 1, WHITE,
                     bold=True)


def blit_scaled(dst, src, x, y, w, h):
    """Nearest-neighbour blit of src into the (x, y, w, h) box, uniform
    scale, centred."""
    s = min(w / float(src.w), h / float(src.h))
    dw = int(src.w * s)
    dh = int(src.h * s)
    ox = x + (w - dw) // 2
    oy = y + (h - dh) // 2
    for dy in range(dh):
        sy = int(dy / s)
        for dx in range(dw):
            sx = int(dx / s)
            i = (sy * src.w + sx) * 3
            dst.set(ox + dx, oy + dy, src.px[i:i + 3])


def render_scene(idx):
    """Render hero idx's scene once into a 280x78 offscreen canvas."""
    cv = Canvas(280, 78, PAPER)
    SCENES[idx](cv, 0, 0, 280, 78)
    return cv


# -------------------------------------------------------------- assembly --
def fit(lines_spec):
    """Assert every (text, max_w, scale, bold, max_lines) fits; return the
    wrapped lines. Raises on any overflow so a bad trim fails loudly."""
    out = []
    for text, max_w, scale, bold, max_lines in lines_spec:
        lines = wrap_text(text, max_w, scale, bold, max_lines)
        if lines is None:
            raise SystemExit("TEXT DOES NOT FIT (%dpx): %r" % (max_w, text))
        out.append(lines)
    return out


def draw_card(cv, x, y, w, h, hero, scene_img, big):
    pin, place, cat, headline, deck, badge, sources, status = hero
    cv.fill_rect(x, y, x + w, y + h, CARD)
    cv.border(x, y, x + w, y + h, LINE)
    pad = 8 if big else 6
    ix = x + pad
    iw = w - 2 * pad
    sy = y + (6 if big else 4)
    sh = 78 if big else 40
    blit_scaled(cv, scene_img, ix, sy, iw, sh)
    # status chip, top-right of the scene
    chip = text_width(status, 2, True) + 10
    cx0 = ix + iw - chip - 2
    cv.fill_rect(cx0, sy + 2, cx0 + chip, sy + 20, RED)
    cv.draw_text(cx0 + 5, sy + 4, status, 2, WHITE, bold=True)
    if big:
        # red badge strip under the scene
        cv.fill_rect(ix, sy + sh + 4, ix + iw, sy + sh + 20, RED)
        cv.draw_text(ix + 6, sy + sh + 6, badge, 2, WHITE, bold=True)
        ky = sy + sh + 24
        kicker = "%s \u00b7 %s" % (place, cat)
        cv.draw_text(ix, ky, kicker, 2, RED, bold=True)
        hy = ky + 16
        hlines = fit([(headline, iw, 2, True, 2)])[0]
        for i, ln in enumerate(hlines):
            cv.draw_text(ix, hy + i * 14, ln, 2, INK, bold=True)
        dy = hy + 28
        dlines = fit([(deck, iw, 2, False, 2)])[0]
        for i, ln in enumerate(dlines):
            cv.draw_text(ix, dy + i * 14, ln, 2, INK)
        cv.hline(ix, ix + iw, dy + 30, LINE)
        cv.draw_text(ix, dy + 34, sources, 2, MUTED)
    else:
        short = place.split(",")[0]
        if short == "FALKLAND ISLANDS":
            short = "FALKLANDS"
        kicker = "%s \u00b7 %s" % (short, cat)
        ky = sy + sh + 3
        cv.draw_text(ix, ky, kicker, 2, RED, bold=True)
        hy = ky + 14
        hlines = fit([(headline, iw, 2, True, 2)])[0]
        for i, ln in enumerate(hlines):
            cv.draw_text(ix, hy + i * 14, ln, 2, INK, bold=True)
        dy = hy + 28
        dlines = fit([(deck, iw, 2, False, 2)])[0]
        for i, ln in enumerate(dlines):
            cv.draw_text(ix, dy + i * 14, ln, 2, INK)
        cv.draw_text(ix, dy + 30, sources, 2, MUTED)


def build():
    cv = Canvas(W, H, PAPER)
    # ---- masthead ------------------------------------------------------
    kicker = ("THE WORLD IN ONE DAY \u00b7 44 STORIES \u00b7 13 DRAWN SCENES "
              "\u00b7 SATURDAY 28 NOVEMBER 2026")
    cv.draw_text(W // 2, 12, kicker, 2, INK, bold=True, align="center")
    cv.draw_text(W // 2, 30, "Saturday 28 November 2026", 5, INK, bold=True,
                 align="center")
    cv.draw_text(
        W // 2, 70,
        "A blast beside an Afghan school kills 10 \u00b7 Taiwan votes as "
        "Chinese jets circle", 2, RED, align="center")
    cv.draw_text(W // 2, 85, "Labor loses Victoria after twelve years", 2,
                 RED, align="center")
    # ---- region pills --------------------------------------------------
    pills = []
    total = 0
    for name, n in REGIONS:
        t = "%s %d" % (name, n)
        pw = text_width(t, 2, True) + 16
        pills.append((t, pw))
        total += pw
    total += 8 * (len(pills) - 1)
    px = (W - total) // 2
    for t, pw in pills:
        cv.border(px, 103, px + pw, 121, RED)
        cv.draw_text(px + pw // 2, 106, t, 2, RED, bold=True, align="center")
        px += pw + 8
    # ---- UTC timeline --------------------------------------------------
    cv.fill_rect(M, 126, W - M, 146, INK)
    cv.draw_text(W // 2, 130, TIMELINE, 2, CREAM_TXT, align="center")
    # ---- hero row: Kunar, Taiwan, Victoria ----------------------------
    hero_y = 152
    hero_h = 204
    hero_w = 324
    for i in range(3):
        x = M + i * (hero_w + 12)
        draw_card(cv, x, hero_y, hero_w, hero_h, HEROES[i],
                  render_scene(i), big=True)
    # ---- numbers strip -------------------------------------------------
    ny = 362
    cv.fill_rect(M, ny, W - M, ny + 54, INK)
    cell_w = (W - 2 * M) // 6
    num_labels = [("1,246", "drones Russia", "claims downed"),
                  ("$13.1bn", "US Black Friday", "online spend"),
                  ("110", "hurt in Kunar", "school blast"),
                  ("~1,000", "rescued off", "Crete in a day"),
                  ("10 of 22", "DPP wins in", "Taiwan polls"),
                  ("12 years", "Labor rule in", "Victoria ends")]
    for i, (num, l1, l2) in enumerate(num_labels):
        cx0 = M + i * cell_w
        if i:
            cv.vline(cx0, ny + 6, ny + 48, bytes((70, 88, 120)))
        ccx = cx0 + cell_w // 2
        cv.draw_text(ccx, ny + 3, num, 3, GOLD, bold=True, align="center")
        cv.draw_text(ccx, ny + 26, l1, 2, CREAM_TXT, align="center")
        cv.draw_text(ccx, ny + 40, l2, 2, CREAM_TXT, align="center")
    # ---- medium rows ---------------------------------------------------
    med_w = 192
    med_h = 134
    for row in range(2):
        my = 422 + row * (med_h + 6)
        for col in range(5):
            idx = 3 + row * 5 + col
            x = M + col * (med_w + 9)
            draw_card(cv, x, my, med_w, med_h, HEROES[idx],
                      render_scene(idx), big=False)
    # ---- lower section: ALSO list + map --------------------------------
    ly = 700
    cv.draw_text(M, ly, "ALSO ON SATURDAY 28 NOVEMBER", 2, INK, bold=True)
    cv.fill_rect(M, ly + 16, M + 260, ly + 18, RED)
    col_x = [M, 356]
    for i, item in enumerate(ALSO):
        col = 0 if i < 16 else 1
        r = i if i < 16 else i - 16
        iy = ly + 22 + r * 14
        num = "%d." % (14 + i)
        # Bold stamps each glyph 1px to the right, which eats the 1px
        # advance gap, so the two digits of a number fused into one red
        # smear. Draw the number a glyph at a time with 2px of extra
        # clearance between digits (3px nominal, 2px clear of ink); the
        # item text keeps its old x so the column fit is unchanged.
        nx = col_x[col]
        for j, ch in enumerate(num):
            nx = cv.draw_text(nx, iy, ch, 2, RED, bold=True)
            if j < len(num) - 1:
                nx += 2
        tx = col_x[col] + text_width(num + " ", 2, True)
        w = fit([(item, 334 - (tx - col_x[col]), 2, False, 1)])[0][0]
        cv.draw_text(tx, iy, w, 2, INK)
    # map panel
    mx = 698
    cv.draw_text(mx, ly, "WHERE IT HAPPENED", 2, INK, bold=True)
    draw_map(cv, mx + 8, ly + 18, 296, 116)
    leg_y = ly + 138
    for j, (pin, label, _lo, _la) in enumerate(MAP_PINS):
        col = 0 if j < 7 else 1
        r = j if j < 7 else j - 7
        lx = mx + 8 + col * 150
        cv.draw_text(lx, leg_y + r * 14, "%d %s" % (pin, label), 2, INK)
    # ---- date check ----------------------------------------------------
    dy = 946
    cv.border(M, dy, W - M, dy + 46, RED, 2)
    # Two lines in a 46px box: start 9px down so the text sits centred
    # with clear padding top and bottom instead of touching the border.
    # The box only fits two lines; fail loudly if a third is ever added.
    assert len(DATE_CHECK) == 2, "date check must be exactly two lines"
    dc = fit([(ln, W - 2 * M - 20, 2, False, 1) for ln in DATE_CHECK])
    for i, lines in enumerate(dc):
        cv.draw_text(M + 10, dy + 9 + i * 14, lines[0], 2, RED_DK)
    # ---- footer --------------------------------------------------------
    cv.draw_text(
        W // 2, 996,
        "OFFICIAL authority's word\u00b7CONFIRMED wire/two sources\u00b7"
        "REPORTED one outlet\u00b7CLAIM one side's word",
        2, MUTED, align="center")
    cv.draw_text(
        W // 2, 1010,
        "Scenes are drawn, not photographs. All 44 stories are from "
        "Saturday 28 November 2026 (UTC).", 2, MUTED, align="center")
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not out_dir:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "entry.png")
    cv = build()
    data = encode_png(cv)
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, out_path)
    import hashlib
    print("wrote %s %d bytes sha256 %s"
          % (out_path, len(data), hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()
