#!/usr/bin/env python3
"""Isännän message_box- ja prompt-komennot moduulin QML:nä (target dialog; spec/qml/dialog.qml): otsikko, teksti, painikkeet kielipaketista, vastaus tulee
message_box_result / prompt_result -tapahtumana, Esc ja Enter, tekstikysely, testikomennot ja yhteyden katketessa ikkunat sulkeutuvat. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_hostdialog.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@dialog", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def invoke(c, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": "@dialog", "object": obj, "method": method})


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("isäntäikkunat")
        with open(os.path.join(ROOT, "spec", "qml", "dialog.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "dialog", "source": f.read()})
        check(c.expect("error", 0.5) is None, "dialog.qml hyväksytään")

        # --- viestiruutu ---
        c.send({"action": "message_box", "message_id": "m1", "title": "Varmistus", "text": "Poistetaanko tiedosto?\nTämä ei palaudu.", "kind": "question", "buttons": ["yes", "no"]})
        check(wait(lambda: qget(c, "title", "text") == "Varmistus"), "viestiruutu on QML ja näyttää otsikon")
        check(qget(c, "message", "text") == "Poistetaanko tiedosto?\nTämä ei palaudu.", "teksti")
        check(qget(c, "btn:yes", "text") == "Kyllä" and qget(c, "btn:no", "text") == "Ei", "painikkeiden tekstit kielipaketista")
        check(qget(c, "btn:cancel", "text") is None, "vain pyydetyt painikkeet")
        invoke(c, "btn:no")
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m1" and e["button"] == "no", "painike lähettää message_box_result'n", e)

        c.send({"action": "message_box", "message_id": "m2", "title": "Tieto", "text": "Valmis.", "kind": "info"})
        wait(lambda: qget(c, "btn:ok", "text") == "OK")
        c.send({"action": "debug_qml_key", "window_id": "@dialog", "object": "", "key": "return"})
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m2" and e["button"] == "ok", "Enter valitsee oletuspainikkeen (ok)", e)

        c.send({"action": "message_box", "message_id": "m3", "title": "K", "text": "Kysymys", "kind": "question", "buttons": ["yes", "no", "cancel"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Kyllä")
        c.send({"action": "debug_qml_key", "window_id": "@dialog", "object": "", "key": "escape"})
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m3" and e["button"] == "cancel", "Esc = peruutus (cancel)", e)

        # testikomento vastaa QML-ikkunaan
        c.send({"action": "message_box", "message_id": "m4", "title": "K", "text": "Kysymys", "buttons": ["yes", "no"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Kyllä")
        c.send({"action": "debug_answer_box", "button": "yes"})
        e = c.expect("message_box_result", 2)
        check(e and e["button"] == "yes", "debug_answer_box vastaa QML-ikkunaan", e)

        # --- tekstikysely ---
        c.send({"action": "prompt", "prompt_id": "p1", "title": "Nimi", "text": "Anna nimi:", "default": "oletus"})
        check(wait(lambda: qget(c, "input", "text") == "oletus"), "kysely näyttää oletusarvon")
        c.send({"action": "debug_qml_type", "window_id": "@dialog", "object": "input", "text": "uusi nimi"})
        wait(lambda: qget(c, "input", "text") == "uusi nimi")
        invoke(c, "btn:ok")
        e = c.expect("prompt_result", 2)
        check(e and e["prompt_id"] == "p1" and e["value"] == "uusi nimi", "OK lähettää kirjoitetun tekstin", e)
        c.send({"action": "prompt", "prompt_id": "p2", "title": "Nimi", "text": "Anna nimi:", "default": ""})
        wait(lambda: qget(c, "input", "text") == "")
        invoke(c, "btn:cancel")
        e = c.expect("prompt_result", 2)
        check(e and e["prompt_id"] == "p2" and e["value"] is None, "Peruuta lähettää null", e)
        c.send({"action": "prompt", "prompt_id": "p3", "title": "Nimi", "text": "Anna nimi:", "default": "x"})
        wait(lambda: qget(c, "input", "text") == "x")
        c.send({"action": "debug_answer_prompt", "value": "testistä"})
        e = c.expect("prompt_result", 2)
        check(e and e["value"] == "testistä", "debug_answer_prompt vastaa QML-kyselyyn", e)

        # --- yhteyden katketessa avoin ikkuna sulkeutuu ---
        c.send({"action": "message_box", "message_id": "m5", "title": "K", "text": "Odottaa", "buttons": ["yes", "no"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Kyllä")
        c.sock.close()
        time.sleep(0.6)
        d = Client(sock)
        d.iconpane = False
        d.hello("toinen")
        d.send({"action": "debug_qml", "window_id": "@dialog", "object": "", "property": "width"})
        e = d.expect("error", 1)
        check(e and e["code"] == "not_found", "moduulin päättyessä sen ikkunat sulkeutuvat")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
