"""Lanzador para PyInstaller (genera DJBetonera.exe)."""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from djbetonera.__main__ import main

    sys.exit(main())
