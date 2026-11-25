"""Intercambio con el Karoo por cable (adb) mientras no exista la sincronización WiFi (fase 4).

    PC → Karoo   paquete de segmentos y récords   /sdcard/Android/data/<app>/files/package/
    Karoo → PC   pasadas registradas en ruta      /sdcard/Android/data/<app>/files/efforts/*.json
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

from .library import ApplyResult, Library
from .matcher import Effort
from .package import build_package

APP_ID = "io.github.sasker.skkst"
REMOTE_ROOT = f"/sdcard/Android/data/{APP_ID}/files"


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


def push(library: Library) -> PushResult:
    """Genera el paquete y lo copia al Karoo de forma atómica (carpeta nueva + renombrado)."""
    serial = device()
    if not _installed():
        raise KarooError("La extensión Sk-kST no está instalada en el Karoo")
    with tempfile.TemporaryDirectory(prefix="skkst-push-") as tmp:
        pkg = Path(tmp) / "package"
        index = build_package(library, pkg)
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
