#!/usr/bin/env python3
"""Läpinäkyvä (ARGB) aloituskuva: ilman koostajaa alfa näkyisi mustana, joten isäntä leikkaa läpinäkyvät kohdat pois (XShape) alfakanavan mukaan.
Asiakas on pkprobe --splash-argb: vasen puolisko alfa 0, oikea peittävä. Säännöt (type=splash) tulevat protokollalla.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_splash.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from test_wm import Session, wait_for
from testlib import HOST, ROOT, Results

R = Results()
check = R.check


def shape_rects(s, xid):
    """Ikkunan (xid) vanhemman rajausmuoto (säiliö) suorakulmioina; None, jos rajausta ei ole."""
    import xcffib
    import xcffib.shape
    import xcffib.xproto
    conn = xcffib.connect(s.display)
    conn.shape = conn(xcffib.shape.key)
    top = conn.core.QueryTree(xid).reply().parent   # ylätason kehys (rajaus on siinä)
    r = conn.shape.GetRectangles(top, xcffib.shape.SK.Bounding).reply()
    return [(q.x, q.y, q.width, q.height) for q in r.rectangles], top


def main():
    probe = os.path.join(os.path.dirname(HOST), "pkprobe")
    if not os.path.exists(probe):
        print("OHITETAAN (pkprobe puuttuu)")
        return 0
    s = Session()
    try:
        s.c.send({"action": "wm_set_rules", "rules": [{"match": {"type": "splash"}, "place": "center", "decorated": False, "taskbar": False}]})
        check(s.c.expect("error", 0.3) is None, "splash-sääntö hyväksytään")
        s.app(probe, "--splash-argb", "--title", "alfa", "--width", "300", "--height", "200", "--exit-after", "20", "--log", "/dev/null")
        w = wait_for(lambda: s.win("alfa"), 15)
        check(w and w["type"] == "splash", "ARGB-aloituskuva tunnistetaan", w)
        check(w and w["decorated"] is False and w["taskbar"] is False, "aloituskuva on kehyksetön ja ilman tehtäväpalkin painiketta", w)
        time.sleep(1.2)
        rects, parent = shape_rects(s, w["xid"])
        xs = [r[0] for r in rects]
        check(rects and min(xs) >= 148 and sum(r[2] * r[3] for r in rects) in range(150 * 200 - 400, 150 * 200 + 400),
              "läpinäkyvä vasen puolisko leikataan pois, vain oikea puolisko jää", rects[:4])
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
