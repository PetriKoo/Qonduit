#!/usr/bin/env python3
"""Keyboard navigation in the icon pane: arrows (Shift extends the selection), Home/End, typing selects by the start of the name, the target is scrolled into view.
Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_keynav.py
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
        c.hello("arrows")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png"})
        for i in range(9):   # a 3x3 grid at fixed positions, ordered row by row
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "t", "name": f"N{i}", "x": 20 + 100 * (i % 3), "y": 20 + 100 * (i // 3)})
        time.sleep(0.4)
        c.send({"action": "debug_select", "item_ids": ["a0"]})
        c.expect("debug_selection")
        check(key(c, "right") == ["a1"], "right moves to the next one")
        check(key(c, "left") == ["a0"], "left moves to the previous one")
        check(key(c, "down") == ["a3"], "down moves to the next row in the same column")
        check(key(c, "down") == ["a6"], "down continues")
        check(key(c, "down") == ["a6"], "on the bottom row down does not move")
        check(key(c, "up") == ["a3"], "up moves a row up")
        check(key(c, "end") == ["a8"], "End selects the last one")
        check(key(c, "home") == ["a0"], "Home selects the first one")
        check(key(c, "left") == ["a0"], "left from the first one does not move")
        check(key(c, "shift+right") == ["a0", "a1"] and key(c, "shift+right") == ["a0", "a1", "a2"], "Shift+right extends the selection")
        check(key(c, "shift+down") == ["a0", "a1", "a2", "a3", "a4", "a5"], "Shift+down extends the focus to the row (a range from the anchor)")
        check(key(c, "shift+left") == ["a0", "a1", "a2", "a3", "a4"], "Shift+left shrinks")
        check(key(c, "down") == ["a7"], "a plain arrow collapses the selection from the focus (a4 → a7)")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, "down") == ["a0"], "without a selection down selects the first one")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, "left") == ["a8"], "without a selection left selects the last one")

        # typing
        for i in range(4):
            c.send({"action": "item_remove", "item_id": f"a{i}"})
        for n, name in enumerate(["Apple", "Banana", "Mango", "Cherry"]):
            c.send({"action": "item_add", "item_id": f"f{n}", "type": "t", "name": name})
        time.sleep(0.4)
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(key(c, text="b") == ["f1"], "typing b selects Banana")
        time.sleep(0.9)
        check(key(c, text="ma") == ["f2"], "a longer prefix (ma) selects Mango")
        time.sleep(0.9)
        check(key(c, text="C") == ["f3"], "upper and lower case do not differ")
        time.sleep(0.9)
        check(key(c, text="x") == ["f3"], "no match: the selection does not change")

        # scrolling
        for i in range(300):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "t", "name": f"Bulk {i:03d}"})
        time.sleep(1)
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        key(c, "end")
        c.send({"action": "debug_pane_info"})
        info = c.expect("debug_pane_info", 2)
        check(info and info["scroll_y"] > 0, "End scrolls the last icon into view", info)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
