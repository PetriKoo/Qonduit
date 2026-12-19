#!/usr/bin/env python3
"""Qonduit-protokollan testit (qonduit/protocol.md luvut 1-6). Ajaa isännän ilman näyttöä (offscreen).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_protocol.py
"""
import os
import shutil
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def window_ids(client):
    return sorted((w["client_id"], w["window_id"]) for w in client.state())


def main():
    with running_host() as (sock_path, cache, run):
        # --- kättely ---
        c = Client(sock_path)
        c.send({"action": "create_window", "window_id": "x"})
        e = c.recv()
        check(e and e["event"] == "error" and e["code"] == "protocol", "ensimmäinen viesti pitää olla hello", e)
        check(c.recv() is None, "yhteys katkeaa ilman hello-viestiä")

        c = Client(sock_path)
        c.send({"action": "hello", "protocol_version": "3.0", "app": "x"})
        e = c.recv()
        check(e and e["event"] == "error" and e["code"] == "version", "väärä pääversio hylätään", e)
        check(c.recv() is None, "yhteys katkeaa väärän version jälkeen")

        c = Client(sock_path)
        w = c.hello("varasto")
        check(w and w["protocol_version"] == "2.14" and w["client_id"] >= 1 and w["cache_dir"] == cache, "welcome", w)
        check(w and w["host"]["name"] == "qonduit", "welcome kertoo isännän")

        old = Client(sock_path)               # vanha 2.x-moduuli toimii (vain pääversio ratkaisee)
        old.send({"action": "hello", "protocol_version": "2.0", "app": "vanha"})
        ow = old.expect("welcome")
        check(ow and ow["event"] == "welcome", "2.0-moduuli hyväksytään", ow)
        old.sock.close()

        c.send_raw("tämä ei ole json\n".encode())
        e = c.recv()
        check(e and e["code"] == "bad_json", "virheellinen JSON antaa virheen", e)
        c.send({"action": "ei_ole_olemassa", "request_id": "r1"})
        e = c.recv()
        check(e and e["code"] == "unknown_action" and e.get("request_id") == "r1", "tuntematon toiminto + request_id toistetaan", e)

        # --- ikkunat ja komponentit ---
        c.send({"action": "create_window", "window_id": "w1", "title": "Haku", "width": 500, "height": 400,
                "components": [
                    {"type": "label", "text": "Hae:"},
                    {"type": "text_input", "id": "q", "text": "alku"},
                    {"type": "checkbox", "id": "chk", "text": "Vain varastossa", "checked": True},
                    {"type": "combo_box", "id": "cmb", "items": ["A", "B", "C"], "selected": "B"},
                    {"type": "text_area", "id": "area", "text": "rivi1"},
                    {"type": "hbox", "components": [
                        {"type": "button", "id": "go", "text": "Hae"},
                        {"type": "spacer"},
                        {"type": "button", "id": "ok", "text": "OK", "enabled": False}]},
                    {"type": "group", "title": "Tulokset", "components": [
                        {"type": "table_view", "id": "tbl", "stretch": 1,
                         "data_source": {"type": "inline", "columns": ["Koodi", "Nimi"], "rows": [["1", "Ruuvi"], ["2", "Naula"]]}}]}]})
        check(window_ids(c) == [(w["client_id"], "w1")], "ikkuna luotu", window_ids(c))

        c.send({"action": "debug_click", "window_id": "w1", "target_id": "go"})
        e = c.expect("user_action")
        check(e and e["action_type"] == "button_click" and e["target_id"] == "go" and e["window_id"] == "w1", "button_click", e)
        check(e and e["form_state"] == {"q": "alku", "chk": True, "cmb": "B", "area": "rivi1"}, "form_state sisältää kaikki syöttökentät", e and e["form_state"])

        c.send({"action": "set_property", "window_id": "w1", "target_id": "q", "property": "text", "value": "uusi"})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "chk", "property": "checked", "value": False})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "cmb", "property": "items", "value": ["X", "Y"]})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "cmb", "property": "selected", "value": "Y"})
        c.send({"action": "debug_click", "window_id": "w1", "target_id": "go"})
        e = c.expect("user_action")
        check(e and e["form_state"] == {"q": "uusi", "chk": False, "cmb": "Y", "area": "rivi1"}, "set_property päivittää tilan", e and e["form_state"])

        c.send({"action": "set_property", "window_id": "w1", "target_id": "go", "property": "checked", "value": True})
        e = c.expect("error")
        check(e and e["code"] == "bad_property", "sopimaton ominaisuus hylätään", e)
        c.send({"action": "set_property", "window_id": "w1", "target_id": "ei", "property": "text", "value": "x"})
        e = c.expect("error")
        check(e and e["code"] == "not_found" and e["window_id"] == "w1", "tuntematon komponentti", e)
        c.send({"action": "set_title", "window_id": "ei-ole", "title": "x"})
        e = c.expect("error")
        check(e and e["code"] == "not_found", "tuntematon ikkuna", e)

        c.send({"action": "create_window", "window_id": "w1", "components": []})
        e = c.expect("error")
        check(e and e["code"] == "duplicate_window", "kaksoisikkuna hylätään", e)
        c.send({"action": "create_window", "window_id": "huono", "components": [
            {"type": "button", "id": "a", "text": "ok"}, {"type": "taikanappi", "id": "b"}]})
        e = c.expect("error")
        check(e and e["code"] == "bad_window", "tuntematon komponenttityyppi hylkää ikkunan", e)
        c.send({"action": "create_window", "window_id": "huono2", "components": [
            {"type": "button", "id": "a", "text": "1"}, {"type": "button", "id": "a", "text": "2"}]})
        e = c.expect("error")
        check(e and e["code"] == "bad_window", "kaksoisid hylkää ikkunan", e)
        check([i for _, i in window_ids(c)] == ["w1"], "virheelliset ikkunat eivät jää osittain luoduiksi", window_ids(c))

        # --- taulukko: inline ---
        c.send({"action": "set_table", "window_id": "w1", "target_id": "tbl",
                "data_source": {"type": "inline", "columns": ["Koodi", "Nimi"], "rows": [["7", "Vasara"], ["8", "Pihdit"], ["9", "Saha"]]}})
        c.send({"action": "debug_activate_row", "window_id": "w1", "target_id": "tbl", "row": 1})
        e = c.expect("user_action")
        check(e and e["action_type"] in ("table_row_activated", "table_selection_changed"), "taulukon tapahtuma", e)
        e2 = e if e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e2 and e2["action_type"] == "table_row_activated" and e2["row"] == {"Koodi": "8", "Nimi": "Pihdit"} and e2["row_index"] == 1,
              "table_row_activated antaa rivin sisällön", e2)

        # --- taulukko: sqlite (suuri data) ---
        db = os.path.join(cache, "inv.sqlite")
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=WAL")   # moduuli voi päivittää tiedostoa, vaikka isäntä lukee sitä
        con.execute("CREATE TABLE products(code TEXT, name TEXT, qty INTEGER)")
        con.executemany("INSERT INTO products VALUES (?,?,?)", ((f"C{i:06d}", f"Tuote {i}", i % 50) for i in range(100_000)))
        con.commit()
        t0 = time.time()
        c.send({"action": "create_window", "window_id": "big", "title": "Iso", "components": [
            {"type": "table_view", "id": "t", "data_source": {"type": "sqlite", "file": "inv.sqlite",
                                                              "query": "SELECT code, name, qty FROM products ORDER BY code"}}]})
        names = [i for _, i in window_ids(c)]
        dt = (time.time() - t0) * 1000
        check("big" in names, "100 000 rivin sqlite-taulukko avautuu", names)
        check(dt < 2000, "iso taulukko avautuu nopeasti", f"{dt:.0f} ms")
        print(f"  100 000 rivin ikkuna valmis {dt:.0f} ms:ssa")
        c.send({"action": "debug_activate_row", "window_id": "big", "target_id": "t", "row": 5})
        e = c.expect("user_action")
        e = e if e and e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e and e["row"] == {"code": "C000005", "name": "Tuote 5", "qty": "5"}, "sqlite-rivin sisältö", e and e.get("row"))

        con.execute("INSERT INTO products VALUES ('AAAAAA','Lisätty',1)")
        con.commit()
        c.send({"action": "refresh_table", "window_id": "big", "target_id": "t"})
        c.send({"action": "debug_activate_row", "window_id": "big", "target_id": "t", "row": 0})
        e = c.expect("user_action")
        e = e if e and e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e and e["row"]["code"] == "AAAAAA", "refresh_table näkee uudet rivit", e and e.get("row"))

        # turvarajat
        outside = os.path.join(run, "ulkona.sqlite")
        shutil.copy(db, outside)
        for src, code, name in [
            ({"type": "sqlite", "file": outside, "query": "SELECT 1"}, "forbidden_path", "polku välimuistin ulkopuolella"),
            ({"type": "sqlite", "file": "../../ulkona.sqlite", "query": "SELECT 1"}, "forbidden_path", "polku ../"),
            ({"type": "sqlite", "file": "../../ei-ole-lainkaan.sqlite", "query": "SELECT 1"}, "forbidden_path", "olematon tiedosto ulkopuolella"),
            ({"type": "sqlite", "file": "/etc/passwd", "query": "SELECT 1"}, "forbidden_path", "järjestelmätiedosto"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "DELETE FROM products"}, "forbidden_query", "DELETE"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "SELECT 1; DROP TABLE products"}, "forbidden_query", "useita lauseita"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "SELECT * FROM ei_ole"}, "bad_query", "virheellinen kysely"),
            ({"type": "sqlite", "file": "ei-ole.sqlite", "query": "SELECT 1"}, "not_found", "puuttuva tiedosto"),
        ]:
            c.send({"action": "set_table", "window_id": "big", "target_id": "t", "data_source": src})
            e = c.expect("error")
            check(e and e["code"] == code, f"turvaraja: {name}", e)
        check(sqlite3.connect(db).execute("SELECT count(*) FROM products").fetchone()[0] == 100_001, "tietokantaa ei muokattu")

        # --- viestiruutu: ei virhettä ---
        c.send({"action": "message_box", "message_id": "m1", "title": "T", "text": "Poistetaanko?", "kind": "question", "buttons": ["yes", "no"]})
        c.send({"action": "debug_state"})
        check(c.expect("debug_state") is not None, "message_box ei kaada isäntää")

        # --- sulkeminen ja eristys ---
        c.send({"action": "close_window", "window_id": "big"})
        check("big" not in [i for _, i in window_ids(c)], "close_window sulkee ikkunan")

        c2 = Client(sock_path)
        w2 = c2.hello("laskutus")
        c2.send({"action": "create_window", "window_id": "w1", "title": "Laskutus", "components": [{"type": "button", "id": "b", "text": "B"}]})
        c2.state()                           # varmistaa, että isäntä on käsitellyt c2:n viestin
        ids = window_ids(c)
        check((w2["client_id"], "w1") in ids and (w["client_id"], "w1") in ids, "eri moduulit voivat käyttää samaa window_id:tä", ids)
        c2.sock.close()                      # moduuli "kaatuu"
        time.sleep(0.3)
        ids = window_ids(c)
        check(ids == [(w["client_id"], "w1")], "yhteyden katkeaminen sulkee vain kyseisen moduulin ikkunat", ids)

        c.sock.close()
        time.sleep(0.3)
        c3 = Client(sock_path)
        c3.hello("kolmas")
        check(window_ids(c3) == [], "kaikkien ikkunoiden sulkeutuminen disconnectissä")
    return R.summary()


sys.exit(main())
