"""Línea de comandos `sk-kst`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .io import iter_activity_files, read_track
from .history import scan_files
from .library import Library, now_iso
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
        raise argparse.ArgumentTypeError("usa el formato LAT,LON (p. ej. 40.4168,-3.7038)") from exc
    return a, b


# --- comandos -------------------------------------------------------------------------------

def cmd_inspect(args, lib: Library) -> int:
    t = read_track(args.file)
    print(f"{Path(t.source).name}: «{t.name}»")
    print(f"  puntos: {len(t.points)}   distancia: {t.length_m / 1000:.2f} km")
    print(f"  tiempos: {'sí' if t.has_time else 'no'}   elevación: {'sí' if t.has_ele else 'no'}")
    if t.has_time:
        dur = (t.points[-1].time - t.points[0].time).total_seconds()
        print(f"  inicio: {t.points[0].time:%Y-%m-%d %H:%M}   duración: {fmt_time(dur)}")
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
        for label, gap in (("inicio", gap_s), ("final", gap_e)):
            if gap > 50:
                print(f"Aviso: el punto de {label} está a {gap:.0f} m de la traza", file=sys.stderr)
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
        print("Aviso: la traza no tiene elevación; el perfil será plano", file=sys.stderr)
    print(f"Segmento creado: {seg['id']}  «{seg['name']}»  {seg['length_m'] / 1000:.2f} km  "
          f"+{seg['elev_gain_m']:.0f} m  {len(seg['checkpoints'])} checkpoints  celda {seg['cell']}")
    return 0


def cmd_segment_list(args, lib: Library) -> int:
    segs = lib.segments()
    recs = lib.records()
    if not segs:
        print(f"No hay segmentos en {lib.root}")
        return 0
    print(f"{'id':12}  {'nombre':30}  {'km':>6}  {'desn.':>6}  {'celda':5}  PR")
    for s in segs:
        r = recs.get(s["id"])
        pr = fmt_time(r["time_s"]) if r and r["segment_version"] == s["version"] else "-"
        print(f"{s['id']:12}  {s['name'][:30]:30}  {s['length_m'] / 1000:6.2f}  "
              f"{s['elev_gain_m']:5.0f}m  {s['cell']:5}  {pr}")
    return 0


def cmd_segment_remove(args, lib: Library) -> int:
    try:
        seg = lib.find(args.id)
    except KeyError:
        print(f"No hay un único segmento con id «{args.id}»", file=sys.stderr)
        return 2
    lib.remove_segment(seg["id"])
    print(f"Eliminado {seg['id']} «{seg['name']}»")
    return 0


def cmd_history_scan(args, lib: Library) -> int:
    segs = lib.segments()
    if not segs:
        print("No hay segmentos definidos todavía.")
        return 0
    by_id = {s["id"]: s for s in segs}
    files = iter_activity_files(args.paths, recursive=not args.no_recursive)
    res = scan_files(lib, files)
    for name, err in res.errors:
        print(f"  ! {name}: {err}", file=sys.stderr)
    if args.verbose:
        for e in res.efforts:
            what = fmt_time(e.elapsed_s) if e.status == "completed" else f"abortado ({e.abort_reason})"
            print(f"  {Path(e.source).name}: «{by_id[e.segment_id]['name']}» {what}")
        for name in res.skipped_no_time:
            print(f"  - {name}: sin tiempos (ruta planificada), se ignora")
    print(f"{res.files} ficheros · {res.completed} esfuerzos completados · {res.aborted} abortados")
    for e in res.new_records:
        print(f"  Nuevo PR «{by_id[e.segment_id]['name']}»: {fmt_time(e.elapsed_s)} "
              f"({e.started_at:%Y-%m-%d}, {Path(e.source).name})")
    return 0


def cmd_build(args, lib: Library) -> int:
    out = Path(args.out)
    index = build_package(lib, out)
    print(f"Paquete en {out.resolve()}: {index['segment_count']} segmentos en {len(index['cells'])} celdas")
    return 0


def cmd_validate(args, lib: Library) -> int:
    from .validate import validate_package

    errors = validate_package(Path(args.package))
    if errors:
        print("\n".join(errors))
        return 1
    print("Paquete válido")
    return 0


def cmd_ui(args, lib: Library) -> int:
    from .web.app import run

    run(lib, port=args.port, open_browser=not args.no_browser)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sk-kst", description="Sk-kST · Karoo Segment Tracker")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--library", type=Path, help="carpeta de la biblioteca (por defecto ~/.sk-kst/library "
                                                "o la variable SK_KST_LIBRARY)")
    sub = p.add_subparsers(dest="cmd", required=True)

    u = sub.add_parser("ui", help="abrir el editor visual en el navegador")
    u.add_argument("--port", type=int, default=8765)
    u.add_argument("--no-browser", action="store_true", help="no abrir el navegador automáticamente")
    u.set_defaults(func=cmd_ui)

    s = sub.add_parser("inspect", help="resumen de un GPX/FIT/TCX")
    s.add_argument("file")
    s.add_argument("--markers", type=float, metavar="KM", help="lista coordenadas cada KM km")
    s.set_defaults(func=cmd_inspect)

    seg = sub.add_parser("segment", help="gestionar segmentos").add_subparsers(dest="segcmd", required=True)
    a = seg.add_parser("add", help="crear un segmento a partir de una ruta")
    a.add_argument("file")
    a.add_argument("--name", required=True)
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--start-km", type=float)
    g.add_argument("--start", type=_latlon, metavar="LAT,LON")
    a.add_argument("--end-km", type=float)
    a.add_argument("--end", type=_latlon, metavar="LAT,LON")
    a.add_argument("--checkpoint-every", type=float, default=None, metavar="M",
                   help="intervalo de checkpoints; por defecto automático: 100 m (<1,4 km), "
                        "200 m (1,4–3 km), 300 m (>3 km, también mínimo)")
    a.add_argument("--force", action="store_true", help="permitir segmentos de menos de 300 m")
    a.set_defaults(func=cmd_segment_add)
    seg.add_parser("list", help="listar segmentos").set_defaults(func=cmd_segment_list)
    r = seg.add_parser("remove", help="eliminar un segmento")
    r.add_argument("id")
    r.set_defaults(func=cmd_segment_remove)

    h = sub.add_parser("history", help="histórico de actividades").add_subparsers(dest="hcmd", required=True)
    sc = h.add_parser("scan", help="calcular PR desde actividades GPX/FIT/TCX")
    sc.add_argument("paths", nargs="+")
    sc.add_argument("--no-recursive", action="store_true")
    sc.add_argument("-v", "--verbose", action="store_true")
    sc.set_defaults(func=cmd_history_scan)

    b = sub.add_parser("build", help="generar el paquete para el Karoo")
    b.add_argument("--out", default="out/package")
    b.set_defaults(func=cmd_build)

    v = sub.add_parser("validate", help="validar un paquete contra los esquemas")
    v.add_argument("package")
    v.set_defaults(func=cmd_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "segment" and args.segcmd == "add":
        if args.start_km is not None and args.end_km is None:
            parser.error("--start-km requiere --end-km")
        if args.start is not None and args.end is None:
            parser.error("--start requiere --end")
    lib = Library(args.library)
    return args.func(args, lib)


if __name__ == "__main__":
    sys.exit(main())
