"""`python -m sk_kst` (y el ejecutable de PyInstaller): igual que la orden `sk-kst`."""

import sys

from sk_kst.cli import main

if __name__ == "__main__":
    sys.exit(main())
