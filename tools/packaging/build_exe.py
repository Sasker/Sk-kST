"""Ejecutable de la herramienta del PC con PyInstaller (Windows: Sk-kST.exe; Linux: sk-kst).

Un solo fichero con Python, la web y las dependencias dentro. Al abrirlo sin argumentos arranca la web
y abre el navegador; con argumentos funciona como la orden `sk-kst` (p. ej. `Sk-kST.exe karoo sync`).

    pip install -e "tools[build]"
    python tools/packaging/build_exe.py          # → tools/dist/Sk-kST.exe  (o tools/dist/sk-kst en Linux)

Lo usa también la GitHub Action al publicar una versión.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
REPO = TOOLS.parent
SRC = TOOLS / "src" / "sk_kst"


def main() -> int:
    windows = os.name == "nt"
    name = "Sk-kST" if windows else "sk-kst"
    sep = ";" if windows else ":"
    work = TOOLS / "build" / "pyinstaller"
    dist = TOOLS / "dist"
    shutil.rmtree(work, ignore_errors=True)
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--name", name,
        "--distpath", str(dist),
        "--workpath", str(work),
        "--specpath", str(work),
        # La web (HTML, JS, CSS) va dentro, en el mismo sitio relativo que en el paquete.
        "--add-data", f"{SRC / 'web' / 'static'}{sep}sk_kst/web/static",
        # uvicorn y zeroconf cargan módulos al vuelo; python-multipart se importa por nombre.
        "--collect-submodules", "uvicorn",
        "--collect-all", "zeroconf",
        "--hidden-import", "python_multipart",
        "--hidden-import", "multipart",
        str(SRC / "__main__.py"),
    ]
    icon = REPO / "karoo" / "release" / "skkst.ico"
    if windows and icon.exists():
        args[args.index("--name"):args.index("--name")] = ["--icon", str(icon)]
    print(" ".join(args))
    res = subprocess.run(args, cwd=TOOLS)
    if res.returncode != 0:
        return res.returncode
    out = dist / (name + (".exe" if windows else ""))
    print(f"\nEjecutable: {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
