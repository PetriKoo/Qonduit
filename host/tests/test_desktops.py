#!/usr/bin/env python3
"""Usean näytön työpöydät (protokolla 7.15): monitors-tapahtuma, päänäytön valinta (tehtäväpalkki ja ikkunoiden työalue siirtyvät), näytön oma työpöytäsäiliö
(set_monitor_desktop, piilotettu säiliöolio) ja virheet. Näytöt annetaan --monitors-valinnalla (yksi Xephyr-ruutu jaettuna kahteen "näyttöön"). Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 host/tests/test_desktops.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, Results
from test_wm import Session, wait_for

R = Results()
check = R.check


def pixel(s, x, y):
    out = s.x("import", "-window", "root", "-crop", "1x1+%d+%d" % (x, y), "txt:-")
    m = __import__("re").search(r"\((\d+),\s*(\d+),\s*(\d+)", out)
    return tuple(int(g) for g in m.groups()) if m else None


def splash_test():
    """Aloitusruudun aikana muut näytöt peittyvät mustalla, ja peite poistuu, kun aloitusruutu päättyy (muuten työpöytä jäisi mustaksi)."""
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"], splash=True)
    try:
        time.sleep(0.6)
        check(wait_for(lambda: (pixel(s, 960, 400) or (1, 1, 1)) == (0, 0, 0), 3), "aloitusruudun aikana toinen näyttö on musta", pixel(s, 960, 400))
        s.x("xdotool", "mousemove", "300", "300", "click", "1")   # klikkaus ohittaa aloitusruudun
        check(wait_for(lambda: (pixel(s, 960, 400) or (0, 0, 0)) != (0, 0, 0), 5), "aloitusruudun päätyttyä peite poistuu ja toisen näytön työpöytä näkyy", pixel(s, 960, 400))
        check(wait_for(lambda: (pixel(s, 300, 400) or (0, 0, 0)) != (0, 0, 0), 2), "päänäytön työpöytä näkyy")
    finally:
        s.close()


def main():
    missing = [t for t in ["Xephyr"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    try:
        c = s.c

        def err_of(msg):
            c.send(msg)
            c.send({"action": "debug_ui"})
            e = None
            while True:
                m = c.recv(2)
                if m is None or m.get("event") == "debug_ui":
                    return e
                if m.get("event") == "error":
                    e = m.get("code")

        # --- monitors-tapahtuma (tilaus subscribe_monitors) ---
        c.send({"action": "subscribe_monitors"})
        mon = c.expect("monitors", 2)
        check(mon is not None and [m["name"] for m in mon["monitors"]] == ["M1", "M2"] and mon["primary"] == "M1", "monitors-tapahtuma: M1 ja M2, päänäyttö M1", mon)
        check(mon and mon["monitors"][1]["x"] == 640 and mon["monitors"][1]["width"] == 640 and mon["monitors"][1]["primary"] is False, "näytön mitat ja paikka")

        # --- ikkunoiden työalue on päänäyttö ilman tehtäväpalkkia ---
        c.send({"action": "wm_subscribe"})
        area = c.expect("wm_area", 2)
        check(area is not None and area["x"] == 0 and area["width"] == 640 and area["height"] == 752, "wm_area = päänäytön työalue (ilman tehtäväpalkkia)", area)

        # --- valintaikkunat keskitetään päänäytölle, ei kaikkien näyttöjen keskelle ---
        import re
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "spec", "qml", "dialog.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "dialog", "source": f.read()})
        c.send({"action": "message_box", "message_id": "m1", "title": "T", "text": "Hei", "kind": "info", "buttons": ["ok"]})

        def dialog_geometry():
            out = s.x("xwininfo", "-root", "-tree")
            for line in out.splitlines():
                m = re.search(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)\s+\+", line)
                if m and (int(m.group(1)), int(m.group(2))) != (1280, 800) and int(m.group(1)) > 300:
                    return tuple(int(g) for g in m.groups())
            return None
        g = wait_for(dialog_geometry, 5)
        check(g is not None and g[2] + g[0] // 2 == 320, "valintaikkuna on päänäytön (0..640) keskellä", g)
        c.send({"action": "debug_qml_invoke", "window_id": "@dialog", "object": "btn:ok", "method": "click", "target_id": "ui"})

        # --- oikeudet ---
        check(err_of({"action": "set_primary_monitor", "name": "M2"}) == "not_allowed", "ilman oliotyyppejä päänäytön vaihto kielletään")

        # --- näytön oma työpöytä ---
        c.send({"action": "define_type", "type": "kansio", "container": True, "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "tiedosto", "icon": "subprogram.png"})
        c.send({"action": "item_add", "item_id": "p1", "type": "tiedosto", "name": "Pää", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "d2", "type": "kansio", "name": "Toinen työpöytä", "hidden": True})
        c.send({"action": "item_add", "item_id": "s1", "type": "tiedosto", "name": "Toisella 1", "parent_id": "d2", "x": 30, "y": 30})
        c.send({"action": "item_add", "item_id": "s2", "type": "tiedosto", "name": "Toisella 2", "parent_id": "d2", "x": 130, "y": 30})
        time.sleep(0.3)

        def pane(cid=None):
            msg = {"action": "debug_pane_info"}
            if cid:
                msg["container_id"] = cid
            c.send(msg)
            return c.expect("debug_pane_info", 2)

        check(pane()["total"] == 1, "piilotettu säiliö ei näy päänäytön paneelissa", pane())
        c.send({"action": "debug_pane_info", "container_id": "d2"})
        e = c.expect("error", 1)
        check(e is not None, "ennen set_monitor_desktop-komentoa säiliön paneelia ei ole")
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "d2"}) is None, "set_monitor_desktop hyväksytään")
        p = pane("d2")
        check(p is not None and p["total"] == 2 and p["view_width"] == 640 and p["view_height"] == 800, "näytön työpöytä näyttää säiliön sisällön koko näytön kokoisena", p)
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "p1"}) == "not_found", "ei-säiliö hylätään")
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "ei-ole"}) == "not_found", "tuntematon säiliö hylätään")

        # --- päänäytön vaihto ---
        check(err_of({"action": "set_primary_monitor", "name": "M9"}) == "not_found", "tuntematon näyttö hylätään")
        c.send({"action": "set_primary_monitor", "name": "M2"})
        mon = c.expect("monitors", 2)
        check(mon is not None and mon["primary"] == "M2", "päänäytön vaihto ilmoitetaan", mon)
        area = c.expect("wm_area", 2)
        check(area is not None and area["x"] == 640 and area["width"] == 640 and area["height"] == 752, "ikkunoiden työalue siirtyy uudelle päänäytölle", area)
        # nyt M1 on toissijainen: sille voi asettaa oman työpöydän
        c.send({"action": "item_add", "item_id": "d1", "type": "kansio", "name": "Ensimmäinen työpöytä", "hidden": True})
        c.send({"action": "item_add", "item_id": "t1", "type": "tiedosto", "name": "Vasemmalla", "parent_id": "d1", "x": 10, "y": 10})
        time.sleep(0.2)
        check(err_of({"action": "set_monitor_desktop", "monitor": "M1", "container_id": "d1"}) is None, "entiselle päänäytölle voi asettaa työpöydän")
        p = pane("d1")
        check(p is not None and p["total"] == 1 and p["view_height"] == 800, "ja se on koko näytön korkuinen", p)
        # poisto
        check(err_of({"action": "set_monitor_desktop", "monitor": "M1", "container_id": ""}) is None, "tyhjä säiliö poistaa näytön työpöydän")
        c.send({"action": "debug_pane_info", "container_id": "d1"})
        check(c.expect("error", 1) is not None, "paneeli poistui")
        # säiliön poisto tyhjentää näytön työpöydän
        c.send({"action": "item_remove", "item_id": "d2"})
        time.sleep(0.3)
        c.send({"action": "debug_pane_info", "container_id": "d2"})
        check(c.expect("error", 1) is not None, "säiliön poisto poistaa näytön paneelin")
    finally:
        s.close()
    splash_test()
    return R.summary()


sys.exit(main())
