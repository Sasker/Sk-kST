"""Genera skkst.png (icono para el manifiesto de actualizaciones) a partir de las formas de
app/src/main/res/drawable/ic_skkst.xml, sin dependencias: rasteriza los polígonos con 4×4
submuestras por píxel y escribe el PNG a mano.

    python karoo/release/make_icon.py
"""

import struct
import zlib
from pathlib import Path

SIZE = 256
SS = 4  # submuestras por eje
BG = (0x1C, 0x1F, 0x25)
SHAPES = [  # (color, polígono en el viewport 24×24 del vector)
    ((0xE8, 0x54, 0x2F), [(2, 20), (8, 12), (12, 15), (18, 6), (22, 10), (22, 20)]),
    ((0xFF, 0xFF, 0xFF), [(17, 2), (17, 7), (18, 7), (18, 4.6), (21.5, 3.3)]),
]
MARGIN = 0.12 * SIZE
RADIUS = 0.2 * SIZE


def inside(poly, x, y):
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def in_round_rect(x, y):
    r = RADIUS
    cx = min(max(x, r), SIZE - r)
    cy = min(max(y, r), SIZE - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def render() -> bytes:
    scale = (SIZE - 2 * MARGIN) / 24
    shapes = [(col, [(MARGIN + px * scale, MARGIN + py * scale) for px, py in poly]) for col, poly in SHAPES]
    rows = []
    for j in range(SIZE):
        row = bytearray([0])  # filtro PNG "none"
        for i in range(SIZE):
            acc = [0, 0, 0, 0]
            for sj in range(SS):
                for si in range(SS):
                    x, y = i + (si + 0.5) / SS, j + (sj + 0.5) / SS
                    if not in_round_rect(x, y):
                        continue
                    col = BG
                    for c, poly in shapes:
                        if inside(poly, x, y):
                            col = c
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 255
            n = SS * SS
            a = acc[3] / n
            row += bytes([round(acc[0] / n * 255 / a) if a else 0, round(acc[1] / n * 255 / a) if a else 0,
                          round(acc[2] / n * 255 / a) if a else 0, round(a)])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    out = Path(__file__).with_name("skkst.png")
    out.write_bytes(render())
    print(f"{out} ({out.stat().st_size} bytes)")
