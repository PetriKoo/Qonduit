#!/usr/bin/env python3
"""Desktops on several displays (protocol 7.15): the monitors event, choosing the primary display (the taskbar and the windows' work area move), a display's own desktop container
(set_monitor_desktop, a hidden container object) and errors. The displays are given with the --monitors option (one Xephyr screen split into two "displays"). On a Xephyr display.

Usage (from the project's root):  python3 host/tests/test_desktops.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Results
from test_wm import Session, wait_for

R = Results()
check = R.check


def pixel(s, x, y):
    out = s.x("import", "-window", "root", "-crop", "1x1+%d+%d" % (x, y), "txt:-")
    m = __import__("re").search(r"\((\d+),\s*(\d+),\s*(\d+)", out)
    return tuple(int(g) for g in m.groups()) if m else None


def splash_test():
    """During the splash screen the other displays are covered with black, and the cover goes away when the splash ends (otherwise the desktop would stay black)."""
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"], splash=True)
    try:
        time.sleep(0.6)
        check(wait_for(lambda: (pixel(s, 960, 400) or (1, 1, 1)) == (0, 0, 0), 3), "during the splash screen the second display is black", pixel(s, 960, 400))
        s.x("xdotool", "mousemove", "300", "300", "click", "1")   # a click skips the splash screen
        check(wait_for(lambda: (pixel(s, 960, 400) or (0, 0, 0)) != (0, 0, 0), 5), "after the splash the cover goes away and the second display's desktop shows", pixel(s, 960, 400))
        check(wait_for(lambda: (pixel(s, 300, 400) or (0, 0, 0)) != (0, 0, 0), 2), "the primary display's desktop shows")
    finally:
        s.close()


def main():
    missing = [t for t in ["Xephyr"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    try:
        c = s.c

        def err_of(msg):
            c.send(msg)
            c.send({"action": "debug_ui"})
            e = None
            while True:
                m = c.recv(2)
                if m is None or m.get("event") == "debug_ui":
                    return e
                if m.get("event") == "error":
                    e = m.get("code")

        # --- the monitors event (subscription subscribe_monitors) ---
        c.send({"action": "subscribe_monitors"})
        mon = c.expect("monitors", 2)
        check(mon is not None and [m["name"] for m in mon["monitors"]] == ["M1", "M2"] and mon["primary"] == "M1", "the monitors event: M1 and M2, primary display M1", mon)
        check(mon and mon["monitors"][1]["x"] == 640 and mon["monitors"][1]["width"] == 640 and mon["monitors"][1]["primary"] is False, "the display's dimensions and position")

        # --- the windows' work area is the primary display without the taskbar ---
        c.send({"action": "wm_subscribe"})
        area = c.expect("wm_area", 2)
        check(area is not None and area["x"] == 0 and area["width"] == 640 and area["height"] == 752, "wm_area = the primary display's work area (without the taskbar)", area)

        # --- dialogs are centered on the primary display, not in the middle of all displays ---
        import re
        with open(os.path.join(SPEC, "qml", "dialog.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "dialog", "source": f.read()})
        c.send({"action": "message_box", "message_id": "m1", "title": "T", "text": "Hei", "kind": "info", "buttons": ["ok"]})

        def dialog_geometry():
            out = s.x("xwininfo", "-root", "-tree")
            for line in out.splitlines():
                m = re.search(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)\s+\+", line)
                if m and (int(m.group(1)), int(m.group(2))) != (1280, 800) and int(m.group(1)) > 300:
                    return tuple(int(g) for g in m.groups())
            return None
        g = wait_for(dialog_geometry, 5)
        check(g is not None and g[2] + g[0] // 2 == 320, "the dialog is in the middle of the primary display (0..640)", g)
        c.send({"action": "debug_qml_invoke", "window_id": "@dialog", "object": "btn:ok", "method": "click", "target_id": "ui"})

        # --- permissions ---
        check(err_of({"action": "set_primary_monitor", "name": "M2"}) == "not_allowed", "without object types changing the primary display is not allowed")

        # --- a display's own desktop ---
        c.send({"action": "define_type", "type": "folder", "container": True, "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "file", "icon": "subprogram.png"})
        c.send({"action": "item_add", "item_id": "p1", "type": "file", "name": "Main", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "d2", "type": "folder", "name": "Second desktop", "hidden": True})
        c.send({"action": "item_add", "item_id": "s1", "type": "file", "name": "On second 1", "parent_id": "d2", "x": 30, "y": 30})
        c.send({"action": "item_add", "item_id": "s2", "type": "file", "name": "On second 2", "parent_id": "d2", "x": 130, "y": 30})
        time.sleep(0.3)

        def pane(cid=None):
            msg = {"action": "debug_pane_info"}
            if cid:
                msg["container_id"] = cid
            c.send(msg)
            return c.expect("debug_pane_info", 2)

        check(pane()["total"] == 1, "a hidden container does not show in the primary display's pane", pane())
        c.send({"action": "debug_pane_info", "container_id": "d2"})
        e = c.expect("error", 1)
        check(e is not None, "before the set_monitor_desktop command the container has no pane")
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "d2"}) is None, "set_monitor_desktop is accepted")
        p = pane("d2")
        check(p is not None and p["total"] == 2 and p["view_width"] == 640 and p["view_height"] == 800, "the display's desktop shows the container's contents at the size of the whole display", p)
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "p1"}) == "not_found", "a non-container is rejected")
        check(err_of({"action": "set_monitor_desktop", "monitor": "M2", "container_id": "missing"}) == "not_found", "an unknown container is rejected")

        # --- changing the primary display ---
        check(err_of({"action": "set_primary_monitor", "name": "M9"}) == "not_found", "an unknown display is rejected")
        c.send({"action": "set_primary_monitor", "name": "M2"})
        mon = c.expect("monitors", 2)
        check(mon is not None and mon["primary"] == "M2", "changing the primary display is reported", mon)
        area = c.expect("wm_area", 2)
        check(area is not None and area["x"] == 640 and area["width"] == 640 and area["height"] == 752, "the windows' work area moves to the new primary display", area)
        # now M1 is secondary: it can get its own desktop
        c.send({"action": "item_add", "item_id": "d1", "type": "folder", "name": "First desktop", "hidden": True})
        c.send({"action": "item_add", "item_id": "t1", "type": "file", "name": "On the left", "parent_id": "d1", "x": 10, "y": 10})
        time.sleep(0.2)
        check(err_of({"action": "set_monitor_desktop", "monitor": "M1", "container_id": "d1"}) is None, "the former primary display can get a desktop")
        p = pane("d1")
        check(p is not None and p["total"] == 1 and p["view_height"] == 800, "and it is as tall as the whole display", p)
        # removal
        check(err_of({"action": "set_monitor_desktop", "monitor": "M1", "container_id": ""}) is None, "an empty container removes the display's desktop")
        c.send({"action": "debug_pane_info", "container_id": "d1"})
        check(c.expect("error", 1) is not None, "the pane went away")
        # removing the container empties the display's desktop
        c.send({"action": "item_remove", "item_id": "d2"})
        time.sleep(0.3)
        c.send({"action": "debug_pane_info", "container_id": "d2"})
        check(c.expect("error", 1) is not None, "removing the container removes the display's pane")
    finally:
        s.close()
    splash_test()
    return R.summary()


sys.exit(main())
