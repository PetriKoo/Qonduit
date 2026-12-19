#!/usr/bin/env python3
"""Täysruudun näkymä ottaa näppäimistön: kun moduuli avaa näkymän (esim. hakupaletti) ohjelman ikkunan ollessa aktiivinen, ikkunanhallinta siirtää kohdistuksen
isännän omalle ikkunalle, ja kun näkymä sulkeutuu, aiempi ikkuna saa kohdistuksen takaisin. Xephyr-näytöllä (pysyvä :77).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_screenfocus.py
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
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        def active():
            out = s.x("xprop", "-root", "_NET_ACTIVE_WINDOW")
            return out.split("#")[-1].strip() if "#" in out else ""

        xterm(s, "kohde")
        w = wait_for(lambda: s.win("kohde"))
        check(w is not None, "ohjelman ikkuna avautuu")
        if not w:
            return R.summary()
        s.c.send({"action": "wm_activate", "xid": w["xid"]})
        check(wait_for(lambda: int(active() or "0", 16) == w["xid"]), "ohjelman ikkuna on aktiivinen", active())
        s.c.send({"action": "create_screen", "screen_id": "paletti", "background": "#C0000000", "components": [{"type": "label", "id": "l", "text": "x"}]})
        check(wait_for(lambda: int(active() or "0", 16) == 0, 5), "täysruudun näkymä ottaa kohdistuksen (ei aktiivista ohjelman ikkunaa)", active())
        s.c.send({"action": "close_window", "window_id": "paletti"})
        check(wait_for(lambda: int(active() or "0", 16) == w["xid"], 5), "näkymän sulkeutuessa ohjelman ikkuna saa kohdistuksen takaisin", active())
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
