"""`python -m sk_kst` (y el ejecutable de PyInstaller): igual que la orden `sk-kst`."""

import multiprocessing
import sys

from sk_kst.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # en el ejecutable, los procesos auxiliares (suggest.py) vuelven a entrar por aquí
    sys.exit(main())
