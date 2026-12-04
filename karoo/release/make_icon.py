"""Icono de Sk-kST: un perfil de subida suave (verde «−2» de la paleta turbo de Barberfish) que llena casi
todo el icono, sobre fondo blanco, con la bandera de meta a cuadros al final de la subida.

Una sola geometría (viewport 24×24, como el vector de Android) para:
  - skkst.png (256 px): icono del manifiesto de actualizaciones, y skkst.ico para el ejecutable del PC;
  - app/src/main/res/drawable/ic_skkst.xml: icono de la app y de la extensión en el Karoo;
  - app/src/main/res/drawable/ic_kst_alert.xml: silueta blanca para los avisos en ruta.

Sin dependencias: rasteriza los polígonos con 4×4 submuestras por píxel y escribe el PNG a mano.

    python karoo/release/make_icon.py            # genera skkst.png e ic_skkst.xml
    python karoo/release/make_icon.py --preview  # solo propuestas en la carpeta temporal
"""

import math
import struct
import sys
import zlib
from pathlib import Path

GREEN = "#30F0A9"  # banda −2 de la paleta turbo (la de los perfiles y el Karoo)
GREEN_ON_WHITE = "#25C187"  # la misma banda en la versión de Barberfish para fondo blanco
WHITE, BLACK, BORDER = "#FFFFFF", "#111111", "#DADDE2"
RADIUS = 4.8  # esquinas del fondo


def catmull_rom(points, steps=12):
    """Curva suave que pasa por los puntos (para el perfil de la subida)."""
    out = []
    pts = [points[0], *points, points[-1]]
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in (0, 1)))
    out.append(points[-1])
    return out


# Perfil: sube de izquierda a derecha con un respiro a mitad, sin pendientes exageradas.
PROFILE = [(1.2, 18.6), (4.5, 16.4), (7.5, 16.2), (11.0, 13.4), (14.5, 11.3), (18.0, 9.4), (21.0, 8.6), (22.8, 8.5)]
POLE_X = 21.0  # mástil al final de la subida


def terrain_y(x):
    curve = catmull_rom(PROFILE)
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)
    return curve[-1][1]


def shapes(green):
    """Lista de (color, polígono) en orden de dibujo."""
    out = []
    mountain = catmull_rom(PROFILE) + [(22.8, 22.8), (1.2, 22.8)]
    out.append((green, mountain))
    # Mástil de la bandera, clavado en la cima.
    base = terrain_y(POLE_X) + 0.3
    top = 1.7
    out.append((BLACK, [(POLE_X - 0.35, top), (POLE_X + 0.35, top), (POLE_X + 0.35, base), (POLE_X - 0.35, base)]))
    # Bandera de meta a cuadros (4×3), ondeando hacia atrás sobre la subida.
    cols, rows, w, h = 4, 3, 1.15, 1.15
    x_right = POLE_X - 0.35
    for r in range(rows):
        for c in range(cols):
            x1 = x_right - c * w
            x0 = x1 - w
            y0 = top + r * h
            out.append((BLACK if (r + c) % 2 == 0 else WHITE, [(x0, y0), (x1, y0), (x1, y0 + h), (x0, y0 + h)]))
    # Contorno fino de la bandera, para que los cuadros blancos no se pierdan en el fondo blanco.
    x0, y0, x1, y1 = x_right - cols * w, top, x_right, top + rows * h
    t = 0.18
    for poly in ([(x0, y0), (x1, y0), (x1, y0 + t), (x0, y0 + t)], [(x0, y1 - t), (x1, y1 - t), (x1, y1), (x0, y1)],
                 [(x0, y0), (x0 + t, y0), (x0 + t, y1), (x0, y1)]):
        out.append((BLACK, poly))
    return out


# --- PNG ---------------------------------------------------------------------------------------
def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _inside(poly, x, y):
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _in_round_rect(x, y, r=RADIUS, size=24.0):
    cx, cy = min(max(x, r), size - r), min(max(y, r), size - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def render_png(green, size=256, ss=4) -> bytes:
    k = 24.0 / size
    shp = [(_rgb(c), p, (min(x for x, _ in p), max(x for x, _ in p), min(y for _, y in p), max(y for _, y in p)))
           for c, p in shapes(green)]
    border = _rgb(BORDER)
    rows = []
    for j in range(size):
        row = bytearray([0])
        for i in range(size):
            acc = [0, 0, 0, 0]
            for sj in range(ss):
                for si in range(ss):
                    x, y = (i + (si + 0.5) / ss) * k, (j + (sj + 0.5) / ss) * k
                    if not _in_round_rect(x, y):
                        continue
                    col = border if not _in_round_rect(x, y, RADIUS - 0.25, 24.0) or not (0.25 <= x <= 23.75 and 0.25 <= y <= 23.75) else _rgb(WHITE)
                    for c, poly, (bx0, bx1, by0, by1) in shp:
                        if bx0 <= x <= bx1 and by0 <= y <= by1 and _inside(poly, x, y):
                            col = c
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 255
            n = ss * ss
            a = acc[3] / n
            row += bytes([round(acc[0] / n * 255 / a) if a else 0, round(acc[1] / n * 255 / a) if a else 0,
                          round(acc[2] / n * 255 / a) if a else 0, round(a)])
        rows.append(bytes(row))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


# --- vector de Android -----------------------------------------------------------------------
def vector_xml(green) -> str:
    def path(color, poly):
        d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in poly) + " Z"
        return f'    <path\n        android:fillColor="#FF{color[1:].upper()}"\n        android:pathData="{d}" />\n'

    r = RADIUS
    bg = (f"M{r},0 L{24 - r},0 A{r},{r} 0 0,1 24,{r} L24,{24 - r} A{r},{r} 0 0,1 {24 - r},24 "
          f"L{r},24 A{r},{r} 0 0,1 0,{24 - r} L0,{r} A{r},{r} 0 0,1 {r},0 Z")
    body = (f'    <path\n        android:fillColor="#FFFFFFFF"\n        android:strokeColor="#FF{BORDER[1:]}"\n'
            f'        android:strokeWidth="0.4"\n        android:pathData="{bg}" />\n')
    body += "".join(path(c, p) for c, p in shapes(green))
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!-- Generado por karoo/release/make_icon.py (no editar a mano): perfil de subida en el verde −2 de la\n'
            '     paleta turbo y bandera de meta a cuadros al final, sobre fondo blanco. -->\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:width="24dp"\n    android:height="24dp"\n'
            '    android:viewportWidth="24"\n    android:viewportHeight="24">\n' + body + "</vector>\n")


def alert_vector_xml(green) -> str:
    """Icono de los avisos en ruta: sin fondo y todo en blanco (van sobre fondos de color). La bandera
    se reconoce por sus cuadros negros (los blancos quedan transparentes)."""
    body = ""
    for c, poly in shapes(green):
        if c == WHITE:
            continue
        d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in poly) + " Z"
        body += f'    <path\n        android:fillColor="#FFFFFFFF"\n        android:pathData="{d}" />\n'
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!-- Generado por karoo/release/make_icon.py (no editar a mano): silueta del icono para los avisos en ruta. -->\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:width="24dp"\n    android:height="24dp"\n'
            '    android:viewportWidth="24"\n    android:viewportHeight="24">\n' + body + "</vector>\n")



if __name__ == "__main__":
    here = Path(__file__).parent
    if "--preview" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--preview") + 1]) if len(sys.argv) > sys.argv.index("--preview") + 1 else here
        out.mkdir(parents=True, exist_ok=True)
        for name, g in (("A_30F0A9", GREEN), ("B_25C187", GREEN_ON_WHITE)):
            for size in (256, 48):
                p = out / f"icono_{name}_{size}.png"
                p.write_bytes(render_png(g, size))
                print(p)
        sys.exit(0)
    color = GREEN if "--light" in sys.argv else GREEN_ON_WHITE  # elegido: el verde −2 para fondo blanco
    png = render_png(color)
    (here / "skkst.png").write_bytes(png)
    # Icono de Windows para el ejecutable del PC: un .ico con el PNG de 256 px dentro (válido desde Vista).
    ico = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22) + png
    (here / "skkst.ico").write_bytes(ico)
    (here.parent / "app/src/main/res/drawable/ic_skkst.xml").write_text(vector_xml(color), encoding="utf-8")
    (here.parent / "app/src/main/res/drawable/ic_kst_alert.xml").write_text(alert_vector_xml(color), encoding="utf-8")
    print("skkst.png e ic_skkst.xml generados con", color)
