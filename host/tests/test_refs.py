#!/usr/bin/env python3
"""Additions of protocol 2.11: icon references (theme: and path:), an icon's own tooltip, container_open, files dropped on the desktop background
(desktop_options, background_files_dropped) and menu entry icons. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_refs.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene", 2)


def item(c, item_id):
    return next((i for i in scene(c)["items"] if i["item_id"] == item_id), None)


def errors_after(c, msg):
    """Sends a message and returns a possible error code (synchronizes with debug_scene)."""
    c.send(msg)
    c.send({"action": "debug_scene"})
    err = None
    while True:
        m = c.recv(2)
        if m is None or m.get("event") == "debug_scene":
            return err
        if m.get("event") == "error":
            err = m.get("code")


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("refs")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png", "container": True, "accepts_files": True})
        png = os.path.join(SPEC, "icons", "user.png")

        # --- icon references ---
        check(errors_after(c, {"action": "item_add", "item_id": "p", "type": "t", "name": "Path", "icon": "path:" + png, "x": 10, "y": 10}) is None, "a path: reference is accepted")
        check(item(c, "p")["icon_source"] == "path", "a path: icon is loaded from the file", item(c, "p"))
        check(errors_after(c, {"action": "item_add", "item_id": "q", "type": "t", "name": "Missing", "icon": "path:/does/not/exist.png", "x": 120, "y": 10}) is None, "a missing file is not an error")
        check(item(c, "q")["icon_source"] != "path", "a missing file's icon is replaced", item(c, "q"))
        check(errors_after(c, {"action": "item_add", "item_id": "r", "type": "t", "name": "Relative", "icon": "path:relative.png"}) is not None, "a relative path: is rejected")
        check(errors_after(c, {"action": "item_add", "item_id": "s", "type": "t", "name": "Bad", "icon": "theme:../x"}) is not None, "an invalid theme: name is rejected")
        check(errors_after(c, {"action": "item_add", "item_id": "u", "type": "t", "name": "Theme", "icon": "theme:folder", "x": 230, "y": 10}) is None, "a theme: reference is accepted")
        check(item(c, "u")["icon_source"] in ("theme", "placeholder", "file"), "a theme: icon has a source", item(c, "u"))
        check(errors_after(c, {"action": "item_update", "item_id": "u", "icon": "path:" + png}) is None and item(c, "u")["icon_source"] == "path", "item_update switches to a reference")

        # --- tooltip ---
        with open(os.path.join(SPEC, "qml", "tooltip.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "tooltip", "source": f.read()})
        check(errors_after(c, {"action": "item_add", "item_id": "v", "type": "t", "name": "With tooltip", "tooltip": "Own tooltip\nline 2", "x": 340, "y": 10}) is None, "item_add tooltip")
        c.send({"action": "debug_tooltip", "item_id": "v"})
        txt = None
        for _ in range(20):
            c.send({"action": "debug_qml", "window_id": "@tooltip", "object": "label", "property": "text"})
            m = c.expect("debug_qml", 1)
            txt = m.get("value") if m else None
            if txt:
                break
            time.sleep(0.1)
        check(txt is not None and "Own tooltip" in txt and "line 2" in txt, "the icon's own tooltip shows", txt)
        c.send({"action": "debug_tooltip", "hide": True})
        check(errors_after(c, {"action": "item_update", "item_id": "v", "tooltip": "New"}) is None, "item_update tooltip")

        # --- container_open ---
        c.send({"action": "debug_open", "item_id": "v"})
        e = c.expect("container_open", 2)
        check(e and e["item_id"] == "v", "opening a container sends container_open", e)

        # --- files dropped on the background ---
        f1 = os.path.join(run, "drop.txt")
        with open(f1, "w") as f:
            f.write("x")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("debug_file_drop", 2)
        check(e and e["accepted"] is False, "without the desktop_options choice the desktop background does not accept files", e)
        check(c.expect("background_files_dropped", 0.3) is None, "no event is sent")
        check(errors_after(c, {"action": "desktop_options", "accepts_files": True}) is None, "desktop_options is accepted")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("background_files_dropped", 2)
        check(e and e["container_id"] == "desktop" and e["files"] == [f1], "a drop on the desktop background sends background_files_dropped", e)
        c.send({"action": "debug_open", "item_id": "v"})
        time.sleep(0.4)
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "v"})
        e = c.expect("background_files_dropped", 2)
        check(e and e["container_id"] == "v", "a drop on a container window's background (an accepts_files type)", e)
        check(errors_after(c, {"action": "desktop_options", "accepts_files": False}) is None, "the choice can be removed")
        c.send({"action": "debug_drop_files", "item_id": "v", "files": [f1], "background": True, "container_id": "desktop"})
        e = c.expect("debug_file_drop", 2)
        check(e and e["accepted"] is False, "a removed choice prevents the drop", e)

        # --- menu icons ---
        entries = [{"type": "submenu", "label": "Group", "icon": "theme:applications-office", "items": [{"type": "item", "id": "x", "label": "X", "icon": "path:" + png}]},
                   {"type": "item", "id": "y", "label": "Y", "icon": "theme:folder"}]
        check(errors_after(c, {"action": "set_start_menu", "items": entries}) is None, "menu entries' icon is accepted")
        c.send({"action": "debug_start_menu"})
        m = c.expect("debug_menu", 2)
        check(m and m["items"][0].get("icon") == "theme:applications-office" and m["items"][0]["items"][0].get("icon") == "path:" + png, "the icon stays in the menu", m)
        bad = [{"type": "item", "id": "z", "label": "Z", "icon": "image.png"}]
        check(errors_after(c, {"action": "set_start_menu", "items": bad}) is not None, "an invalid menu icon is rejected")
    return R.summary()


sys.exit(main())
