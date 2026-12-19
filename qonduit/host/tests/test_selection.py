#!/usr/bin/env python3
"""Usean ikonin valinta ja ryhmäraahaus (qonduit/protocol.md luku 7.4, 7.8): valinta, valintakehys, Ctrl+A, usean olion
item_drop, hylkäys, usean olion poistopyyntö. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_selection.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def sel(c, container="desktop"):
    c.send({"action": "debug_selection", "container_id": container})
    return sorted(c.expect("debug_selection")["selected"])


def do(c, action, container="desktop", **kw):
    c.send(dict(kw, action=action, container_id=container))
    m = c.expect("debug_selection")
    return sorted(m["selected"]) if m else None


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("valinta")
        c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png", "creatable": True})
        c.send({"action": "define_type", "type": "henkilö", "icon": "user.png", "creatable": True})
        c.send({"action": "define_type", "type": "tilaus", "icon": "group.png", "container": True, "accepts": ["tuote"], "creatable": True})
        for i, (x, y) in enumerate([(20, 30), (130, 30), (240, 30), (20, 160)], 1):
            c.send({"action": "item_add", "item_id": f"k{i}", "type": "tuote", "name": f"Tuote {i}", "x": x, "y": y})
        c.send({"action": "item_add", "item_id": "p1", "type": "henkilö", "name": "Petri", "x": 500, "y": 30})
        c.send({"action": "item_add", "item_id": "t1", "type": "tilaus", "name": "Tilaus", "x": 500, "y": 160})
        time.sleep(0.3)

        # --- valinta ---
        check(sel(c) == [], "alussa ei valintaa")
        check(do(c, "debug_select", item_ids=["k1", "k2"]) == ["k1", "k2"], "usean ikonin valinta")
        check(do(c, "debug_select", item_ids=["k3"], additive=True) == ["k1", "k2", "k3"], "lisäävä valinta")
        check(do(c, "debug_select", item_ids=["k4"]) == ["k4"], "uusi valinta korvaa vanhan")
        check(do(c, "debug_select_rect", x=0, y=0, width=230, height=140) == ["k1", "k2"], "valintakehys valitsee sen alle jäävät ikonit")
        check(do(c, "debug_select_rect", x=230, y=0, width=60, height=60, additive=True) == ["k1", "k2", "k3"], "valintakehys lisäävänä")
        check(do(c, "debug_pane_key", key="escape") == [], "Esc poistaa valinnan")
        check(len(do(c, "debug_pane_key", key="ctrl+a")) == 6, "Ctrl+A valitsee kaikki", sel(c))
        do(c, "debug_pane_key", key="escape")

        # --- ryhmäpudotus: yksi item_drop, kaikki oliot paikkoineen ---
        do(c, "debug_select", item_ids=["k1", "k2", "k3"])
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k1", "target_id": "t1", "x": 300, "y": 200, "copy": False})
        d = c.expect("item_drop")
        check(d and d["item_id"] == "k1" and (d["x"], d["y"]) == (300, 200) and d["target_id"] == "t1" and d["copy"] is False, "item_drop: ensisijainen olio ja paikka", d)
        got = [(i["item_id"], i["x"], i["y"]) for i in d["items"]] if d else []
        check(got == [("k1", 300, 200), ("k2", 410, 200), ("k3", 520, 200)], "items: kaikki valitut, keskinäinen asettelu säilyy", got)
        check(c.expect("item_drop", 0.4) is None, "yksi tapahtuma koko joukolle")
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})
        time.sleep(0.2)

        # Ctrl = kopio
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k2", "target_id": "t1", "x": 5, "y": 6, "copy": True})
        d = c.expect("item_drop")
        check(d and d["copy"] is True and d["item_id"] == "k2" and [i["item_id"] for i in d["items"]] == ["k2", "k1", "k3"] and (d["items"][1]["x"], d["items"][1]["y"]) == (0, 6),
              "primary ensin, kopio-lippu, paikat eivät mene negatiivisiksi", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # raahattu olio, joka ei kuulu valintaan: vain se
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k4", "target_id": "t1", "x": 7, "y": 8, "copy": False})
        d = c.expect("item_drop")
        check(d and [i["item_id"] for i in d["items"]] == ["k4"], "valinnan ulkopuolinen olio raahautuu yksin", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- yksikin kelpaamaton hylkää koko pudotuksen ---
        do(c, "debug_select", item_ids=["k1", "p1"])
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k1", "target_id": "t1", "x": 1, "y": 1, "copy": False})
        check(c.expect("item_drop", 0.6) is None, "kohde ei hyväksy kaikkia: pudotus hylätään eikä moduuli saa tapahtumaa")

        # --- suora usean olion pudotus (debug_drop items) ---
        c.send({"action": "debug_drop", "target_id": "t1", "copy": False, "items": [{"item_id": "k3", "x": 1, "y": 2}, {"item_id": "k4", "x": 3, "y": 4}]})
        d = c.expect("item_drop")
        check(d and d["item_id"] == "k3" and [(i["item_id"], i["x"], i["y"]) for i in d["items"]] == [("k3", 1, 2), ("k4", 3, 4)], "debug_drop items", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": True})
        c.send({"action": "debug_drop", "item_id": "k1", "target_id": "t1", "x": 9, "y": 9, "copy": False})
        d = c.expect("item_drop")
        check(d and len(d["items"]) == 1 and d["items"][0]["item_id"] == "k1", "yksittäinenkin pudotus sisältää items-listan", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- poisto: yksi pyyntö koko valinnalle ---
        do(c, "debug_select", item_ids=["k1", "k2"])
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "delete"})
        e = c.expect("item_delete_request")
        c.expect("debug_selection")
        check(e and e["item_id"] == "k1" and e["items"] == ["k1", "k2"], "Delete: yksi item_delete_request, kaikki valitut", e)
        check(c.expect("item_delete_request", 0.4) is None, "ei erillisiä pyyntöjä jokaiselle")
        c.send({"action": "debug_request_delete", "item_id": "k3"})
        e = c.expect("item_delete_request")
        check(e and e["items"] == ["k3"], "yksittäinen poistopyyntö sisältää items-listan", e)

        # --- valinta pysyy järkevänä, kun olioita poistuu ---
        do(c, "debug_select", item_ids=["k1", "k2", "k3"])
        c.send({"action": "item_remove", "item_id": "k2"})
        time.sleep(0.3)
        check(sel(c) == ["k1", "k3"], "poistunut olio poistuu valinnasta", sel(c))

        # --- säiliön ikkunan paneeli ---
        c.send({"action": "item_add", "item_id": "k9", "type": "tuote", "name": "Sisällä 1", "parent_id": "t1"})
        c.send({"action": "item_add", "item_id": "k10", "type": "tuote", "name": "Sisällä 2", "parent_id": "t1"})
        c.send({"action": "debug_open", "item_id": "t1"})
        time.sleep(0.5)
        check(do(c, "debug_select", container="t1", item_ids=["k9", "k10"]) == ["k10", "k9"], "valinta toimii säiliön ikkunassa")
        check(sel(c) == ["k1", "k3"], "paneelien valinnat ovat erillisiä")
        check(len(do(c, "debug_pane_key", container="t1", key="ctrl+a")) == 2, "Ctrl+A valitsee vain avoimen paneelin ikonit")
        c.send({"action": "debug_selection", "container_id": "ei-ole"})
        check(c.expect("error")["code"] == "not_found", "tuntematon paneeli: not_found")

        # --- pitkä painallus = oikea painike (kosketusnäyttö) ---
        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def mouse(kind, x, y, **kw):
            c.send(dict({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y}, **kw))

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 300}}})
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": []})
        c.expect("debug_selection")
        mouse("press", 40, 40, item_id="k4")
        time.sleep(0.15)
        check(popup()["open"] is False, "ennen aikarajaa ei valikkoa")
        time.sleep(0.5)
        p = popup()
        check(p["open"] and any("Avaa" in t for t in p["items"]), "pitkä painallus ikonilla avaa ikonin valikon", p)
        check(sel(c) == ["k4"], "pitkä painallus valitsee ikonin", sel(c))
        popup(close=True)
        mouse("release", 40, 40, item_id="k4")
        check(sel(c) == ["k4"], "vapautus valikon jälkeen ei muuta valintaa")

        mouse("press", 40, 40, item_id="k3")
        time.sleep(0.1)
        mouse("release", 40, 40, item_id="k3")
        time.sleep(0.5)
        check(popup()["open"] is False and sel(c) == ["k3"], "lyhyt painallus ei avaa valikkoa (tavallinen klikkaus)")

        mouse("press", 40, 40, item_id="k3")
        time.sleep(0.1)
        mouse("move", 80, 80, item_id="k3")   # yli raahauskynnyksen: raahaus, ei valikkoa
        time.sleep(0.5)
        check(popup()["open"] is False, "liike ennen aikarajaa peruu pitkän painalluksen")
        mouse("release", 80, 80, item_id="k3")
        time.sleep(0.3)

        mouse("press", 700, 500)   # tyhjä kohta
        time.sleep(0.8)
        p = popup()
        check(p["open"] and any("Uusi" in t for t in p["items"]), "pitkä painallus tyhjässä kohdassa avaa tyhjän kohdan valikon", p)
        popup(close=True)
        mouse("release", 700, 500)

        mouse("press", 700, 500)
        time.sleep(0.1)
        mouse("move", 760, 560)   # valintakehys alkaa
        time.sleep(0.5)
        check(popup()["open"] is False, "valintakehyksen veto peruu pitkän painalluksen")
        mouse("release", 760, 560)

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 0}}})
        mouse("press", 40, 40, item_id="k4")
        time.sleep(1.0)
        check(popup()["open"] is False, "long_press 0 poistaa toiminnon käytöstä")
        mouse("release", 40, 40, item_id="k4")
        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 99999}}})
        e = c.expect("error")
        check(e and e["code"] == "bad_theme", "liian suuri aika hylätään", e)
    return R.summary()


sys.exit(main())
