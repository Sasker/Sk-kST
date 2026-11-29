"""Intercambio con el Karoo por cable (adb) mientras no exista la sincronización WiFi (fase 4).

    PC → Karoo   paquete de segmentos y récords   /sdcard/Android/data/<app>/files/package/
    Karoo → PC   pasadas registradas en ruta      /sdcard/Android/data/<app>/files/efforts/*.json
    Karoo → PC   actividades grabadas (FIT)       /sdcard/FitFiles/*.fit   (solo lectura)

`sync` es el flujo recomendado: el PC es la fuente de verdad. Baja las salidas nuevas, calcula en el
PC pasadas, PR y Media 6, y envía un paquete forzado cuyos récords sustituyen a los del Karoo.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .activities import ActivityStore, ImportResult
from .library import ApplyResult, Library
from .matcher import Effort, iso
from .package import build_package

APP_STABLE = "io.github.sasker.skkst"
APP_DEV = "io.github.sasker.skkst.dev"  # variante de desarrollo (datos aparte en el Karoo)
APP_ID = APP_DEV if os.environ.get("SK_KST_KAROO") == "dev" else APP_STABLE
REMOTE_ROOT = f"/sdcard/Android/data/{APP_ID}/files"


def use_app(dev: bool) -> None:
    """Elige con qué variante de la extensión se habla: Sk-kST (por defecto) o Sk-kST Dev."""
    global APP_ID, REMOTE_ROOT
    APP_ID = APP_DEV if dev else APP_STABLE
    REMOTE_ROOT = f"/sdcard/Android/data/{APP_ID}/files"
REMOTE_FITS = "/sdcard/FitFiles"
SAME_PASS_S = 5.0  # una pasada del Karoo y una calculada en el PC son la misma si empiezan a ±5 s
SAME_TIME_S = 1.5  # y cuadran si sus tiempos difieren menos de esto


class KarooError(RuntimeError):
    pass


def adb_exe() -> str:
    found = shutil.which("adb")
    if found:
        return found
    home = os.environ.get("ANDROID_HOME")
    if home:
        exe = Path(home) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
        if exe.exists():
            return str(exe)
    raise KarooError("No se encuentra adb: revisa ANDROID_HOME y el PATH (MANUAL.md, sección 8)")


def _adb(*args: str, check: bool = True) -> str:
    res = subprocess.run([adb_exe(), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and res.returncode != 0:
        raise KarooError((res.stderr or res.stdout).strip() or f"adb {' '.join(args)} falló")
    return res.stdout


def device() -> str:
    """Número de serie del Karoo conectado (error claro si no hay ninguno o hay varios)."""
    lines = [l.split() for l in _adb("devices").splitlines()[1:] if l.strip()]
    ready = [l[0] for l in lines if len(l) > 1 and l[1] == "device"]
    if any(len(l) > 1 and l[1] == "unauthorized" for l in lines):
        raise KarooError("El Karoo pide autorizar la depuración USB: acepta el aviso en su pantalla")
    if not ready:
        raise KarooError("No hay ningún Karoo conectado (enciende la pantalla y revisa el cable)")
    if len(ready) > 1:
        raise KarooError(f"Hay varios dispositivos conectados: {', '.join(ready)}")
    return ready[0]


def _installed() -> bool:
    return APP_ID in _adb("shell", "pm", "list", "packages", APP_ID)


@dataclass
class PushResult:
    serial: str
    segment_count: int
    cells: int


def push(library: Library, authoritative: bool = False) -> PushResult:
    """Genera el paquete y lo copia al Karoo de forma atómica (carpeta nueva + renombrado).
    authoritative=True: el Karoo sustituirá sus récords por los del PC al empezar la próxima actividad."""
    serial = device()
    if not _installed():
        raise KarooError(f"La extensión {'Sk-kST Dev' if APP_ID == APP_DEV else 'Sk-kST'} no está instalada en el Karoo ({APP_ID})")
    with tempfile.TemporaryDirectory(prefix="skkst-push-") as tmp:
        pkg = Path(tmp) / "package"
        index = build_package(library, pkg, authoritative=authoritative)
        _adb("shell", "mkdir", "-p", REMOTE_ROOT)
        _adb("shell", "rm", "-rf", f"{REMOTE_ROOT}/package.new")
        _adb("push", str(pkg), f"{REMOTE_ROOT}/package.new")
        _adb("shell", f"rm -rf {REMOTE_ROOT}/package && mv {REMOTE_ROOT}/package.new {REMOTE_ROOT}/package")
    return PushResult(serial, index["segment_count"], len(index["cells"]))


@dataclass
class PullResult:
    files: int
    completed: int
    aborted: int
    applied: ApplyResult


def effort_from_json(data: dict) -> Effort:
    started = datetime.strptime(data["started_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    prof = data.get("time_profile")
    return Effort(
        segment_id=data["segment_id"],
        segment_version=data["segment_version"],
        started_at=started,
        status=data["status"],
        elapsed_s=data["elapsed_s"],
        abort_reason=data.get("abort_reason"),
        time_profile=prof["t"] if prof else None,
        profile_step_m=prof["step_m"] if prof else 25.0,
        source="karoo",
    )


def pull(library: Library, keep_on_device: bool = False) -> PullResult:
    """Recoge las pasadas del Karoo y las incorpora (PR y Media 6). Después las borra del Karoo."""
    device()
    listing = _adb("shell", f"ls {REMOTE_ROOT}/efforts 2>/dev/null", check=False).split()
    names = [n for n in listing if n.endswith(".json")]
    if not names:
        return PullResult(0, 0, 0, ApplyResult())
    with tempfile.TemporaryDirectory(prefix="skkst-pull-") as tmp:
        _adb("pull", f"{REMOTE_ROOT}/efforts", tmp)
        local = Path(tmp) / "efforts"
        efforts = [effort_from_json(json.loads((local / n).read_text(encoding="utf-8")))
                   for n in names if (local / n).exists()]
    by_id = {s["id"]: s for s in library.segments()}
    applied = library.apply_efforts(efforts, by_id)
    if not keep_on_device:
        # Solo se borra lo que se ha recogido (si entretanto llegó otra pasada, se queda).
        _adb("shell", "rm", *[f"{REMOTE_ROOT}/efforts/{n}" for n in names])
    done = sum(1 for e in efforts if e.status == "completed")
    return PullResult(len(efforts), done, len(efforts) - done, applied)


# --- sincronización completa ------------------------------------------------------------------
@dataclass
class EffortCheck:
    segment: str
    started_at: str
    karoo_s: float
    pc_s: float | None  # None: el PC no la encontró en ningún FIT (se añade la del Karoo)


@dataclass
class SyncResult:
    serial: str = ""
    fits_on_device: int = 0
    downloaded: int = 0
    imported: ImportResult | None = None
    checked: int = 0  # pasadas del Karoo comparadas con las calculadas en el PC
    differ: list[EffortCheck] = None  # type: ignore[assignment]
    only_karoo: list[EffortCheck] = None  # type: ignore[assignment]
    push: PushResult | None = None

    def __post_init__(self) -> None:
        self.differ = self.differ or []
        self.only_karoo = self.only_karoo or []


def riding() -> bool:
    out = _adb("shell", f"ls {REMOTE_ROOT}/riding 2>/dev/null", check=False)
    return "riding" in out


def test_windows() -> list[tuple[float, float]]:
    """Salidas en modo pruebas que apuntó la extensión (epoch inicio, fin)."""
    raw = _adb("shell", f"cat {REMOTE_ROOT}/test_rides.json 2>/dev/null", check=False).strip()
    try:
        rides = json.loads(raw) if raw else []
    except ValueError:
        return []
    out = []
    for r in rides:
        start = float(r.get("start", 0))
        out.append((start, float(r.get("end", start + 12 * 3600))))
    return out


def fit_listing() -> list[tuple[str, int, int]]:
    """FIT del Karoo: (nombre, tamaño, fecha de modificación epoch), del más antiguo al más nuevo."""
    out = _adb("shell", f"stat -c '%Y %s %n' {REMOTE_FITS}/*.fit 2>/dev/null", check=False)
    rows = []
    for line in out.splitlines():
        parts = line.strip().split(" ", 2)
        if len(parts) == 3 and parts[2].endswith(".fit"):
            rows.append((Path(parts[2]).name, int(parts[1]), int(parts[0])))
    return sorted(rows, key=lambda r: r[2])


def sync(library: Library, res: ImportResult | None = None, push_after: bool = True) -> SyncResult:
    """Baja las salidas nuevas del Karoo, las analiza en el PC y envía el paquete forzado.

    El orden importa: primero se baja y se calcula todo, y solo después se envía, para que el
    paquete forzado no borre ninguna pasada que el PC aún no tuviera."""
    out = SyncResult(serial=device())
    res = res or ImportResult()
    if not _installed():
        raise KarooError(f"La extensión {'Sk-kST Dev' if APP_ID == APP_DEV else 'Sk-kST'} no está instalada en el Karoo ({APP_ID})")
    if riding():
        raise KarooError("Hay una actividad en curso en el Karoo: termínala o descártala y vuelve a sincronizar")

    store = ActivityStore(library)
    listing = fit_listing()
    out.fits_on_device = len(listing)
    seen = store.karoo_seen()
    new = [(n, size, mt) for n, size, mt in listing if seen.get(n) != size]
    windows = test_windows()
    with tempfile.TemporaryDirectory(prefix="skkst-sync-") as tmp:
        local: list[Path] = []
        for k, (name, _size, _mt) in enumerate(new, start=1):
            res.current = f"Bajando del Karoo {k} de {len(new)}: {name}"
            res.files = len(new)
            res.done = 0
            dest = Path(tmp) / name
            _adb("pull", f"{REMOTE_FITS}/{name}", str(dest))
            local.append(dest)
        out.downloaded = len(local)
        # Del más antiguo al más nuevo: una reproducción siempre llega después que su original.
        store.import_files(local, res=res, test_windows=windows, detect_replays=True)
    store.mark_karoo_seen({n: size for n, size, _ in listing})
    out.imported = res

    _check_karoo_efforts(library, out, res)
    if push_after:
        res.current = "Enviando el paquete al Karoo…"
        out.push = push(library, authoritative=True)
    res.current = ""
    return out


def _check_karoo_efforts(library: Library, out: SyncResult, res: ImportResult) -> None:
    """Compara las pasadas que midió el Karoo en ruta con las calculadas en el PC desde los FIT.
    Las que el PC no encuentre (p. ej. si falta el FIT) se añaden tal cual, para no perderlas."""
    listing = _adb("shell", f"ls {REMOTE_ROOT}/efforts 2>/dev/null", check=False).split()
    names = [n for n in listing if n.endswith(".json")]
    if not names:
        return
    res.current = "Comparando con las pasadas medidas por el Karoo…"
    segs = {s["id"]: s for s in library.segments()}
    with tempfile.TemporaryDirectory(prefix="skkst-eff-") as tmp:
        _adb("pull", f"{REMOTE_ROOT}/efforts", tmp)
        local = Path(tmp) / "efforts"
        efforts = [effort_from_json(json.loads((local / n).read_text(encoding="utf-8")))
                   for n in names if (local / n).exists()]
    missing: list[Effort] = []
    for e in efforts:
        seg = segs.get(e.segment_id)
        if e.status != "completed" or seg is None or e.segment_version != seg["version"]:
            continue
        out.checked += 1
        start = e.started_at.timestamp()
        pc = next((p for p in library.passes(e.segment_id, e.segment_version)
                   if abs(_ts(p["achieved_at"]) - start) <= SAME_PASS_S), None)
        chk = EffortCheck(seg["name"], iso(e.started_at), round(e.elapsed_s, 1),
                          None if pc is None else round(pc["time_s"], 1))
        if pc is None:
            out.only_karoo.append(chk)
            missing.append(e)
        elif abs(pc["time_s"] - e.elapsed_s) > SAME_TIME_S:
            out.differ.append(chk)
    if missing:
        library.apply_efforts(missing, segs)
    # El PC ya las tiene todas (calculadas o añadidas): se quitan del Karoo.
    _adb("shell", "rm", *[f"{REMOTE_ROOT}/efforts/{n}" for n in names])


def _ts(s: str) -> float:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
