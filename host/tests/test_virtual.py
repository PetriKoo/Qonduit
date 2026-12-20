#!/usr/bin/env python3
"""Virtualized icons for thousands of objects (protocol.md chapter 7.12): only the visible icons are widgets, the pane scrolls,
large additions and removals are fast and selection, the band and group drops work while scrolled. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_virtual.py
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
        c.hello("virtual")
        c.send({"action": "define_type", "type": "product", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "folder", "container": True})
        c.send({"action": "item_add", "item_id": "folder", "type": "folder", "name": "Folder", "x": 1000, "y": 5})
        time.sleep(0.2)

        # --- a large addition ---
        t0 = time.time()
        bulk(c, [{"action": "item_add", "item_id": f"i{n}", "type": "product", "name": f"Product {n}"} for n in range(N)])
        i = wait_total(c, N + 1)
        dt = time.time() - t0
        print(f"  {N} objects added and laid out in {dt:.1f} s")
        check(i and i["total"] == N + 1, f"{N} objects on the desktop", i)
        check(dt < 20, "a large addition is reasonably fast", f"{dt:.1f} s")
        check(i["visible_icons"] < 400, "only the visible icons are widgets", i)
        check(i["content_height"] > 100 * 98, "the content's height grows with the objects (scrolling)", i)

        # --- scrolling ---
        mid = i["content_height"] // 2
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": mid})
        j = c.expect("debug_pane_info")
        check(abs(j["scroll_y"] - mid) < 5 and j["visible_icons"] < 400, "scrolling to the middle: the icons are recycled", j)
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": 10 ** 9})
        j = c.expect("debug_pane_info")
        check(j["scroll_y"] == j["content_height"] - j["view_height"], "scrolling to the end is limited to the end of the content", j)
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": -5})
        check(c.expect("debug_pane_info")["scroll_y"] == 0, "scrolling to the start")

        # --- an object deep down is usable (scrolled into view) ---
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": [f"i{N - 1}", "i0"]})
        sel = c.expect("debug_selection")["selected"]
        check(sorted(sel) == sorted([f"i{N - 1}", "i0"]), "selection works for invisible objects")
        c.send({"action": "debug_rename_edit", "item_id": f"i{N - 7}", "text": "Deep", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == f"i{N - 7}" and r["name"] == "Deep", "renaming scrolls the object into view and works", r)
        j = info(c)
        check(j["scroll_y"] > j["content_height"] // 2 and j["visible_icons"] < 400, "scrolling followed the object", j)

        # --- Ctrl+A and the band ---
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "ctrl+a"})
        check(len(c.expect("debug_selection", 20)["selected"]) == N + 1, "Ctrl+A selects all objects (the invisible ones too)")
        c.send({"action": "debug_pane_key", "container_id": "desktop", "key": "escape"})
        c.expect("debug_selection")
        c.send({"action": "debug_scroll", "container_id": "desktop", "y": 20000})
        c.expect("debug_pane_info")
        c.send({"action": "debug_select_rect", "container_id": "desktop", "x": 0, "y": 0, "width": 500, "height": 200})
        picked = c.expect("debug_selection")["selected"]
        nums = sorted(int(x[1:]) for x in picked if x.startswith("i"))
        check(0 < len(picked) < 100 and nums[0] > 100, "the selection band in a scrolled pane hits the scrolled spot", (len(picked), nums[:3]))

        # --- a group drop of thousands ---
        ids = [f"i{n}" for n in range(3000, 5000)]
        c.send({"action": "debug_select", "container_id": "desktop", "item_ids": ids})
        c.expect("debug_selection")
        c.send({"action": "debug_drop_selection", "container_id": "desktop", "item_id": "i3000", "target_id": "folder", "x": 10, "y": 10, "copy": False})
        d = c.expect("item_drop", 20)
        check(d and len(d["items"]) == 2000 and d["items"][0]["item_id"] == "i3000", "a group drop of 2000 objects as one event", len(d["items"]) if d else None)
        c.send({"action": "drop_result", "drop_id": d["drop_id"], "accepted": False})

        # --- removal one by one ---
        t0 = time.time()
        bulk(c, [{"action": "item_remove", "item_id": f"i{n}"} for n in range(20000)])
        i = wait_total(c, N + 1 - 20000)
        dt = time.time() - t0
        print(f"  20000 objects removed in {dt:.1f} s")
        check(i and i["total"] == N + 1 - 20000, "20,000 removals", i)
        check(dt < 20, "the removals are fast (not O(n²))", f"{dt:.1f} s")

        # --- the container's window and moving ---
        for n in range(30000, 30500):
            c.send({"action": "item_move", "item_id": f"i{n}", "parent_id": "folder"})
        time.sleep(1)
        c.send({"action": "debug_open", "item_id": "folder"})
        time.sleep(0.5)
        k = wait_total(c, 500, "folder")
        check(k and k["total"] == 500 and k["visible_icons"] <= 500, "the container's window shows the moved objects", k)
        check(wait_total(c, N + 1 - 20000 - 500)["total"] == N + 1 - 20000 - 500, "the moved objects left the desktop")

        # --- when the module ends everything is cleaned up ---
        t0 = time.time()
        b = Client(sock_path)
        b.hello("loader")
        b.send({"action": "define_type", "type": "t", "icon": "user.png"})
        bulk(b, [{"action": "item_add", "item_id": f"x{n}", "type": "t", "name": f"x{n}"} for n in range(30000)])
        wait_total(c, N + 1 - 20000 - 500 + 30000)
        b.sock.close()
        i = wait_total(c, N + 1 - 20000 - 500, timeout=30)
        dt = time.time() - t0
        print(f"  a module of 30000 objects was added and cleaned up in {dt:.1f} s")
        check(i and i["total"] == N + 1 - 20000 - 500, "when the module ends all its objects go away fast", i)
        c.send({"action": "debug_state"})
        check(c.expect("debug_state", 5) is not None, "the host still answers")
    return R.summary()


sys.exit(main())
