#!/usr/bin/env python3
"""Telakoiden reunavaraukset (_NET_WM_STRUT_PARTIAL / _NET_WM_STRUT): paneeli (_NET_WM_WINDOW_TYPE_DOCK) pienentää työpöytäaluetta, _NET_WORKAREA julkaistaan,
suurennettu ikkuna väistää telakkaa ja alue palautuu telakan kadotessa. Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_strut.py
"""
import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def main():
    missing = [t for t in ["Xephyr", "xterm", "xprop", "xdotool"] if not shutil.which(t)]
    try:
        import xcffib
        import xcffib.xproto as xp
    except ImportError:
        missing.append("python3-xcffib")
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        base = s.wm()
        check(base["struts"] == {"left": 0, "top": 0, "right": 0, "bottom": 0}, "ilman telakoita reunavarauksia ei ole", base.get("struts"))

        conn = xcffib.connect(s.display)
        setup = conn.get_setup()
        root = setup.roots[0].root

        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom

        def dock(x, y, w, h, strut_partial=None, strut=None):
            win = conn.generate_id()
            conn.core.CreateWindow(setup.roots[0].root_depth, win, root, x, y, w, h, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual,
                                   xp.CW.BackPixel, [0x335577])
            conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_WINDOW_TYPE"), 4, 32, 1, struct.pack("I", atom("_NET_WM_WINDOW_TYPE_DOCK")))
            if strut_partial:
                conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_STRUT_PARTIAL"), 6, 32, 12, struct.pack("12I", *strut_partial))
            if strut:
                conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_STRUT"), 6, 32, 4, struct.pack("4I", *strut))
            conn.core.MapWindow(win)
            conn.flush()
            return win

        def struts():
            return s.wm()["struts"]

        d1 = dock(0, 0, 1280, 40, strut_partial=(0, 0, 40, 0, 0, 0, 0, 0, 0, 1279, 0, 0))
        check(wait_for(lambda: struts()["top"] == 40), "yläreunan paneeli varaa 40 px", struts())
        wa = s.x("xprop", "-root", "_NET_WORKAREA")
        check("0, 40, 1280, 760" in wa, "_NET_WORKAREA julkaistaan", wa)

        # suurennettu ikkuna täyttää vain jäljelle jäävän alueen
        xterm(s, "iso")
        wait_for(lambda: s.win("iso"))
        s.c.send({"action": "wm_state", "xid": s.win("iso")["xid"], "state": "maximized"})
        w = wait_for(lambda: (lambda x: x if x and x["state"] == "maximized" else None)(s.win("iso")))
        import re
        geo = s.x("xdotool", "getwindowgeometry", str(w["xid"])) if w else ""
        m = re.search(r"Position: (\d+),(\d+)", geo)
        check(m and int(m.group(2)) >= 40 + 20, "suurennettu ikkuna jää paneelin alle (ruutukoordinaatit)", geo)

        # toinen telakka: vasen reuna (vanha _NET_WM_STRUT)
        d2 = dock(0, 40, 30, 700, strut=(30, 0, 0, 0))
        check(wait_for(lambda: struts()["left"] == 30 and struts()["top"] == 40), "toinen telakka lisää vasemman varauksen (_NET_WM_STRUT)", struts())

        # telakan katoaminen vapauttaa reunan
        conn.core.DestroyWindow(d1)
        conn.flush()
        check(wait_for(lambda: struts()["top"] == 0 and struts()["left"] == 30), "telakan kadotessa sen varaus poistuu", struts())
        conn.core.DestroyWindow(d2)
        conn.flush()
        check(wait_for(lambda: struts() == {"left": 0, "top": 0, "right": 0, "bottom": 0}), "kaikkien kadotessa alue palautuu", struts())
        wa = s.x("xprop", "-root", "_NET_WORKAREA")
        check("0, 0, 1280, 800" in wa, "_NET_WORKAREA palautuu", wa)
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
