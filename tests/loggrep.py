#!/usr/bin/env python3
"""Affiche les lignes d'un journal de console (out/vm-<phase>.log) qui contiennent un motif.

Usage : python3 tests/loggrep.py <phase> <motif> [lignes_après]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
phase, pat = sys.argv[1], sys.argv[2]
after = int(sys.argv[3]) if len(sys.argv) > 3 else 0
with open(os.path.join(ROOT, "out", f"vm-{phase}.log"), "rb") as f:
    t = f.read().decode(errors="replace")
t = re.sub(r"\x1b[78]|\x1b\[[0-9;?]*[A-Za-z]", "", t)
t = re.sub(r"\s*\d+% [█ ]+", "", t)
lines = t.replace("\r", "").split("\n")
for i, line in enumerate(lines):
    if pat in line:
        print("\n".join(lines[i:i + after + 1]))
        print("--")
