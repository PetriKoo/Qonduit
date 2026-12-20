#!/usr/bin/env python3
"""Tests of the Qonduit protocol (protocol.md chapters 1-6). Runs the host without a display (offscreen).

Usage (from the project's root):  python3 host/tests/test_protocol.py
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
        # --- handshake ---
        c = Client(sock_path)
        c.send({"action": "create_window", "window_id": "x"})
        e = c.recv()
        check(e and e["event"] == "error" and e["code"] == "protocol", "the first message must be hello", e)
        check(c.recv() is None, "the connection is closed without a hello message")

        c = Client(sock_path)
        c.send({"action": "hello", "protocol_version": "3.0", "app": "x"})
        e = c.recv()
        check(e and e["event"] == "error" and e["code"] == "version", "a wrong major version is rejected", e)
        check(c.recv() is None, "the connection is closed after a wrong version")

        c = Client(sock_path)
        w = c.hello("inventory")
        check(w and w["protocol_version"] == "2.14" and w["client_id"] >= 1 and w["cache_dir"] == cache, "welcome", w)
        check(w and w["host"]["name"] == "qonduit", "welcome tells the host")

        old = Client(sock_path)               # an old 2.x module works (only the major version decides)
        old.send({"action": "hello", "protocol_version": "2.0", "app": "old"})
        ow = old.expect("welcome")
        check(ow and ow["event"] == "welcome", "a 2.0 module is accepted", ow)
        old.sock.close()

        c.send_raw("this is not json\n".encode())
        e = c.recv()
        check(e and e["code"] == "bad_json", "invalid JSON gives an error", e)
        c.send({"action": "does_not_exist", "request_id": "r1"})
        e = c.recv()
        check(e and e["code"] == "unknown_action" and e.get("request_id") == "r1", "an unknown action + request_id is repeated", e)

        # --- windows and components ---
        c.send({"action": "create_window", "window_id": "w1", "title": "Search", "width": 500, "height": 400,
                "components": [
                    {"type": "label", "text": "Hae:"},
                    {"type": "text_input", "id": "q", "text": "start"},
                    {"type": "checkbox", "id": "chk", "text": "Only in stock", "checked": True},
                    {"type": "combo_box", "id": "cmb", "items": ["A", "B", "C"], "selected": "B"},
                    {"type": "text_area", "id": "area", "text": "line1"},
                    {"type": "hbox", "components": [
                        {"type": "button", "id": "go", "text": "Hae"},
                        {"type": "spacer"},
                        {"type": "button", "id": "ok", "text": "OK", "enabled": False}]},
                    {"type": "group", "title": "Results", "components": [
                        {"type": "table_view", "id": "tbl", "stretch": 1,
                         "data_source": {"type": "inline", "columns": ["Code", "Name"], "rows": [["1", "Screw"], ["2", "Nail"]]}}]}]})
        check(window_ids(c) == [(w["client_id"], "w1")], "window created", window_ids(c))

        c.send({"action": "debug_click", "window_id": "w1", "target_id": "go"})
        e = c.expect("user_action")
        check(e and e["action_type"] == "button_click" and e["target_id"] == "go" and e["window_id"] == "w1", "button_click", e)
        check(e and e["form_state"] == {"q": "start", "chk": True, "cmb": "B", "area": "line1"}, "form_state contains all input fields", e and e["form_state"])

        c.send({"action": "set_property", "window_id": "w1", "target_id": "q", "property": "text", "value": "new"})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "chk", "property": "checked", "value": False})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "cmb", "property": "items", "value": ["X", "Y"]})
        c.send({"action": "set_property", "window_id": "w1", "target_id": "cmb", "property": "selected", "value": "Y"})
        c.send({"action": "debug_click", "window_id": "w1", "target_id": "go"})
        e = c.expect("user_action")
        check(e and e["form_state"] == {"q": "new", "chk": False, "cmb": "Y", "area": "line1"}, "set_property updates the state", e and e["form_state"])

        c.send({"action": "set_property", "window_id": "w1", "target_id": "go", "property": "checked", "value": True})
        e = c.expect("error")
        check(e and e["code"] == "bad_property", "an unsuitable property is rejected", e)
        c.send({"action": "set_property", "window_id": "w1", "target_id": "none", "property": "text", "value": "x"})
        e = c.expect("error")
        check(e and e["code"] == "not_found" and e["window_id"] == "w1", "unknown component", e)
        c.send({"action": "set_title", "window_id": "missing", "title": "x"})
        e = c.expect("error")
        check(e and e["code"] == "not_found", "unknown window", e)

        c.send({"action": "create_window", "window_id": "w1", "components": []})
        e = c.expect("error")
        check(e and e["code"] == "duplicate_window", "a duplicate window is rejected", e)
        c.send({"action": "create_window", "window_id": "bad", "components": [
            {"type": "button", "id": "a", "text": "ok"}, {"type": "magicbutton", "id": "b"}]})
        e = c.expect("error")
        check(e and e["code"] == "bad_window", "an unknown component type rejects the window", e)
        c.send({"action": "create_window", "window_id": "huono2", "components": [
            {"type": "button", "id": "a", "text": "1"}, {"type": "button", "id": "a", "text": "2"}]})
        e = c.expect("error")
        check(e and e["code"] == "bad_window", "a duplicate id rejects the window", e)
        check([i for _, i in window_ids(c)] == ["w1"], "invalid windows do not stay partly created", window_ids(c))

        # --- table: inline ---
        c.send({"action": "set_table", "window_id": "w1", "target_id": "tbl",
                "data_source": {"type": "inline", "columns": ["Code", "Name"], "rows": [["7", "Hammer"], ["8", "Pliers"], ["9", "Saw"]]}})
        c.send({"action": "debug_activate_row", "window_id": "w1", "target_id": "tbl", "row": 1})
        e = c.expect("user_action")
        check(e and e["action_type"] in ("table_row_activated", "table_selection_changed"), "a table event", e)
        e2 = e if e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e2 and e2["action_type"] == "table_row_activated" and e2["row"] == {"Code": "8", "Name": "Pliers"} and e2["row_index"] == 1,
              "table_row_activated gives the row's content", e2)

        # --- table: sqlite (large data) ---
        db = os.path.join(cache, "inv.sqlite")
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=WAL")   # the module can update the file while the host reads it
        con.execute("CREATE TABLE products(code TEXT, name TEXT, qty INTEGER)")
        con.executemany("INSERT INTO products VALUES (?,?,?)", ((f"C{i:06d}", f"Product {i}", i % 50) for i in range(100_000)))
        con.commit()
        t0 = time.time()
        c.send({"action": "create_window", "window_id": "big", "title": "Iso", "components": [
            {"type": "table_view", "id": "t", "data_source": {"type": "sqlite", "file": "inv.sqlite",
                                                              "query": "SELECT code, name, qty FROM products ORDER BY code"}}]})
        names = [i for _, i in window_ids(c)]
        dt = (time.time() - t0) * 1000
        check("big" in names, "a 100,000-row sqlite table opens", names)
        check(dt < 2000, "a big table opens fast", f"{dt:.0f} ms")
        print(f"  a window of 100,000 rows ready in {dt:.0f} ms")
        c.send({"action": "debug_activate_row", "window_id": "big", "target_id": "t", "row": 5})
        e = c.expect("user_action")
        e = e if e and e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e and e["row"] == {"code": "C000005", "name": "Product 5", "qty": "5"}, "the sqlite row's content", e and e.get("row"))

        con.execute("INSERT INTO products VALUES ('AAAAAA','Added',1)")
        con.commit()
        c.send({"action": "refresh_table", "window_id": "big", "target_id": "t"})
        c.send({"action": "debug_activate_row", "window_id": "big", "target_id": "t", "row": 0})
        e = c.expect("user_action")
        e = e if e and e["action_type"] == "table_row_activated" else c.expect("user_action")
        check(e and e["row"]["code"] == "AAAAAA", "refresh_table sees the new rows", e and e.get("row"))

        # security limits
        outside = os.path.join(run, "outside.sqlite")
        shutil.copy(db, outside)
        for src, code, name in [
            ({"type": "sqlite", "file": outside, "query": "SELECT 1"}, "forbidden_path", "a path outside the cache"),
            ({"type": "sqlite", "file": "../../outside.sqlite", "query": "SELECT 1"}, "forbidden_path", "path ../"),
            ({"type": "sqlite", "file": "../../does-not-exist.sqlite", "query": "SELECT 1"}, "forbidden_path", "a nonexistent file outside"),
            ({"type": "sqlite", "file": "/etc/passwd", "query": "SELECT 1"}, "forbidden_path", "a system file"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "DELETE FROM products"}, "forbidden_query", "DELETE"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "SELECT 1; DROP TABLE products"}, "forbidden_query", "several statements"),
            ({"type": "sqlite", "file": "inv.sqlite", "query": "SELECT * FROM missing"}, "bad_query", "an invalid query"),
            ({"type": "sqlite", "file": "missing.sqlite", "query": "SELECT 1"}, "not_found", "a missing file"),
        ]:
            c.send({"action": "set_table", "window_id": "big", "target_id": "t", "data_source": src})
            e = c.expect("error")
            check(e and e["code"] == code, f"security limit: {name}", e)
        check(sqlite3.connect(db).execute("SELECT count(*) FROM products").fetchone()[0] == 100_001, "the database was not modified")

        # --- message box: no error ---
        c.send({"action": "message_box", "message_id": "m1", "title": "T", "text": "Delete?", "kind": "question", "buttons": ["yes", "no"]})
        c.send({"action": "debug_state"})
        check(c.expect("debug_state") is not None, "message_box does not crash the host")

        # --- closing and isolation ---
        c.send({"action": "close_window", "window_id": "big"})
        check("big" not in [i for _, i in window_ids(c)], "close_window closes the window")

        c2 = Client(sock_path)
        w2 = c2.hello("billing")
        c2.send({"action": "create_window", "window_id": "w1", "title": "Billing", "components": [{"type": "button", "id": "b", "text": "B"}]})
        c2.state()                           # makes sure the host has handled c2's message
        ids = window_ids(c)
        check((w2["client_id"], "w1") in ids and (w["client_id"], "w1") in ids, "different modules can use the same window_id", ids)
        c2.sock.close()                      # the module "crashes"
        time.sleep(0.3)
        ids = window_ids(c)
        check(ids == [(w["client_id"], "w1")], "losing the connection closes only that module's windows", ids)

        c.sock.close()
        time.sleep(0.3)
        c3 = Client(sock_path)
        c3.hello("third")
        check(window_ids(c3) == [], "all windows close on disconnect")
    return R.summary()


sys.exit(main())
