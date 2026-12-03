#!/usr/bin/env python3
"""Affiche la fin lisible d'un journal de console (out/vm-<phase>.log), sans barres de progression.

Usage : python3 tests/logtail.py <phase> [nombre_de_caractères]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
phase = sys.argv[1] if len(sys.argv) > 1 else "setup"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
with open(os.path.join(ROOT, "out", f"vm-{phase}.log"), "rb") as f:
    t = f.read().decode(errors="replace")
t = re.sub(r"\x1b[78]|\x1b\[[0-9;?]*[A-Za-z]", "", t)
t = re.sub(r"\s*\d+% [█ ]+", "", t)
print(t.replace("\r", "")[-n:])
