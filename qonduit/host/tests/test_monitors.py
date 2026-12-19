#!/usr/bin/env python3
"""Usean näytön tuki: kuori peittää koko työpöydän ja suurennus täyttää vain sen näytön, jolla ikkuna on (palautus muistaa paikan ja koon), reunaan kiinnitys toimii
näytön reunoihin ja wm_state/wm_move_resize noudattavat samaa. Näytöt annetaan --monitors-valinnalla (yksi Xephyr-ruutu jaettuna kahteen "näyttöön"). Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_monitors.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def main():
    missing = [t for t in ["Xephyr", "xterm"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    try:
        with open(os.path.join(ROOT, "spec", "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        xterm(s, "kone")
        w = wait_for(lambda: s.win("kone"))
        xid = w["xid"]
        fr = w["frame"]

        def win():
            return s.win("kone")

        def frame_invoke(obj, method="click", args=None):
            m = {"action": "debug_qml_invoke", "window_id": "@frame:kone", "object": obj, "method": method}
            if args:
                m["args"] = args
            s.c.send(m)

        def outer(w_):   # kehyksen ulkomitat työpöytäalueen koordinaateissa
            return (w_["x"] - w_["frame"]["left"], w_["y"] - w_["frame"]["top"], w_["width"] + w_["frame"]["left"] + w_["frame"]["right"],
                    w_["height"] + w_["frame"]["top"] + w_["frame"]["bottom"])

        # oikea näyttö
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 700, "y": 120, "width": 300, "height": 200})
        time.sleep(0.4)
        before = outer(win())
        frame_invoke("btn:maximize")
        check(wait_for(lambda: win()["state"] == "maximized"), "suurennuspainike: tila maximized")
        o = outer(win())
        check(o[0] == 640 and o[2] == 640 and o[1] == 0 and o[3] == 800, "suurennus täyttää vain oikean näytön (640..1280); muulla kuin päänäytöllä ei ole tehtäväpalkkia", o)
        frame_invoke("btn:maximize")
        check(wait_for(lambda: win()["state"] == "normal") and outer(win()) == before, "uusi painallus palauttaa edellisen koon ja paikan", (outer(win()), before))

        # vasen näyttö
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 100, "y": 100})
        time.sleep(0.3)
        s.c.send({"action": "wm_state", "xid": xid, "state": "maximized"})
        check(wait_for(lambda: win()["state"] == "maximized"), "wm_state maximized")
        o = outer(win())
        check(o[0] == 0 and o[2] == 640 and o[3] == 752, "vasemmalla (pää)näytöllä suurennus täyttää näytön tehtäväpalkin yläpuolelle (0..640)", o)
        s.c.send({"action": "wm_state", "xid": xid, "state": "normal"})
        wait_for(lambda: win()["state"] == "normal")

        # wm_move_resize poistaa näytön täytön
        s.c.send({"action": "wm_state", "xid": xid, "state": "maximized"})
        wait_for(lambda: win()["state"] == "maximized")
        s.c.send({"action": "wm_move_resize", "xid": xid, "width": 300, "height": 200})
        check(wait_for(lambda: win()["state"] == "normal" and win()["width"] == 300), "koon asettaminen komennolla poistaa näytön täytön")

        # reunaan kiinnitys näytön mukaan: oikean näytön vasemmassa reunassa (x = 640) ikkuna täyttää tämän näytön vasemman puolikkaan
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 900, "y": 150})
        time.sleep(0.3)
        o = outer(win())
        frame_invoke("titlebar", "release", [641 - o[0], 300 - o[1]])
        check(wait_for(lambda: outer(win())[0] == 640 and outer(win())[2] == 320), "oikean näytön vasempaan reunaan raahaus: tämän näytön vasen puolikas", outer(win()))
        frame_invoke("titlebar", "release", [1279 - outer(win())[0], 300 - outer(win())[1]])
        check(wait_for(lambda: outer(win())[0] == 960 and outer(win())[2] == 320), "oikeaan reunaan: tämän näytön oikea puolikas", outer(win()))
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 100, "y": 150})
        time.sleep(0.3)
        o = outer(win())
        frame_invoke("titlebar", "release", [200 - o[0], 0 - o[1]])
        check(wait_for(lambda: win()["state"] == "maximized"), "yläreunaan raahaus suurentaa ikkunan")
        check(outer(win())[0] == 0 and outer(win())[2] == 640, "ja se täyttää vasemman näytön", outer(win()))
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
