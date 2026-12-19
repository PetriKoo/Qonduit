#!/usr/bin/env python3
"""Isännän varavaihtoehdot, kun moduuli ei ole lähettänyt QML:ää: uuden olion nimikysely (QInputDialog) ja sammutusvahvistus (QMessageBox).
Muut varavaihtoehdot (QMenu, widget-tehtäväpalkki, QLineEdit-nimeäminen, Qt:n ikkunakehys) on katettu test_selection-, test_menus-, test_ui-, test_rename-
ja test_frame-testeissä. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_fallback.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def modal(c, **kw):
    c.send(dict({"action": "debug_modal"}, **kw))
    return c.expect("debug_modal", 2)


def wait_modal(c, want=True, timeout=4):
    end = time.time() + timeout
    m = None
    while time.time() < end:
        m = modal(c)
        if m and m["open"] == want:
            return m
        time.sleep(0.1)
    return m


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("varavaihtoehdot")
        c.send({"action": "define_type", "type": "tuote", "label": "Tuote", "creatable": True})

        # --- uuden olion nimikysely: QInputDialog ---
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 11, "y": 22, "dialog": True})
        m = wait_modal(c)
        check(m["open"] and m["kind"] == "input" and m["title"] == "Uusi Tuote" and m["label"] == "Nimi:", "nimikysely avautuu QInputDialogina kielipaketin teksteillä", m)
        modal(c, **{"text": "  Kahvi  ", "do": "accept"})
        e = c.expect("item_create_request", 3)
        check(e and e["type"] == "tuote" and e["name"] == "Kahvi" and e["x"] == 11 and e["y"] == 22, "OK lähettää luontipyynnön (nimi trimmattu)", e)
        check(wait_modal(c, False)["open"] is False, "kysely sulkeutuu")

        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 1, "y": 2, "dialog": True})
        wait_modal(c)
        modal(c, **{"text": "Ei", "do": "reject"})
        check(c.expect("item_create_request", 0.8) is None and wait_modal(c, False)["open"] is False, "Peruuta ei lähetä mitään")

        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:tuote", "x": 1, "y": 2, "dialog": True})
        wait_modal(c)
        modal(c, **{"text": "   ", "do": "accept"})
        check(c.expect("item_create_request", 0.8) is None, "tyhjää nimeä ei lähetetä")

        # --- sammutusvahvistus: QMessageBox ---
        c.send({"action": "request_shutdown", "confirm": True})
        m = wait_modal(c)
        check(m["open"] and m["kind"] == "message" and m["title"] == "Sammuta" and m["text"] == "Sammutetaanko Qonduit?" and m["buttons"] == ["Kyllä", "Ei"],
              "sammutusvahvistus on QMessageBox kielipaketin teksteillä", m)
        modal(c, **{"do": "click", "button": "Ei"})
        check(wait_modal(c, False)["open"] is False and c.expect("shutdown", 0.6) is None, "Ei jättää käyntiin")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_modal(c)
        modal(c, **{"do": "click", "button": "Kyllä"})
        check(c.expect("shutdown", 3) is not None, "Kyllä sammuttaa (shutdown-tapahtuma)")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
