"""Escritor FIT mínimo para actividades de ciclismo (sin dependencias).

Genera ficheros que leen fitdecode, Garmin Connect, Strava y karoo-ride-replay: file_id, evento de
inicio, un `record` por punto (tiempo, posición, distancia, altitud, velocidad), evento de parada,
vuelta, sesión y actividad. Protocolo FIT 2.0, little endian, con CRC.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ..model import Track
from ..i18n import tr

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
_SEMI = 2**31 / 180.0

# Tipos base FIT: (código, formato struct, valor inválido)
ENUM = (0x00, "B", 0xFF)
UINT16 = (0x84, "H", 0xFFFF)
SINT32 = (0x85, "i", 0x7FFFFFFF)
UINT32 = (0x86, "I", 0xFFFFFFFF)
UINT32Z = (0x8C, "I", 0x00000000)

_CRC_TABLE = (0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
              0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400)


def fit_crc(data: bytes, crc: int = 0) -> int:
    for byte in data:
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[byte & 0xF]
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[(byte >> 4) & 0xF]
    return crc


@dataclass(frozen=True)
class _Msg:
    local: int
    global_num: int
    fields: tuple[tuple[int, tuple[int, str, int]], ...]  # (número de campo, tipo base)

    def definition(self) -> bytes:
        out = struct.pack("<BBBHB", 0x40 | self.local, 0, 0, self.global_num, len(self.fields))
        for num, (code, fmt, _) in self.fields:
            out += struct.pack("<BBB", num, struct.calcsize("<" + fmt), code)
        return out

    def data(self, values: dict[int, int | None]) -> bytes:
        out = struct.pack("<B", self.local)
        for num, (_, fmt, invalid) in self.fields:
            v = values.get(num)
            out += struct.pack("<" + fmt, invalid if v is None else v)
        return out


FILE_ID = _Msg(0, 0, ((0, ENUM), (1, UINT16), (2, UINT16), (3, UINT32Z), (4, UINT32)))
EVENT = _Msg(1, 21, ((253, UINT32), (0, ENUM), (1, ENUM)))
RECORD = _Msg(2, 20, ((253, UINT32), (0, SINT32), (1, SINT32), (5, UINT32), (2, UINT16), (78, UINT32),
                      (6, UINT16), (73, UINT32)))
LAP = _Msg(3, 19, ((253, UINT32), (2, UINT32), (7, UINT32), (8, UINT32), (9, UINT32), (0, ENUM), (1, ENUM)))
SESSION = _Msg(4, 18, ((253, UINT32), (2, UINT32), (7, UINT32), (8, UINT32), (9, UINT32), (5, ENUM), (6, ENUM),
                       (25, UINT16), (26, UINT16), (0, ENUM), (1, ENUM)))
ACTIVITY = _Msg(5, 34, ((253, UINT32), (0, UINT32), (1, UINT16), (2, ENUM), (3, ENUM), (4, ENUM), (5, UINT32)))


def _ts(t: datetime) -> int:
    return int((t - FIT_EPOCH).total_seconds())


def _alt(ele: float | None, scale: int) -> int | None:
    return None if ele is None else max(0, round((ele + 500.0) * scale))


def write_fit(track: Track, path: str | Path) -> Path:
    """Escribe una actividad FIT. La traza debe tener tiempo en todos los puntos."""
    if not track.has_time or len(track.points) < 2:
        raise ValueError(tr("La traza necesita tiempo en cada punto (usa retime() para rutas planificadas)",
                             "The track needs a time on every point (use retime() for planned routes)"))
    pts = track.points
    cum = track.distances()
    t_start, t_end = pts[0].time, pts[-1].time
    total_s = (t_end - t_start).total_seconds()

    body = bytearray()
    for msg in (FILE_ID, EVENT, RECORD, LAP, SESSION, ACTIVITY):
        body += msg.definition()
    # file_id: actividad (4), fabricante "development" (255), producto 0.
    body += FILE_ID.data({0: 4, 1: 255, 2: 0, 3: 1, 4: _ts(t_start)})
    body += EVENT.data({253: _ts(t_start), 0: 0, 1: 0})  # temporizador: start
    for i, (p, d) in enumerate(zip(pts, cum)):
        if i == 0:
            speed = 0.0
        else:
            dt = (p.time - pts[i - 1].time).total_seconds()
            speed = (d - cum[i - 1]) / dt if dt > 0 else 0.0
        body += RECORD.data({
            253: _ts(p.time),
            0: round(p.lat * _SEMI), 1: round(p.lon * _SEMI),
            5: round(d * 100),
            2: _alt(p.ele, 5), 78: _alt(p.ele, 5),
            6: min(0xFFFE, round(speed * 1000)), 73: round(speed * 1000),
        })
    body += EVENT.data({253: _ts(t_end), 0: 0, 1: 4})  # temporizador: stop_all
    ms, dist = round(total_s * 1000), round(cum[-1] * 100)
    body += LAP.data({253: _ts(t_end), 2: _ts(t_start), 7: ms, 8: ms, 9: dist, 0: 9, 1: 1})
    body += SESSION.data({253: _ts(t_end), 2: _ts(t_start), 7: ms, 8: ms, 9: dist, 5: 2, 6: 0,
                          25: 0, 26: 1, 0: 8, 1: 1})
    body += ACTIVITY.data({253: _ts(t_end), 0: ms, 1: 1, 2: 0, 3: 26, 4: 1, 5: _ts(t_end)})

    header = struct.pack("<BBHI4s", 14, 0x20, 2132, len(body), b".FIT")
    header += struct.pack("<H", fit_crc(header))
    data = header + bytes(body)
    data += struct.pack("<H", fit_crc(data))
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out


def track_summary(track: Track) -> str:
    total = int((track.points[-1].time - track.points[0].time).total_seconds())
    h, rem = divmod(total, 3600)
    dur = f"{h}:{rem // 60:02d}:{rem % 60:02d}" if h else f"{rem // 60}:{rem % 60:02d}"
    return f"{len(track.points)} " + tr("puntos", "points") + f" · {track.length_m / 1000:.2f} km · {dur}"
