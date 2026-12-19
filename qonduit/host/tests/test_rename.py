#!/usr/bin/env python3
"""Olioiden uudelleennimeäminen isännässä (qonduit/protocol.md luku 7.9): valikko, F2, muokkauskenttä (Enter, Esc, kohdistuksen
poistuminen), item_rename_request ja nimen vaihtuminen vasta moduulin vahvistuksella. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_rename.py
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
    return c.expect("debug_scene")


def name_of(c, item_id):
    return next((i["name"] for i in scene(c)["items"] if i["item_id"] == item_id), None)


def main():
    for qml in (True, False):   # moduulin lähettämä QML-muokkain ja isännän varalla oleva QLineEdit
        print("--- muokkain:", "QML" if qml else "QLineEdit (varalla)")
        run_all(qml)
    return R.summary()


def run_all(qml):
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("nimeä")
        if qml:
            with open(os.path.join(ROOT, "spec", "qml", "rename.qml"), encoding="utf-8") as f:
                c.send({"action": "set_shell_qml", "target": "rename", "source": f.read()})
            check(c.expect("error", 0.5) is None, "rename.qml hyväksytään")
        c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "kansio", "container": True})
        c.send({"action": "item_add", "item_id": "a", "type": "tuote", "name": "Alku", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "b", "type": "tuote", "name": "Toinen", "x": 140, "y": 20})
        c.send({"action": "item_add", "item_id": "k", "type": "kansio", "name": "Kansio", "x": 260, "y": 20})
        c.send({"action": "item_add", "item_id": "s", "type": "tuote", "name": "Sisällä", "parent_id": "k"})
        time.sleep(0.3)

        # --- oletusvalikko ---
        c.send({"action": "debug_item_menu", "item_id": "a"})
        m = c.expect("debug_menu")
        check([i["id"] for i in m["items"]] == ["open", "rename", "delete"] and m["items"][1]["label"] == "Nimeä uudelleen…", "oletusvalikossa on Nimeä uudelleen…", m)

        # --- muokkauskenttä: Enter lähettää pyynnön, nimi ei vaihdu ennen vahvistusta ---
        c.send({"action": "debug_rename_edit", "item_id": "a", "text": "  Uusi nimi  ", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "a" and r["name"] == "Uusi nimi", "Enter: item_rename_request trimmattuna", r)
        check(name_of(c, "a") == "Alku", "isäntä ei vaihda nimeä itse")
        c.send({"action": "item_update", "item_id": "a", "name": "Uusi nimi"})
        time.sleep(0.2)
        check(name_of(c, "a") == "Uusi nimi", "nimi vaihtuu, kun moduuli vahvistaa item_updatella")

        # Enter ei saa avata oliota (QLineEdit päästää Enterin eteenpäin)
        c.send({"action": "debug_rename_edit", "item_id": "k", "text": "Kansio", "finish": "enter"})
        time.sleep(0.3)
        check(scene(c)["open_containers"] == [], "Enter nimenmuokkauksessa ei avaa säiliötä")

        # --- peruutus, tyhjä, muuttumaton ---
        for how, text, label in [("escape", "Jokin muu", "Esc peruu"), ("enter", "   ", "tyhjä nimi ei lähde"), ("enter", "Uusi nimi", "muuttumaton nimi ei lähde")]:
            c.send({"action": "debug_rename_edit", "item_id": "a", "text": text, "finish": how})
            check(c.expect("item_rename_request", 0.5) is None, label)
        # kohdistuksen poistuminen vahvistaa
        c.send({"action": "debug_rename_edit", "item_id": "b", "text": "Blur", "finish": "blur"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "b" and r["name"] == "Blur", "kohdistuksen poistuminen vahvistaa", r)
        c.send({"action": "item_update", "item_id": "b", "name": "Toinen"})

        # --- valikko ja F2 avaavat muokkauskentän ---
        check(scene(c)["rename_editors"] == [], "ei muokkausta aluksi")
        c.send({"action": "debug_item_menu_click", "item_id": "a", "id": "rename"})
        time.sleep(0.2)
        check(scene(c)["rename_editors"] == ["a"], "valikon Nimeä uudelleen… avaa muokkauskentän")
        c.send({"action": "debug_select", "item_ids": ["b"]})
        c.expect("debug_selection")
        c.send({"action": "debug_pane_key", "key": "f2"})
        c.expect("debug_selection")
        time.sleep(0.2)
        check(scene(c)["rename_editors"] == ["b"], "F2 avaa valitun ikonin muokkauksen (aiempi sulkeutuu)", scene(c)["rename_editors"])
        c.send({"action": "debug_select", "item_ids": ["a", "b"]})
        c.expect("debug_selection")
        c.send({"action": "debug_pane_key", "key": "escape"})
        c.expect("debug_selection")

        # --- säiliön ikkunassa ---
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.4)
        c.send({"action": "debug_rename_edit", "item_id": "s", "text": "Sisällä uusi", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "s" and r["name"] == "Sisällä uusi", "nimeäminen toimii säiliön ikkunassa", r)
        c.send({"action": "debug_rename", "item_id": "b", "name": "Suora"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "b" and r["name"] == "Suora", "debug_rename lähettää pyynnön", r)
        c.send({"action": "item_update", "item_id": "k", "name": "Kansio 2"})
        time.sleep(0.2)
        check(name_of(c, "k") == "Kansio 2", "säiliön nimen vaihto päivittää sen")
        if qml:   # QML-muokkaimen oma käyttö: kenttä, Enter ja Esc suoraan QML:ään
            c.send({"action": "debug_rename_edit", "item_id": "a", "text": "Kesken", "finish": "none"})
            time.sleep(0.2)
            c.send({"action": "debug_qml", "window_id": "@rename", "object": "field", "property": "text"})
            e = c.expect("debug_qml", 2)
            check(e and e["value"] == "Kesken", "muokkain on QML-näkymä ja kenttä sisältää tekstin", e)
            c.send({"action": "debug_qml", "window_id": "@rename", "object": "field", "property": "maximumLength"})
            e = c.expect("debug_qml", 2)
            check(e and e["value"] == 128, "isäntä antaa enimmäispituuden", e)
            c.send({"action": "debug_qml_key", "window_id": "@rename", "object": "field", "key": "return"})
            r = c.expect("item_rename_request", 2)
            check(r and r["item_id"] == "a" and r["name"] == "Kesken", "Enter QML:ssä lähettää pyynnön", r)
            time.sleep(0.2)
            check(scene(c)["rename_editors"] == [], "muokkain sulkeutuu")
            c.send({"action": "set_shell_qml", "target": "rename", "source": "import os\nItem { }"})
            e = c.expect("error", 1)
            check(e and e["code"] == "bad_qml", "kielletty QML hylätään")
    return None


sys.exit(main())
