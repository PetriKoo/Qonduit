#!/usr/bin/env python3
"""Protokollan 2.11 lisäykset: kuvakeviitteet (theme: ja path:), ikonin oma vihje, container_open, työpöydän taustalle pudotetut tiedostot
(desktop_options, background_files_dropped) ja valikkokohtien kuvakkeet. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_refs.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene", 2)


def item(c, item_id):
    return next((i for i in scene(c)["items"] if i["item_id"] == item_id), None)


def errors_after(c, msg):
    """Lähettää viestin ja palauttaa mahdollisen virhekoodin (synkronoi debug_scenellä)."""
    c.send(msg)
    c.send({"action": "debug_scene"})
    err = None
    while True:
        m = c.recv(2)
        if m is None or m.get("event") == "debug_scene":
            return err
        if m.get("event") == "error":
            err = m.get("code")


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("viitteet")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png", "container": True, "accepts_files": True})
        png = os.path.join(ROOT, "spec", "icons", "user.png")

        # --- kuvakeviitteet ---
        check(errors_after(c, {"action": "item_add", "item_id": "p", "type": "t", "name": "Polku", "icon": "path:" + png, "x": 10, "y": 10}) is None, "path:-viite hyväksytään")
        check(item(c, "p")["icon_source"] == "path", "path:-kuvake ladataan tiedostosta", item(c, "p"))
        check(errors_after(c, {"action": "item_add", "item_id": "q", "type": "t", "name": "Puuttuva", "icon": "path:/ei/ole/tata.png", "x": 120, "y": 10}) is None, "puuttuva tiedosto ei ole virhe")
        check(item(c, "q")["icon_source"] != "path", "puuttuvan tiedoston kuvake korvautuu", item(c, "q"))
        check(errors_after(c, {"action": "item_add", "item_id": "r", "type": "t", "name": "Suhteellinen", "icon": "path:suhteellinen.png"}) is not None, "suhteellinen path: hylätään")
        check(errors_after(c, {"action": "item_add", "item_id": "s", "type": "t", "name": "Huono", "icon": "theme:../x"}) is not None, "kelpaamaton theme:-nimi hylätään")
        check(errors_after(c, {"action": "item_add", "item_id": "u", "type": "t", "name": "Teema", "icon": "theme:folder", "x": 230, "y": 10}) is None, "theme:-viite hyväksytään")
        check(item(c, "u")["icon_source"] in ("theme", "placeholder", "file"), "theme:-kuvakkeella on lähde", item(c, "u"))
        check(errors_after(c, {"action": "item_update", "item_id": "u", "icon": "path:" + png}) is None and item(c, "u")["icon_source"] == "path", "item_update vaihtaa viitteeseen")

        # --- vihje ---
        with open(os.path.join(ROOT, "spec", "qml", "tooltip.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "tooltip", "source": f.read()})
        check(errors_after(c, {"action": "item_add", "item_id": "v", "type": "t", "name": "Vihjeellinen", "tooltip": "Oma vihje\nrivi 2", "x": 340, "y": 10}) is None, "item_add tooltip")
        c.send({"action": "debug_tooltip", "item_id": "v"})
        txt = None
        for _ in range(20):
            c.send({"action": "debug_qml", "window_id": "@tooltip", "object": "label", "property": "text"})
            m = c.expect("debug_qml", 1)
            txt = m.get("value") if m else None
            if txt:
                break
            time.sleep(0.1)
        check(txt is not None and "Oma vihje" in txt and "rivi 2" in txt, "ikonin oma vihje näkyy", txt)
        c.send({"action": "debug_tooltip", "hide": True})
        check(errors_after(c, {"action": "item_update", "item_id": "v", "tooltip": "Uusi"}) is None, "item_update tooltip")

        # --- container_open ---
        c.send({"action": "debug_open", "item_id": "v"})
        e = c.expect("container_open", 2)
        check(e and e["item_id"] == "v", "säiliön avaus lähettää container_open", e)

        # --- taustalle pudotetut tiedostot ---
        f1 = os.path.join(run, "pudotus.txt")
        with open(f1, "w") as f:
            f.write("x")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("debug_file_drop", 2)
        check(e and e["accepted"] is False, "ilman desktop_options-valintaa työpöydän tausta ei ota tiedostoja", e)
        check(c.expect("background_files_dropped", 0.3) is None, "tapahtumaa ei lähetetä")
        check(errors_after(c, {"action": "desktop_options", "accepts_files": True}) is None, "desktop_options hyväksytään")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("background_files_dropped", 2)
        check(e and e["container_id"] == "desktop" and e["files"] == [f1], "työpöydän taustalle pudotus lähettää background_files_dropped", e)
        c.send({"action": "debug_open", "item_id": "v"})
        time.sleep(0.4)
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "v"})
        e = c.expect("background_files_dropped", 2)
        check(e and e["container_id"] == "v", "säiliön ikkunan taustalle pudotus (accepts_files-tyyppi)", e)
        check(errors_after(c, {"action": "desktop_options", "accepts_files": False}) is None, "valinnan voi poistaa")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("debug_file_drop", 2)
        check(e and e["accepted"] is False, "poistettu valinta estää pudotuksen", e)

        # --- valikon kuvakkeet ---
        entries = [{"type": "submenu", "label": "Ryhmä", "icon": "theme:applications-office", "items": [{"type": "item", "id": "x", "label": "X", "icon": "path:" + png}]},
                   {"type": "item", "id": "y", "label": "Y", "icon": "theme:folder"}]
        check(errors_after(c, {"action": "set_start_menu", "items": entries}) is None, "valikkokohtien icon hyväksytään")
        c.send({"action": "debug_start_menu"})
        m = c.expect("debug_menu", 2)
        check(m and m["items"][0].get("icon") == "theme:applications-office" and m["items"][0]["items"][0].get("icon") == "path:" + png, "icon säilyy valikossa", m)
        bad = [{"type": "item", "id": "z", "label": "Z", "icon": "kuva.png"}]
        check(errors_after(c, {"action": "set_start_menu", "items": bad}) is not None, "kelpaamaton valikon icon hylätään")
    return R.summary()


sys.exit(main())
