"""Graphics and sound: the shared rules, plus the interpreter's screen.

Both backends draw with exactly these integer algorithms (the C runtime in
runtime/fairbear_graphics.h mirrors this file), so a picture drawn by the
interpreter is byte-for-byte the same as the native one. Tests compare them.

Coordinates: (0, 0) is the top-left corner, x goes right, y goes down.
"""

from __future__ import annotations

import math
import os
from typing import Dict, List, Optional

DEFAULT_WIDTH = 800
DEFAULT_HEIGHT = 600
MAX_SIZE = 4096
CLAMP = 100000            # coordinates further away than this are pinned (far off-screen anyway)

# name -> 0xRRGGBB. Spaces, underscores and capitals are ignored: "Sky Blue" == "skyblue".
COLORS: Dict[str, int] = {
    "black": 0x000000, "white": 0xFFFFFF, "red": 0xE53935, "green": 0x43A047, "blue": 0x1E88E5,
    "yellow": 0xFDD835, "orange": 0xFB8C00, "purple": 0x8E24AA, "pink": 0xF48FB1, "brown": 0x795548,
    "gray": 0x9E9E9E, "lightgray": 0xD0D0D0, "darkgray": 0x505050, "skyblue": 0x81D4FA,
    "darkblue": 0x0D2B6B, "navy": 0x0D2B6B, "lightblue": 0xB3E5FC, "darkgreen": 0x1B5E20,
    "lightgreen": 0xA5D6A7, "lime": 0xC6FF00, "cyan": 0x00BCD4, "teal": 0x00897B,
    "magenta": 0xD81B60, "gold": 0xFFC107, "silver": 0xC0C0C0, "beige": 0xF5E6C8,
    "cream": 0xFFF8E1, "tan": 0xD2B48C, "darkred": 0x8B0000, "violet": 0xB39DDB,
}
COLOR_ALIASES = {"grey": "gray", "lightgrey": "lightgray", "darkgrey": "darkgray"}

KEYS: List[str] = [chr(c) for c in range(ord("a"), ord("z") + 1)] + [str(d) for d in range(10)] + \
    ["left", "right", "up", "down", "space", "enter", "escape", "shift"]
KEY_INDEX = {k: i for i, k in enumerate(KEYS)}
KEY_ALIASES = {"return": "enter", "esc": "escape", "spacebar": "space", "arrowleft": "left",
               "arrowright": "right", "arrowup": "up", "arrowdown": "down"}

NOTE_STEPS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}

FONT = bytes.fromhex("000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000183c3c1818001800363600000000000036367f367f3636000c3e031e301f0c00006333180c6663001c361c6e3b336e000606030000000000180c0606060c1800060c1818180c060000663cff3c660000000c0c3f0c0c000000000000000c0c060000003f0000000000000000000c0c006030180c060301003e63737b6f673e000c0e0c0c0c0c3f001e33301c06333f001e33301c30331e00383c36337f3078003f031f3030331e001c06031f33331e003f3330180c0c0c001e33331e33331e001e33333e30180e00000c0c00000c0c00000c0c00000c0c06180c0603060c180000003f00003f0000060c1830180c06001e3330180c000c003e637b7b7b031e000c1e33333f3333003f66663e66663f003c66030303663c001f36666666361f007f46161e16467f007f46161e16060f003c66030373667c003333333f333333001e0c0c0c0c0c1e007830303033331e006766361e366667000f06060646667f0063777f7f6b63630063676f7b736363001c36636363361c003f66663e06060f001e3333333b1e38003f66663e366667001e33070e38331e003f2d0c0c0c0c1e003333333333333f0033333333331e0c006363636b7f7763006363361c1c3663003333331e0c0c1e007f6331184c667f001e06060606061e0003060c18306040001e18181818181e00081c36630000000000000000000000ff0c0c18000000000000001e303e336e000706063e66663b0000001e3303331e003830303e33336e0000001e333f031e001c36060f06060f0000006e33333e301f0706366e666667000c000e0c0c0c1e00300030303033331e070666361e3667000e0c0c0c0c0c1e000000337f7f6b630000001f333333330000001e3333331e0000003b66663e060f00006e33333e307800003b6e66060f0000003e031e301f00080c3e0c0c2c18000000333333336e0000003333331e0c000000636b7f7f3600000063361c36630000003333333e301f00003f190c263f00380c0c070c0c38001818180018181800070c0c380c0c07006e3b0000000000000000000000000000")   # 8x8 public-domain font (font8x8_basic), bit 0 = left


def normalize(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch not in " _-\t")


def color_value(text: str) -> Optional[int]:
    t = normalize(text)
    t = COLOR_ALIASES.get(t, t)
    if t in COLORS:
        return COLORS[t]
    if len(t) == 7 and t[0] == "#" and all(c in "0123456789abcdef" for c in t[1:]):
        return int(t[1:], 16)
    return None


def key_index(text: str) -> Optional[int]:
    t = normalize(text)
    t = KEY_ALIASES.get(t, t)
    return KEY_INDEX.get(t)


def note_frequency(text: str) -> Optional[float]:
    """"C4", "f#3", "Bb5" -> Hz (A4 = 440). Octave defaults to 4."""
    t = normalize(text)
    if not t or t[0] not in NOTE_STEPS:
        return None
    step = NOTE_STEPS[t[0]]
    i = 1
    if i < len(t) and t[i] in "#b":
        step += 1 if t[i] == "#" else -1
        i += 1
    octave = 4
    if i < len(t):
        if not t[i:].isdigit() or len(t[i:]) > 1:
            return None
        octave = int(t[i:])
    midi = (octave + 1) * 12 + step
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def px(d: float) -> int:
    """A coordinate or size as whole pixels: pinned to +-CLAMP, halves away from zero."""
    if d != d:
        return 0
    if d > CLAMP:
        d = CLAMP
    elif d < -CLAMP:
        d = -CLAMP
    fl = math.floor(abs(d))
    r = fl + (1 if abs(d) - fl >= 0.5 else 0)
    return int(-r if d < 0 else r)


def isqrt(n: int) -> int:
    return math.isqrt(n) if n > 0 else 0


def rgb_text(r: int, g: int, b: int) -> str:
    c = [max(0, min(255, v)) for v in (r, g, b)]
    return "#%02x%02x%02x" % tuple(c)


class Screen:
    """A width x height picture, 3 bytes (R, G, B) per pixel."""

    def __init__(self, width: int, height: int):
        self.w = width
        self.h = height
        self.buf = bytearray(width * height * 3)

    def span(self, y: int, x0: int, x1: int, c: bytes):
        """Fill pixels x0..x1 (inclusive) on row y."""
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= self.w:
            x1 = self.w - 1
        if x0 > x1:
            return
        i = (y * self.w + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = c * (x1 - x0 + 1)

    def background(self, c: bytes):
        self.buf[:] = c * (self.w * self.h)

    def rectangle(self, x: int, y: int, w: int, h: int, c: bytes):
        if w <= 0 or h <= 0:
            return
        for yy in range(max(y, 0), min(y + h, self.h)):
            self.span(yy, x, x + w - 1, c)

    def circle(self, cx: int, cy: int, r: int, c: bytes):
        if r < 0:
            return
        for dy in range(max(-r, -cy), min(r, self.h - 1 - cy) + 1):
            dx = isqrt(r * r - dy * dy)
            self.span(cy + dy, cx - dx, cx + dx, c)

    def plot(self, x: int, y: int, c: bytes):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i + 3] = c

    def line(self, x0: int, y0: int, x1: int, y1: int, c: bytes):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.plot(x0, y0, c)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def triangle(self, x0, y0, x1, y1, x2, y2, c: bytes):
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if area == 0:
            self.line(x0, y0, x1, y1, c)
            self.line(x1, y1, x2, y2, c)
            return
        if area < 0:                       # make the corners go the same way round
            x1, y1, x2, y2 = x2, y2, x1, y1
        top = max(min(y0, y1, y2), 0)
        bottom = min(max(y0, y1, y2), self.h - 1)
        left = max(min(x0, x1, x2), 0)
        right = min(max(x0, x1, x2), self.w - 1)
        for y in range(top, bottom + 1):
            first = -1
            last = -1
            for x in range(left, right + 1):
                if (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0) >= 0 and \
                        (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) >= 0 and \
                        (x0 - x2) * (y - y2) - (y0 - y2) * (x - x2) >= 0:
                    if first < 0:
                        first = x
                    last = x
                elif first >= 0:
                    break                  # a triangle row is one unbroken run
            if first >= 0:
                self.span(y, first, last, c)

    def write(self, text: str, x: int, y: int, size: int, c: bytes):
        scale = max(1, (size + 4) // 8)
        cx = x
        for ch in text:
            if ch == "\n":
                cx = x
                y += 10 * scale
                continue
            code = ord(ch)
            if code >= 128 or code < 32:
                code = ord("?")
            glyph = FONT[code * 8:code * 8 + 8]
            for row in range(8):
                bits = glyph[row]
                if not bits:
                    continue
                for col in range(8):
                    if bits >> col & 1:
                        self.rectangle(cx + col * scale, y + row * scale, scale, scale, c)
            cx += 8 * scale

    def ppm(self) -> bytes:
        return b"P6\n%d %d\n255\n" % (self.w, self.h) + bytes(self.buf)


def color_bytes(v: int) -> bytes:
    return bytes(((v >> 16) & 255, (v >> 8) & 255, v & 255))


class InputScript:
    """FAIRBEAR_INPUT: a file of '<frame> press <key>', '<frame> release <key>',
    '<frame> mouse <x> <y>', '<frame> down', '<frame> up' lines, for tests."""

    def __init__(self, path: Optional[str]):
        self.events = []
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    parts = line.split()
                    if len(parts) >= 2 and parts[0].isdigit():
                        self.events.append((int(parts[0]), parts[1:]))
