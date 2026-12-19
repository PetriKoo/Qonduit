#!/usr/bin/env python3
"""Virtualisoidut ikonit tuhansille olioille (qonduit/protocol.md luku 7.12): vain näkyvät ikonit ovat widgettejä, paneeli vierittyy,
suuret lisäykset ja poistot ovat nopeita ja valinta, kehys ja ryhmäpudotus toimivat vieritettynä. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_virtual.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check
N = 50000


def info(c, container="desktop"):
    c.send({"action": "debug_pane_info", "container_id": container})
    return c.expect("debug_pane_info", 10)


def wait_total(c, n, container="desktop", timeout=30):
    end = time.time() + timeout
    i = None
    while time.time() < end:
        i = info(c, container)
        if i and i["total"] == n:
            return i
        time.sleep(0.1)
    return i


def bulk(c, msgs, batch=4000):
    for k in range(0, len(msgs), batch):
        c.send_raw(("\n".join(json.dumps(m) for m in msgs[k:k + batch]) + "\n").encode())


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("virtuaali")
        c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "kansio", "container": True})
        c.send({"action": "item_add", "item_id": "kansio", "type": "kansio", "name": "Kansio", "x": 1000, "y": 5})
        time.sleep(0.2)

        # --- suuri lisäys ---
        t0 = time.time()
        bulk(c, [{"action": "item_add", "item_id": f"i{n}", "type": "tuote", "name": f"Tuote {n}"} for n in range(N)])
        i = wait_total(c, N + 1)
        dt = time.time() - t0
        print(f"  {N} oliota lisätty ja asetettu {dt:.1f} s:ssa")
        check(i and i["total"] == N + 1, f"{N} oliota työpöydällä", i)
        check(dt < 20, "suuri lisäys on kohtuullisen nopea", f"{dt:.1f} s")
        check(i["visible_icons"] < 400, "vain näkyvät ikonit ovat widgettejä", i)
        check(i["content_height"] > 100 * 98, "sisällön korkeus kasvaa olioiden mukana (vieritys)", i)

        # --- vieritys ---
        mid = i["content_height"] // 2
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": mid})
        j = c.expect("debug_pane_info")
        check(abs(j["scroll_y"] - mid) < 5 and j["visible_icons"] < 400, "vieritys keskelle: ikonit kierrätetään", j)
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": 10 ** 9})
        j = c.expect("debug_pane_info")
        check(j["scroll_y"] == j["content_height"] - j["view_height"], "vieritys loppuun rajautuu sisällön loppuun", j)
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": -5})
        check(c.expect("debug_pane_info")["scroll_y"] == 0, "vieritys alkuun")

        # --- syvällä oleva olio on käytettävissä (vieritetään näkyviin) ---
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": [f"i{N - 1}", "i0"]})
        sel = c.expect("debug_selection")["selected"]
        check(sorted(sel) == sorted([f"i{N - 1}", "i0"]), "valinta toimii näkymättömille olioille")
        c.send({"action": "debug_rename_edit", "item_id": f"i{N - 7}", "text": "Syvällä", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == f"i{N - 7}" and r["name"] == "Syvällä", "nimeäminen vierittää olion näkyviin ja toimii", r)
        j = info(c)
        check(j["scroll_y"] > j["content_height"] // 2 and j["visible_icons"] < 400, "vieritys seurasi olioon", j)

        # --- Ctrl+A ja kehys ---
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "ctrl+a"})
        check(len(c.expect("debug_selection", 20)["selected"]) == N + 1, "Ctrl+A valitsee kaikki oliot (myös näkymättömät)")
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "escape"})
        c.expect("debug_selection")
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": 20000})
        c.expect("debug_pane_info")
        c.send({"action": "debug_select_rect", "container_id": "desktop", "x": 0, "y": 0, "width": 500, "height": 200})
        picked = c.expect("debug_selection")["selected"]
        nums = sorted(int(x[1:]) for x in picked if x.startswith("i"))
        check(0 < len(picked) < 100 and nums[0] > 100, "valintakehys vieritetyssä paneelissa osuu vieritettyyn kohtaan", (len(picked), nums[:3]))

        # --- ryhmäpudotus tuhansista ---
        ids = [f"i{n}" for n in range(3000, 5000)]
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": ids})
        c.expect("debug_selection")
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "i3000", "target_id": "kansio", "x": 10, "y": 10, "copy": False})
        d = c.expect("item_drop", 20)
        check(d and len(d["items"]) == 2000 and d["items"][0]["item_id"] == "i3000", "2000 olion ryhmäpudotus yhtenä tapahtumana", len(d["items"]) if d else None)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- poisto yksitellen ---
        t0 = time.time()
        bulk(c, [{"action": "item_remove", "item_id": f"i{n}"} for n in range(20000)])
        i = wait_total(c, N + 1 - 20000)
        dt = time.time() - t0
        print(f"  20000 oliota poistettu {dt:.1f} s:ssa")
        check(i and i["total"] == N + 1 - 20000, "20 000 poistoa", i)
        check(dt < 20, "poistot ovat nopeita (ei O(n²))", f"{dt:.1f} s")

        # --- säiliön ikkuna ja siirto ---
        for n in range(30000, 30500):
            c.send({"action": "item_move", "item_id": f"i{n}", "parent_id": "kansio"})
        time.sleep(1)
        c.send({"action": "debug_open", "item_id": "kansio"})
        time.sleep(0.5)
        k = wait_total(c, 500, "kansio")
        check(k and k["total"] == 500 and k["visible_icons"] <= 500, "säiliön ikkuna näyttää siirretyt oliot", k)
        check(wait_total(c, N + 1 - 20000 - 500)["total"] == N + 1 - 20000 - 500, "siirretyt oliot poistuivat työpöydältä")

        # --- moduulin päättyessä kaikki siivotaan ---
        t0 = time.time()
        b = Client(sock_path)
        b.hello("kuormittaja")
        b.send({"action": "define_type", "type": "t", "icon": "user.png"})
        bulk(b, [{"action": "item_add", "item_id": f"x{n}", "type": "t", "name": f"x{n}"} for n in range(30000)])
        wait_total(c, N + 1 - 20000 - 500 + 30000)
        b.sock.close()
        i = wait_total(c, N + 1 - 20000 - 500, timeout=30)
        dt = time.time() - t0
        print(f"  30000 olion moduuli lisättiin ja siivottiin {dt:.1f} s:ssa")
        check(i and i["total"] == N + 1 - 20000 - 500, "moduulin päättyessä sen kaikki oliot poistuvat nopeasti", i)
        c.send({"action": "debug_state"})
        check(c.expect("debug_state", 5) is not None, "isäntä vastaa edelleen")
    return R.summary()


sys.exit(main())
