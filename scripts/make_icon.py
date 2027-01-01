"""Draw app icons without extra dependencies."""

import struct
import zlib
from pathlib import Path

BG = (16, 24, 32, 255)
GOLD = (15, 125, 150, 255)
CREAM = (215, 226, 234, 255)
GREEN = (15, 125, 150, 255)
PLAY = (244, 251, 252, 255)


def draw(size: int) -> bytes:
    scale = size / 180
    img = [[(0, 0, 0, 0) for _ in range(size)] for _ in range(size)]

    def setp(x: int, y: int, color: tuple[int, int, int, int]) -> None:
        if 0 <= x < size and 0 <= y < size:
            img[y][x] = color

    def inside_round(x: int, y: int, radius: int) -> bool:
        if radius <= x < size - radius and 0 <= y < size:
            return True
        if radius <= y < size - radius and 0 <= x < size:
            return True
        corners = (
            (radius, radius),
            (size - 1 - radius, radius),
            (radius, size - 1 - radius),
            (size - 1 - radius, size - 1 - radius),
        )
        for cx, cy in corners:
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                return True
        return False

    def round_rect(x0: int, y0: int, w: int, h: int, radius: int, color: tuple[int, int, int, int]) -> None:
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                dx = 0
                if x < x0 + radius:
                    dx = x0 + radius - x
                elif x >= x0 + w - radius:
                    dx = x - (x0 + w - radius - 1)
                dy = 0
                if y < y0 + radius:
                    dy = y0 + radius - y
                elif y >= y0 + h - radius:
                    dy = y - (y0 + h - radius - 1)
                if dx * dx + dy * dy <= radius * radius:
                    setp(x, y, color)

    def line(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int], thick: int) -> None:
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            x = round(x0 + (x1 - x0) * i / steps)
            y = round(y0 + (y1 - y0) * i / steps)
            for dy in range(-thick, thick + 1):
                for dx in range(-thick, thick + 1):
                    if dx * dx + dy * dy <= thick * thick:
                        setp(x + dx, y + dy, color)

    def s(value: float) -> int:
        return int(round(value * scale))

    radius = max(8, s(40))
    for y in range(size):
        for x in range(size):
            if inside_round(x, y, radius):
                setp(x, y, BG)

    round_rect(s(32), s(40), s(116), s(78), max(4, s(16)), GOLD)
    for y in range(s(62), s(97)):
        t = (y - s(62)) / max(1, s(34))
        x0 = s(76)
        x1 = s(76) + int(s(30) * (1 - abs(2 * t - 1)))
        for x in range(x0, x1 + 1):
            setp(x, y, PLAY)
    round_rect(s(48), s(132), s(84), s(22), max(3, s(10)), CREAM)
    line(s(64), s(143), s(104), s(143), GREEN, max(2, s(3)))
    line(s(96), s(135), s(108), s(143), GREEN, max(2, s(3)))
    line(s(96), s(151), s(108), s(143), GREEN, max(2, s(3)))

    raw = bytearray()
    for row in img:
        raw.append(0)
        for red, green, blue, alpha in row:
            raw.extend((red, green, blue, alpha))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


icon_180 = draw(180)
Path("icon.png").write_bytes(icon_180)
Path("app/static/icon.png").write_bytes(icon_180)
Path("app/static/icon-192.png").write_bytes(draw(192))
Path("app/static/icon-512.png").write_bytes(draw(512))
print("icons written")
