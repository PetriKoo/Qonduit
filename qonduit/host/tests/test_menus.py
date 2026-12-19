#!/usr/bin/env python3
"""Qonduitin valikot (qonduit/protocol.md luku 10): Käynnistä-valikko, ikonien valikot, tyhjän kohdan valikot ja
tehtäväpalkin liput. PKDesktop-moduulin valikot: tests/test_menus_module.py.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_menus.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def dbg_menu(c, action, **kw):
    c.send({"action": action, **kw})
    m = c.expect("debug_menu")
    return m["items"] if m else None


def sub(items):
    """Kohdat lyhyessä muodossa: (tyyppi, id/otsikko)."""
    return [(i["type"], i.get("id") or i.get("label", "")) for i in items]


def send_err(c, msg):
    """Lähettää komennon ja palauttaa mahdollisen error-tapahtuman (synkronoi debug_ui-kutsulla)."""
    c.send(msg)
    c.send({"action": "debug_ui"})
    while True:
        m = c.recv()
        if m is None:
            return None
        if m.get("event") == "debug_ui":
            return None
        if m.get("event") == "error":
            c.expect("debug_ui")
            return m


def quiet(c, t=0.4):
    """Varmistaa, ettei asiakas saa tapahtumia."""
    return c.recv(t) is None


def protocol_tests(sock):
    a = Client(sock)
    a.hello("a")

    # --- Käynnistä-valikko ---
    check(dbg_menu(a, "debug_start_menu") == [], "alussa ei moduulien valikkoa")
    entries = [{"type": "header", "label": "Hei"}, {"type": "separator"}, {"type": "item", "id": "a1", "label": "Yksi"},
               {"type": "submenu", "label": "Alla", "items": [{"type": "item", "id": "a2", "label": "Kaksi"},
                                                              {"type": "item", "id": "a3", "label": "Harmaa", "enabled": False}]},
               {"type": "item", "action": "shutdown", "label": "Sammuta"}]
    check(send_err(a, {"action": "set_start_menu", "items": entries}) is None, "kelvollinen valikko")
    got = dbg_menu(a, "debug_start_menu")
    check(sub(got) == [("header", "Hei"), ("separator", ""), ("item", "a1"), ("submenu", "Alla"), ("item", "Sammuta")], "valikon rakenne", sub(got))
    check(got[3]["items"][1]["enabled"] is False and got[4]["action"] == "shutdown", "alivalikko, harmaa kohta ja sisäänrakennettu toiminto")
    a.send({"action": "debug_start_click", "id": "a2"})
    e = a.expect("menu_action")
    check(e and e["menu"] == "start" and e["id"] == "a2", "alivalikon kohdan valinta tulee omistajalle", e)

    b = Client(sock)
    b.hello("b")
    send_err(b, {"action": "set_start_menu", "items": [{"type": "item", "id": "b1", "label": "B-kohta"}]})
    got = dbg_menu(a, "debug_start_menu")
    check(sub(got)[-2:] == [("separator", ""), ("item", "b1")] and len(got) == 7, "kahden moduulin osat peräkkäin erottimella", sub(got))
    b.send({"action": "debug_start_click", "id": "b1"})
    check(b.expect("menu_action")["id"] == "b1" and quiet(a), "kohta menee vain omalle moduulille")
    send_err(a, {"action": "set_start_menu", "items": []})
    check(sub(dbg_menu(a, "debug_start_menu")) == [("item", "b1")], "tyhjä lista poistaa oman osan")
    b.sock.close()
    time.sleep(0.4)
    check(dbg_menu(a, "debug_start_menu") == [], "moduulin päättyessä sen osa poistuu")
    a.send({"action": "debug_start_click", "id": "ei-ole"})
    check(a.expect("error")["code"] == "not_found", "tuntematon kohta")

    # --- valikon validointi ---
    base = dbg_menu(a, "debug_start_menu")
    send_err(a, {"action": "set_start_menu", "items": [{"type": "item", "id": "x", "label": "X"}]})
    deep = {"type": "item", "id": "d", "label": "D"}
    for _ in range(5):
        deep = {"type": "submenu", "label": "S", "items": [deep]}
    before = dbg_menu(a, "debug_start_menu")
    for name, items in [
        ("ei lista", "valikko"), ("kohta ei objekti", ["x"]), ("tuntematon type", [{"type": "nappi", "label": "x"}]),
        ("label puuttuu", [{"type": "item", "id": "x"}]), ("liian pitkä label", [{"type": "item", "id": "x", "label": "x" * 201}]),
        ("id ja action puuttuvat", [{"type": "item", "label": "X"}]), ("tuntematon action", [{"type": "item", "action": "poista", "label": "X"}]),
        ("liian pitkä id", [{"type": "item", "id": "i" * 129, "label": "X"}]), ("liian syvä", [deep]),
        ("liikaa kohtia", [{"type": "item", "id": f"i{n}", "label": "x"} for n in range(301)]),
        ("alivalikolta puuttuu items", [{"type": "submenu", "label": "S"}]),
    ]:
        e = send_err(a, {"action": "set_start_menu", "items": items})
        check(e is not None and e["code"] == "bad_menu", f"virheellinen valikko: {name}", e)
    check(dbg_menu(a, "debug_start_menu") == before, "hylätty valikko ei muuta mitään")
    send_err(a, {"action": "set_start_menu", "items": []})

    # --- ikonien valikot ---
    a.send({"action": "define_type", "type": "perus"})
    a.send({"action": "define_type", "type": "oma", "creatable": True, "menu": [
        {"type": "item", "id": "kopioi", "label": "Kopioi…"}, {"type": "separator"}, {"type": "item", "id": "open", "label": "Suorita"},
        {"type": "item", "id": "delete", "label": "Hävitä"}, {"type": "item", "id": "harmaa", "label": "Ei nyt", "enabled": False}]})
    a.send({"action": "define_type", "type": "kansio", "container": True, "creatable": True, "menu": [{"type": "item", "id": "open", "label": "Avaa"}],
            "background_menu": [{"type": "item", "id": "jarjesta", "label": "Järjestä"}, {"type": "separator"}, {"type": "item", "id": "tyhjenna", "label": "Tyhjennä"}]})
    for iid, typ in (("p", "perus"), ("o", "oma"), ("k", "kansio")):
        a.send({"action": "item_add", "item_id": iid, "type": typ, "name": iid})
    default = dbg_menu(a, "debug_item_menu", item_id="p")
    check(sub(default) == [("item", "open"), ("item", "rename"), ("item", "delete")] and default[0]["label"] == "Avaa"
          and default[1]["label"] == "Nimeä uudelleen…" and default[2]["label"] == "Poista…",
          "oletusvalikko: Avaa, Nimeä uudelleen ja Poista", sub(default))
    custom = dbg_menu(a, "debug_item_menu", item_id="o")
    check(sub(custom) == [("item", "kopioi"), ("separator", ""), ("item", "open"), ("item", "delete"), ("item", "harmaa")]
          and custom[2]["label"] == "Suorita" and custom[4]["enabled"] is False, "tyypin oma valikko", sub(custom))
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "kopioi"})
    e = a.expect("item_menu")
    check(e and e["item_id"] == "o" and e["id"] == "kopioi", "oma kohta lähettää item_menu-tapahtuman", e)
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "open"})
    check(a.expect("item_open")["item_id"] == "o", "open kutsuu avaamisen (ei-säiliö: item_open)")
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "delete"})
    check(a.expect("item_delete_request")["item_id"] == "o", "delete lähettää poistopyynnön")
    a.send({"action": "debug_item_menu_click", "item_id": "k", "id": "open"})
    a.send({"action": "debug_scene"})
    check(a.expect("debug_scene")["open_containers"] == ["k"], "open avaa säiliön isännän ikkunaksi")
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "ei-ole"})
    check(a.expect("error")["code"] == "not_found", "tuntematon kohta ikonin valikossa")
    a.send({"action": "define_type", "type": "oma", "creatable": True, "menu": [{"type": "item", "id": "uusi", "label": "Uusi kohta"}]})
    check(sub(dbg_menu(a, "debug_item_menu", item_id="o")) == [("item", "uusi")], "tyypin uudelleenmäärittely päivittää valikon")
    e = send_err(a, {"action": "define_type", "type": "rikki", "menu": [{"type": "item", "label": "ilman id:tä"}]})
    check(e and e["code"] == "bad_menu", "virheellinen tyypin valikko", e)
    a.send({"action": "item_add", "item_id": "r", "type": "rikki", "name": "r"})
    check(a.expect("error")["code"] == "bad_type", "hylätty tyyppi ei tule määritellyksi")
    e = send_err(a, {"action": "define_type", "type": "rikki2", "container": True,
                     "background_menu": [{"type": "submenu", "label": "S", "items": []}]})
    check(e and e["code"] == "bad_menu", "tyhjän kohdan valikko ei tue alivalikkoja", e)

    # --- tyhjän kohdan valikot ---
    bg = dbg_menu(a, "debug_background_menu", container_id="k")
    news = {i["id"] for i in bg if i["type"] == "item" and i.get("create")}
    check(news == {"new:oma", "new:kansio"}, "säiliön valikossa luontikohdat luotavista tyypeistä", news)
    tail = [i for i in bg if not i.get("create")]
    check(sub(tail) == [("separator", ""), ("item", "jarjesta"), ("separator", ""), ("item", "tyhjenna")], "omat kohdat luontikohtien jälkeen", sub(tail))
    a.send({"action": "debug_background_menu_click", "container_id": "k", "id": "jarjesta", "x": 12, "y": 34})
    e = a.expect("background_menu")
    check(e and e["container_id"] == "k" and e["id"] == "jarjesta" and e["x"] == 12 and e["y"] == 34, "oma tyhjän kohdan kohta", e)
    a.send({"action": "debug_background_menu_click", "container_id": "k", "id": "new:oma", "x": 5, "y": 6})
    e = a.expect("item_create_request")
    check(e and e["parent_id"] == "k" and e["type"] == "oma" and e["x"] == 5, "luontikohta lähettää luontipyynnön", e)

    send_err(a, {"action": "set_desktop_menu", "items": [{"type": "item", "id": "d1", "label": "Päivitä"}]})
    b = Client(sock)
    b.hello("b2")
    b.send({"action": "set_desktop_menu", "items": [{"type": "item", "id": "d2", "label": "Toinen"}]})
    time.sleep(0.2)
    root = dbg_menu(a, "debug_background_menu", container_id="desktop")
    ids = [i.get("id") for i in root if i["type"] == "item" and not i.get("create")]
    check(ids == ["d1", "d2"], "työpöydän valikko kokoaa moduulien kohdat", ids)
    b.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "d2", "x": 1, "y": 2})
    e = b.expect("background_menu")
    check(e and e["container_id"] == "desktop" and e["id"] == "d2" and quiet(a), "työpöydän kohta menee omistajalle")
    e = send_err(a, {"action": "set_desktop_menu", "items": [{"type": "submenu", "label": "S", "items": []}]})
    check(e and e["code"] == "bad_menu", "työpöydän valikko ei tue alivalikkoja", e)
    b.sock.close()
    time.sleep(0.4)
    root = dbg_menu(a, "debug_background_menu", container_id="desktop")
    check([i.get("id") for i in root if not i.get("create") and i["type"] == "item"] == ["d1"], "päättyneen moduulin työpöytäkohdat poistuvat")

    # --- tehtäväpalkin liput ---
    a.send({"action": "debug_ui"})
    ui = a.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["start_visible"] and ui["windows_visible"] and ui["clock_visible"], "oletuksena kaikki tehtäväpalkin osat näkyvät", ui)
    send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_clock": False, "taskbar_windows": False}}})
    a.send({"action": "debug_ui"})
    ui = a.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["start_visible"] and not ui["clock_visible"] and not ui["windows_visible"], "liput piilottavat osia heti", ui)
    send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_visible": False}}})
    a.send({"action": "debug_ui"})
    check(a.expect("debug_ui")["taskbar"]["visible"] is False, "koko tehtäväpalkin voi piilottaa")
    e = send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_clock": "kyllä"}}})
    check(e and e["code"] == "bad_theme", "lippu ei ole totuusarvo", e)
    e = send_err(a, {"action": "set_theme", "theme": {"flags": {"ei_ole": True}}})
    check(e and e["code"] == "unknown_theme_keys", "tuntematon lippu", e)
    a.send({"action": "debug_theme"})
    check(a.expect("debug_theme")["theme"]["flags"]["taskbar_visible"] is False, "liput näkyvät teeman dumpissa")
    a.sock.close()
    time.sleep(0.4)
    c = Client(sock)
    c.hello("c")
    c.send({"action": "debug_ui"})
    ui = c.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["clock_visible"] and ui["windows_visible"], "moduulin päättyessä liput palautuvat")
    check(dbg_menu(c, "debug_start_menu") == [], "kaikki valikko-osat poistuneet")


def main():
    with running_host() as (sock, cache, run):
        protocol_tests(sock)
    return R.summary()


sys.exit(main())
