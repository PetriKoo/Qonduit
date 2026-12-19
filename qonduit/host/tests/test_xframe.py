#!/usr/bin/env python3
"""Muiden ohjelmien X11-ikkunat moduulin QML-kehyksellä (windowframe): xterm saa QML-otsikkopalkin, otsikko ja aktiivisuus päivittyvät, kehyksen mitat
näkyvät wm-kuvauksessa, suurenna/pienennä/sulje-painikkeet toimivat (sulku lähettää WM_DELETE_WINDOW), kehyksetön sääntö ohittaa kehyksen. Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_xframe.py
"""
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def main():
    missing = [t for t in ["Xephyr", "xterm", "xdotool", "wmctrl", "xprop"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        with open(os.path.join(ROOT, "spec", "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        p = xterm(s, "kehystetty")
        w = wait_for(lambda: s.win("kehystetty"))
        check(w is not None and w["decorated"] is True, "xterm tulee hallintaan ja on kehystetty", w)
        check(w and w["frame"]["top"] > 20 and w["frame"]["left"] > 0, "kehyksen mitat näkyvät (otsikkopalkki + reunus)", w and w["frame"])
        check(wait_for(lambda: qget(s.c, "@frame:kehystetty", "title", "text") == "kehystetty"), "QML-otsikkopalkki näyttää ikkunan otsikon")
        check(qget(s.c, "@frame:kehystetty", "", "d")["active"] is True, "uusi ikkuna on aktiivinen")

        s.x("xdotool", "search", "--name", "kehystetty", "set_window", "--name", "uusi otsikko")
        check(wait_for(lambda: qget(s.c, "@frame:uusi otsikko", "title", "text") == "uusi otsikko"), "otsikon vaihto päivittää palkin")

        # ohjelma muuttaa itse oman ikkunansa kokoa (esim. GTK-pääte kirjaimiin sovittaessa): kehys seuraa, eikä asiakkaan alle jää tyhjää aluetta.
        # xterm sovittaa koon kirjainruudukkoon, joten lopullinen koko voi poiketa pyydetystä: kehyksen ja asiakkaan koon pitää silti täsmätä.
        time.sleep(1.3)   # hallintaan ottamisen jälkeinen asettelu (noin sekunti) ei saa sekoittua ohjelman omaan koonmuutokseen
        s.x("xdotool", "search", "--name", "uusi otsikko", "windowsize", "520", "330")

        def client_size():
            m = re.search(r"Geometry: (\d+)x(\d+)", s.x("xdotool", "search", "--name", "uusi otsikko", "getwindowgeometry"))
            return (int(m.group(1)), int(m.group(2))) if m else None

        def synced():
            w_ = s.win("uusi otsikko")
            return w_ is not None and client_size() == (w_["width"], w_["height"]) and w_["width"] > 400
        check(wait_for(synced, 5), "ohjelman oma koonmuutos: kehys ja asiakasikkuna pysyvät samankokoisina", (client_size(), {k: (s.win("uusi otsikko") or {}).get(k) for k in ("width", "height")}))

        # suurenna ja palauta
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:uusi otsikko", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "maximized"), "suurennuspainike suurentaa X11-ikkunan")
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:uusi otsikko", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "normal"), "uusi painallus palauttaa sen")

        # pienennä
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:uusi otsikko", "object": "btn:minimize", "method": "click"})
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "minimized"), "pienennyspainike pienentää ikkunan")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("uusi otsikko")["xid"]})
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "normal"), "aktivointi palauttaa pienennetyn")

        # huomiopyyntö (_NET_WM_STATE_DEMANDS_ATTENTION) ja koko ruutu (_NET_WM_STATE_FULLSCREEN)
        with open(os.path.join(ROOT, "spec", "qml", "taskbar.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "taskbar", "source": f.read(), "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
        xterm(s, "toinen")
        wait_for(lambda: s.win("toinen"))
        # 1) WM_HINTS-urgency: xterm asettaa sen äänimerkistä (bellIsUrgent)
        s.app("xterm", "-T", "kello", "-xrm", "XTerm*bellIsUrgent: true", "-e", "sh", "-c", "sleep 1.5; printf '\\a'; sleep 60")
        wait_for(lambda: s.win("kello"))
        xterm(s, "peittävä")   # uusin ikkuna on aktiivinen, joten kello ei ole
        wait_for(lambda: s.win("peittävä"))
        check(wait_for(lambda: (s.win("kello") or {}).get("urgent") is True, 8), "WM_HINTS-urgency merkitsee ikkunan (urgent)")
        def task_urgent(title):
            s.c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "tasks"})
            m = s.c.expect("debug_qml", 1.5)
            return [t["urgent"] for t in (m or {}).get("value") or [] if t["title"] == title]
        check(wait_for(lambda: task_urgent("kello") == [True]), "tehtäväpalkin painike saa urgent-tilan")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("kello")["xid"]})
        check(wait_for(lambda: (s.win("kello") or {}).get("urgent") is False and task_urgent("kello") == [False]), "aktivointi kuittaa huomiopyynnön")
        # 2) _NET_WM_STATE_DEMANDS_ATTENTION (ClientMessage juureen)
        import xcffib, xcffib.xproto as xp, struct
        conn = xcffib.connect(s.display)
        root = conn.get_setup().roots[0].root
        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom
        target = s.win("uusi otsikko")["xid"]
        def state_msg(action, name):
            ev = struct.pack("BBHII", 33, 32, 0, target, atom("_NET_WM_STATE")) + struct.pack("5I", action, atom(name), 0, 1, 0)
            conn.core.SendEvent(False, root, xp.EventMask.SubstructureRedirect | xp.EventMask.SubstructureNotify, ev)
            conn.flush()
        state_msg(1, "_NET_WM_STATE_DEMANDS_ATTENTION")
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("urgent") is True), "_NET_WM_STATE_DEMANDS_ATTENTION merkitsee ikkunan")
        state_msg(0, "_NET_WM_STATE_DEMANDS_ATTENTION")
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("urgent") is False), "poisto kuittaa sen")
        xid = hex(target)
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "maximized"), "fullscreen täyttää työpöytäalueen (suurennus)")
        s.x("wmctrl", "-i", "-r", xid, "-b", "remove,fullscreen")
        check(wait_for(lambda: (s.win("uusi otsikko") or {}).get("state") == "normal"), "fullscreenin poisto palauttaa ikkunan")

        # kehyksetön sääntö
        s.c.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "alasti"}, "decorated": False}]})
        s.c.expect("wm_rules", 1)
        xterm(s, "alasti")
        w2 = wait_for(lambda: s.win("alasti"))
        check(w2 is not None and w2["decorated"] is False and qget(s.c, "@frame:alasti", "title", "text") is None, "sääntö decorated=false ohittaa QML-kehyksen", w2)

        # sulku lähettää WM_DELETE_WINDOW: xterm päättyy
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:uusi otsikko", "object": "btn:close", "method": "click"})
        check(wait_for(lambda: s.win("uusi otsikko") is None, 6) and wait_for(lambda: p.poll() is not None, 6), "sulkupainike sulkee ikkunan ja ohjelma saa WM_DELETE_WINDOWin")
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
