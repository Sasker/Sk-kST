"""Simulador: pasa una ruta por el MISMO motor Kotlin que lleva el Karoo (módulo karoo/core-sim).

Flujo: ruta (con o sin tiempos) → fixes [[t, lat, lon]] → paquete temporal de la biblioteca →
`core-sim` (Java) → eventos JSON por línea → salida legible.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .library import Library
from .model import Track
from .package import build_package
from .timing import relative_fixes

REPO = Path(__file__).resolve().parents[3]
KAROO_DIR = REPO / "karoo"
SIM_LIB = KAROO_DIR / "core-sim" / "build" / "install" / "core-sim" / "lib"
MAIN_CLASS = "io.github.sasker.skkst.sim.MainKt"


class SimError(RuntimeError):
    pass


def java_exe() -> str:
    home = os.environ.get("JAVA_HOME")
    if home:
        exe = Path(home) / "bin" / ("java.exe" if os.name == "nt" else "java")
        if exe.exists():
            return str(exe)
    found = shutil.which("java")
    if not found:
        raise SimError("No se encuentra Java: define JAVA_HOME (docs/DESARROLLO.md, sección 10)")
    return found


def ensure_runner(rebuild: bool = False, log=print) -> Path:
    """Compila core-sim si no está (o si se pide). Devuelve la carpeta con los jar."""
    if rebuild or not any(SIM_LIB.glob("core.jar")):
        gradlew = KAROO_DIR / ("gradlew.bat" if os.name == "nt" else "gradlew")
        log("Compilando el motor del Karoo para el simulador (solo la primera vez, ~30 s)…")
        res = subprocess.run([str(gradlew), ":core-sim:installDist", "-q"], cwd=KAROO_DIR,
                             capture_output=True, text=True)
        if res.returncode != 0:
            raise SimError("Falló la compilación de core-sim:\n" + (res.stderr or res.stdout)[-2000:])
    return SIM_LIB


@dataclass
class SimResult:
    events: list[dict] = field(default_factory=list)

    def of(self, kind: str) -> list[dict]:
        return [e for e in self.events if e["type"] == kind]

    @property
    def stats(self) -> dict:
        s = self.of("stats")
        return s[-1] if s else {}


def run(library: Library, track: Track, every_s: float = 10.0, reference: str = "pr", log=print) -> SimResult:
    """`reference`: "pr" o "average" (Media 6) para la proyección y el fantasma."""
    if not track.has_time:
        raise SimError("La traza necesita tiempos (las rutas planificadas se cronometran con --speed)")
    lib_dir = ensure_runner(log=log)
    with tempfile.TemporaryDirectory(prefix="skkst-sim-") as tmp:
        tmp_p = Path(tmp)
        build_package(library, tmp_p / "package")
        (tmp_p / "fixes.json").write_text(json.dumps(relative_fixes(track)), encoding="utf-8")
        cmd = [java_exe(), "-cp", str(lib_dir / "*"), MAIN_CLASS,
               "--package", str(tmp_p / "package"), "--fixes", str(tmp_p / "fixes.json"),
               "--every", str(every_s), "--t0", str(track.points[0].time.timestamp()),
               "--reference", "average" if reference == "average" else "pr"]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise SimError("El motor falló:\n" + res.stderr[-2000:])
    return SimResult([json.loads(line) for line in res.stdout.splitlines() if line.strip()])


# --- presentación ---------------------------------------------------------------------------

REASONS = {
    "off_course": "se salió del trazado",
    "missed_checkpoint": "se saltó un checkpoint",
    "ride_stopped": "la actividad terminó a mitad",
    "timeout": "tiempo máximo superado",
}


def fmt_t(s: float) -> str:
    s = int(round(s))
    h, rem = divmod(abs(s), 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def fmt_delta(s: float) -> str:
    r = round(s)
    return ("-" if r < 0 else "+" if r > 0 else "") + fmt_t(abs(r))


def fmt_km(m: float) -> str:
    return f"{m / 1000:.2f}".replace(".", ",") + " km"


def render(result: SimResult, idle_every_s: float = 300.0, out=sys.stdout) -> None:
    last_idle_t = -1e9
    last_next = None
    for e in result.events:
        t, kind = e.get("t", 0.0), e["type"]
        if kind == "idle":
            nxt = e.get("next")
            if nxt != last_next or t - last_idle_t >= idle_every_s:
                where = f"próximo «{nxt}» a {fmt_km(e['next_dist'])}" if nxt else "sin segmentos cerca"
                print(f"{fmt_t(t):>8}  · {where}", file=out)
                last_idle_t, last_next = t, nxt
        elif kind == "started":
            print(f"{fmt_t(e['start']):>8}  ▶ Empieza «{e['segment']}»", file=out)
            last_next = None
        elif kind == "live":
            parts = [f"{fmt_t(e['elapsed'])}", f"{fmt_km(e['progress'])} / {fmt_km(e['length'])}",
                     f"quedan {fmt_km(e['remaining'])}"]
            if "delta" in e:
                parts.append(f"Δ PR {fmt_delta(e['delta'])}")
                if "delta_average" in e:
                    parts.append(f"Δ Media6 {fmt_delta(e['delta_average'])}")
                parts.append(f"proyección {fmt_t(e['projected'])}")
            else:
                parts.append("sin PR")
            if e.get("off_course"):
                parts.append("⚠ fuera del trazado")
            print(f"{fmt_t(t):>8}    «{e['segment']}» " + " · ".join(parts), file=out)
        elif kind == "completed":
            pr = ""
            if e["new_pr"]:
                pr = f" · ¡NUEVO PR! (antes {fmt_t(e['previous_pr'])})" if "previous_pr" in e else " · primer tiempo (PR)"
            elif "previous_pr" in e:
                pr = f" · PR {fmt_t(e['previous_pr'])} ({fmt_delta(e['elapsed'] - e['previous_pr'])})"
            if "previous_average" in e:
                pr += f" · Media6 era {fmt_t(e['previous_average'])} ({fmt_delta(e['elapsed'] - e['previous_average'])})"
            pr += f" → ahora {fmt_t(e['average'])} ({e['average_count']})"
            print(f"{fmt_t(t):>8}  ✔ Completado «{e['segment']}» en {fmt_t(e['elapsed'])}{pr}", file=out)
        elif kind == "aborted":
            why = REASONS.get(e["reason"], e["reason"])
            print(f"{fmt_t(t):>8}  ✖ Anulado «{e['segment']}» tras {fmt_t(e['elapsed'])}: {why}", file=out)

    s = result.stats
    done, aborted = len(result.of("completed")), len(result.of("aborted"))
    print(f"\nResultado: {done} completados, {aborted} anulados", file=out)
    if s:
        print(f"Coste del motor: {s['fixes']} posiciones · {s['cell_changes']} cambios de celda · "
              f"{s['disk_reads']} lecturas de disco · {s['proximity_checks']} comprobaciones de proximidad · "
              f"{s['tracker_steps']} pasos de seguimiento", file=out)
        if s["fixes"]:
            print(f"                 ({s['proximity_checks'] / s['fixes']:.1%} de las posiciones "
                  f"comprueban proximidad; {s['segments_in_package']} segmentos en el paquete)", file=out)
