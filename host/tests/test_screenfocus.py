#!/usr/bin/env python3
"""A full-screen view takes the keyboard: when a module opens a view (e.g. a search palette) while a program's window is active, the window management moves the focus
to the host's own window, and when the view closes, the earlier window gets the focus back. On a Xephyr display (the persistent :77).

Usage (from the project's root):  python3 host/tests/test_screenfocus.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check
TOOLS = ["Xephyr", "xterm", "xprop"]


def main():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        def active():
            out = s.x("xprop", "-root", "_NET_ACTIVE_WINDOW")
            return out.split("#")[-1].strip() if "#" in out else ""

        xterm(s, "target")
        w = wait_for(lambda: s.win("target"))
        check(w is not None, "the program's window opens")
        if not w:
            return R.summary()
        s.c.send({"action": "wm_activate", "xid": w["xid"]})
        check(wait_for(lambda: int(active() or "0", 16) == w["xid"]), "the program's window is active", active())
        s.c.send({"action": "create_screen", "screen_id": "palette", "background": "#C0000000", "components": [{"type": "label", "id": "l", "text": "x"}]})
        check(wait_for(lambda: int(active() or "0", 16) == 0, 5), "the full-screen view takes the focus (no active program window)", active())
        s.c.send({"action": "close_window", "window_id": "palette"})
        check(wait_for(lambda: int(active() or "0", 16) == w["xid"], 5), "when the view closes the program's window gets the focus back", active())
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
