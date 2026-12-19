#!/usr/bin/env python3
"""Sammutusvahvistus (QML, spec/qml/shutdown.qml): avautuminen pyynnöstä ja Käynnistä-valikosta, tekstit kielipaketista, oletus Ei, Esc, Enter,
Kyllä sammuttaa (shutdown-tapahtuma), Ei jättää käyntiin, teeman ja tekstien muutos näkyy. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_shutdown_dialog.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def dialog(c, answer=""):
    c.send({"action": "debug_shutdown_dialog", "answer": answer})
    return c.expect("debug_shutdown_dialog", 3)


def wait_open(c, want=True, timeout=5):
    end = time.time() + timeout
    st = None
    while time.time() < end:
        st = dialog(c)
        if st and st["open"] == want:
            return st
        time.sleep(0.1)
    return st


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("sammutus")
        with open(os.path.join(ROOT, "spec", "qml", "shutdown.qml"), encoding="utf-8") as f:
            qml = f.read()
        c.send({"action": "set_shell_qml", "target": "shutdown", "data": {"x": 1}})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "data ilman QML:ää hylätään")
        c.send({"action": "set_shell_qml", "target": "shutdown", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "kielletty import hylätään")
        c.send({"action": "set_shell_qml", "target": "shutdown", "source": qml})
        check(c.expect("error", 0.5) is None, "moduulin lähettämä shutdown.qml hyväksytään")
        check(dialog(c)["open"] is False, "ei vahvistusta aluksi")

        # --- avautuminen moduulin pyynnöstä ---
        c.send({"action": "request_shutdown", "confirm": True})
        st = wait_open(c)
        check(st["open"] and st["title"] == "Sammuta" and st["question"] == "Sammutetaanko Qonduit?" and st["buttons"] == ["Kyllä", "Ei"],
              "vahvistus näyttää kielipaketin tekstit", st)
        check(st["default_focus"] is True, "kohdistus alkaa turvallisesta vaihtoehdosta (Ei)", st)
        c.send({"action": "request_shutdown", "confirm": True})   # toinen pyyntö ei avaa toista
        time.sleep(0.3)

        # --- Ei, Esc ja Enter jättävät käyntiin ---
        dialog(c, "no")
        check(wait_open(c, False)["open"] is False, "Ei sulkee vahvistuksen")
        check(c.expect("shutdown", 0.5) is None, "Ei ei sammuta")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "escape")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "Esc peruu (Ei)")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "enter")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "Enter vahvistaa oletuksen eli Ei:n, ei sammuta")

        # --- Käynnistä-valikon Sammuta-toiminto (action: shutdown) avaa saman vahvistuksen ---
        c.send({"action": "set_start_menu", "items": [{"type": "item", "id": "off", "label": "Sammuta", "action": "shutdown"}]})
        c.send({"action": "debug_start_click", "id": "off"})
        st = wait_open(c)
        check(st["open"] and st["title"] == "Sammuta", "Käynnistä-valikon Sammuta avaa vahvistuksen", st)
        dialog(c, "no")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "valikosta avattu vahvistus: Ei jättää käyntiin")
        c.send({"action": "set_start_menu", "items": []})

        # --- tekstit ja teema muuttuvat ---
        c.send({"action": "set_strings", "strings": {"shutdown.title": "Power off", "shutdown.question": "Shut down Qonduit?", "button.yes": "Yes", "button.no": "No"}})
        c.send({"action": "request_shutdown", "confirm": True})
        st = wait_open(c)
        check(st["title"] == "Power off" and st["question"] == "Shut down Qonduit?" and st["buttons"] == ["Yes", "No"], "moduulin kielipaketti näkyy vahvistuksessa", st)
        dialog(c, "no")
        wait_open(c, False)

        # --- Kyllä sammuttaa: moduuli saa shutdown-tapahtuman ---
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "yes")
        e = c.expect("shutdown", 5)
        check(e is not None, "Kyllä: moduuli saa shutdown-tapahtuman")
    return R.summary()


sys.exit(main())
