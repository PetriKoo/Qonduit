#!/usr/bin/env python3
"""QML-ponnahdusikkunat oikealla X11-syötteellä (xdotool): Käynnistä-valikko sulkeutuu ulkopuolisesta napsautuksesta, nuolinäppäimet liikuttavat
valintaa, kirjoittaminen hakee valikosta ja Esc tyhjentää haun ennen sulkemista. Isäntä on itse ikkunanhallinta, jolloin Qt ei anna ponnahdusikkunalle
näppäinkohdistusta; PopupGuard välittää näppäimet QML:lle (host.keyPressed). Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_popupkeys.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for

R = Results()
check = R.check


def src(name):
    with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
        return f.read()


def main():
    missing = [t for t in ["Xephyr", "xdotool"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        c = s.c

        def q(prop, win="@startmenu"):
            c.send({"action": "debug_qml", "window_id": win, "object": "", "property": prop})
            m = c.expect("debug_qml", 2)
            return m.get("value") if m else None

        c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
        c.send({"action": "set_shell_qml", "target": "startmenu", "source": src("startmenu.qml")})
        c.send({"action": "set_start_menu", "items": [
            {"type": "item", "id": "a", "label": "Alfa"}, {"type": "item", "id": "b", "label": "Beeta"},
            {"type": "submenu", "label": "Ryhmä", "items": [{"type": "item", "id": "g", "label": "Gamma"}]}]})
        time.sleep(0.5)

        def open_menu():
            c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "start", "method": "click"})
            return wait_for(lambda: q("current") is not None)

        check(open_menu(), "valikko avautuu")
        s.x("xdotool", "mousemove", "800", "400")
        time.sleep(0.2)
        s.x("xdotool", "click", "1")
        check(wait_for(lambda: q("current") is None), "ulkopuolinen napsautus sulkee valikon")

        check(open_menu(), "valikko avautuu uudelleen")
        s.x("xdotool", "key", "Down")
        check(wait_for(lambda: q("current") == 1), "nuoli alas siirtää valintaa (oikea X11-näppäin)", q("current"))
        s.x("xdotool", "type", "gam")
        check(wait_for(lambda: q("query") == "gam"), "kirjoittaminen asettaa haun", q("query"))
        s.x("xdotool", "key", "BackSpace")
        check(wait_for(lambda: q("query") == "ga"), "Backspace poistaa merkin", q("query"))
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("query") == ""), "Esc tyhjentää haun", q("query"))
        check(q("current") is not None, "valikko jäi auki")
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("current") is None), "toinen Esc sulkee valikon")

        check(open_menu(), "valikko avautuu kolmannen kerran")
        s.x("xdotool", "type", "beet")
        wait_for(lambda: q("query") == "beet")
        s.x("xdotool", "key", "Return")
        e = c.expect("menu_action", 3)
        check(e and e["id"] == "b", "Enter valitsee haun tuloksen ja lähettää toiminnon", e)

        # kontekstivalikko oikealla napsautuksella: kaikki rivit näkyvät (ikkunan korkeus seuraa sisältöä) ja nuoli liikuttaa valintaa
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
        c.send({"action": "set_shell_qml", "target": "iconpane", "source": src("iconpane.qml")})
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png", "menu": [
            {"type": "item", "id": "open", "label": "Avaa"}, {"type": "item", "id": "x", "label": "Toinen"}, {"type": "separator"},
            {"type": "item", "id": "y", "label": "Kolmas"}, {"type": "item", "id": "z", "label": "Neljäs"}]})
        c.send({"action": "item_add", "item_id": "a", "type": "t", "name": "Alku", "x": 20, "y": 20})
        time.sleep(0.8)
        s.x("xdotool", "mousemove", "50", "45")
        time.sleep(0.3)
        s.x("xdotool", "click", "3")
        check(wait_for(lambda: (q("height", "@contextmenu") or 0) > 120), "kontekstivalikon korkeus sisältää kaikki rivit", q("height", "@contextmenu"))
        s.x("xdotool", "key", "Down")
        check(wait_for(lambda: q("current", "@contextmenu") == 1), "nuoli alas liikuttaa kontekstivalikon valintaa", q("current", "@contextmenu"))
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("current", "@contextmenu") is None), "Esc sulkee kontekstivalikon")
    finally:
        s.close()
    return R.summary()


sys.exit(main())
