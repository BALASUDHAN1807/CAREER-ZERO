"""Build a standalone desktop app with PyInstaller.

    pip install pyinstaller
    python tools/build_desktop.py

Output: dist/CAREER-ZERO(.exe) on Windows/Linux, dist/CAREER-ZERO.app on macOS.
"""
import os
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "career_zero" / "data" / "questions.json"

args = [
    str(ROOT / "main.py"),
    "--name", "CAREER-ZERO",
    "--onefile",
    "--windowed",                      # no console window
    "--noconfirm",
    "--clean",
    "--add-data", f"{DATA}{os.pathsep}career_zero/data",
    "--distpath", str(ROOT / "dist"),
    "--workpath", str(ROOT / "build"),
    "--specpath", str(ROOT / "build"),
]
if sys.platform == "darwin":
    args.remove("--onefile")           # a .app bundle starts faster and is what Mac users expect

PyInstaller.__main__.run(args)
