"""Modelo común de trazas, independiente del formato de origen (GPX, FIT, TCX)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import geo


@dataclass(frozen=True, slots=True)
class TrackPoint:
    lat: float
    lon: float
    ele: float | None = None
    time: datetime | None = None  # siempre timezone-aware (UTC)
    hr: float | None = None  # pulsaciones por minuto, si el fichero las trae


@dataclass
class Track:
    name: str
    source: str
    points: list[TrackPoint]
    sport: str | None = None  # el que declara el fichero, tal cual («Biking», «cycling/generic»…)
    # Muestras sin posición (hora, pulso): actividades sin GPS (pesas, rodillo) o el rato sin señal.
    bare: list[tuple[datetime, float | None]] = field(default_factory=list, repr=False)
    _dist: list[float] | None = field(default=None, repr=False, compare=False)

    @property
    def has_time(self) -> bool:
        return bool(self.points) and all(p.time is not None for p in self.points)

    @property
    def has_ele(self) -> bool:
        return any(p.ele is not None for p in self.points)

    def distances(self) -> list[float]:
        """Distancia acumulada (m) en cada punto."""
        if self._dist is None:
            self._dist = geo.cumulative_distances([(p.lat, p.lon) for p in self.points])
        return self._dist

    @property
    def length_m(self) -> float:
        d = self.distances()
        return d[-1] if d else 0.0
