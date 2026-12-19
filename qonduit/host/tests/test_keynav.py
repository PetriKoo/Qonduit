#!/usr/bin/env python3
"""Ikonipaneelin näppäimistöliikkuminen: nuolet (Shift laajentaa valintaa), Home/End, kirjoitus valitsee nimen alun mukaan, kohde vieritetään näkyviin.
Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_keynav.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def key(c, k=None, text=None):
    m = {"action": "debug_pane_key"}
    if k:
        m["key"] = k
    if text:
        m["text"] = text
    c.send(m)
    return sorted(c.expect("debug_selection", 2)["selected"])


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("nuolet")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png"})
        for i in range(9):   # 3x3-ruudukko kiinteissä paikoissa, järjestys rivi riviltä
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "t", "name": f"N{i}", "x": 20 + 100 * (i % 3), "y": 20 + 100 * (i // 3)})
        time.sleep(0.4)
        c.send({"action": "debug_select", "item_ids": ["a0"]})
        c.expect("debug_selection")
        check(key(c, "right") == ["a1"], "oikea siirtyy seuraavaan")
        check(key(c, "left") == ["a0"], "vasen siirtyy edelliseen")
        check(key(c, "down") == ["a3"], "alas siirtyy seuraavalle riville samaan sarakkeeseen")
        check(key(c, "down") == ["a6"], "alas jatkuu")
        check(key(c, "down") == ["a6"], "alimmalla rivillä alas ei liiku")
        check(key(c, "up") == ["a3"], "ylös siirtyy riviä ylemmäs")
        check(key(c, "end") == ["a8"], "End valitsee viimeisen")
        check(key(c, "home") == ["a0"], "Home valitsee ensimmäisen")
        check(key(c, "left") == ["a0"], "ensimmäisestä vasemmalle ei liiku")
        check(key(c, "shift+right") == ["a0", "a1"] and key(c, "shift+right") == ["a0", "a1", "a2"], "Shift+oikea laajentaa valintaa")
        check(key(c, "shift+down") == ["a0", "a1", "a2", "a3", "a4", "a5"], "Shift+alas laajentaa kohdistuksen riville (väli ankkurista)")
        check(key(c, "shift+left") == ["a0", "a1", "a2", "a3", "a4"], "Shift+vasen supistaa")
        check(key(c, "down") == ["a7"], "tavallinen nuoli kokoaa valinnan kohdistuksesta (a4 → a7)")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, "down") == ["a0"], "ilman valintaa alas valitsee ensimmäisen")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, "left") == ["a8"], "ilman valintaa vasen valitsee viimeisen")

        # kirjoitus
        for i in range(4):
            c.send({"action": "item_remove", "item_id": f"a{i}"})
        for n, name in enumerate(["Omena", "Banaani", "Mustikka", "Kirsikka"]):
            c.send({"action": "item_add", "item_id": f"f{n}", "type": "t", "name": name})
        time.sleep(0.4)
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, text="b") == ["f1"], "kirjoitus b valitsee Banaanin")
        time.sleep(0.9)
        check(key(c, text="mu") == ["f2"], "pidempi alku (mu) valitsee Mustikan")
        time.sleep(0.9)
        check(key(c, text="K") == ["f3"], "isoilla ja pienillä ei eroa")
        time.sleep(0.9)
        check(key(c, text="x") == ["f3"], "ei osumaa: valinta ei muutu")

        # vieritys
        for i in range(300):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "t", "name": f"Massa {i:03d}"})
        time.sleep(1)
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        key(c, "end")
        c.send({"action": "debug_pane_info"})
        info = c.expect("debug_pane_info", 2)
        check(info and info["scroll_y"] > 0, "End vierittää viimeisen ikonin näkyviin", info)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
