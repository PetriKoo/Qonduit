#!/usr/bin/env python3
"""Ikonipaneeli QML:nä (protokolla 13.6, target iconpane): moduulin QML piirtää ikonit, valinnan, valintakehyksen ja korostukset; isäntä antaa tilan
(näkyvät ikonit, valinta, vieritys, kehys, pudotustila, teeman värit ja mitat) ja hoitaa syötteet. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_iconpane.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def d(c, win="@iconpane"):
    c.send({"action": "debug_qml", "window_id": win, "object": "", "property": "d"})
    m = c.expect("debug_qml", 2)
    return m["value"] if m and "value" in m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def src():
    with open(os.path.join(ROOT, "spec", "qml", "iconpane.qml"), encoding="utf-8") as f:
        return f.read()


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("ikonipaneeli")
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "", "property": "width"})
        check(c.expect("error", 1)["code"] == "not_found", "ilman moduulin QML:ää paneelilla ei ole QML-näkymää")

        c.send({"action": "set_shell_qml", "target": "iconpane", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "kielletty QML hylätään")
        c.send({"action": "set_shell_qml", "target": "iconpane", "data": {"x": 1}})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "data ilman lähdettä hylätään")

        c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png", "label": "Tuote"})
        c.send({"action": "define_type", "type": "kansio", "container": True, "icon": "group.png"})
        for i in range(3):
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "tuote", "name": f"Olio {i}", "x": 20 + 100 * i, "y": 20})
        c.send({"action": "item_add", "item_id": "k", "type": "kansio", "name": "Kansio", "x": 20, "y": 200})
        c.send({"action": "set_shell_qml", "target": "iconpane", "source": src(), "data": {"oma": 42}})
        check(c.expect("error", 0.5) is None, "iconpane.qml hyväksytään")
        check(wait(lambda: (d(c) or {}).get("items") and len(d(c)["items"]) == 4), "paneeli saa ikonit QML:lle", (d(c) or {}).get("items"))
        s = d(c)
        names = sorted(i["name"] for i in s["items"])
        check(names == ["Kansio", "Olio 0", "Olio 1", "Olio 2"] and all(i["icon"].startswith("data:image/png;base64,") for i in s["items"]),
              "nimet ja kuvat (data-URL)", names)
        check(s["cellW"] > 0 and s["cellH"] > 0 and s["iconSize"] > 0 and s["onDark"] is True and s["isRoot"] is True, "mitat ja tila", {k: s[k] for k in ("cellW", "cellH", "iconSize", "onDark", "isRoot")})
        check(s["colors"]["accent"].lower() == "#ff4f7cff", "teeman värit (accent)", s["colors"])
        check(s.get("oma") == 42, "moduulin data yhdistyy host.data-arvoihin", s.get("oma"))

        # kuvat piirtyvät: QML-kohteet löytyvät
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "name", "property": "text"})
        check(c.expect("debug_qml", 2).get("value") in ("Olio 0", "Olio 1", "Olio 2", "Kansio"), "ikonin nimi piirretään QML:ssä")

        # valinta
        c.send({"action": "debug_select", "item_ids": ["a0", "a2"]})
        c.expect("debug_selection")
        check(wait(lambda: len((d(c) or {}).get("selected", {})) == 2), "valinta näkyy QML:lle")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(wait(lambda: len((d(c) or {}).get("selected", {"x": 1})) == 0), "valinnan tyhjennys")

        # valintakehys
        def mouse(kind, x, y):
            c.send({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y})
        mouse("press", 600, 400)
        mouse("move", 700, 480)
        check(wait(lambda: (d(c) or {}).get("band", {}).get("active") is True), "valintakehys näkyy raahatessa")
        b = d(c)["band"]
        check(b["w"] >= 90 and b["h"] >= 70, "kehyksen koko", b)
        mouse("release", 700, 480)
        check(wait(lambda: (d(c) or {}).get("band", {}).get("active") is False), "kehys katoaa vapautuksessa")

        # nimen ja kuvan päivitys
        c.send({"action": "item_update", "item_id": "a1", "name": "Uusi nimi"})
        check(wait(lambda: "Uusi nimi" in [i["name"] for i in (d(c) or {}).get("items", [])]), "nimen muutos päivittyy QML:ään")

        # säiliön paneeli
        c.send({"action": "item_add", "item_id": "s", "type": "tuote", "name": "Sisällä", "parent_id": "k"})
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.5)
        sk = d(c, "@iconpane:k")
        check(sk and [i["name"] for i in sk["items"]] == ["Sisällä"] and sk["isRoot"] is False and sk["onDark"] is False, "säiliön ikkunan paneeli on myös QML", sk and sk["items"])

        # säiliöikkunan tilarivi QML:nä
        with open(os.path.join(ROOT, "spec", "qml", "statusbar.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "statusbar", "source": f.read()})
        c.send({"action": "item_update", "item_id": "k", "status": "Tuotteita: 2   Yhteensä: 9,00 €"})
        def status_text():
            c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "text", "property": "text"})
            m = c.expect("debug_qml", 1.5)
            return m["value"] if m and "value" in m else None
        check(wait(lambda: status_text() == "Tuotteita: 2   Yhteensä: 9,00 €"), "säiliön tilarivi on QML ja näyttää olion status-tekstin")
        c.send({"action": "item_update", "item_id": "k", "status": "Muuttunut"})
        check(wait(lambda: status_text() == "Muuttunut"), "tilarivin teksti päivittyy")
        c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "", "property": "height"})
        check(c.expect("debug_qml", 2)["value"] == 26, "tilarivin korkeus (oletus 26)")
        c.send({"action": "item_update", "item_id": "k", "status": ""})
        def status_widget_visible():
            c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "", "property": "width"})
            return c.expect("debug_qml", 1.5)["widget_visible"]
        check(wait(lambda: status_widget_visible() is False), "tyhjä teksti piilottaa tilarivin")

        # vihje ja raahauksen haamu QML:nä
        for tgt in ("tooltip", "dragghost"):
            with open(os.path.join(ROOT, "spec", "qml", tgt + ".qml"), encoding="utf-8") as f:
                c.send({"action": "set_shell_qml", "target": tgt, "source": f.read()})
        def qv(win, obj, prop):
            c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
            m = c.expect("debug_qml", 1.5)
            return m["value"] if m and "value" in m else None
        c.send({"action": "debug_tooltip", "item_id": "a0"})
        check(wait(lambda: qv("@tooltip", "label", "text") == "tuote: Olio 0"), "vihje on QML ja näyttää olion tyypin ja nimen")
        c.send({"action": "debug_qml", "window_id": "@tooltip", "object": "", "property": "width"})
        check(c.expect("debug_qml", 2)["width"] > 40, "vihjeen koko tulee sisällöstä")
        c.send({"action": "debug_tooltip", "hide": True})

        def gone(win):   # näkymää ei enää ole: debug_qml vastaa not_found
            c.send({"action": "debug_qml", "window_id": win, "object": "", "property": "width"})
            e = c.expect("error", 1.0)
            return bool(e and e["code"] == "not_found")
        check(wait(lambda: gone("@tooltip")), "vihje piilotetaan ja poistetaan")
        def mouse2(kind, x, y, item):
            c.send({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y, "item_id": item})
        c.send({"action": "debug_select", "item_ids": ["a0", "a1"]})
        c.expect("debug_selection")
        mouse2("press", 40, 40, "a0")
        mouse2("move", 90, 90, "a0")
        check(wait(lambda: qv("@dragghost", "name", "text") == "Olio 0"), "raahauksen haamu on QML ja näyttää olion nimen")
        check(qv("@dragghost", "badge", "visible") is True, "usean olion raahauksessa lukumäärä näkyy")
        mouse2("release", 90, 90, "a0")
        check(wait(lambda: gone("@dragghost")), "haamu poistuu pudotuksen jälkeen")

        # virtualisointi ja vieritys
        for i in range(400):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "tuote", "name": f"Massa {i}"})
        time.sleep(0.8)
        s = d(c)
        check(0 < len(s["items"]) < 150, "QML saa vain näkyvät ikonit", len(s["items"]))
        n0 = s["itemsNonce"]
        c.send({"action": "debug_scroll", "y": 1500})
        c.expect("debug_pane_info")
        check(wait(lambda: (d(c) or {}).get("scrollY") == 1500), "vieritys välittyy")
        check(d(c)["itemsNonce"] > n0, "näkyvä ikonijoukko vaihtui")
        sb = d(c)["scrollbar"]
        check(sb["visible"] and sb["w"] > 0 and 24 <= sb["thumbH"] < sb["h"] and sb["thumbY"] > 0 and sb["thumbY"] + sb["thumbH"] <= sb["h"],
              "vierityspalkin peukalo näkyy QML:lle ja on oikeassa kohdassa", sb)
        check(sb["pressed"] is False and sb["hover"] is False, "palkki ei ole painettu eikä osoitin sen päällä")
        c.send({"action": "debug_scroll", "y": 0})
        c.expect("debug_pane_info")
        check(wait(lambda: d(c)["scrollbar"]["thumbY"] == 0), "peukalo palaa alkuun vieritettäessä ylös")
        c.send({"action": "debug_scroll", "y": 100000})
        info = c.expect("debug_pane_info")
        sb = d(c)["scrollbar"]
        check(wait(lambda: (lambda b: b["thumbY"] + b["thumbH"] >= b["h"] - 1)(d(c)["scrollbar"])), "peukalo ylettää loppuun vieritettäessä alas", d(c)["scrollbar"])
        c.send({"action": "debug_scroll", "y": 1500})
        c.expect("debug_pane_info")

        # vierityspalkin hover- ja painettu-tila
        c.send({"action": "debug_scrollbar", "hover": True, "pressed": False})
        check(wait(lambda: d(c)["scrollbar"]["hover"] is True and d(c)["scrollbar"]["pressed"] is False), "osoitin palkin päällä välittyy QML:lle")
        c.send({"action": "debug_scrollbar", "hover": True, "pressed": True})
        check(wait(lambda: d(c)["scrollbar"]["pressed"] is True), "painettu-tila välittyy QML:lle")
        c.send({"action": "debug_scrollbar", "hover": False, "pressed": False})
        check(wait(lambda: d(c)["scrollbar"]["hover"] is False and d(c)["scrollbar"]["pressed"] is False), "tilat palaavat lepoon")

        # pudotuskorostus säiliöikkunassa ja työpöydällä
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "accept"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "accept"), "säiliön pudotustila accept välittyy QML:lle")
        c.send({"action": "debug_qml", "window_id": "@iconpane:k", "object": "dropBorder", "property": "visible"})
        check(c.expect("debug_qml", 2)["value"] is True, "pudotusreunus näkyy säiliöikkunassa")
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "deny"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "deny"), "deny välittyy")
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "none"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "none"), "none poistaa korostuksen")
        c.send({"action": "debug_drop_state", "container_id": "desktop", "state": "accept"})
        time.sleep(0.2)
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "dropBorder", "property": "visible"})
        check(c.expect("debug_qml", 2)["value"] is False, "työpöydällä pudotusreunusta ei piirretä")
        c.send({"action": "debug_drop_state", "container_id": "desktop", "state": "none"})

        # tiedoston pudotuskorostus ikonin päällä (accepts_files)
        c.send({"action": "define_type", "type": "kuvallinen", "accepts_files": True, "icon": "group.png"})
        c.send({"action": "item_add", "item_id": "kv", "type": "kuvallinen", "name": "Kuvat", "x": 400, "y": 20})
        time.sleep(0.3)
        c.send({"action": "debug_scroll", "y": 0})
        c.expect("debug_pane_info")
        c.send({"action": "debug_drop_files", "item_id": "kv", "files": ["/tmp/a.png"], "hold": True})
        c.expect("debug_file_drop", 2)
        check(wait(lambda: (d(c) or {}).get("fileHover", "") != ""), "tiedosto ikonin päällä: fileHover-avain välittyy QML:lle", (d(c) or {}).get("fileHover"))
        c.send({"action": "debug_drop_files", "item_id": "kv", "files": ["/tmp/a.png"], "leave": True})
        c.expect("debug_file_drop", 2)
        check(wait(lambda: (d(c) or {}).get("fileHover", "x") == ""), "poistuminen poistaa fileHover-korostuksen")

        # teeman muutos
        c.send({"action": "set_theme", "theme": {"colors": {"accent": "#FF0000FF"}, "metrics": {"icon_size": 40}}})
        check(wait(lambda: (d(c) or {}).get("colors", {}).get("accent", "").lower() == "#ffff0000" and d(c)["iconSize"] == 40), "teeman väri ja mitat päivittyvät", d(c)["colors"])

        # yhteyden katketessa paneelit palaavat varapiirtoon
        c.sock.close()
        time.sleep(0.5)
        e2 = Client(sock)
        e2.iconpane = False
        e2.hello("toinen")
        e2.send({"action": "debug_qml", "window_id": "@iconpane", "object": "", "property": "width"})
        check(e2.expect("error", 1)["code"] == "not_found", "moduulin päättyessä paneeli palaa varapiirtoon")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
