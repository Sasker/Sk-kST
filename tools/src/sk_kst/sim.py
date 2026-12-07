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

from .i18n import tr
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
        raise SimError(tr("No se encuentra Java: define JAVA_HOME (docs/DESARROLLO.md, sección 10)",
                          "Java not found: set JAVA_HOME (docs/DESARROLLO.md, section 10)"))
    return found


def ensure_runner(rebuild: bool = False, log=print) -> Path:
    """Compila core-sim si no está (o si se pide). Devuelve la carpeta con los jar."""
    if rebuild or not any(SIM_LIB.glob("core.jar")):
        gradlew = KAROO_DIR / ("gradlew.bat" if os.name == "nt" else "gradlew")
        log(tr("Compilando el motor del Karoo para el simulador (solo la primera vez, ~30 s)…",
               "Building the Karoo engine for the simulator (first time only, ~30 s)…"))
        res = subprocess.run([str(gradlew), ":core-sim:installDist", "-q"], cwd=KAROO_DIR,
                             capture_output=True, text=True)
        if res.returncode != 0:
            raise SimError(tr("Falló la compilación de core-sim:", "core-sim build failed:") + "\n" + (res.stderr or res.stdout)[-2000:])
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
        raise SimError(tr("La traza necesita tiempos (las rutas planificadas se cronometran con --speed)",
                       "The track needs times (planned routes are timed with --speed)"))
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
        raise SimError(tr("El motor falló:", "The engine failed:") + "\n" + res.stderr[-2000:])
    return SimResult([json.loads(line) for line in res.stdout.splitlines() if line.strip()])


# --- presentación ---------------------------------------------------------------------------

def reason(code: str) -> str:
    return {
        "off_course": tr("se salió del trazado", "left the course"),
        "missed_checkpoint": tr("se saltó un checkpoint", "missed a checkpoint"),
        "ride_stopped": tr("la actividad terminó a mitad", "the ride ended halfway"),
        "timeout": tr("tiempo máximo superado", "time limit exceeded"),
    }.get(code, code)


def fmt_t(s: float) -> str:
    s = int(round(s))
    h, rem = divmod(abs(s), 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def fmt_delta(s: float) -> str:
    r = round(s)
    return ("-" if r < 0 else "+" if r > 0 else "") + fmt_t(abs(r))


def fmt_km(m: float) -> str:
    return f"{m / 1000:.2f}".replace(".", tr(",", ".")) + " km"


def render(result: SimResult, idle_every_s: float = 300.0, out=sys.stdout) -> None:
    last_idle_t = -1e9
    last_next = None
    for e in result.events:
        t, kind = e.get("t", 0.0), e["type"]
        if kind == "idle":
            nxt = e.get("next")
            if nxt != last_next or t - last_idle_t >= idle_every_s:
                where = (tr(f"próximo «{nxt}» a {fmt_km(e['next_dist'])}", f"next “{nxt}” in {fmt_km(e['next_dist'])}")
                         if nxt else tr("sin segmentos cerca", "no segments nearby"))
                print(f"{fmt_t(t):>8}  · {where}", file=out)
                last_idle_t, last_next = t, nxt
        elif kind == "started":
            print(f"{fmt_t(e['start']):>8}  ▶ " + tr(f"Empieza «{e['segment']}»", f"Starts “{e['segment']}”"), file=out)
            last_next = None
        elif kind == "live":
            parts = [f"{fmt_t(e['elapsed'])}", f"{fmt_km(e['progress'])} / {fmt_km(e['length'])}",
                     tr(f"quedan {fmt_km(e['remaining'])}", f"{fmt_km(e['remaining'])} left")]
            if "delta" in e:
                parts.append(f"Δ PR {fmt_delta(e['delta'])}")
                if "delta_average" in e:
                    parts.append(tr("Δ Media6 ", "Δ AVG6 ") + fmt_delta(e['delta_average']))
                parts.append(tr("proyección ", "projection ") + fmt_t(e['projected']))
            else:
                parts.append(tr("sin PR", "no PR"))
            if e.get("off_course"):
                parts.append(tr("⚠ fuera del trazado", "⚠ off course"))
            print(f"{fmt_t(t):>8}    «{e['segment']}» " + " · ".join(parts), file=out)
        elif kind == "completed":
            pr = ""
            if e["new_pr"]:
                pr = (tr(f" · ¡NUEVO PR! (antes {fmt_t(e['previous_pr'])})", f" · NEW PR! (was {fmt_t(e['previous_pr'])})")
                      if "previous_pr" in e else tr(" · primer tiempo (PR)", " · first time (PR)"))
            elif "previous_pr" in e:
                pr = f" · PR {fmt_t(e['previous_pr'])} ({fmt_delta(e['elapsed'] - e['previous_pr'])})"
            if "previous_average" in e:
                pr += tr(" · Media6 era ", " · AVG6 was ") + f"{fmt_t(e['previous_average'])} ({fmt_delta(e['elapsed'] - e['previous_average'])})"
            pr += tr(" → ahora ", " → now ") + f"{fmt_t(e['average'])} ({e['average_count']})"
            print(f"{fmt_t(t):>8}  ✔ " + tr(f"Completado «{e['segment']}» en {fmt_t(e['elapsed'])}",
                                            f"Completed “{e['segment']}” in {fmt_t(e['elapsed'])}") + pr, file=out)
        elif kind == "split":
            label = f"P{e['index'] + 1}" + (f" {e['name']}" if e.get("name") else "")
            extra = f" · Δ PR {fmt_delta(e['delta'])}" if "delta" in e else ""
            print(f"{fmt_t(t):>8}  ◆ «{e['segment']}» {label}: {fmt_t(e['elapsed'])}" +
                  tr(f" (tramo {fmt_t(e['sector'])})", f" (sector {fmt_t(e['sector'])})") + extra, file=out)
        elif kind == "aborted":
            why = reason(e["reason"])
            print(f"{fmt_t(t):>8}  ✖ " + tr(f"Anulado «{e['segment']}» tras {fmt_t(e['elapsed'])}",
                                            f"Voided “{e['segment']}” after {fmt_t(e['elapsed'])}") + f": {why}", file=out)

    s = result.stats
    done, aborted = len(result.of("completed")), len(result.of("aborted"))
    print("\n" + tr(f"Resultado: {done} completados, {aborted} anulados", f"Result: {done} completed, {aborted} voided"), file=out)
    if s:
        print(tr(f"Coste del motor: {s['fixes']} posiciones · {s['cell_changes']} cambios de celda · "
                 f"{s['disk_reads']} lecturas de disco · {s['proximity_checks']} comprobaciones de proximidad · "
                 f"{s['tracker_steps']} pasos de seguimiento",
                 f"Engine cost: {s['fixes']} positions · {s['cell_changes']} cell changes · "
                 f"{s['disk_reads']} disk reads · {s['proximity_checks']} proximity checks · "
                 f"{s['tracker_steps']} tracking steps"), file=out)
        if s["fixes"]:
            pct = s['proximity_checks'] / s['fixes']
            print("                 " + tr(f"({pct:.1%} de las posiciones comprueban proximidad; "
                                           f"{s['segments_in_package']} segmentos en el paquete)",
                                           f"({pct:.1%} of positions check proximity; "
                                           f"{s['segments_in_package']} segments in the package)"), file=out)
