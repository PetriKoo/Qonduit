#!/usr/bin/env python3
"""Uuden olion nimikysely QML:nä (protokolla 13.6, target newname): avautuminen luontikohdasta, tekstit, OK pois käytöstä tyhjällä nimellä,
Enter/OK lähettää item_create_requestin, Esc/Peruuta ei lähetä mitään, kielletty QML hylätään. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_newname.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@newname", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def closed(c):
    return wait(lambda: qget(c, "field", "text") is None)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("nimikysely")
        c.send({"action": "define_type", "type": "tuote", "label": "Tuote", "creatable": True})
        c.send({"action": "set_shell_qml", "target": "newname", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "kielletty QML hylätään")
        with open(os.path.join(ROOT, "spec", "qml", "newname.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "newname", "source": f.read()})
        check(c.expect("error", 0.5) is None, "newname.qml hyväksytään")

        def open_dialog():
            c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 30, "y": 40, "dialog": True})
            return wait(lambda: qget(c, "field", "text") is not None)

        check(open_dialog(), "kysely avautuu luontikohdasta")
        check(qget(c, "title", "text") == "Uusi Tuote" and qget(c, "label", "text") == "Nimi:", "otsikko ja ohje kielipaketista")
        check(qget(c, "btn:ok", "text") == "OK" and qget(c, "btn:cancel", "text") == "Peruuta", "painikkeiden tekstit")
        check(qget(c, "btn:ok", "enabled") is False, "OK on pois käytöstä tyhjällä nimellä")
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:ok", "method": "click"})
        check(c.expect("item_create_request", 0.6) is None, "tyhjää nimeä ei lähetetä")

        # Enter
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "  Kahvi  "})
        check(wait(lambda: qget(c, "btn:ok", "enabled") is True), "OK aktivoituu nimestä")
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "return"})
        e = c.expect("item_create_request", 2)
        check(e and e["type"] == "tuote" and e["name"] == "Kahvi" and e["parent_id"] == "desktop" and e["x"] == 30 and e["y"] == 40,
              "Enter lähettää luontipyynnön (nimi trimmattu, paikka mukana)", e)
        check(closed(c), "kysely sulkeutuu")

        # OK-painike
        open_dialog()
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "Tee"})
        wait(lambda: qget(c, "btn:ok", "enabled") is True)
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:ok", "method": "click"})
        e = c.expect("item_create_request", 2)
        check(e and e["name"] == "Tee", "OK-painike lähettää luontipyynnön", e)
        check(closed(c), "kysely sulkeutuu OK:sta")

        # Esc ja Peruuta
        open_dialog()
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "Ei"})
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        check(closed(c) and c.expect("item_create_request", 0.6) is None, "Esc peruu")
        open_dialog()
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:cancel", "method": "click"})
        check(closed(c) and c.expect("item_create_request", 0.6) is None, "Peruuta peruu")

        # toinen avaus ei tee kahta kyselyä
        open_dialog()
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 1, "y": 1, "dialog": True})
        time.sleep(0.3)
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        check(closed(c), "yksi kysely kerrallaan")

        # yhteyden katketessa QML poistuu (isäntä palaisi QInputDialogiin)
        c.sock.close()
        time.sleep(0.4)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
