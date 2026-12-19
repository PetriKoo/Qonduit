#!/usr/bin/env python3
"""Ikkunoiden sijoittelu: ohjelman pyytämä paikka (WM_NORMAL_HINTS USPosition/PPosition) kunnioitetaan porrastuksen sijaan, ja
ilmoitusikkuna (_NET_WM_WINDOW_TYPE_NOTIFICATION) on oletuksena kehyksetön, ilman tehtäväpalkin painiketta ja kohdistusta, pyydetyssä paikassa.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_placement.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_wm import Session, wait_for
from testlib import Results

R = Results()
check = R.check

TK = ("import tkinter as t, time\nr = t.Tk()\nr.withdraw()\nd = t.Toplevel(r)\nd.title('{title}')\n{extra}d.geometry('{geom}')\nd.update()\ntime.sleep(30)")


def main():
    s = Session()
    try:
        # tavallinen ikkuna, jolla on paikka (tk asettaa USPosition): kunnioitetaan
        s.app("python3", "-c", TK.format(title="paikkaikkuna", extra="", geom="300x200+400+250"))
        w = wait_for(lambda: s.win("paikkaikkuna"), 20)
        check(w and abs(w["x"] - 400) <= 2 and abs(w["y"] - 250) <= 2, "ohjelman pyytämä paikka kunnioitetaan (ei porrastusta)", w)
        # paikka näytön ulkopuolella rajataan työalueelle
        s.app("python3", "-c", TK.format(title="ulkona", extra="", geom="300x200+5000+5000"))
        o = wait_for(lambda: s.win("ulkona"), 20)
        check(o and o["x"] < 1280 - 90 and o["y"] < 800 - 30, "näytön ulkopuolinen paikka rajataan näkyviin", o)
        # ilmoitusikkuna
        before = next((x for x in s.windows() if x.get("active")), None)
        s.app("python3", "-c", TK.format(title="ilmoitus", extra="d.attributes('-type', 'notification')\n", geom="200x80+1000+20"))
        n = wait_for(lambda: s.win("ilmoitus"), 20)
        check(n and n["type"] == "notification", "ilmoitus tunnistetaan", n)
        check(n and n["decorated"] is False and n["taskbar"] is False, "ilmoituksella ei ole kehystä eikä tehtäväpalkin painiketta", n)
        check(n and abs(n["x"] - 1000) <= 2 and abs(n["y"] - 20) <= 2, "ilmoitus on pyydetyssä paikassa", n)
        check(n and n["active"] is False, "ilmoitus ei ota kohdistusta", n)
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
