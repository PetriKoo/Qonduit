#!/usr/bin/env python3
"""Isännän omien näkymien QML (set_shell_qml) kokonaisuutena: kaikki toimitetut QML-tiedostot latautuvat ja toimivat ilman virheitä (shell_qml_error),
kerrokset toimivat moduuleittain (uusin voittaa, edellinen palaa, varavaihtoehto lopussa), ajonaikaiset virheet menevät lähteen asettaneelle moduulille
ja ikkunakehyksen QML:n vaihto päivittää myös auki olevat ikkunat. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_shellqml.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check
TARGETS = {"taskbar": "taskbar.qml", "startmenu": "startmenu.qml", "shutdown": "shutdown.qml", "rename": "rename.qml", "newname": "newname.qml",
           "contextmenu": "contextmenu.qml", "windowframe": "windowframe.qml", "iconpane": "iconpane.qml", "statusbar": "statusbar.qml", "dragghost": "dragghost.qml",
           "tooltip": "tooltip.qml", "wallpaper": "wallpaper.qml", "dialog": "dialog.qml"}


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


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def drain(c, seconds=0.8):
    """Kerää kaikki saapuneet tapahtumat."""
    out = []
    end = time.time() + seconds
    while time.time() < end:
        m = c.recv(0.1)
        if m:
            out.append(m)
    return out


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("kokonaisuus")
        c.send({"action": "set_shell_qml", "target": "nappi", "source": "Item {}"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml" and "taskbar" in e["message"], "tuntematon kohde hylätään ja kohteet luetellaan", e)

        # --- kaikki toimitetut QML:t, käyttö ja virheetön ajo ---
        c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png", "label": "Tuote", "creatable": True,
                "menu": [{"type": "item", "id": "avaa", "label": "Avaa"}]})
        c.send({"action": "define_type", "type": "kansio", "container": True, "icon": "group.png", "creatable": True})
        for t, f in TARGETS.items():
            data = {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."} if t == "taskbar" else None
            m = {"action": "set_shell_qml", "target": t, "source": src(f)}
            if data:
                m["data"] = data
            c.send(m)
        c.send({"action": "set_start_menu", "items": [{"type": "item", "id": "a", "label": "Alfa"}]})
        for i in range(60):
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "tuote", "name": f"Olio {i}", "x": 20 + 100 * (i % 6), "y": 20 + 100 * (i // 6)})
        c.send({"action": "item_add", "item_id": "k", "type": "kansio", "name": "Kansio", "x": 700, "y": 20})
        c.send({"action": "create_window", "window_id": "w", "title": "Ikkuna", "width": 300, "height": 200, "layout": "vbox", "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.8)
        # käyttö: Käynnistä-valikko, kontekstivalikko, sammutus, nimeäminen, nimikysely, vieritys, valinta
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "start", "method": "click"})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 200}}})
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "press", "x": 40, "y": 40, "item_id": "a0"})
        wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "release", "x": 40, "y": 40, "item_id": "a0"})
        c.send({"action": "debug_popup", "close": True})
        c.expect("debug_popup", 2)
        c.send({"action": "debug_rename_edit", "item_id": "a1", "text": "Uusi", "finish": "none"})
        time.sleep(0.3)
        c.send({"action": "debug_qml_key", "window_id": "@rename", "object": "field", "key": "escape"})
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 5, "y": 5, "dialog": True})
        wait(lambda: qget(c, "@newname", "field", "text") is not None)
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        c.send({"action": "debug_select", "item_ids": ["a2", "a3"]})
        c.send({"action": "debug_scroll", "y": 80})
        c.send({"action": "debug_shutdown_dialog", "answer": ""})
        c.send({"action": "request_shutdown", "confirm": True})
        wait(lambda: (c.send({"action": "debug_shutdown_dialog", "answer": ""}) or True) and (c.expect("debug_shutdown_dialog", 1) or {}).get("open"))
        c.send({"action": "debug_shutdown_dialog", "answer": "no"})
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.5)
        c.send({"action": "item_add", "item_id": "ks", "type": "tuote", "name": "Sisällä", "parent_id": "k"})
        c.send({"action": "item_update", "item_id": "k", "status": "Tila"})   # säiliön tilarivi
        c.send({"action": "debug_tooltip", "item_id": "a2"})                   # vihje
        time.sleep(0.3)
        c.send({"action": "debug_tooltip", "hide": True})
        c.send({"action": "debug_select", "item_ids": ["a2", "a3"]})
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "press", "x": 40, "y": 40, "item_id": "a2"})   # raahauksen haamu
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "move", "x": 90, "y": 90, "item_id": "a2"})
        time.sleep(0.3)
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "release", "x": 90, "y": 90, "item_id": "a2"})
        c.send({"action": "set_theme", "theme": {"wallpaper": {"from": "#223344FF", "to": "#112233FF"}}})   # taustakuva
        c.send({"action": "message_box", "message_id": "mb", "title": "Otsikko", "text": "Teksti", "buttons": ["yes", "no"]})   # isännän viestiruutu
        time.sleep(0.4)
        c.send({"action": "debug_answer_box", "button": "yes"})
        errors = [m for m in drain(c, 1.2) if m.get("event") == "shell_qml_error"]
        check(not errors, "toimitetut QML:t toimivat ilman virheitä (shell_qml_error)", [(e["target"], e["message"]) for e in errors][:5])

        # --- kerrokset: uusin voittaa, edellinen palaa, lopuksi varavaihtoehto ---
        def probe_rename(client_for_items=c):
            client_for_items.send({"action": "debug_rename_edit", "item_id": "a5", "text": "Kokeilu", "finish": "none"})
            time.sleep(0.25)
            who = qget(client_for_items, "@rename", "", "who")
            client_for_items.send({"action": "debug_qml_key", "window_id": "@rename", "object": "", "key": "escape"}) if who is not None else None
            time.sleep(0.15)
            return who

        a = Client(sock); a.iconpane = False; a.hello("A")
        b = Client(sock); b.iconpane = False; b.hello("B")
        layer = lambda who: f'import QtQuick\nItem {{ property string who: "{who}" }}'
        a.send({"action": "set_shell_qml", "target": "rename", "source": layer("A")})
        time.sleep(0.2)
        b.send({"action": "set_shell_qml", "target": "rename", "source": layer("B")})
        time.sleep(0.2)
        check(probe_rename() == "B", "uusimman moduulin QML on voimassa")
        b.sock.close()
        time.sleep(0.5)
        check(probe_rename() == "A", "kun uusin katoaa, edellisen moduulin QML palaa")
        a.sock.close()
        time.sleep(0.5)
        c.send({"action": "set_shell_qml", "target": "rename", "source": src("rename.qml")})   # c:n oma kerros on alimpana
        check(c.expect("error", 0.4) is None, "oma kerros hyväksytään")
        # c:n kerros oli jo ennen A:ta ja B:tä; A ja B ovat nyt poissa. Poistetaan c:n kerros: varavaihtoehto
        c2 = Client(sock); c2.iconpane = False; c2.hello("C2")
        c.sock.close()
        time.sleep(0.5)
        c2.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png"})
        c2.send({"action": "item_add", "item_id": "z", "type": "tuote", "name": "Z"})
        time.sleep(0.2)
        c2.send({"action": "debug_rename_edit", "item_id": "z", "text": "x", "finish": "none"})
        time.sleep(0.2)
        check(qget(c2, "@rename", "", "who") is None, "kaikkien kerrosten poistuttua muokkain on varavaihtoehto (QLineEdit)")
        c2.send({"action": "debug_pane_key", "key": "escape"})

        # --- ajonaikainen virhe menee lähteen asettaneelle moduulille ---
        bad = 'import QtQuick\nItem { property string who: "bad"; property int x2: nope.value }'
        c2.send({"action": "set_shell_qml", "target": "rename", "source": bad})
        time.sleep(0.2)
        c2.send({"action": "debug_rename_edit", "item_id": "z", "text": "x", "finish": "none"})
        e = c2.expect("shell_qml_error", 3)
        check(e and e["target"] == "rename" and "nope" in e["message"], "QML:n ajonaikainen virhe tulee asettaneelle moduulille", e)

        # --- ikkunakehyksen vaihto päivittää auki olevat ikkunat ---
        f1 = 'import QtQuick\nRectangle { property string tag: "v1"; readonly property var d: host.data }'
        f2 = 'import QtQuick\nRectangle { property string tag: "v2"; readonly property var d: host.data }'
        c2.send({"action": "set_shell_qml", "target": "windowframe", "source": f1})
        c2.send({"action": "create_window", "window_id": "w2", "title": "Kehys", "width": 300, "height": 200, "layout": "vbox", "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.4)
        check(qget(c2, "@frame:Kehys", "", "tag") == "v1", "uusi ikkuna saa kehyksen")
        c2.send({"action": "set_shell_qml", "target": "windowframe", "source": f2})
        check(wait(lambda: qget(c2, "@frame:Kehys", "", "tag") == "v2"), "kehyksen QML:n vaihto päivittää myös auki olevan ikkunan")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
