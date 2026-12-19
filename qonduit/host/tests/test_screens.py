#!/usr/bin/env python3
"""Täysruudun näkymät (protokolla luku 8): create_screen, komponentit (clock, image, tyyli), sulkeutuminen (pito,
klikkaus, näppäin, moduuli), virheet, siivous yhteyden katketessa ja request_shutdown.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_screens.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def screens(c):
    c.send({"action": "debug_state"})
    return [w["window_id"] for w in c.expect("debug_state")["windows"] if w.get("screen")]


def widgets(c, sid):
    c.send({"action": "debug_widgets", "window_id": sid})
    r = c.expect("debug_widgets")
    return r["widgets"] if r else None


def error_of(c, msg):
    """Lähettää komennon ja palauttaa mahdollisen virheen (tai None)."""
    c.send(msg)
    c.send({"action": "debug_state"})
    while True:
        m = c.recv()
        if m is None:
            return None
        if m["event"] == "debug_state":
            return None
        if m["event"] == "error":
            c.expect("debug_state")
            return m


def wait_gone(c, sid, timeout=3):
    end = time.time() + timeout
    while time.time() < end:
        if sid not in screens(c):
            return True
        time.sleep(0.05)
    return False


def dismiss(c, sid, kind):
    """Simuloi klikkauksen tai näppäimen; palauttaa (closed, window_closed-tapahtuma tai None)."""
    c.send({"action": "debug_screen_dismiss", "window_id": sid, "kind": kind})
    closed, ev = None, None
    end = time.time() + 2
    while time.time() < end:
        m = c.recv(max(0.1, end - time.time()))
        if m is None:
            break
        if m["event"] == "debug_dismiss":
            closed = m["closed"]
            if not closed:
                break
        elif m["event"] == "window_closed":
            ev = m
            if closed is not None:
                break
        if closed and ev:
            break
    return closed, ev


def screen(sid, **extra):
    m = {"action": "create_screen", "screen_id": sid, "layout": "vbox", "components": [
        {"type": "label", "id": "t", "text": "Hei", "style": "title", "text_align": "center"},
        {"type": "spacer", "size": 12},
        {"type": "button", "id": "b", "text": "Paina", "style": "primary", "autofocus": True}]}
    m.update(extra)
    return m


def main():
    with running_host() as (sock, cache, run):
        a = Client(sock)
        a.hello("a")

        # --- luonti ---
        check(error_of(a, screen("s1")) is None, "näkymän luonti onnistuu")
        check(screens(a) == ["s1"], "näkymä näkyy debug_statessa", screens(a))
        check(widgets(a, "s1")["t"] == "Hei", "komponentit rakentuvat kuten ikkunassa")
        e = error_of(a, screen("s1"))
        check(e and e["code"] == "duplicate_window", "sama tunnus kahdesti hylätään", e)
        a.send({"action": "set_property", "window_id": "s1", "target_id": "t", "property": "text", "value": "Moi"})
        check(widgets(a, "s1")["t"] == "Moi", "set_property toimii näkymässä")
        a.send({"action": "close_window", "window_id": "s1"})
        check(wait_gone(a, "s1"), "close_window sulkee näkymän")
        check(a.expect("window_closed", 0.5) is None, "moduulin oma sulkeminen ei anna window_closed-tapahtumaa")

        # --- virheet ---
        for name, msg in [
            ("tunnus puuttuu", {"action": "create_screen", "layout": "vbox", "components": []}),
            ("tuntematon dismiss", screen("e1", dismiss="ehkä")),
            ("virheellinen tausta", screen("e2", background="ei-väri")),
            ("negatiivinen pito", screen("e3", hold=-1)),
            ("pito liian suuri", screen("e4", hold=99999999)),
            ("reunukset väärin", screen("e5", margins=[1, 2, 3])),
            ("häivytys ei luku", screen("e6", fade_in="nopea")),
            ("tuntematon kuva", {"action": "create_screen", "screen_id": "e7", "layout": "vbox",
                                 "components": [{"type": "image", "file": "ei-ole.png"}]}),
            ("tuntematon komponentti", {"action": "create_screen", "screen_id": "e8", "layout": "vbox",
                                        "components": [{"type": "hologrammi"}]}),
        ]:
            e = error_of(a, msg)
            check(e is not None and e["code"] in ("bad_window", "bad_component"), f"virhe: {name}", e)
        check(screens(a) == [], "virheelliset näkymät eivät jää näkyviin", screens(a))

        # --- kello ja kuva ---
        m = {"action": "create_screen", "screen_id": "k", "background": "#102030", "layout": "vbox", "margins": [10, 20, 10, 20],
             "components": [{"type": "clock", "id": "c", "format": "HH:mm", "style": "clock_big"},
                            {"type": "image", "id": "i", "file": "logo-mark.png", "width": "20%"}]}
        check(error_of(a, m) is None, "kello ja kuva (spec-kansion kuva) hyväksytään")
        txt = widgets(a, "k")["c"]
        check(len(txt) == 5 and txt[2] == ":" and txt[:2].isdigit(), "kello näyttää ajan", txt)
        a.send({"action": "close_window", "window_id": "k"})
        wait_gone(a, "k")

        # --- sulkeutuminen: dismiss ---
        error_of(a, screen("d0"))
        check(dismiss(a, "d0", "click")[0] is False and screens(a) == ["d0"], "dismiss none: klikkaus ei sulje")
        a.send({"action": "close_window", "window_id": "d0"})
        wait_gone(a, "d0")

        error_of(a, screen("d1", dismiss="click"))
        check(dismiss(a, "d1", "key")[0] is False, "dismiss click: näppäin ei sulje")
        _, e = dismiss(a, "d1", "click")
        check(e and e["window_id"] == "d1" and e["reason"] == "dismissed", "klikkaus sulkee ja kertoo syyn", e)
        check(wait_gone(a, "d1"), "näkymä poistuu klikkauksesta")

        error_of(a, screen("d2", dismiss="key"))
        check(dismiss(a, "d2", "click")[0] is False, "dismiss key: klikkaus ei sulje")
        _, e = dismiss(a, "d2", "key")
        check(e and e["reason"] == "dismissed", "näppäin sulkee", e)

        error_of(a, screen("d3", dismiss="any"))
        closed, e = dismiss(a, "d3", "key")
        check(closed is True and e is not None, "dismiss any: näppäin sulkee")

        e = error_of(a, {"action": "debug_screen_dismiss", "window_id": "ei-ole"})
        check(e and e["code"] == "not_found", "tuntematon näkymä debug-toiminnossa", e)

        # --- sulkeutuminen: pito ---
        t0 = time.time()
        error_of(a, screen("h", fade_in=100, hold=300, fade_out=100))
        e = a.expect("window_closed", 3)
        dt = time.time() - t0
        check(e and e["window_id"] == "h" and e["reason"] == "timeout", "pidon jälkeen näkymä sulkeutuu itsestään (timeout)", e)
        check(0.4 < dt < 2.0, "ajoitus vastaa häivytyksiä ja pitoa", round(dt, 2))
        check("h" not in screens(a), "näkymä on poistunut")

        # --- käyttäjän klikkaus näkymän painikkeeseen ---
        error_of(a, screen("p"))
        a.send({"action": "debug_click", "window_id": "p", "target_id": "b"})
        e = a.expect("user_action")
        check(e and e["window_id"] == "p" and e["target_id"] == "b" and e["action_type"] == "button_click", "painike näkymässä lähettää user_actionin", e)

        # --- siivous yhteyden katketessa ---
        b = Client(sock)
        b.hello("b")
        error_of(b, screen("bs"))
        check("bs" in screens(a), "toisen moduulin näkymä näkyy")
        b.sock.close()
        check(wait_gone(a, "bs"), "näkymä poistuu moduulin yhteyden katketessa")
        a.send({"action": "close_window", "window_id": "p"})
        wait_gone(a, "p")

        # --- sammutus heti ---
        a.send({"action": "request_shutdown", "confirm": False})
        e = a.expect("shutdown", 3)
        check(e is not None, "request_shutdown ilman varmistusta lähettää shutdown-tapahtuman")
    return R.summary()


sys.exit(main())
