#!/usr/bin/env python3
"""Tiedostojen pudotus tiedostonhallinnasta ikonille (qonduit/protocol.md luku 7.11): accepts_files, paikalliset tiedostot,
item_files_dropped. Pudotus simuloidaan Qt:n pudotustapahtumilla (debug_drop_files). Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_filedrop.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


LAST = []   # pudotuksen aikana saapuneet item_files_dropped-tapahtumat (tulevat ennen debug_file_drop-vastausta)


def drop(c, item, files, **kw):
    LAST.clear()
    c.send(dict({"action": "debug_drop_files", "item_id": item, "files": files}, **kw))
    while True:
        m = c.recv()
        if m is None:
            return None
        if m["event"] == "item_files_dropped":
            LAST.append(m)
        elif m["event"] == "debug_file_drop":
            return m["accepted"]


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("tiedostot")
        c.send({"action": "define_type", "type": "kuvallinen", "accepts_files": True})
        c.send({"action": "define_type", "type": "tavallinen"})
        c.send({"action": "item_add", "item_id": "k", "type": "kuvallinen", "name": "Kuvallinen", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "t", "type": "tavallinen", "name": "Tavallinen", "x": 140, "y": 20})
        time.sleep(0.3)

        # --- hyväksyvä tyyppi ---
        check(drop(c, "k", ["/tmp/kuva.png", "/home/x/toinen kuva.jpg"]) is True, "accepts_files-tyypin ikoni hyväksyy tiedostot")
        e = LAST[0] if LAST else None
        check(e and e["item_id"] == "k" and e["files"] == ["/tmp/kuva.png", "/home/x/toinen kuva.jpg"], "item_files_dropped: olio ja tiedostopolut järjestyksessä", e)

        # --- muut ---
        check(drop(c, "t", ["/tmp/kuva.png"]) is False, "tyyppi ilman accepts_files ei hyväksy")
        check(LAST == [], "eikä lähetä tapahtumaa")
        check(drop(c, "k", [], remote=True) is False and LAST == [], "ei-paikallinen osoite hylätään")
        check(drop(c, "k", ["/tmp/a.png"], remote=True) is True, "paikallinen + ei-paikallinen: hyväksytään")
        e = LAST[0] if LAST else None
        check(e and e["files"] == ["/tmp/a.png"], "vain paikalliset tiedostot välitetään", e)
        check(drop(c, "k", ["/tmp/f%d.png" % i for i in range(150)]) is True, "paljon tiedostoja")
        e = LAST[0] if LAST else None
        check(e and len(e["files"]) == 100, "enintään 100 tiedostoa kerralla", len(e["files"]) if e else None)
        c.send({"action": "debug_drop_files", "item_id": "ei-ole", "files": ["/tmp/a.png"]})
        check(c.expect("error")["code"] == "not_found", "tuntematon olio: not_found")
        c.send({"action": "debug_selection", "container_id": "desktop"})
        check(c.expect("debug_selection")["selected"] == ["k"], "pudotuksen kohde tulee valituksi")

        # --- moduulin päättyessä tapahtumia ei tule toisille ---
        b = Client(sock_path)
        b.hello("toinen")
        drop(c, "k", ["/tmp/z.png"])
        check(b.expect("item_files_dropped", 0.4) is None, "tapahtuma menee vain olion omistajalle")
    return R.summary()


sys.exit(main())
