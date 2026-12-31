"""Intercambio con el Karoo, por cable (adb) o por WiFi (shared/format/SYNC.md).

    PC → Karoo   paquete de segmentos y récords   /sdcard/Android/data/<app>/files/package/
    Karoo → PC   pasadas registradas en ruta      /sdcard/Android/data/<app>/files/efforts/*.json
    Karoo → PC   actividades grabadas (FIT)       /sdcard/FitFiles/*.fit   (solo lectura)

`sync` es el flujo recomendado: el PC es la fuente de verdad. Baja las salidas nuevas, calcula en el
PC pasadas, PR y Media 6, y envía un paquete forzado cuyos récords sustituyen a los del Karoo.
El mismo `sync` funciona sobre un `Transport`: `AdbTransport` (cable) o `WifiTransport` (red local).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .activities import ActivityStore, ImportResult
from .i18n import tr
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
    raise KarooError(tr("No se encuentra adb (solo hace falta para el cable; por WiFi no): instala las «platform-tools» de Android y añádelas al PATH, o define ANDROID_HOME (docs/DESARROLLO.md)",
                         "adb not found (only needed for USB, not for WiFi): install the Android “platform-tools” and add them to PATH, or set ANDROID_HOME (docs/DESARROLLO.md)"))


def _adb(*args: str, check: bool = True) -> str:
    res = subprocess.run([adb_exe(), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and res.returncode != 0:
        raise KarooError((res.stderr or res.stdout).strip() or f"adb {' '.join(args)} " + tr("falló", "failed"))
    return res.stdout


def device() -> str:
    """Número de serie del Karoo conectado (error claro si no hay ninguno o hay varios)."""
    lines = [l.split() for l in _adb("devices").splitlines()[1:] if l.strip()]
    ready = [l[0] for l in lines if len(l) > 1 and l[1] == "device"]
    if any(len(l) > 1 and l[1] == "unauthorized" for l in lines):
        raise KarooError(tr("El Karoo pide autorizar la depuración USB: acepta el aviso en su pantalla", "The Karoo asks to authorise USB debugging: accept the prompt on its screen"))
    if not ready:
        raise KarooError(tr("No hay ningún Karoo conectado (enciende la pantalla y revisa el cable)", "No Karoo connected (turn the screen on and check the cable)"))
    if len(ready) > 1:
        raise KarooError(tr("Hay varios dispositivos conectados: ", "Several devices connected: ") + ", ".join(ready))
    return ready[0]


def _installed() -> bool:
    return APP_ID in _adb("shell", "pm", "list", "packages", APP_ID)


@dataclass
class PushResult:
    serial: str
    segment_count: int
    cells: int


def push(library: Library, authoritative: bool = False, transport: Transport | None = None) -> PushResult:
    """Genera el paquete y lo copia al Karoo de forma atómica (por cable o WiFi).
    authoritative=True: el Karoo sustituirá sus récords por los del PC al empezar la próxima actividad."""
    t = transport or AdbTransport()
    t.check_ready()
    with tempfile.TemporaryDirectory(prefix="skkst-push-") as tmp:
        pkg = Path(tmp) / "package"
        index = build_package(library, pkg, authoritative=authoritative)
        t.push_package(pkg)
    return PushResult(t.name, index["segment_count"], len(index["cells"]))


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
    discarded: list[EffortCheck] = None  # type: ignore[assignment]  # pasadas de salidas simuladas
    push: PushResult | None = None

    def __post_init__(self) -> None:
        self.differ = self.differ or []
        self.only_karoo = self.only_karoo or []
        self.discarded = self.discarded or []


def riding() -> bool:
    out = _adb("shell", f"ls {REMOTE_ROOT}/riding 2>/dev/null", check=False)
    return "riding" in out


def test_windows() -> list[tuple[float, float]]:
    """Salidas en modo pruebas que apuntó la extensión (epoch inicio, fin). Se miran las dos variantes: el FIT es
    el mismo aunque se sincronice con la estable una prueba hecha con la Dev."""
    rides = []
    for app in (APP_STABLE, APP_DEV):
        raw = _adb("shell", f"cat /sdcard/Android/data/{app}/files/test_rides.json 2>/dev/null", check=False).strip()
        try:
            rides += json.loads(raw) if raw else []
        except ValueError:
            continue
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


def sync(library: Library, res: ImportResult | None = None, push_after: bool = True,
         transport: Transport | None = None) -> SyncResult:
    """Baja las salidas nuevas del Karoo, las analiza en el PC y envía el paquete forzado.
    Por cable si hay un Karoo conectado; si no, por WiFi (ver `connect`).

    El orden importa: primero se baja y se calcula todo, y solo después se envía, para que el
    paquete forzado no borre ninguna pasada que el PC aún no tuviera."""
    res = res or ImportResult()
    t = transport or connect()
    t.check_ready()
    out = SyncResult(serial=t.name)
    if t.riding():
        raise KarooError(tr("Hay una actividad en curso en el Karoo: termínala o descártala y vuelve a sincronizar", "A ride is in progress on the Karoo: finish or discard it and sync again"))

    store = ActivityStore(library)
    listing = t.fit_listing()
    out.fits_on_device = len(listing)
    seen = store.karoo_seen()
    new = [(n, size, mt) for n, size, mt in listing if seen.get(n) != size]
    windows = t.test_windows()
    with tempfile.TemporaryDirectory(prefix="skkst-sync-") as tmp:
        local: list[Path] = []
        for k, (name, _size, _mt) in enumerate(new, start=1):
            res.current = tr(f"Bajando del Karoo ({t.kind}) {k} de {len(new)}: {name}", f"Downloading from the Karoo ({t.kind}) {k} of {len(new)}: {name}")
            res.files = len(new)
            res.done = 0
            dest = Path(tmp) / name
            t.download_fit(name, dest)
            local.append(dest)
        out.downloaded = len(local)
        # Del más antiguo al más nuevo: una reproducción siempre llega después que su original.
        store.import_files(local, res=res, test_windows=windows, detect_replays=True)
    store.mark_karoo_seen({n: size for n, size, _ in listing})
    out.imported = res

    _check_karoo_efforts(library, store, out, res, t)
    if push_after:
        res.current = tr("Enviando el paquete al Karoo…", "Sending the package to the Karoo…")
        out.push = push(library, authoritative=True, transport=t)
    res.current = ""
    return out


def _check_karoo_efforts(library: Library, store: ActivityStore, out: SyncResult, res: ImportResult, t: Transport) -> None:
    """Compara las pasadas que midió el Karoo en ruta con las calculadas en el PC desde los FIT.
    Las que el PC no encuentre (p. ej. si falta el FIT) se añaden tal cual, para no perderlas, salvo las
    de una salida simulada: la app estable no tiene modo pruebas y también cronometra las reproducciones."""
    names = t.effort_names()
    if not names:
        return
    res.current = tr("Comparando con las pasadas medidas por el Karoo…", "Comparing with the efforts measured by the Karoo…")
    segs = {s["id"]: s for s in library.segments()}
    efforts = [effort_from_json(d) for d in t.read_efforts(names).values()]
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
        if pc is None and store.is_simulated_effort(e):
            out.discarded.append(chk)
        elif pc is None:
            out.only_karoo.append(chk)
            missing.append(e)
        elif abs(pc["time_s"] - e.elapsed_s) > SAME_TIME_S:
            out.differ.append(chk)
    if missing:
        library.apply_efforts(missing, segs)
    # El PC ya las tiene todas (calculadas o añadidas): se quitan del Karoo.
    t.delete_efforts(names)


def _ts(s: str) -> float:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


# --- transportes ------------------------------------------------------------------------------
class Transport:
    """Cómo se habla con el Karoo. `sync` y `push` solo usan estos métodos."""

    kind = ""
    name = ""

    def check_ready(self) -> None: ...
    def riding(self) -> bool: ...
    def test_windows(self) -> list[tuple[float, float]]: ...
    def fit_listing(self) -> list[tuple[str, int, int]]: ...
    def download_fit(self, name: str, dest: Path) -> None: ...
    def effort_names(self) -> list[str]: ...
    def read_efforts(self, names: list[str]) -> dict[str, dict]: ...
    def delete_efforts(self, names: list[str]) -> None: ...
    def push_package(self, pkg_dir: Path) -> None: ...


class AdbTransport(Transport):
    """Por cable USB (adb)."""

    kind = "cable"

    def __init__(self) -> None:
        self.name = device()

    def check_ready(self) -> None:
        if not _installed():
            name = 'Sk-kST Dev' if APP_ID == APP_DEV else 'Sk-kST'
            raise KarooError(tr(f"La extensión {name} no está instalada en el Karoo ({APP_ID})",
                                f"The {name} extension is not installed on the Karoo ({APP_ID})"))

    def riding(self) -> bool:
        return riding()

    def test_windows(self):
        return test_windows()

    def fit_listing(self):
        return fit_listing()

    def download_fit(self, name, dest):
        _adb("pull", f"{REMOTE_FITS}/{name}", str(dest))

    def effort_names(self):
        listing = _adb("shell", f"ls {REMOTE_ROOT}/efforts 2>/dev/null", check=False).split()
        return [n for n in listing if n.endswith(".json")]

    def read_efforts(self, names):
        with tempfile.TemporaryDirectory(prefix="skkst-eff-") as tmp:
            _adb("pull", f"{REMOTE_ROOT}/efforts", tmp)
            local = Path(tmp) / "efforts"
            return {n: json.loads((local / n).read_text(encoding="utf-8")) for n in names if (local / n).exists()}

    def delete_efforts(self, names):
        if names:
            _adb("shell", "rm", *[f"{REMOTE_ROOT}/efforts/{n}" for n in names])

    def push_package(self, pkg_dir):
        _adb("shell", "mkdir", "-p", REMOTE_ROOT)
        _adb("shell", "rm", "-rf", f"{REMOTE_ROOT}/package.new")
        _adb("push", str(pkg_dir), f"{REMOTE_ROOT}/package.new")
        _adb("shell", f"rm -rf {REMOTE_ROOT}/package && mv {REMOTE_ROOT}/package.new {REMOTE_ROOT}/package")


# --- WiFi -------------------------------------------------------------------------------------
SERVICE_TYPE = "_skkst._tcp.local."
DEFAULT_PORT = 8767
DEV_PORT = 8768  # la variante Dev escucha en otro puerto para no chocar con la estable


def default_port() -> int:
    return DEV_PORT if APP_ID == APP_DEV else DEFAULT_PORT


def _settings_path() -> Path:
    env = os.environ.get("SK_KST_KAROO_FILE")
    return Path(env) if env else Path.home() / ".sk-kst" / "karoo.json"


def paired_devices() -> dict[str, dict]:
    """Karoo emparejados, por paquete de la app: {app: {host, port, token, name}}."""
    p = _settings_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("devices", {})
    except (OSError, ValueError):
        return {}


def _save_device(app: str, info: dict) -> None:
    p = _settings_path()
    devices = paired_devices()
    devices[app] = info
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"devices": devices}, indent=1), encoding="utf-8")
    tmp.replace(p)


def forget_device(app: str | None = None) -> None:
    p = _settings_path()
    devices = paired_devices()
    devices.pop(app or APP_ID, None)
    if p.exists():
        p.write_text(json.dumps({"devices": devices}, indent=1), encoding="utf-8")


def discover(timeout: float = 3.0, app: str | None = None) -> list[dict]:
    """Karoo con Sk-kST anunciados en la red local (mDNS). [{name, host, port, app}]."""
    try:
        from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
    except ImportError:  # pragma: no cover - dependencia del proyecto
        return []
    import time

    found: dict[str, dict] = {}

    class Listener(ServiceListener):
        def _add(self, zc, type_, name):
            info = zc.get_service_info(type_, name, timeout=1500)
            if not info:
                return
            props = {k.decode(): (v or b"").decode() for k, v in (info.properties or {}).items()}
            addrs = [a for a in info.parsed_addresses() if ":" not in a]  # IPv4
            if addrs:
                found[name] = {"name": name.split(".")[0], "host": addrs[0], "port": info.port,
                               "app": props.get("app", "")}

        add_service = update_service = _add

        def remove_service(self, zc, type_, name):
            found.pop(name, None)

    zc = Zeroconf()
    try:
        ServiceBrowser(zc, SERVICE_TYPE, Listener())
        time.sleep(timeout)
    finally:
        zc.close()
    want = app or APP_ID
    return [d for d in found.values() if not d["app"] or d["app"] == want]


class WifiTransport(Transport):
    """Por la red local, contra el servidor de la extensión (shared/format/SYNC.md)."""

    kind = "WiFi"

    def __init__(self, host: str, port: int, token: str | None = None, timeout: float = 15.0) -> None:
        self.host, self.port, self.token, self.timeout = host, port, token, timeout
        self.name = f"{host}:{port}"

    # HTTP --------------------------------------------------------------------------------------
    def _req(self, method: str, path: str, body: bytes | None = None, auth: bool = True) -> tuple[int, bytes]:
        req = urllib.request.Request(f"http://{self.host}:{self.port}/v1{path}", data=body, method=method)
        if auth and self.token:
            req.add_header("X-SkKst-Token", self.token)
        if body is not None:
            req.add_header("Content-Type", "application/octet-stream")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise KarooError(tr(f"No se puede hablar con el Karoo en {self.name} por WiFi ({e}). ¿Está encendido, "
                                "en la misma WiFi y sin actividad en curso?",
                                f"Cannot talk to the Karoo at {self.name} over WiFi ({e}). Is it on, "
                                "on the same WiFi and with no ride in progress?")) from e

    def _json(self, method: str, path: str, body: bytes | None = None, auth: bool = True):
        code, data = self._req(method, path, body, auth)
        try:
            doc = json.loads(data.decode("utf-8")) if data else None
        except ValueError:
            doc = None
        if code == 401:
            raise KarooError(tr("El Karoo no reconoce este PC: vuelve a emparejarlos (sk-kst karoo pair)", "The Karoo does not recognise this PC: pair them again (sk-kst karoo pair)"))
        if code >= 400:
            err = doc.get("error") if isinstance(doc, dict) else str(code)
            raise KarooError(tr(f"El Karoo respondió {code} ({err}) a {method} {path}", f"The Karoo answered {code} ({err}) to {method} {path}"))
        return doc

    def hello(self) -> dict:
        return self._json("GET", "/hello")  # con el token, si lo hay: así dice si este PC está emparejado

    # Transport ---------------------------------------------------------------------------------
    def check_ready(self) -> None:
        h = self.hello()
        if h.get("app") != APP_ID:
            raise KarooError(tr(f"En {self.name} responde {h.get('app')}, no {APP_ID} (¿variante Dev? usa --dev)",
                                f"{self.name} answers as {h.get('app')}, not {APP_ID} (Dev variant? use --dev)"))
        if not h.get("paired"):
            raise KarooError(tr("El Karoo no reconoce este PC: vuelve a emparejarlos (sk-kst karoo pair)", "The Karoo does not recognise this PC: pair them again (sk-kst karoo pair)"))
        self.name = f"{h.get('name', 'Karoo')} ({self.host}, WiFi)"

    def riding(self) -> bool:
        return bool(self._json("GET", "/status").get("riding"))

    def test_windows(self):
        out = []
        for r in self._json("GET", "/test-rides") or []:
            start = float(r.get("start", 0))
            out.append((start, float(r.get("end", start + 12 * 3600))))
        return out

    def fit_listing(self):
        code, data = self._req("GET", "/fits")
        if code == 403:
            raise KarooError(tr("El Karoo no deja leer sus actividades: en la app Sk-kST del Karoo pulsa «Permitir acceso "
                                "a los archivos» (o concédelo por cable: docs/DESARROLLO.md, sección 5)",
                                "The Karoo does not allow reading its activities: in the Sk-kST app on the Karoo press "
                                "“Allow file access” (or grant it over USB: docs/DESARROLLO.md, section 5)"))
        if code >= 400:
            raise KarooError(tr(f"El Karoo respondió {code} al pedir la lista de actividades", f"The Karoo answered {code} when asked for the activity list"))
        rows = [(f["name"], int(f["size"]), int(f["mtime"])) for f in json.loads(data.decode("utf-8"))]
        return sorted(rows, key=lambda r: r[2])

    def download_fit(self, name, dest):
        code, data = self._req("GET", f"/fits/{name}")
        if code != 200:
            raise KarooError(tr(f"No se pudo bajar {name} del Karoo ({code})", f"Could not download {name} from the Karoo ({code})"))
        Path(dest).write_bytes(data)

    def effort_names(self):
        return list(self._json("GET", "/efforts") or [])

    def read_efforts(self, names):
        return {n: self._json("GET", f"/efforts/{n}") for n in names}

    def delete_efforts(self, names):
        for n in names:
            self._json("DELETE", f"/efforts/{n}")

    def push_package(self, pkg_dir):
        import io

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(Path(pkg_dir).rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(pkg_dir).as_posix())
        self._json("PUT", "/package", buf.getvalue())


def pair(code: str, host: str | None = None, port: int | None = None) -> dict:
    """Empareja este PC con el Karoo (código de 6 dígitos que muestra la app Sk-kST del Karoo).
    Sin host, lo busca en la red. Guarda el token en ~/.sk-kst/karoo.json."""
    if host is None:
        found = discover()
        if not found:
            raise KarooError(tr("No encuentro el Karoo en la red: ¿está encendido, en la misma WiFi y sin actividad? "
                                "También puedes indicar su IP (la muestra la app Sk-kST del Karoo)",
                                "Cannot find the Karoo on the network: is it on, on the same WiFi and with no ride? "
                                "You can also give its IP (the Sk-kST app on the Karoo shows it)"))
        if len(found) > 1:
            raise KarooError(tr("Hay varios Karoo en la red: indica la IP del tuyo (", "Several Karoos on the network: give the IP of yours (") +
                             ", ".join(f"{d['name']} {d['host']}" for d in found) + ")")
        host, port = found[0]["host"], found[0]["port"]
    t = WifiTransport(host, port or default_port())
    h = t.hello()
    if h.get("app") != APP_ID:
        raise KarooError(tr(f"En {t.name} responde {h.get('app')}, no {APP_ID} (¿variante Dev? usa --dev)",
                            f"{t.name} answers as {h.get('app')}, not {APP_ID} (Dev variant? use --dev)"))
    body = json.dumps({"code": code.replace(" ", "").strip(), "pc": socket.gethostname()}).encode()
    code_, data = t._req("POST", "/pair", body, auth=False)
    if code_ == 403:
        raise KarooError(tr("Código incorrecto o caducado: pide uno nuevo en la app Sk-kST del Karoo", "Wrong or expired code: ask for a new one in the Sk-kST app on the Karoo"))
    if code_ == 429:
        raise KarooError(tr("Demasiados intentos: pide un código nuevo en la app Sk-kST del Karoo", "Too many attempts: ask for a new code in the Sk-kST app on the Karoo"))
    if code_ != 200:
        raise KarooError(tr(f"El Karoo respondió {code_} al emparejar", f"The Karoo answered {code_} when pairing"))
    info = {"host": t.host, "port": t.port, "token": json.loads(data)["token"], "name": h.get("name", "Karoo")}
    _save_device(APP_ID, info)
    return info


def wifi_transport(discover_timeout: float = 3.0) -> WifiTransport:
    """El Karoo emparejado por WiFi: en la última dirección conocida o, si cambió, buscándolo en la red."""
    info = paired_devices().get(APP_ID)
    if not info:
        raise KarooError(tr("No hay ningún Karoo conectado por cable ni emparejado por WiFi. Para la WiFi: en la app "
                            "Sk-kST del Karoo pulsa «Emparejar con un PC» y escribe el código en el PC (sk-kst karoo pair)",
                            "No Karoo connected over USB or paired over WiFi. For WiFi: in the Sk-kST app on the "
                            "Karoo press “Pair with a PC” and type the code on the PC (sk-kst karoo pair)"))
    t = WifiTransport(info["host"], info["port"], info["token"])
    try:
        t.hello()
        return t
    except KarooError:
        pass
    for d in discover(discover_timeout):
        t = WifiTransport(d["host"], d["port"], info["token"])
        try:
            t.hello()
        except KarooError:
            continue
        _save_device(APP_ID, {**info, "host": d["host"], "port": d["port"]})
        return t
    raise KarooError(tr("El Karoo emparejado no aparece en la WiFi: ¿está encendido, en la misma red y sin actividad "
                        "en curso? (o conéctalo por cable)",
                        "The paired Karoo does not show up on the WiFi: is it on, on the same network and with no ride "
                        "in progress? (or connect it over USB)"))


def connect(prefer: str | None = None) -> Transport:
    """Cable si hay un Karoo conectado por USB; si no, WiFi. `prefer`: "cable" o "wifi" para forzar uno."""
    if prefer == "wifi":
        return wifi_transport()
    try:
        return AdbTransport()
    except KarooError as cable_error:
        if prefer == "cable":
            raise
        try:
            return wifi_transport()
        except KarooError as wifi_error:
            raise KarooError(f"{wifi_error} (" + tr("por cable", "over USB") + f": {cable_error})") from wifi_error
