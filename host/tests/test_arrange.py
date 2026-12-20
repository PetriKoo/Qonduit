#!/usr/bin/env python3
"""Arranging icons (item_arrange) and the icon size change request (icon_zoom, Ctrl+wheel): the given order, automatic layout (fixed positions removed), errors,
only the module's own objects, the zoom event for modules. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_arrange.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene", 2)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("order")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "k", "container": True, "icon": "group.png"})
        for i, name in enumerate(["Cc", "Aa", "Bb", "Dd"]):
            c.send({"action": "item_add", "item_id": name, "type": "t", "name": name, "x": 20 + 100 * i, "y": 300})
        c.send({"action": "item_add", "item_id": "K", "type": "k", "name": "K", "x": 20, "y": 20})
        for n in ["z", "y", "x"]:
            c.send({"action": "item_add", "item_id": n, "type": "t", "name": n, "parent_id": "K"})
        time.sleep(0.4)
        check(scene(c)["order"]["desktop"] == ["Cc", "Aa", "Bb", "Dd", "K"], "the initial order is the order of addition", scene(c)["order"])

        c.send({"action": "item_arrange", "ids": ["Aa", "Bb", "Cc"]})
        time.sleep(0.2)
        o = scene(c)["order"]["desktop"]
        check(o == ["Dd", "K", "Aa", "Bb", "Cc"], "the given ones move to the end in the given order, the rest stay ahead", o)
        it = {i["item_id"]: i for i in scene(c)["items"]}
        check("x" in it["Aa"] and it["Aa"]["x"] == 120, "without the auto choice fixed positions stay", it["Aa"])

        c.send({"action": "item_arrange", "ids": ["Cc", "Bb", "Aa", "Dd", "K"], "auto": True})
        time.sleep(0.2)
        s = scene(c)
        check(s["order"]["desktop"] == ["Cc", "Bb", "Aa", "Dd", "K"], "all in order", s["order"]["desktop"])
        it = {i["item_id"]: i for i in s["items"]}
        check(all("x" not in it[n] for n in ["Cc", "Bb", "Aa", "Dd", "K"]), "auto: fixed positions are removed (automatic layout)", it["Aa"])

        # inside a container
        c.send({"action": "item_arrange", "parent_id": "K", "ids": ["x", "y", "z"], "auto": True})
        time.sleep(0.2)
        check(scene(c)["order"]["K"] == ["x", "y", "z"], "the container's children are ordered", scene(c)["order"].get("K"))

        # errors
        def err(**m):
            c.send(dict({"action": "item_arrange"}, **m))
            return c.expect("error", 1)
        e = err(ids=["missing"])
        check(e and e["code"] == "not_found", "an unknown object is rejected", e)
        e = err(ids=["x"])
        check(e and e["code"] == "bad_request", "an object in another container is rejected", e)
        e = err(ids="Aa")
        check(e and e["code"] == "bad_request", "ids must be a list", e)
        e = err(ids=["Aa"], parent_id="missing")
        check(e and e["code"] in ("not_found", "bad_parent"), "an unknown container is rejected", e)

        # another module's objects do not belong to this one
        d = Client(sock)
        d.hello("second")
        d.send({"action": "define_type", "type": "u"})
        d.send({"action": "item_add", "item_id": "Ö", "type": "u", "name": "Ö"})
        time.sleep(0.2)
        c.send({"action": "item_arrange", "ids": ["Ö"]})
        check(c.expect("error", 1)["code"] == "not_found", "another module's object cannot be arranged")

        # Ctrl+wheel: icon_zoom for all modules that have types; an ordinary wheel does not
        c.send({"action": "debug_wheel", "delta": 120, "ctrl": True})
        z = c.expect("icon_zoom", 2)
        check(z and z["direction"] == 1, "Ctrl+wheel up: icon_zoom +1", z)
        check(d.expect("icon_zoom", 2) is not None, "the other module gets it too")
        c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
        check(c.expect("icon_zoom", 2)["direction"] == -1, "Ctrl+wheel down: icon_zoom −1")
        c.send({"action": "debug_wheel", "delta": 120})
        check(c.expect("icon_zoom", 0.6) is None, "an ordinary wheel does not send a zoom")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
