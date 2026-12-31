"""Línea de comandos `sk-kst`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .io import base_name, iter_activity_files, read_track
from .history import scan_files, seed_reference
from .i18n import tr
from .library import Library, media6, now_iso
from .package import build_package
from .segments import SegmentError, SegmentOptions, build_segment, snap_to_track


def fmt_time(s: float) -> str:
    s = int(round(s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _latlon(text: str) -> tuple[float, float]:
    try:
        a, b = (float(v) for v in text.replace(" ", "").split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(tr("usa el formato LAT,LON (p. ej. 40.4168,-3.7038)", "use the LAT,LON format (e.g. 40.4168,-3.7038)")) from exc
    return a, b


# --- comandos -------------------------------------------------------------------------------

def cmd_inspect(args, lib: Library) -> int:
    t = read_track(args.file)
    print(f"{Path(t.source).name}: «{t.name}»")
    yes, no = tr("sí", "yes"), "no"
    print(tr("  puntos: ", "  points: ") + f"{len(t.points)}   " + tr("distancia: ", "distance: ") + f"{t.length_m / 1000:.2f} km")
    print(tr("  tiempos: ", "  times: ") + (yes if t.has_time else no) + "   " +
          tr("elevación: ", "elevation: ") + (yes if t.has_ele else no))
    if t.has_time:
        dur = (t.points[-1].time - t.points[0].time).total_seconds()
        print(tr("  inicio: ", "  start: ") + f"{t.points[0].time:%Y-%m-%d %H:%M}   " + tr("duración: ", "duration: ") + fmt_time(dur))
    if args.markers:
        cum = t.distances()
        step = args.markers * 1000
        nxt = 0.0
        print("  km     lat         lon        ele")
        for p, d in zip(t.points, cum):
            if d >= nxt:
                ele = f"{p.ele:7.1f}" if p.ele is not None else "      -"
                print(f"  {d / 1000:5.1f}  {p.lat:10.6f}  {p.lon:10.6f}  {ele}")
                nxt += step
    return 0


def cmd_segment_add(args, lib: Library) -> int:
    t = read_track(args.file)
    if args.start_km is not None:
        start_m, end_m = args.start_km * 1000, args.end_km * 1000
    else:
        start_m, gap_s = snap_to_track(t, *args.start)
        end_m, gap_e = snap_to_track(t, *args.end, after_m=start_m + 1)
        for label, gap in ((tr("inicio", "start"), gap_s), (tr("final", "finish"), gap_e)):
            if gap > 50:
                print(tr(f"Aviso: el punto de {label} está a {gap:.0f} m de la traza",
                         f"Warning: the {label} point is {gap:.0f} m from the track"), file=sys.stderr)
    opts = SegmentOptions(checkpoint_every_m=args.checkpoint_every)
    try:
        seg = build_segment(t, start_m, end_m, args.name, opts, allow_short=args.force)
    except SegmentError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    lib.save_segment(seg, {
        "source": str(Path(args.file).resolve()),
        "start_m": round(start_m, 1),
        "end_m": round(end_m, 1),
        "created_at": now_iso(),
    })
    if not t.has_ele:
        print(tr("Aviso: la traza no tiene elevación; el perfil será plano", "Warning: the track has no elevation; the profile will be flat"), file=sys.stderr)
    print(tr("Segmento creado: ", "Segment created: ") + f"{seg['id']}  «{seg['name']}»  {seg['length_m'] / 1000:.2f} km  "
          f"+{seg['elev_gain_m']:.0f} m  {len(seg['checkpoints'])} checkpoints  " + tr("celda", "cell") + f" {seg['cell']}")
    seeded = seed_reference(lib, seg, t)
    if seeded.added:
        pr = lib.records()[seg["id"]]["time_s"]
        print(tr(f"Pasada de referencia de esta actividad: {fmt_time(pr)} (PR inicial y primera de Media 6)", f"Reference effort from this activity: {fmt_time(pr)} (initial PR and first of AVG 6)"))
    elif t.has_time:
        print(tr("Aviso: no se detectó una pasada completa en esta actividad (¿empieza justo en el inicio?)",
                 "Warning: no complete effort detected in this activity (does it start right at the start?)"),
              file=sys.stderr)
    return 0


def cmd_segment_list(args, lib: Library) -> int:
    segs = lib.segments()
    recs = lib.records()
    if not segs:
        print(tr(f"No hay segmentos en {lib.root}", f"No segments in {lib.root}"))
        return 0
    name_h, gain_h, cell_h, avg_h = tr("nombre", "name"), tr("desn.", "gain"), tr("celda", "cell"), tr("Media 6", "AVG 6")
    print(f"{'id':12}  {name_h:30}  {'km':>6}  {gain_h:>6}  {cell_h:5}  {'PR':>7}  {avg_h}")
    for s in segs:
        r = recs.get(s["id"])
        valid = r if r and r["segment_version"] == s["version"] else None
        pr = fmt_time(valid["time_s"]) if valid else "-"
        m = media6(valid)
        avg = f"{fmt_time(m['time_s'])} ({m['count']})" if m else "-"
        print(f"{s['id']:12}  {s['name'][:30]:30}  {s['length_m'] / 1000:6.2f}  "
              f"{s['elev_gain_m']:5.0f}m  {s['cell']:5}  {pr:>7}  {avg}")
    return 0


def cmd_segment_remove(args, lib: Library) -> int:
    try:
        seg = lib.find(args.id)
    except KeyError:
        print(tr(f"No hay un único segmento con id «{args.id}»", f"There is no single segment with id “{args.id}”"), file=sys.stderr)
        return 2
    lib.remove_segment(seg["id"])
    print(tr("Eliminado ", "Deleted ") + f"{seg['id']} «{seg['name']}»")
    return 0


def cmd_history_scan(args, lib: Library) -> int:
    segs = lib.segments()
    if not segs:
        print(tr("No hay segmentos definidos todavía.", "No segments defined yet."))
        return 0
    by_id = {s["id"]: s for s in segs}
    files = iter_activity_files(args.paths, recursive=not args.no_recursive)
    res = scan_files(lib, files)
    for name, err in res.errors:
        print(f"  ! {name}: {err}", file=sys.stderr)
    if args.verbose:
        for e in res.efforts:
            what = fmt_time(e.elapsed_s) if e.status == "completed" else tr("abortado", "aborted") + f" ({e.abort_reason})"
            print(f"  {Path(e.source).name}: «{by_id[e.segment_id]['name']}» {what}")
        for name in res.skipped_no_time:
            print(f"  - {name}: " + tr("sin tiempos (ruta planificada), se ignora", "no times (planned route), ignored"))
    print(tr(f"{res.files} ficheros · {res.completed} esfuerzos completados · {res.aborted} abortados · "
             f"{res.added} pasadas nuevas para Media 6",
             f"{res.files} files · {res.completed} completed efforts · {res.aborted} aborted · "
             f"{res.added} new efforts for AVG 6"))
    for e in res.new_records:
        print(tr("  Nuevo PR", "  New PR") + f" «{by_id[e.segment_id]['name']}»: {fmt_time(e.elapsed_s)} "
              f"({e.started_at:%Y-%m-%d}, {Path(e.source).name})")
    return 0


def cmd_build(args, lib: Library) -> int:
    out = Path(args.out)
    index = build_package(lib, out)
    print(tr(f"Paquete en {out.resolve()}: {index['segment_count']} segmentos en {len(index['cells'])} celdas",
             f"Package in {out.resolve()}: {index['segment_count']} segments in {len(index['cells'])} cells"))
    return 0


def cmd_validate(args, lib: Library) -> int:
    from .validate import validate_package

    errors = validate_package(Path(args.package))
    if errors:
        print("\n".join(errors))
        return 1
    print(tr("Paquete válido", "Valid package"))
    return 0


def _load_for_sim(args, lib: Library):
    """Devuelve (biblioteca, traza con tiempos, descripción). Admite `escenario:<nombre>` (o `scenario:`)."""
    import tempfile

    from .timing import retime

    src = args.input
    if src.startswith(("escenario:", "scenario:")):
        from .fixtures import scenarios

        name = src.split(":", 1)[1]
        found = {n: (d, s, t) for n, d, s, t in scenarios()}
        if name not in found:
            raise SystemExit(tr(f"Escenario desconocido «{name}». Disponibles: {', '.join(found)}",
                                  f"Unknown scenario “{name}”. Available: {', '.join(found)}"))
        desc, seg, track = found[name]
        tmp_lib = Library(Path(tempfile.mkdtemp(prefix="skkst-esc-")))
        tmp_lib.save_segment(seg, {"source": "escenario"})
        return tmp_lib, track, tr(f"escenario «{name}»: {desc}", f"scenario “{name}”: {desc}")

    t = read_track(src)
    if args.speed is not None or not t.has_time:
        speed = args.speed or 25.0
        t = retime(t, speed_kmh=speed, noise_m=args.noise, climb_factor=0.0 if args.flat else 8.0)
        how = tr(f"cronometrada a {speed:g} km/h", f"timed at {speed:g} km/h") + (
            "" if args.flat else tr(" (más lenta en subida)", " (slower uphill)"))
    else:
        how = tr("con sus tiempos reales", "with its real times")
    return lib, t, f"{Path(src).name} {how}"


def cmd_sim(args, lib: Library) -> int:
    from .sim import SimError, render, run

    sim_lib, track, desc = _load_for_sim(args, lib)
    print(tr(f"Simulación de {desc}", f"Simulation of {desc}"))
    print(f"  {track.length_m / 1000:.2f} km · {len(track.points)} " + tr("posiciones", "positions") + " · "
          f"{len(sim_lib.segments())} " + tr("segmentos en la biblioteca", "segments in the library") + "\n")
    try:
        result = run(sim_lib, track, every_s=args.every, reference=args.reference,
                     log=lambda m: print(m, file=sys.stderr))
    except SimError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        for e in result.events:
            print(json.dumps(e, ensure_ascii=False))
    else:
        render(result)
    if args.fit:
        from .io.fitwrite import write_fit

        print("\n" + tr("FIT guardado en ", "FIT saved to ") + str(write_fit(track, args.fit)))
    return 0


def cmd_fit(args, lib: Library) -> int:
    from .io.fitwrite import track_summary, write_fit

    _, track, desc = _load_for_sim(args, lib)
    out = Path(args.out or base_name(args.input.split(":", 1)[-1]) + ".sim.fit")
    write_fit(track, out)
    print(tr(f"FIT de {desc}: {track_summary(track)}", f"FIT of {desc}: {track_summary(track)}"))
    print(tr(f"Guardado en {out.resolve()}", f"Saved to {out.resolve()}"))
    print(tr("Para reproducirlo en el Karoo (karoo-ride-replay): adb push <fichero> /sdcard/FitFiles/", "To replay it on the Karoo (karoo-ride-replay): adb push <file> /sdcard/FitFiles/"))
    return 0


def cmd_karoo_push(args, lib: Library) -> int:
    from .karoo import KarooError, push

    try:
        r = push(lib)
    except KarooError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(tr(f"Paquete copiado al Karoo {r.serial}: {r.segment_count} segmentos en {r.cells} celdas.", f"Package copied to Karoo {r.serial}: {r.segment_count} segments in {r.cells} cells."))
    print(tr("Se cargará al empezar la próxima actividad (o al abrir la app Sk-kST en el Karoo).", "It will load when the next ride starts (or when the Sk-kST app is opened on the Karoo)."))
    return 0


def cmd_karoo_pair(args, lib: Library) -> int:
    from .karoo import KarooError, pair

    code = args.code or input(tr("Código de 6 dígitos que muestra la app Sk-kST del Karoo: ", "6-digit code shown by the Sk-kST app on the Karoo: "))
    host, port = None, None
    if args.host:
        host, _, p = args.host.partition(":")
        port = int(p) if p else None
    try:
        info = pair(code, host=host, port=port)
    except KarooError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(tr(f"Emparejado con {info['name']} ({info['host']}:{info['port']}). Ya puedes sincronizar por WiFi: ",
             f"Paired with {info['name']} ({info['host']}:{info['port']}). You can now sync over WiFi: ") +
          "sk-kst karoo sync")
    return 0


def cmd_karoo_forget(args, lib: Library) -> int:
    from .karoo import forget_device

    forget_device()
    print(tr("Olvidado el Karoo emparejado por WiFi (en el Karoo, «Olvidar los PC emparejados»).", "Forgot the Karoo paired over WiFi (on the Karoo, “Forget paired PCs”)."))
    return 0


def cmd_karoo_sync(args, lib: Library) -> int:
    from .activities import ImportResult
    from .karoo import KarooError, connect, sync

    res = ImportResult()
    try:
        prefer = "wifi" if args.wifi else "cable" if args.cable else None
        r = sync(lib, res=res, push_after=not args.no_push, transport=connect(prefer))
    except KarooError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(sync_summary(r))
    return 0


def sync_summary(r) -> str:
    imp = r.imported
    lines = [tr(f"Karoo {r.serial}: {r.fits_on_device} actividades en el Karoo, {r.downloaded} nuevas bajadas.",
                f"Karoo {r.serial}: {r.fits_on_device} activities on the Karoo, {r.downloaded} new downloaded.")]
    if imp is not None:
        known = imp.known + len(imp.duplicates)
        lines.append(tr(f"  Guardadas {len(imp.added)} · ya estaban {known}"
                        f" · sin tiempos {len(imp.no_time)} · muy cortas {len(imp.too_short)}"
                        f" · pasadas nuevas {imp.passes_added}",
                        f"  Saved {len(imp.added)} · already there {known}"
                        f" · without times {len(imp.no_time)} · too short {len(imp.too_short)}"
                        f" · new efforts {imp.passes_added}"))
        for f, why in imp.simulated:
            lines.append(tr("  Descartada ", "  Discarded ") + f"{f}: {why}")
        for f, err in imp.errors:
            lines.append(tr("  Error en ", "  Error in ") + f"{f}: {err}")
    if r.checked:
        ok = r.checked - len(r.differ) - len(r.only_karoo) - len(r.discarded)
        lines.append(tr(f"  Pasadas medidas por el Karoo: {r.checked} · {ok} cuadran con el PC",
                        f"  Efforts measured by the Karoo: {r.checked} · {ok} match the PC"))
        for c in r.differ:
            lines.append(f"    ≠ {c.segment} {c.started_at}: Karoo {c.karoo_s} s, PC {c.pc_s} s")
        for c in r.discarded:
            lines.append(f"    - {c.segment} {c.started_at}: " + tr(f"de una salida simulada ({c.karoo_s} s), descartada",
                                                                     f"from a simulated ride ({c.karoo_s} s), discarded"))
        for c in r.only_karoo:
            lines.append(f"    + {c.segment} {c.started_at}: " + tr(f"solo en el Karoo ({c.karoo_s} s), se añade",
                                                                     f"only on the Karoo ({c.karoo_s} s), added"))
    if r.push is not None:
        lines.append(tr(f"  Paquete forzado enviado: {r.push.segment_count} segmentos. El Karoo lo cargará al"
                        " empezar la próxima actividad y sus récords quedarán iguales a los del PC.",
                        f"  Forced package sent: {r.push.segment_count} segments. The Karoo will load it when"
                        " the next ride starts and its records will match the PC's."))
    return "\n".join(lines)


def cmd_karoo_pull(args, lib: Library) -> int:
    from .karoo import KarooError, pull

    try:
        r = pull(lib, keep_on_device=args.keep)
    except KarooError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not r.files:
        print(tr("No hay pasadas nuevas en el Karoo.", "No new efforts on the Karoo."))
        return 0
    by_id = {s["id"]: s for s in lib.segments()}
    print(tr(f"{r.files} pasadas recogidas del Karoo: {r.completed} completadas, {r.aborted} anuladas · "
             f"{r.applied.added} nuevas para Media 6",
             f"{r.files} efforts collected from the Karoo: {r.completed} completed, {r.aborted} voided · "
             f"{r.applied.added} new for AVG 6"))
    for e in r.applied.new_records:
        name = by_id.get(e.segment_id, {}).get("name", e.segment_id)
        print(tr("  Nuevo PR", "  New PR") + f" «{name}»: {fmt_time(e.elapsed_s)} ({e.started_at:%Y-%m-%d})")
    return 0


def cmd_ui(args, lib: Library) -> int:
    print(tr("Abriendo Sk-kST…", "Opening Sk-kST…"), flush=True)  # cargar la web puede tardar en un disco lento
    from .web.app import run

    run(lib, port=args.port, open_browser=not args.no_browser)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sk-kst", description="Sk-kST · Karoo Segment Tracker")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--dev", action="store_true",
                   help=tr("hablar con la variante Sk-kST Dev del Karoo (o la variable SK_KST_KAROO=dev)", "talk to the Sk-kST Dev variant on the Karoo (or the SK_KST_KAROO=dev variable)"))
    p.add_argument("--library", type=Path, help=tr("carpeta de la biblioteca (por defecto ~/.sk-kst/library o la variable SK_KST_LIBRARY)",
                                                   "library folder (default ~/.sk-kst/library or the SK_KST_LIBRARY variable)"))
    sub = p.add_subparsers(dest="cmd", required=True)

    u = sub.add_parser("ui", help=tr("abrir el editor visual en el navegador", "open the visual editor in the browser"))
    u.add_argument("--port", type=int, default=8765)
    u.add_argument("--no-browser", action="store_true", help=tr("no abrir el navegador automáticamente", "do not open the browser automatically"))
    u.set_defaults(func=cmd_ui)

    s = sub.add_parser("inspect", help=tr("resumen de un GPX/FIT/TCX (también .gz)", "summary of a GPX/FIT/TCX (also .gz)"))
    s.add_argument("file")
    s.add_argument("--markers", type=float, metavar="KM", help=tr("lista coordenadas cada KM km", "list coordinates every KM km"))
    s.set_defaults(func=cmd_inspect)

    seg = sub.add_parser("segment", help=tr("gestionar segmentos", "manage segments")).add_subparsers(dest="segcmd", required=True)
    a = seg.add_parser("add", help=tr("crear un segmento a partir de una ruta", "create a segment from a route"))
    a.add_argument("file")
    a.add_argument("--name", required=True)
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--start-km", type=float)
    g.add_argument("--start", type=_latlon, metavar="LAT,LON")
    a.add_argument("--end-km", type=float)
    a.add_argument("--end", type=_latlon, metavar="LAT,LON")
    a.add_argument("--checkpoint-every", type=float, default=None, metavar="M",
                   help=tr("intervalo de checkpoints; por defecto automático: 100 m (<1,4 km), "
                           "200 m (1,4–3 km), 300 m (>3 km, también mínimo)",
                           "checkpoint spacing; automatic by default: 100 m (<1.4 km), "
                           "200 m (1.4–3 km), 300 m (>3 km, also the minimum)"))
    a.add_argument("--force", action="store_true", help=tr("permitir segmentos de menos de 300 m", "allow segments shorter than 300 m"))
    a.set_defaults(func=cmd_segment_add)
    seg.add_parser("list", help=tr("listar segmentos", "list segments")).set_defaults(func=cmd_segment_list)
    r = seg.add_parser("remove", help=tr("eliminar un segmento", "delete a segment"))
    r.add_argument("id")
    r.set_defaults(func=cmd_segment_remove)

    h = sub.add_parser("history", help=tr("histórico de actividades", "activity history")).add_subparsers(dest="hcmd", required=True)
    sc = h.add_parser("scan", help=tr("calcular PR y Media 6 desde actividades GPX/FIT/TCX (también .gz)", "compute PR and AVG 6 from GPX/FIT/TCX activities (also .gz)"))
    sc.add_argument("paths", nargs="+")
    sc.add_argument("--no-recursive", action="store_true")
    sc.add_argument("-v", "--verbose", action="store_true")
    sc.set_defaults(func=cmd_history_scan)

    b = sub.add_parser("build", help=tr("generar el paquete para el Karoo", "build the package for the Karoo"))
    b.add_argument("--out", default="out/package")
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("validate", help=tr("validar un paquete contra los esquemas", "validate a package against the schemas"))
    v.add_argument("package")
    v.set_defaults(func=cmd_validate)

    def timing_args(sp):
        sp.add_argument("input", help=tr("GPX/FIT/TCX (también .gz) o escenario:<nombre> (perfect, shortcut, two_laps…)", "GPX/FIT/TCX (also .gz) or scenario:<name> (perfect, shortcut, two_laps…)"))
        sp.add_argument("--speed", type=float, metavar="KMH",
                        help=tr("cronometrar a esta velocidad (obligatorio en rutas sin tiempos; por defecto 25)", "time it at this speed (required for routes without times; default 25)"))
        sp.add_argument("--flat", action="store_true", help=tr("velocidad constante también en subidas y bajadas", "constant speed uphill and downhill too"))
        sp.add_argument("--noise", type=float, default=0.0, metavar="M", help=tr("ruido GPS simulado en metros", "simulated GPS noise in metres"))

    s = sub.add_parser("sim", help=tr("simular una ruta con el motor del Karoo y tus segmentos", "simulate a route with the Karoo engine and your segments"))
    timing_args(s)
    s.add_argument("--every", type=float, default=30.0, metavar="S",
                   help=tr("segundos entre líneas de estado durante un segmento (por defecto 30)", "seconds between status lines during a segment (default 30)"))
    s.add_argument("--reference", choices=("pr", "average"), default="pr",
                   help=tr("referencia de la proyección y el fantasma: pr (por defecto) o average (Media 6)", "projection and ghost reference: pr (default) or average (AVG 6)"))
    s.add_argument("--fit", metavar=tr("FICHERO", "FILE"), help=tr("guardar además la ruta simulada como FIT", "also save the simulated route as FIT"))
    s.add_argument("--json", action="store_true", help=tr("salida JSON cruda del motor", "raw JSON output from the engine"))
    s.set_defaults(func=cmd_sim)

    k = sub.add_parser("karoo", help=tr("intercambiar datos con el Karoo, por cable (adb) o por WiFi", "exchange data with the Karoo, over USB (adb) or WiFi")).add_subparsers(
        dest="kcmd", required=True)
    ks = k.add_parser("sync", help=tr("bajar las salidas nuevas, calcularlo todo en el PC y enviar el paquete forzado", "download new rides, compute everything on the PC and send the forced package"))
    ks.add_argument("--no-push", action="store_true", help=tr("solo bajar y calcular, sin enviar el paquete", "only download and compute, without sending the package"))
    via = ks.add_mutually_exclusive_group()
    via.add_argument("--wifi", action="store_true", help=tr("por WiFi aunque haya cable", "over WiFi even if USB is connected"))
    via.add_argument("--cable", action="store_true", help=tr("solo por cable", "USB only"))
    ks.set_defaults(func=cmd_karoo_sync)
    kpair = k.add_parser("pair", help=tr("emparejar con el Karoo para sincronizar por WiFi", "pair with the Karoo to sync over WiFi"))
    kpair.add_argument("code", nargs="?", help=tr("código de 6 dígitos que muestra la app Sk-kST del Karoo", "6-digit code shown by the Sk-kST app on the Karoo"))
    kpair.add_argument("--host", metavar=tr("IP[:PUERTO]", "IP[:PORT]"), help=tr("si no lo encuentra solo: la IP que muestra la app", "if it is not found automatically: the IP the app shows"))
    kpair.set_defaults(func=cmd_karoo_pair)
    k.add_parser("forget", help=tr("olvidar el Karoo emparejado por WiFi", "forget the Karoo paired over WiFi")).set_defaults(func=cmd_karoo_forget)
    k.add_parser("push", help=tr("enviar segmentos y récords al Karoo", "send segments and records to the Karoo")).set_defaults(func=cmd_karoo_push)
    kp = k.add_parser("pull", help=tr("recoger las pasadas registradas por el Karoo", "collect the efforts recorded by the Karoo"))
    kp.add_argument("--keep", action="store_true", help=tr("no borrarlas del Karoo tras recogerlas", "do not delete them from the Karoo after collecting"))
    kp.set_defaults(func=cmd_karoo_pull)

    f = sub.add_parser("fit", help=tr("convertir una ruta en actividad FIT (para karoo-ride-replay)", "turn a route into a FIT activity (for karoo-ride-replay)"))
    timing_args(f)
    f.add_argument("-o", "--out", metavar=tr("FICHERO", "FILE"), help=tr("fichero de salida (por defecto <ruta>.sim.fit)", "output file (default <route>.sim.fit)"))
    f.set_defaults(func=cmd_fit)
    return p


def default_argv(argv: list[str] | None) -> list[str]:
    """Sin argumentos (doble clic en el ejecutable o «sk-kst» a secas) se abre la web."""
    argv = sys.argv[1:] if argv is None else argv
    # Solo opciones generales («--dev», «--library X»): también la web.
    commands = {"ui", "inspect", "segment", "history", "build", "validate", "sim", "karoo", "fit"}
    asks_info = any(a in ("-h", "--help", "--version") for a in argv)
    if not asks_info and not any(a in commands for a in argv):
        return [*argv, "ui"]
    return argv


def main(argv: list[str] | None = None) -> int:
    # Evita que un símbolo no representable en la consola (▶, ✔, Δ…) aborte el programa.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = build_parser()
    args = parser.parse_args(default_argv(argv))
    if args.cmd == "segment" and args.segcmd == "add":
        if args.start_km is not None and args.end_km is None:
            parser.error(tr("--start-km requiere --end-km", "--start-km requires --end-km"))
        if args.start is not None and args.end is None:
            parser.error(tr("--start requiere --end", "--start requires --end"))
    if args.dev:
        from . import karoo

        karoo.use_app(True)
    lib = Library(args.library)
    from .io import UnsupportedFormat

    try:
        return args.func(args, lib)
    except KeyboardInterrupt:
        # Ctrl+C en cualquier orden: sin traza de Python (130 = interrumpido, como en las shells).
        print(tr("\nInterrumpido.", "\nInterrupted."), file=sys.stderr)
        return 130
    except (UnsupportedFormat, SegmentError, FileNotFoundError) as exc:
        # Errores esperables (fichero que no existe o no se puede leer): mensaje, sin traza de Python.
        detail = (tr("No existe: ", "Not found: ") + str(exc.filename)
                  if isinstance(exc, FileNotFoundError) and exc.filename else exc)
        print(f"Error: {detail}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
