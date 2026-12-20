#!/usr/bin/env python3
"""Selecting several icons and group dragging (protocol.md chapters 7.4, 7.8): selection, the selection band, Ctrl+A, an item_drop of several
objects, rejection, a delete request for several objects. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_selection.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def sel(c, container="desktop"):
    c.send({"action": "debug_selection", "container_id": container})
    return sorted(c.expect("debug_selection")["selected"])


def do(c, action, container="desktop", **kw):
    c.send(dict(kw, action=action, container_id=container))
    m = c.expect("debug_selection")
    return sorted(m["selected"]) if m else None


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("selection")
        c.send({"action": "define_type", "type": "product", "icon": "subprogram.png", "creatable": True})
        c.send({"action": "define_type", "type": "person", "icon": "user.png", "creatable": True})
        c.send({"action": "define_type", "type": "order", "icon": "group.png", "container": True, "accepts": ["product"], "creatable": True})
        for i, (x, y) in enumerate([(20, 30), (130, 30), (240, 30), (20, 160)], 1):
            c.send({"action": "item_add", "item_id": f"k{i}", "type": "product", "name": f"Product {i}", "x": x, "y": y})
        c.send({"action": "item_add", "item_id": "p1", "type": "person", "name": "Alice", "x": 500, "y": 30})
        c.send({"action": "item_add", "item_id": "t1", "type": "order", "name": "Order", "x": 500, "y": 160})
        time.sleep(0.3)

        # --- selection ---
        check(sel(c) == [], "no selection at first")
        check(do(c, "debug_select", item_ids=["k1", "k2"]) == ["k1", "k2"], "selecting several icons")
        check(do(c, "debug_select", item_ids=["k3"], additive=True) == ["k1", "k2", "k3"], "an additive selection")
        check(do(c, "debug_select", item_ids=["k4"]) == ["k4"], "a new selection replaces the old one")
        check(do(c, "debug_select_rect", x=0, y=0, width=230, height=140) == ["k1", "k2"], "the selection band selects the icons under it")
        check(do(c, "debug_select_rect", x=230, y=0, width=60, height=60, additive=True) == ["k1", "k2", "k3"], "the selection band as additive")
        check(do(c, "debug_pane_key", key="escape") == [], "Esc clears the selection")
        check(len(do(c, "debug_pane_key", key="ctrl+a")) == 6, "Ctrl+A selects all", sel(c))
        do(c, "debug_pane_key", key="escape")

        # --- group drop: one item_drop, all objects with their positions ---
        do(c, "debug_select", item_ids=["k1", "k2", "k3"])
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k1", "target_id": "t1", "x": 300, "y": 200, "copy": False})
        d = c.expect("item_drop")
        check(d and d["item_id"] == "k1" and (d["x"], d["y"]) == (300, 200) and d["target_id"] == "t1" and d["copy"] is False, "item_drop: the primary object and the position", d)
        got = [(i["item_id"], i["x"], i["y"]) for i in d["items"]] if d else []
        check(got == [("k1", 300, 200), ("k2", 410, 200), ("k3", 520, 200)], "items: all selected ones, the relative layout is kept", got)
        check(c.expect("item_drop", 0.4) is None, "one event for the whole set")
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})
        time.sleep(0.2)

        # Ctrl = copy
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k2", "target_id": "t1", "x": 5, "y": 6, "copy": True})
        d = c.expect("item_drop")
        check(d and d["copy"] is True and d["item_id"] == "k2" and [i["item_id"] for i in d["items"]] == ["k2", "k1", "k3"] and (d["items"][1]["x"], d["items"][1]["y"]) == (0, 6),
              "primary first, the copy flag, the positions do not go negative", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # a dragged object that is not in the selection: only it
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k4", "target_id": "t1", "x": 7, "y": 8, "copy": False})
        d = c.expect("item_drop")
        check(d and [i["item_id"] for i in d["items"]] == ["k4"], "an object outside the selection is dragged alone", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- even one unacceptable object rejects the whole drop ---
        do(c, "debug_select", item_ids=["k1", "p1"])
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "k1", "target_id": "t1", "x": 1, "y": 1, "copy": False})
        check(c.expect("item_drop", 0.6) is None, "the target does not accept all: the drop is rejected and the module gets no event")

        # --- a direct drop of several objects (debug_drop items) ---
        c.send({"action": "debug_drop", "target_id": "t1", "copy": False, "items": [{"item_id": "k3", "x": 1, "y": 2}, {"item_id": "k4", "x": 3, "y": 4}]})
        d = c.expect("item_drop")
        check(d and d["item_id"] == "k3" and [(i["item_id"], i["x"], i["y"]) for i in d["items"]] == [("k3", 1, 2), ("k4", 3, 4)], "debug_drop items", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": True})
        c.send({"action": "debug_drop", "item_id": "k1", "target_id": "t1", "x": 9, "y": 9, "copy": False})
        d = c.expect("item_drop")
        check(d and len(d["items"]) == 1 and d["items"][0]["item_id"] == "k1", "even a single drop contains the items list", d)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- removal: one request for the whole selection ---
        do(c, "debug_select", item_ids=["k1", "k2"])
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "delete"})
        e = c.expect("item_delete_request")
        c.expect("debug_selection")
        check(e and e["item_id"] == "k1" and e["items"] == ["k1", "k2"], "Delete: one item_delete_request, all selected ones", e)
        check(c.expect("item_delete_request", 0.4) is None, "no separate requests for each")
        c.send({"action": "debug_request_delete", "item_id": "k3"})
        e = c.expect("item_delete_request")
        check(e and e["items"] == ["k3"], "a single delete request contains the items list", e)

        # --- the selection stays sensible when objects go away ---
        do(c, "debug_select", item_ids=["k1", "k2", "k3"])
        c.send({"action": "item_remove", "item_id": "k2"})
        time.sleep(0.3)
        check(sel(c) == ["k1", "k3"], "a removed object leaves the selection", sel(c))

        # --- the container window's pane ---
        c.send({"action": "item_add", "item_id": "k9", "type": "product", "name": "Inside 1", "parent_id": "t1"})
        c.send({"action": "item_add", "item_id": "k10", "type": "product", "name": "Inside 2", "parent_id": "t1"})
        c.send({"action": "debug_open", "item_id": "t1"})
        time.sleep(0.5)
        check(do(c, "debug_select", container="t1", item_ids=["k9", "k10"]) == ["k10", "k9"], "selection works in the container's window")
        check(sel(c) == ["k1", "k3"], "the panes' selections are separate")
        check(len(do(c, "debug_pane_key", container="t1", key="ctrl+a")) == 2, "Ctrl+A selects only the open pane's icons")
        c.send({"action": "debug_selection", "container_id": "missing"})
        check(c.expect("error")["code"] == "not_found", "unknown pane: not_found")

        # --- a long press = right click (touch screen) ---
        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def mouse(kind, x, y, **kw):
            c.send(dict({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y}, **kw))

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 300}}})
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": []})
        c.expect("debug_selection")
        mouse("press", 40, 40, item_id="k4")
        time.sleep(0.15)
        check(popup()["open"] is False, "no menu before the time limit")
        time.sleep(0.5)
        p = popup()
        check(p["open"] and any("Open" in t for t in p["items"]), "a long press on an icon opens the icon's menu", p)
        check(sel(c) == ["k4"], "a long press selects the icon", sel(c))
        popup(close=True)
        mouse("release", 40, 40, item_id="k4")
        check(sel(c) == ["k4"], "the release after the menu does not change the selection")

        mouse("press", 40, 40, item_id="k3")
        time.sleep(0.1)
        mouse("release", 40, 40, item_id="k3")
        time.sleep(0.5)
        check(popup()["open"] is False and sel(c) == ["k3"], "a short press does not open the menu (an ordinary click)")

        mouse("press", 40, 40, item_id="k3")
        time.sleep(0.1)
        mouse("move", 80, 80, item_id="k3")   # beyond the drag threshold: dragging, no menu
        time.sleep(0.5)
        check(popup()["open"] is False, "moving before the time limit cancels the long press")
        mouse("release", 80, 80, item_id="k3")
        time.sleep(0.3)

        mouse("press", 700, 500)   # an empty spot
        time.sleep(0.8)
        p = popup()
        check(p["open"] and any("New" in t for t in p["items"]), "a long press on an empty spot opens the empty-spot menu", p)
        popup(close=True)
        mouse("release", 700, 500)

        mouse("press", 700, 500)
        time.sleep(0.1)
        mouse("move", 760, 560)   # the selection band starts
        time.sleep(0.5)
        check(popup()["open"] is False, "dragging a selection band cancels the long press")
        mouse("release", 760, 560)

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 0}}})
        mouse("press", 40, 40, item_id="k4")
        time.sleep(1.0)
        check(popup()["open"] is False, "long_press 0 disables the feature")
        mouse("release", 40, 40, item_id="k4")
        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 99999}}})
        e = c.expect("error")
        check(e and e["code"] == "bad_theme", "too long a time is rejected", e)
    return R.summary()


sys.exit(main())
