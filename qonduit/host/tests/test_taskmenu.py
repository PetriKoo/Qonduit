#!/usr/bin/env python3
"""Tehtäväpalkin ikkunavalikko (protokolla 14): oikea painike ikkunapainikkeessa. Isännän vähimmäisvalikko ilman tilaajaa, task_menu_subscribe ->
task_menu_request, popup_menu -> menu_action, task_command (minimize, restore, maximize, snap, close), virheet sekä QML-palkin oikea painike.
Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_taskmenu.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def src(name):
    with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
        return f.read()


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("tehtavat")

        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def pick(i):
            c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:%d" % i, "method": "click"})

        def right(row=0):
            c.send({"action": "debug_task_menu", "row": row})

        def request():
            right()
            return c.expect("task_menu_request", 3)

        def err(msg):
            c.send(msg)
            return c.expect("error", 1)

        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
        check(c.expect("error", 0.5) is None, "contextmenu.qml hyväksytään")
        c.send({"action": "create_window", "window_id": "w1", "title": "Testi", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.5)

        # --- ilman tilaajaa: isännän vähimmäisvalikko ---
        right()
        check(wait(lambda: popup()["open"]), "oikea painike avaa valikon (varapalkki)")
        check(popup()["items"] == ["Pienennä", "Suurenna", "Pidä päällimmäisenä", "Sulje"], "vähimmäisvalikon rivit", popup())
        pick(1)   # Suurenna
        check(wait(lambda: popup()["open"] is False), "valinta sulkee valikon")
        check(err({"action": "debug_task_menu", "row": 5})["code"] == "not_found", "riviä ei ole -> not_found")

        # --- tilaus: moduuli saa pyynnön ---
        c.send({"action": "task_menu_subscribe"})
        e = request()
        check(e is not None, "task_menu_request saapuu tilaajalle")
        if e is None:
            return R.summary()
        check(e["title"] == "Testi" and e["owner"] == "module" and e["maximized"] is True and e["minimized"] is False,
              "pyynnön tiedot (suurennettu moduulin ikkuna)", e)
        check("xid" not in e and isinstance(e["task_id"], int) and "x" in e and "y" in e, "moduulin ikkunalla ei ole xid:tä", e)
        tid = e["task_id"]
        check(popup()["open"] is False, "tilaajan ollessa isäntä ei avaa omaa valikkoa")

        # --- popup_menu ja menu_action ---
        items = [{"type": "item", "id": "a", "label": "Alfa"}, {"type": "separator"},
                 {"type": "submenu", "label": "Siirrä", "items": [{"type": "item", "id": "snap_left", "label": "Vasen"}]},
                 {"type": "item", "id": "g", "label": "Harmaa", "enabled": False}]
        check(err({"action": "popup_menu", "menu": "task", "ref": tid, "items": items}) is None, "popup_menu hyväksytään")
        check(wait(lambda: popup()["open"]), "valikko avautuu")
        check(popup()["items"] == ["Alfa", "Siirrä", "Harmaa"], "moduulin rivit", popup())
        pick(0)
        a = c.expect("menu_action", 2)
        check(a and a["menu"] == "task" and a["ref"] == tid and a["id"] == "a", "valinta tulee moduulille", a)
        check(wait(lambda: popup()["open"] is False), "valinta sulkee valikon")

        # --- task_command ---
        def state(key):
            e = request()
            return e[key] if e else None

        c.send({"action": "task_command", "task_id": tid, "command": "minimize"})
        check(wait(lambda: state("minimized") is True), "minimize pienentää")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("minimized") is False), "restore palauttaa")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("maximized") is False), "restore purkaa suurennuksen")
        c.send({"action": "task_command", "task_id": tid, "command": "maximize"})
        check(wait(lambda: state("maximized") is True), "maximize suurentaa")
        c.send({"action": "task_command", "task_id": tid, "command": "snap_left"})
        check(wait(lambda: state("maximized") is False), "snap_left purkaa suurennuksen")
        c.send({"action": "task_command", "task_id": tid, "command": "activate"})
        check(wait(lambda: state("active") is True), "activate aktivoi")

        # --- aina päällimmäisenä, siirto ja koonmuutos ---
        c.send({"action": "task_command", "task_id": tid, "command": "above"})
        check(wait(lambda: state("above") is True), "above vaihtaa tilan päälle (ilman on-kenttää)")
        c.send({"action": "task_command", "task_id": tid, "command": "above", "on": False})
        check(wait(lambda: state("above") is False), "above on=false poistaa tilan")
        c.send({"action": "task_command", "task_id": tid, "command": "above", "on": True})
        check(wait(lambda: state("above") is True), "above on=true asettaa tilan")

        def geom():
            c.send({"action": "debug_state"})
            w = next(x for x in c.expect("debug_state")["windows"] if x["title"] == "Testi")
            return w["x"], w["y"], w["width"], w["height"]

        x0, y0, w0, h0 = geom()
        c.send({"action": "task_command", "task_id": tid, "command": "move_by", "dx": 40, "dy": 25})
        check(wait(lambda: geom()[:2] == (x0 + 40, y0 + 25)), "move_by siirtää ikkunaa", (geom(), (x0, y0)))
        c.send({"action": "task_command", "task_id": tid, "command": "resize_by", "dw": 60, "dh": 30})
        check(wait(lambda: geom()[2:] == (w0 + 60, h0 + 30)), "resize_by muuttaa kokoa", (geom(), (w0, h0)))
        c.send({"action": "task_command", "task_id": tid, "command": "move_by", "dx": -100000, "dy": 100000})
        x1, y1, w1, h1 = geom()
        check(wait(lambda: geom()[0] <= -(w1 - 60) + 1 and geom()[1] > 0), "move_by ei vie ikkunaa kokonaan pois työpöydältä", geom())
        c.send({"action": "task_command", "task_id": tid, "command": "resize_by", "dw": -100000, "dh": -100000})
        check(wait(lambda: geom()[2] >= 140 and geom()[3] >= 80 and geom()[2] < w1), "resize_by ei pienennä alle vähimmäiskoon", geom())
        c.send({"action": "task_command", "task_id": tid, "command": "maximize"})
        wait(lambda: state("maximized") is True)
        check(err({"action": "task_command", "task_id": tid, "command": "move_by", "dx": 5, "dy": 5})["code"] == "bad_command", "suurennettua ikkunaa ei voi siirtää")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("maximized") is False), "restore purkaa suurennuksen")

        # --- virheet ---
        check(err({"action": "task_command", "task_id": 9999, "command": "close"})["code"] == "not_found", "tuntematon ikkuna -> not_found")
        check(err({"action": "task_command", "task_id": tid, "command": "tanssi"})["code"] == "bad_command", "tuntematon komento -> bad_command")
        check(err({"action": "task_command", "task_id": tid, "command": "to_workspace", "workspace": 1})["code"] == "bad_command",
              "to_workspace vaatii muun ohjelman ikkunan")
        check(err({"action": "task_command", "task_id": tid, "command": "kill"})["code"] == "bad_command", "kill vaatii muun ohjelman ikkunan")
        check(err({"action": "task_command", "task_id": tid, "command": "sticky"})["code"] == "bad_command", "sticky vaatii muun ohjelman ikkunan")
        check(err({"action": "task_command", "command": "close"})["code"] == "bad_request", "task_id puuttuu -> bad_request")
        check(err({"action": "popup_menu", "menu": "task", "ref": 9999, "items": items})["code"] == "not_found", "popup_menu: tuntematon ikkuna")
        check(err({"action": "popup_menu", "menu": "muu", "ref": tid, "items": items})["code"] == "bad_request", "popup_menu: tuntematon valikko")
        check(err({"action": "popup_menu", "menu": "task", "ref": tid, "items": [{"type": "item", "label": "ilman id:tä"}]})["code"] == "bad_menu",
              "popup_menu: virheellinen valikko")

        # --- QML-palkin oikea painike ---
        data = {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M.yyyy"}
        c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": data})
        check(c.expect("error", 0.5) is None, "taskbar.qml hyväksytään")
        time.sleep(0.5)
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "task:0", "method": "rightClick"})
        e = c.expect("task_menu_request", 3)
        check(e is not None and e["task_id"] == tid and e["title"] == "Testi", "QML-painikkeen oikea painike lähettää pyynnön", e)

        # --- otsikkopalkin oikea painike ---
        c.send({"action": "set_shell_qml", "target": "windowframe", "source": src("windowframe.qml")})
        check(c.expect("error", 0.5) is None, "windowframe.qml hyväksytään")
        c.send({"action": "create_window", "window_id": "w2", "title": "Kehys", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.6)
        c.send({"action": "debug_qml_invoke", "window_id": "@frame:Kehys", "object": "titlebar-menu", "method": "rightClick"})
        e = c.expect("task_menu_request", 3)
        check(e is not None and e["title"] == "Kehys", "otsikkopalkin oikea painike lähettää saman pyynnön", e)

        # --- tehtäväpalkin QML:n omat tapahtumat kulkevat moduulille ---
        c.send({"action": "set_shell_qml", "target": "taskbar", "source": "import QtQuick\nItem { objectName: 'probe'\n  function fire() { host.send('launch', { id: 'xterm' }) }\n  function fireStart() { host.send('start', { x: 0 }) } }"})
        check(c.expect("error", 0.5) is None, "oma tehtäväpalkki-QML hyväksytään")
        time.sleep(0.3)
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "probe", "method": "fire"})
        e = c.expect("shell_qml_event", 3)
        check(e is not None and e["target"] == "taskbar" and e["name"] == "launch" and e["value"] == {"id": "xterm"}, "tuntematon QML-tapahtuma välitetään moduulille", e)

        # --- tilauksen peruutus: takaisin vähimmäisvalikkoon ---
        c.send({"action": "task_menu_unsubscribe"})
        right()
        check(wait(lambda: popup()["open"]), "tilauksen jälkeen isäntä näyttää oman valikon")
        check(popup()["items"] == ["Pienennä", "Suurenna", "Pidä päällimmäisenä", "Sulje"], "vähimmäisvalikko palaa", popup())
        pick(3)   # Sulje
        check(wait(lambda: (lambda x: x and x["code"] == "not_found")(err({"action": "debug_task_menu", "row": 1}))), "sulje-valinta sulki ikkunan (tehtäväpalkissa on enää yksi rivi)")

    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
