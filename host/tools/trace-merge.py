#!/usr/bin/env python3
"""Merges the logs of the window management (wm-trace.log) and the test program (client-trace.log) in time order for comparison.
Usage:  python3 host/tools/trace-merge.py [wm-trace.log client-trace.log ...]   (default: ~/.cache/pkdesktop/*.log)
The lines start with a timestamp HH:MM:SS.mmm; only the lines of the latest session/run (after the "===" line) are taken, unless --all."""
import glob
import os
import re
import sys

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args:
    args = sorted(glob.glob(os.path.expanduser("~/.cache/pkdesktop/*-trace.log")))
rows = []
for path in args:
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    if "--all" not in sys.argv:
        starts = [i for i, l in enumerate(lines) if "===" in l and ("begins" in l or "alkaa" in l)]
        if starts:
            lines = lines[starts[-1]:]
    for n, l in enumerate(lines):
        m = re.match(r"(\d\d:\d\d:\d\d\.\d\d\d) (.*)", l)
        if m:
            rows.append((m.group(1), os.path.basename(path), n, m.group(2)))
rows.sort(key=lambda r: (r[0], r[1], r[2]))
for t, f, n, text in rows:
    print(t, text)
