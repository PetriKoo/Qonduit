#!/usr/bin/env python3
"""Tests of Qonduit's object desktop (protocol.md chapter 7). Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_objects.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    """Asks for the state; returns (debug_scene, other events that came in between)."""
    c.send({"action": "debug_scene"})
    others = []
    while True:
        m = c.recv()
        if m is None:
            return None, others
        if m.get("event") == "debug_scene":
            return m, others
        others.append(m)


def items(c):
    sc, _ = scene(c)
    return {i["item_id"]: i for i in sc["items"]}


def define_types(c):
    c.send({"action": "define_type", "type": "person", "icon": "user.png", "creatable": True})
    c.send({"action": "define_type", "type": "group", "icon": "group.png", "container": True, "accepts": ["person"], "creatable": True})
    c.send({"action": "define_type", "type": "product", "icon": "subprogram.png", "creatable": True})
    c.send({"action": "define_type", "type": "order", "icon": "group.png", "container": True, "accepts": ["product"], "creatable": True})
    c.send({"action": "define_type", "type": "folder", "container": True})   # accepts everything, no icon (placeholder)


def err(c, **msg):
    c.send(msg)
    return c.expect("error")


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        w = c.hello("objects")
        check(w and w["protocol_version"] == "2.14", "handshake")
        define_types(c)

        # --- objects and errors ---
        c.send({"action": "item_add", "item_id": "g1", "type": "group", "name": "users"})
        c.send({"action": "item_add", "item_id": "p1", "type": "person", "name": "Alice", "parent_id": "desktop", "x": 20, "y": 30})
        c.send({"action": "item_add", "item_id": "p2", "type": "person", "name": "Bob", "parent_id": "g1"})
        c.send({"action": "item_add", "item_id": "t1", "type": "order", "name": "Order 1"})
        c.send({"action": "item_add", "item_id": "k1", "type": "product", "name": "Coffee"})
        c.send({"action": "item_add", "item_id": "dir", "type": "folder", "name": "Folder"})
        c.send({"action": "item_add", "item_id": "dir2", "type": "folder", "name": "Subfolder", "parent_id": "dir"})
        it = items(c)
        check(set(it) == {"g1", "p1", "p2", "t1", "k1", "dir", "dir2"}, "objects added", set(it))
        check(it["p1"]["parent_id"] == "desktop" and it["p1"]["x"] == 20 and it["p1"]["y"] == 30, "the position is stored", it["p1"])
        check(it["p2"]["parent_id"] == "g1" and "x" not in it["p2"], "an object without a position has no x,y", it["p2"])
        check(it["dir2"]["parent_id"] == "dir", "a container in a container")

        e = err(c, action="item_add", item_id="p1", type="person", name="Copy")
        check(e and e["code"] == "duplicate_item" and e["item_id"] == "p1", "duplicate", e)
        e = err(c, action="item_add", item_id="x1", type="magictype", name="x")
        check(e and e["code"] == "bad_type", "unknown type", e)
        e = err(c, action="item_add", item_id="x2", type="person", name="x", parent_id="missing")
        check(e and e["code"] == "not_found", "parent not found", e)
        e = err(c, action="item_add", item_id="x3", type="person", name="x", parent_id="p1")
        check(e and e["code"] == "not_container", "the parent is not a container", e)
        e = err(c, action="item_add", item_id="", type="person", name="x")
        check(e and e["code"] == "bad_item", "empty identifier", e)
        e = err(c, action="item_remove", item_id="missing")
        check(e and e["code"] == "not_found", "removal: object not found", e)
        e = err(c, action="item_move", item_id="dir", parent_id="dir2")
        check(e and e["code"] == "forbidden", "a container cannot be moved into its own subtree", e)
        check(len(items(c)) == 7, "the errors did not change the state")

        # --- opening ---
        c.send({"action": "debug_open", "item_id": "p1"})
        e = c.expect("item_open")
        check(e and e["item_id"] == "p1", "opening a non-container goes to the module", e)
        c.send({"action": "debug_open", "item_id": "g1"})
        c.send({"action": "debug_open", "item_id": "g1"})
        sc, others = scene(c)
        check(sc["open_containers"] == ["g1"], "a container opens as one window (not two)", sc["open_containers"])
        check(not [o for o in others if o.get("event") == "item_open"], "opening a container does not go to the module")

        # --- drop: an accepted move ---
        c.send({"action": "debug_drop", "item_id": "p1", "target_id": "g1", "x": 40, "y": 50, "copy": False})
        e = c.expect("item_drop")
        check(e and e["item_id"] == "p1" and e["target_id"] == "g1" and e["x"] == 40 and e["y"] == 50 and e["copy"] is False
              and isinstance(e["drop_id"], int), "the item_drop event", e)
        c.send({"action": "item_move", "item_id": "p1", "parent_id": "g1", "x": e["x"], "y": e["y"]})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        it = items(c)
        check(it["p1"]["parent_id"] == "g1" and it["p1"]["x"] == 40, "the move succeeded", it["p1"])

        # --- drop: a rejected one leaves things as they were ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "desktop", "x": 5, "y": 6, "copy": False})
        e = c.expect("item_drop")
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": False})
        check(items(c)["p2"]["parent_id"] == "g1", "a rejected drop changes nothing")

        # --- drop: the same pane (position only) ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "g1", "x": 100, "y": 110, "copy": False})
        e = c.expect("item_drop")
        check(e and e["target_id"] == "g1", "a move within the same pane is also an item_drop", e)
        c.send({"action": "item_move", "item_id": "p2", "x": 100, "y": 110})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        check(items(c)["p2"]["x"] == 100, "the position changed")

        # --- drop: Ctrl copy ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "desktop", "x": 200, "y": 210, "copy": True})
        e = c.expect("item_drop")
        check(e and e["copy"] is True and e["target_id"] == "desktop", "the copy flag is passed on", e)
        c.send({"action": "item_add", "item_id": "p2-copy", "type": "person", "name": "Bob", "parent_id": "desktop", "x": e["x"], "y": e["y"]})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        it = items(c)
        check("p2-copy" in it and "p2" in it and it["p2"]["parent_id"] == "g1", "the copy was made, the original stayed", list(it))

        # --- local rules: the module gets no event ---
        for name, drop in [
            ("type not accepted (product → group)", dict(item_id="k1", target_id="g1")),
            ("person → order", dict(item_id="p1", target_id="t1")),
            ("container into itself", dict(item_id="dir", target_id="dir")),
            ("container into its own subcontainer", dict(item_id="dir", target_id="dir2")),
            ("into a non-container (person → person)", dict(item_id="p2-copy", target_id="p1")),
            ("unknown target", dict(item_id="k1", target_id="missing")),
        ]:
            c.send(dict(action="debug_drop", x=1, y=1, copy=False, **drop))
            sc, others = scene(c)
            check(not [o for o in others if o.get("event") == "item_drop"], "local rule: " + name, others)

        # --- an unanswered and an invalid drop_result do not crash ---
        c.send({"action": "debug_drop", "item_id": "k1", "target_id": "t1", "x": 1, "y": 1, "copy": False})
        c.expect("item_drop")
        c.send({"action": "drop_result", "drop_id": 99999, "accepted": True})   # an unknown identifier
        check(scene(c)[0] is not None, "an unknown drop_id does not crash the host")

        # --- update ---
        c.send({"action": "item_update", "item_id": "t1", "name": "Order 1 (new)", "status": "Products: 0   Total: 0.00 €"})
        it = items(c)
        check(it["t1"]["name"] == "Order 1 (new)" and it["t1"]["status"].startswith("Products"), "the name and the status bar are updated", it["t1"])
        e = err(c, action="item_update", item_id="missing", name="x")
        check(e and e["code"] == "not_found", "update: object not found", e)

        # --- menu requests ---
        c.send({"action": "debug_request_delete", "item_id": "k1"})
        e = c.expect("item_delete_request")
        check(e and e["item_id"] == "k1", "a delete request", e)
        c.send({"action": "debug_request_create", "parent_id": "desktop", "type": "person", "name": "New", "x": 7, "y": 8})
        e = c.expect("item_create_request")
        check(e and e["parent_id"] == "desktop" and e["type"] == "person" and e["name"] == "New" and e["x"] == 7, "a create request", e)

        # --- removal: subtree and windows ---
        c.send({"action": "item_remove", "item_id": "g1"})
        sc, _ = scene(c)
        ids = {i["item_id"] for i in sc["items"]}
        check("g1" not in ids and "p1" not in ids and "p2" not in ids, "removing a container takes its contents", ids)
        check(sc["open_containers"] == [], "the removed container's window closes", sc["open_containers"])

        # --- the module ending removes its objects ---
        c2 = Client(sock_path)
        c2.hello("second")
        define_types(c2)
        c2.send({"action": "item_add", "item_id": "a", "type": "folder", "name": "Others"})
        c2.send({"action": "debug_open", "item_id": "a"})
        sc, _ = scene(c2)
        check(sc["open_containers"] == ["a"], "the other module's container is open")
        c2.sock.close()
        time.sleep(0.4)
        sc, _ = scene(c)
        check(all(i["client_id"] == w["client_id"] for i in sc["items"]), "the ended module's objects go away")
        check(sc["open_containers"] == [], "the ended module's windows close", sc["open_containers"])

        # --- load: 5,000 objects ---
        t0 = time.time()
        for i in range(5000):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "person", "name": f"Person {i}", "parent_id": "dir"})
        sc, _ = scene(c)
        dt = (time.time() - t0) * 1000
        n = sum(1 for i in sc["items"] if i["item_id"].startswith("m"))
        check(n == 5000, "5,000 objects added", n)
        check(dt < 5000, "5,000 objects are added in a reasonable time", f"{dt:.0f} ms")
        print(f"  5,000 objects ({len(sc['items'])} in total) in {dt:.0f} ms")
        c.send({"action": "debug_open", "item_id": "dir"})
        t0 = time.time()
        sc, _ = scene(c)
        print(f"  opening a container with 5,000 icons: {(time.time() - t0) * 1000:.0f} ms")

    return R.summary()


sys.exit(main())
