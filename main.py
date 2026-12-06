#!/usr/bin/env python3
"""Funniest Screenshot On Your Phone - round 2 rebuild.

Draws a realistic phone screenshot of a family group chat where someone
accidentally sends a message meant for their partner into the family
group, tries to delete it, and gets caught by Dad.

Pure Python 3 standard library only (struct + zlib PNG encoder, hand-made
single-stroke vector font, no network, no randomness). Deterministic:
same bytes on every run.

Writes /output/entry.png (1024x1024, well under 1 MiB).
"""

import hashlib
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor: draw at 2048x2048, downsample to 1024
IW, IH = W * SS, H * SS

buf = bytearray(IW * IH * 3)

# ---------------------------------------------------------------- colors
WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
INK = (17, 27, 25)          # chat text
GRAY = (103, 116, 112)       # timestamps
GRAY_TXT = (120, 120, 120)
STATUS_BG = (7, 94, 84)      # Android status bar over WhatsApp (dark teal)
HEADER_BG = (0, 128, 105)    # WhatsApp header green
HEADER_SUB = (178, 223, 219) # typing indicator green
CHAT_BG = (239, 234, 226)    # WhatsApp chat wallpaper
DOODLE = (228, 219, 206)     # faint wallpaper doodles
BUBBLE_IN = (255, 255, 255)
BUBBLE_OUT = (217, 253, 211) # outgoing bubble green
BUBBLE_DEL = (217, 253, 211)
NAME_AYAH = (30, 136, 229)   # blue
NAME_IBU = (216, 27, 96)     # pink
NAME_SARI = (0, 137, 123)    # teal
CHIP_BG = (222, 226, 230)
CHIP_TXT = (70, 80, 85)
TICK_BLUE = (83, 189, 235)
MIC_GREEN = (0, 168, 132)
AVATAR_BG = (144, 164, 174)
YELLOW = (255, 213, 74)      # emoji face
TEAR_BLUE = (66, 165, 245)
HEART_RED = (229, 57, 53)
LIP_RED = (231, 84, 128)

# ---------------------------------------------------------------- canvas
def _set(ix, iy, col):
    if 0 <= ix < IW and 0 <= iy < IH:
        o = (iy * IW + ix) * 3
        buf[o] = col[0]
        buf[o + 1] = col[1]
        buf[o + 2] = col[2]


def disc_i(cx, cy, r, col):
    """Filled disc, internal (supersampled) coordinates."""
    if r <= 0:
        return
    x0 = max(0, int(cx - r))
    x1 = min(IW - 1, int(cx + r) + 1)
    y0 = max(0, int(cy - r))
    y1 = min(IH - 1, int(cy + r) + 1)
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y - cy
        rem = r2 - dy * dy
        if rem < 0:
            continue
        dx = rem ** 0.5
        xa = max(x0, int(cx - dx))
        xb = min(x1, int(cx + dx))
        o = (y * IW + xa) * 3
        for _x in range(xa, xb + 1):
            buf[o] = col[0]
            buf[o + 1] = col[1]
            buf[o + 2] = col[2]
            o += 3


def disc(cx, cy, r, col):
    """Filled disc, final (1024) coordinates."""
    disc_i(cx * SS, cy * SS, r * SS, col)


def fill_rect(x0, y0, x1, y1, col):
    """Filled rectangle, final coordinates (x1/y1 exclusive)."""
    ix0 = max(0, int(round(x0 * SS)))
    ix1 = min(IW, int(round(x1 * SS)))
    iy0 = max(0, int(round(y0 * SS)))
    iy1 = min(IH, int(round(y1 * SS)))
    if ix1 <= ix0 or iy1 <= iy0:
        return
    row = bytes(col) * (ix1 - ix0)
    for y in range(iy0, iy1):
        s = (y * IW + ix0) * 3
        buf[s:s + len(row)] = row


def round_rect(x0, y0, x1, y1, r, col):
    fill_rect(x0 + r, y0, x1 - r, y1, col)
    fill_rect(x0, y0 + r, x1, y1 - r, col)
    disc(x0 + r, y0 + r, r, col)
    disc(x1 - r, y0 + r, r, col)
    disc(x0 + r, y1 - r, r, col)
    disc(x1 - r, y1 - r, r, col)


def rect_outline(x0, y0, x1, y1, w, col):
    fill_rect(x0, y0, x1, y0 + w, col)
    fill_rect(x0, y1 - w, x1, y1, col)
    fill_rect(x0, y0, x0 + w, y1, col)
    fill_rect(x1 - w, y0, x1, y1, col)


def line(x0, y0, x1, y1, w, col):
    """Thick line with round caps, final coordinates."""
    x0 *= SS
    y0 *= SS
    x1 *= SS
    y1 *= SS
    w *= SS
    dx = x1 - x0
    dy = y1 - y0
    length = (dx * dx + dy * dy) ** 0.5
    if length < 0.001:
        disc_i(x0, y0, w / 2, col)
        return
    step = max(0.6, w * 0.45)
    n = int(length / step) + 1
    for i in range(n + 1):
        t = i / n
        disc_i(x0 + dx * t, y0 + dy * t, w / 2, col)


def polyline(pts, w, col, closed=False):
    if len(pts) < 2:
        return
    seq = list(pts)
    if closed:
        seq.append(pts[0])
    for (x0, y0), (x1, y1) in zip(seq, seq[1:]):
        line(x0, y0, x1, y1, w, col)


def fill_poly(pts, col):
    """Scanline polygon fill, final coordinates."""
    ip = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in ip]
    y0 = max(0, int(min(ys)))
    y1 = min(IH - 1, int(max(ys)) + 1)
    n = len(ip)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = ip[i]
            x2, y2p = ip[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(xs[k]))
            xb = min(IW - 1, int(xs[k + 1]))
            o = (y * IW + xa) * 3
            for _x in range(xa, xb + 1):
                buf[o] = col[0]
                buf[o + 1] = col[1]
                buf[o + 2] = col[2]
                o += 3


def arc_points(cx, cy, r, a0, a1, n=12):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def circle_outline(cx, cy, r, w, col):
    polyline(arc_points(cx, cy, r, 0, 360, 20), w, col, closed=True)


# ------------------------------------------------------------------- font
# Single-stroke vector font. Glyph grid: x 0..~7, y 0..10.
# Cap top y=0, baseline y=7, descenders to y=9.5, x-height top y=2.5.
# Entry: (advance width in units, [strokes]); a stroke is a list of points;
# a one-point stroke is drawn as a dot.
FONT = {
    'A': (6.6, [[(0, 7), (3, 0), (6, 7)], [(1.5, 4.7), (4.5, 4.7)]]),
    'B': (6.6, [[(0, 0), (0, 7)], [(0, 0), (4, 0), (5.5, 1.5), (4, 3.5), (0, 3.5)],
                   [(0, 3.5), (4, 3.5), (5.5, 5.5), (4, 7), (0, 7)]]),
    'C': (6.6, [[(5.5, 1.5), (4, 0), (1.5, 0), (0, 1.5), (0, 5.5), (1.5, 7), (4, 7), (5.5, 5.5)]]),
    'D': (6.6, [[(0, 0), (0, 7)], [(0, 0), (3.5, 0), (5.5, 2), (5.5, 5), (3.5, 7), (0, 7)]]),
    'E': (6.0, [[(0, 0), (0, 7)], [(0, 0), (5.5, 0)], [(0, 3.5), (4.5, 3.5)], [(0, 7), (5.5, 7)]]),
    'F': (6.0, [[(0, 0), (0, 7)], [(0, 0), (5.5, 0)], [(0, 3.5), (4.5, 3.5)]]),
    'G': (6.6, [[(5.5, 1.5), (4, 0), (1.5, 0), (0, 1.5), (0, 5.5), (1.5, 7), (4, 7), (6, 5), (6, 3.5), (3.5, 3.5)]]),
    'H': (6.6, [[(0, 0), (0, 7)], [(6, 0), (6, 7)], [(0, 3.5), (6, 3.5)]]),
    'I': (3.6, [[(1.5, 0), (1.5, 7)], [(0.2, 0), (2.8, 0)], [(0.2, 7), (2.8, 7)]]),
    'J': (5.6, [[(4.5, 0), (4.5, 5.5), (3, 7), (1.5, 7), (0.5, 5.5)]]),
    'K': (6.6, [[(0, 0), (0, 7)], [(5.5, 0), (0, 3.5), (5.5, 7)]]),
    'L': (6.0, [[(0, 0), (0, 7)], [(0, 7), (5.5, 7)]]),
    'M': (7.6, [[(0, 7), (0, 0), (3.5, 3.5), (7, 0), (7, 7)]]),
    'N': (6.6, [[(0, 7), (0, 0), (6, 7), (6, 0)]]),
    'O': (6.6, [[(1.5, 0), (4.5, 0), (6, 1.5), (6, 5.5), (4.5, 7), (1.5, 7), (0, 5.5), (0, 1.5), (1.5, 0)]]),
    'P': (6.6, [[(0, 0), (0, 7)], [(0, 0), (4, 0), (5.5, 1.5), (4, 3.5), (0, 3.5)]]),
    'Q': (6.6, [[(1.5, 0), (4.5, 0), (6, 1.5), (6, 5.5), (4.5, 7), (1.5, 7), (0, 5.5), (0, 1.5), (1.5, 0)],
                 [(3.8, 4.8), (6.2, 7.2)]]),
    'R': (6.6, [[(0, 0), (0, 7)], [(0, 0), (4, 0), (5.5, 1.5), (4, 3.5), (0, 3.5)], [(2.8, 3.5), (6, 7)]]),
    'S': (6.6, [[(5.5, 1.5), (4, 0), (2, 0), (0.5, 1.5), (1, 3), (5, 4), (5.5, 5.5), (4, 7), (2, 7), (0.5, 5.5)]]),
    'T': (6.6, [[(0, 0), (6, 0)], [(3, 0), (3, 7)]]),
    'U': (6.6, [[(0, 0), (0, 5.5), (1.5, 7), (4.5, 7), (6, 5.5), (6, 0)]]),
    'V': (6.6, [[(0, 0), (3, 7), (6, 0)]]),
    'W': (7.6, [[(0, 0), (1.7, 7), (3.5, 3.5), (5.3, 7), (7, 0)]]),
    'X': (6.6, [[(0, 0), (6, 7)], [(6, 0), (0, 7)]]),
    'Y': (6.6, [[(0, 0), (3, 3.5), (6, 0)], [(3, 3.5), (3, 7)]]),
    'Z': (6.6, [[(0, 0), (6, 0), (0, 7), (6, 7)]]),
    'a': (6.0, [[(1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5), (0, 4), (1.5, 2.5)],
                 [(5.5, 2.5), (5.5, 7)]]),
    'b': (6.0, [[(0, 0), (0, 7)], [(0, 3.5), (1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5)]]),
    'c': (6.0, [[(5.5, 4), (4, 2.5), (1.5, 2.5), (0, 4), (0, 5.5), (1.5, 7), (4, 7), (5.5, 5.5)]]),
    'd': (6.0, [[(6, 0), (6, 7)], [(6, 3.5), (4.5, 2.5), (2, 2.5), (0.5, 4), (0.5, 5.5), (2, 7), (4.5, 7), (6, 5.5)]]),
    'e': (6.0, [[(5.5, 5.2), (4, 7), (1.5, 7), (0, 5.5), (0, 4), (1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 4.7), (0, 4.7)]]),
    'f': (4.6, [[(2, 0.5), (3.5, 0.5), (4.5, 2), (4.5, 7)], [(1.5, 3), (5, 3)]]),
    'g': (6.0, [[(1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5), (0, 4), (1.5, 2.5)],
                 [(5.5, 7), (5.5, 8.5), (4, 9.5), (1.5, 9.5), (0.5, 8.5)]]),
    'h': (6.0, [[(0, 0), (0, 7)], [(0, 4), (1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 7)]]),
    'i': (3.2, [[(1.6, 2.5), (1.6, 7)], [(1.6, 0.7)]]),
    'j': (4.0, [[(2.8, 2.5), (2.8, 6.5), (2, 9), (0.8, 9), (0.2, 7.8)], [(2.8, 0.7)]]),
    'k': (6.0, [[(0, 0), (0, 7)], [(5.5, 2.5), (0, 4.8), (5.5, 7)]]),
    'l': (3.2, [[(1.6, 0), (1.6, 7)]]),
    'm': (7.6, [[(0, 7), (0, 2.5)], [(0, 4), (1.5, 2.5), (3, 2.5), (3.5, 4), (3.5, 7)],
                 [(3.5, 4), (5, 2.5), (6.5, 2.5), (7, 4), (7, 7)]]),
    'n': (6.0, [[(0, 7), (0, 2.5)], [(0, 4), (1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 7)]]),
    'o': (6.0, [[(1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5), (0, 4), (1.5, 2.5)]]),
    'p': (6.0, [[(0, 2.5), (0, 9.5)], [(0, 4), (1.5, 2.5), (4, 2.5), (5.5, 4), (5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5)]]),
    'q': (6.0, [[(6, 2.5), (6, 9.5)], [(6, 4), (4.5, 2.5), (2, 2.5), (0.5, 4), (0.5, 5.5), (2, 7), (4.5, 7), (6, 5.5)]]),
    'r': (4.6, [[(0, 7), (0, 2.5)], [(0, 4), (1.5, 2.5), (3.5, 2.5), (4.6, 4)]]),
    's': (6.0, [[(5, 3.5), (4, 2.5), (2, 2.5), (0.5, 3.8), (1, 5), (5, 5.2), (5.5, 6), (4, 7), (2, 7), (0.5, 5.8)]]),
    't': (4.6, [[(2.3, 0.5), (2.3, 7), (3.3, 7), (4.3, 7)], [(0.8, 2.5), (4.6, 2.5)]]),
    'u': (6.0, [[(0, 2.5), (0, 5.5), (1.5, 7), (4, 7), (5.5, 5.5), (5.5, 2.5)]]),
    'v': (6.0, [[(0, 2.5), (2.75, 7), (5.5, 2.5)]]),
    'w': (7.6, [[(0, 2.5), (1.7, 7), (3.5, 4), (5.3, 7), (7, 2.5)]]),
    'x': (6.0, [[(0, 2.5), (5.5, 7)], [(5.5, 2.5), (0, 7)]]),
    'y': (6.0, [[(0, 2.5), (2.75, 7), (5.5, 2.5)], [(4, 5.5), (4, 9), (3, 9.5), (1.5, 9.5), (0.5, 8.5)]]),
    'z': (6.0, [[(0, 2.5), (5.5, 2.5), (0, 7), (5.5, 7)]]),
    '0': (6.6, [[(1.5, 0), (4.5, 0), (6, 1.5), (6, 5.5), (4.5, 7), (1.5, 7), (0, 5.5), (0, 1.5), (1.5, 0)]]),
    '1': (6.0, [[(3.5, 0), (3.5, 7)], [(1.5, 1.5), (3.5, 0)], [(1, 7), (5.5, 7)]]),
    '2': (6.6, [[(0.5, 1.5), (2, 0), (4, 0), (5.5, 1.5), (5, 3.5), (0, 7), (6, 7)]]),
    '3': (6.6, [[(0.5, 1), (2, 0), (4, 0), (5.5, 1.5), (4, 3.5), (5.5, 5.5), (4, 7), (2, 7), (0.5, 6)]]),
    '4': (6.6, [[(0, 5), (4, 0), (4, 7)], [(0, 5), (6, 5)]]),
    '5': (6.6, [[(5.5, 0), (0.5, 0), (0.5, 3.5), (4, 3.5), (5.5, 5), (4, 7), (2, 7), (0.5, 5.5)]]),
    '6': (6.6, [[(5.5, 1), (4, 0), (1.5, 0), (0, 1.5), (0, 5.5), (1.5, 7), (4, 7), (5.5, 5.5), (5.5, 4), (4, 2.5), (1.5, 2.5), (0, 4)]]),
    '7': (6.6, [[(0, 0), (6, 0), (3, 7)]]),
    '8': (6.6, [[(1.5, 0), (4.5, 0), (6, 1.5), (4.5, 3.5), (1.5, 3.5), (0, 1.5), (1.5, 0)],
                 [(1.5, 3.5), (4.5, 3.5), (6, 5.5), (4.5, 7), (1.5, 7), (0, 5.5), (1.5, 3.5)]]),
    '9': (6.6, [[(1.5, 0), (4, 0), (5.5, 1.5), (5.5, 4), (4, 5.5), (1.5, 5.5), (0.5, 4), (0.5, 1.5), (1.5, 0)],
                 [(5.5, 1.5), (5.5, 7)]]),
    '.': (3.2, [[(1.6, 6.9)]]),
    ',': (3.4, [[(1.7, 6.8), (1.7, 7.6), (1.0, 8.6)]]),
    '!': (3.4, [[(1.7, 0), (1.7, 5)], [(1.7, 6.9)]]),
    '?': (6.0, [[(1, 1.5), (2, 0.3), (4, 0.3), (5.5, 1.5), (5, 3), (3, 4.5), (3, 5.5)], [(3, 6.9)]]),
    ':': (3.4, [[(1.7, 2.6)], [(1.7, 5.8)]]),
    ';': (3.6, [[(1.8, 2.6)], [(1.8, 5.2), (1.8, 6.2), (1.2, 7.4)]]),
    "'": (3.0, [[(1.8, 0), (1.2, 2)]]),
    '"': (4.6, [[(1.2, 0), (0.7, 2)], [(3.4, 0), (2.9, 2)]]),
    '(': (3.8, [[(2.8, 0), (1.2, 1.5), (1.2, 5.5), (2.8, 7)]]),
    ')': (3.8, [[(1, 0), (2.6, 1.5), (2.6, 5.5), (1, 7)]]),
    '-': (5.0, [[(0.8, 4), (4.2, 4)]]),
    '+': (6.0, [[(3, 1.5), (3, 5.5)], [(0.5, 3.5), (5.5, 3.5)]]),
    '/': (5.6, [[(4.6, 0), (1, 7)]]),
    '@': (7.2, [[(5.5, 5.5), (4, 7), (1.5, 7), (0, 5.5), (0, 2), (1.5, 0), (4.5, 0), (6, 1.5), (6, 5),
                  (4.5, 6.2), (3, 5.5), (3, 3.5), (4.5, 3)]]),
    '#': (6.6, [[(2, 0), (1.5, 7)], [(4.5, 0), (4, 7)], [(0, 2.5), (6, 2.5)], [(0, 5), (6, 5)]]),
    '%': (7.2, [[(0.8, 1.2), (2.2, 1.2), (2.2, 2.8), (0.8, 2.8), (0.8, 1.2)],
                 [(3.8, 4.2), (5.2, 4.2), (5.2, 5.8), (3.8, 5.8), (3.8, 4.2)], [(5.5, 0), (0.5, 7)]]),
    '=': (6.0, [[(0.5, 2.8), (5.5, 2.8)], [(0.5, 5.2), (5.5, 5.2)]]),
    '_': (6.0, [[(0.5, 9.5), (5.5, 9.5)]]),
    ' ': (3.2, []),
}


def text_width(s, size):
    ux = size / 7.5
    return sum(FONT.get(ch, (3.2, []))[0] for ch in s) * ux


def draw_text(x, y, s, size, col, weight=1.0):
    """Draw text; x,y = top-left of cap height. Returns width drawn."""
    ux = size / 7.5
    uy = size / 7.0
    w = size * 0.115 * weight
    cx = x
    for ch in s:
        adv, strokes = FONT.get(ch, (3.2, []))
        for st in strokes:
            if len(st) == 1:
                px, py = st[0]
                disc(cx + px * ux, y + py * uy, w * 0.62, col)
            else:
                pts = [(cx + px * ux, y + py * uy) for px, py in st]
                polyline(pts, w, col)
        cx += adv * ux
    return cx - x


def wrap_text(s, size, max_w):
    words = s.split(" ")
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(trial, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------- emoji
def draw_heart(cx, cy, s, col):
    pts = []
    for i in range(28):
        t = 2 * math.pi * i / 28
        x = 16 * (math.sin(t) ** 3)
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 34, cy - y * s / 34))
    fill_poly(pts, col)


def draw_emoji_kiss(cx, cy, r):
    """Kiss face: yellow face, closed happy eyes, lips, tiny heart."""
    disc(cx, cy, r, YELLOW)
    dark = (60, 45, 20)
    polyline([(cx - r * 0.62, cy - r * 0.28), (cx - r * 0.42, cy - r * 0.48), (cx - r * 0.22, cy - r * 0.28)], 2.2, dark)
    polyline([(cx + r * 0.22, cy - r * 0.28), (cx + r * 0.42, cy - r * 0.48), (cx + r * 0.62, cy - r * 0.28)], 2.2, dark)
    disc(cx, cy + r * 0.38, r * 0.17, LIP_RED)
    draw_heart(cx + r * 0.72, cy - r * 0.62, r * 0.55, HEART_RED)


def draw_emoji_laugh(cx, cy, r):
    """Face with tears of joy: closed happy eyes, open smile, blue tears."""
    disc(cx, cy, r, YELLOW)
    dark = (60, 45, 20)
    polyline([(cx - r * 0.62, cy - r * 0.22), (cx - r * 0.42, cy - r * 0.42), (cx - r * 0.22, cy - r * 0.22)], 2.2, dark)
    polyline([(cx + r * 0.22, cy - r * 0.22), (cx + r * 0.42, cy - r * 0.42), (cx + r * 0.62, cy - r * 0.22)], 2.2, dark)
    mouth = arc_points(cx, cy + r * 0.05, r * 0.48, 15, 165, 12)
    fill_poly(mouth + [(cx + r * 0.48 * math.cos(math.radians(15)), cy + r * 0.05)], (90, 50, 30))
    disc(cx - r * 0.98, cy + r * 0.18, r * 0.20, TEAR_BLUE)
    disc(cx + r * 0.98, cy + r * 0.18, r * 0.20, TEAR_BLUE)


# ------------------------------------------------------------------- icons
def draw_check(x, y, s, col):
    polyline([(x, y + s * 0.55), (x + s * 0.35, y + s * 0.9), (x + s, y)], 2.4, col)


def draw_ticks(x, y):
    draw_check(x, y, 11, TICK_BLUE)
    draw_check(x + 8, y, 11, TICK_BLUE)


def draw_signal_bars(x, y, col):
    for i, h in enumerate((7, 11, 15, 19)):
        fill_rect(x + i * 7, y + 19 - h, x + i * 7 + 5, y + 19, col)


def draw_wifi(cx, cy, col):
    for r in (7, 12, 17):
        polyline(arc_points(cx, cy + 5, r, 205, 335, 8), 2.4, col)
    disc(cx, cy + 4, 2.2, col)


def draw_battery(x, y, pct, col):
    rect_outline(x, y, x + 30, y + 15, 2, col)
    fill_rect(x + 30, y + 5, x + 33, y + 10, col)
    inner = 26 * pct / 100.0
    if inner > 2:
        fill_rect(x + 2, y + 2, x + 2 + inner, y + 13, col)


def draw_avatar(cx, cy, r):
    disc(cx, cy, r, AVATAR_BG)
    disc(cx - r * 0.28, cy - r * 0.28, r * 0.24, WHITE)
    disc(cx + r * 0.30, cy - r * 0.22, r * 0.20, WHITE)
    polyline(arc_points(cx - r * 0.28, cy + r * 0.55, r * 0.38, 200, 340, 8), 5.5, WHITE)
    polyline(arc_points(cx + r * 0.30, cy + r * 0.60, r * 0.32, 200, 340, 8), 5.0, WHITE)


def draw_video_icon(x, y, col):
    rect_outline(x, y, x + 30, y + 22, 3, col)
    fill_poly([(x + 30, y + 6), (x + 42, y + 11), (x + 30, y + 16)], col)


def draw_phone_icon(cx, cy, col):
    polyline(arc_points(cx, cy, 13, 195, 345, 10), 4.5, col)
    disc(cx + 13 * math.cos(math.radians(195)), cy + 13 * math.sin(math.radians(195)), 4.2, col)
    disc(cx + 13 * math.cos(math.radians(345)), cy + 13 * math.sin(math.radians(345)), 4.2, col)


# ------------------------------------------------------------------ layout
TEXT_SIZE = 26
NAME_SIZE = 23
TIME_SIZE = 19
LINE_H = 35
PAD_V = 11
PAD_H = 16
BUBBLE_MAX_W = 800
CHAT_TOP = 128
CHAT_BOTTOM = 918
GAP = 9

# (kind, sender, name_color, text, time, emoji)
MESSAGES = [
    ("chip", None, None, "Hari ini", None, None),
    ("in", "Ayah", NAME_AYAH, "Besok arisan di rumah Tante Rina ya.", "20:41", None),
    ("in", "Ibu", NAME_IBU, "Siap, kuenya udah dibikin.", "20:43", None),
    ("out", None, None, "Sayang, nanti malam pakai baju merah yang kemarin aku beliin ya. Jangan lupa parfumnya", "21:46", "kiss"),
    ("deleted", None, None, "Anda menghapus pesan ini", "21:46", None),
    ("in", "Ayah", NAME_AYAH, "Baju merah yang mana, Nak?", "21:47", None),
    ("in", "Sari", NAME_SARI, "WKWKWKWK Udah aku screenshot", "21:47", "laugh"),
    ("out", None, None, "MAAF SALAH KIRIM!!!", "21:47", None),
    ("in", "Ayah", NAME_AYAH, "Yang kemarin dibeliin itu siapa?", "21:48", None),
]


def measure_bubble(kind, text, emoji):
    """Return (width, height) of a bubble for the given content."""
    if kind == "chip":
        return (text_width(text, 22) + 44, 36)
    if kind == "deleted":
        # icon + text + gap + timestamp, all on one line (no overlap)
        tw = 26 + text_width(text, 24) + 10 + text_width("21:46", TIME_SIZE)
        return (tw + 2 * PAD_H, PAD_V + 30 + PAD_V)
    lines = wrap_text(text, TEXT_SIZE, BUBBLE_MAX_W - 2 * PAD_H)
    time_w = text_width("21:48", TIME_SIZE) + 10
    extra = time_w + (38 if emoji else 0)
    widest = 0
    for i, ln in enumerate(lines):
        w = text_width(ln, TEXT_SIZE)
        if i == len(lines) - 1:
            w += extra
        widest = max(widest, w)
    height = PAD_V + len(lines) * LINE_H + PAD_V
    if kind == "in":
        height += NAME_SIZE + 4
    return (min(BUBBLE_MAX_W, widest + 2 * PAD_H), height)


def draw_bubble(kind, sender, name_col, text, time, emoji, y):
    w, h = measure_bubble(kind, text, emoji)
    if kind == "chip":
        x = (W - w) // 2
        round_rect(x, y, x + w, y + h, 18, CHIP_BG)
        tw = text_width(text, 22)
        draw_text(x + (w - tw) / 2, y + 8, text, 22, CHIP_TXT, weight=1.2)
        return h
    if kind == "deleted":
        x = W - 22 - w
        fill_poly([(x + 2, y + 4), (x + 2, y + 28), (x + 16, y + 4)], BUBBLE_DEL)
        round_rect(x, y, x + w, y + h, 14, BUBBLE_DEL)
        cx = x + PAD_H + 11
        cy = y + h / 2
        circle_outline(cx, cy, 10, 2.4, GRAY)
        line(cx - 7, cy + 7, cx + 7, cy - 7, 2.4, GRAY)
        text_top = y + PAD_V + 3
        draw_text(x + PAD_H + 26, text_top, text, 24, GRAY_TXT)
        tx = x + PAD_H + 26 + text_width(text, 24) + 10
        draw_text(tx, text_top + 24 - TIME_SIZE, time, TIME_SIZE, GRAY)
        return h

    incoming = kind == "in"
    x = 22 if incoming else W - 22 - w
    col = BUBBLE_IN if incoming else BUBBLE_OUT
    # tail
    if incoming:
        fill_poly([(x + 2, y + 4), (x + 2, y + 28), (x - 12, y + 4)], col)
    else:
        fill_poly([(x + w - 2, y + 4), (x + w - 2, y + 28), (x + w + 12, y + 4)], col)
    round_rect(x, y, x + w, y + h, 14, col)

    ty = y + PAD_V
    if incoming:
        draw_text(x + PAD_H, ty, sender, NAME_SIZE, name_col, weight=1.4)
        ty += NAME_SIZE + 4
    lines = wrap_text(text, TEXT_SIZE, BUBBLE_MAX_W - 2 * PAD_H)
    for i, ln in enumerate(lines):
        draw_text(x + PAD_H, ty, ln, TEXT_SIZE, INK)
        if i == len(lines) - 1:
            lw = text_width(ln, TEXT_SIZE)
            ex = x + PAD_H + lw
            ey = ty + TEXT_SIZE / 2
            if emoji == "kiss":
                draw_emoji_kiss(ex + 18, ey, 15)
                ex += 38
            elif emoji == "laugh":
                draw_emoji_laugh(ex + 18, ey, 15)
                ex += 38
            tw = text_width(time, TIME_SIZE)
            draw_text(ex + 8, ty + TEXT_SIZE - TIME_SIZE, time, TIME_SIZE, GRAY)
            if not incoming:
                draw_ticks(ex + 8 + tw + 6, ty + TEXT_SIZE - 13)
        ty += LINE_H
    return h


def draw_status_bar():
    fill_rect(0, 0, W, 40, STATUS_BG)
    draw_text(30, 8, "21:47", 26, WHITE, weight=1.4)
    draw_signal_bars(800, 11, WHITE)
    draw_wifi(858, 12, WHITE)
    draw_text(892, 10, "23%", 22, WHITE, weight=1.2)
    draw_battery(944, 13, 23, WHITE)


def draw_header():
    fill_rect(0, 40, W, 128, HEADER_BG)
    fill_rect(0, 128, W, 130, (0, 90, 80))
    # back chevron
    polyline([(40, 62), (26, 84), (40, 106)], 4.5, WHITE)
    draw_avatar(106, 84, 33)
    draw_text(156, 50, "Keluarga Besar", 32, WHITE, weight=1.3)
    draw_text(156, 98, "Ayah sedang mengetik...", 22, HEADER_SUB, weight=1.1)
    draw_video_icon(798, 73, WHITE)
    draw_phone_icon(886, 84, WHITE)
    for i in range(3):
        disc(956, 68 + i * 16, 3.6, WHITE)


def draw_chat_bg():
    fill_rect(0, CHAT_TOP, W, CHAT_BOTTOM, CHAT_BG)
    # faint wallpaper doodles (deterministic LCG, fixed seed)
    seed = 12345
    shapes = 0
    while shapes < 80:
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        rx = 12 + seed % 1000
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        ry = CHAT_TOP + 14 + seed % 760
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        kind = seed % 4
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        s = 7 + seed % 9
        if kind == 0:  # tiny star
            line(rx - s, ry, rx + s, ry, 2, DOODLE)
            line(rx, ry - s, rx, ry + s, 2, DOODLE)
        elif kind == 1:  # squiggle
            polyline([(rx - s, ry), (rx - s / 2, ry - s / 2), (rx + s / 2, ry + s / 2), (rx + s, ry)], 2, DOODLE)
        elif kind == 2:  # circle outline
            circle_outline(rx, ry, s / 2 + 3, 2, DOODLE)
        else:  # tiny heart outline
            pts = []
            for i in range(10):
                t = 2 * math.pi * i / 10
                hx = 16 * (math.sin(t) ** 3)
                hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
                pts.append((rx + hx * s / 30, ry - hy * s / 30))
            polyline(pts, 2, DOODLE, closed=True)
        shapes += 1


def draw_input_bar():
    fill_rect(0, CHAT_BOTTOM, W, H, CHAT_BG)
    round_rect(16, 928, 896, 996, 30, WHITE)
    # smiley
    circle_outline(54, 962, 15, 2.4, (150, 150, 150))
    disc(49, 957, 2.4, (150, 150, 150))
    disc(59, 957, 2.4, (150, 150, 150))
    polyline(arc_points(54, 960, 8, 25, 155, 8), 2.4, (150, 150, 150))
    draw_text(84, 949, "Ketik pesan", 27, (160, 160, 160))
    # paperclip
    polyline([(788, 976), (786, 958), (791, 949), (800, 949), (806, 956), (804, 970), (796, 972), (792, 964)],
             2.4, (150, 150, 150))
    # camera
    rect_outline(824, 952, 854, 974, 2.4, (150, 150, 150))
    fill_rect(833, 948, 843, 953, (150, 150, 150))
    circle_outline(839, 963, 6, 2.4, (150, 150, 150))
    # mic button
    disc(956, 962, 34, MIC_GREEN)
    round_rect(950, 946, 962, 966, 6, WHITE)
    polyline(arc_points(956, 962, 11, 15, 165, 8), 2.6, WHITE)
    line(956, 973, 956, 980, 2.6, WHITE)
    line(948, 980, 964, 980, 2.6, WHITE)
    # Android home indicator
    round_rect(392, 1010, 632, 1018, 4, (158, 158, 158))


# --------------------------------------------------------------------- png
def downsample():
    out = bytearray(W * H * 3)
    for oy in range(H):
        sy = oy * 2
        r0 = sy * IW * 3
        r1 = (sy + 1) * IW * 3
        do = oy * W * 3
        for ox in range(W):
            sx = ox * 2 * 3
            o = do + ox * 3
            a = r0 + sx
            b = r1 + sx
            out[o] = (buf[a] + buf[a + 3] + buf[b] + buf[b + 3] + 2) // 4
            out[o + 1] = (buf[a + 1] + buf[a + 4] + buf[b + 1] + buf[b + 4] + 2) // 4
            out[o + 2] = (buf[a + 2] + buf[a + 5] + buf[b + 2] + buf[b + 5] + 2) // 4
    return out


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))
    comp = zlib.compress(raw, 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw_status_bar()
    draw_header()
    draw_chat_bg()
    y = 142
    for msg in MESSAGES:
        kind, sender, ncol, text, time, emoji = msg
        h = draw_bubble(kind, sender, ncol, text, time, emoji, y)
        y += h + GAP
    draw_input_bar()
    total = y - GAP
    print("chat content ends at y=%d (limit %d)" % (total, CHAT_BOTTOM))
    rgb = downsample()
    path = "/output/entry.png"
    size = write_png(path, rgb)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print("wrote %s  %d bytes  sha256=%s" % (path, size, digest))


if __name__ == "__main__":
    main()
