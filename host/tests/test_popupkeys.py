#!/usr/bin/env python3
"""QML popups with real X11 input (xdotool): the Start menu closes on an outside click, the arrow keys move
the selection, typing searches the menu and Esc clears the search before closing. The host is the window manager itself, so Qt does not give the popup
key focus; PopupGuard passes the keys to the QML (host.keyPressed). On a Xephyr display.

Usage (from the project's root):  python3 host/tests/test_popupkeys.py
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


def src(name):
    with open(os.path.join(SPEC, "qml", name), encoding="utf-8") as f:
        return f.read()


def main():
    missing = [t for t in ["Xephyr", "xdotool"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        c = s.c

        def q(prop, win="@startmenu"):
            c.send({"action": "debug_qml", "window_id": win, "object": "", "property": prop})
            m = c.expect("debug_qml", 2)
            return m.get("value") if m else None

        c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": {"locale": "en", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
        c.send({"action": "set_shell_qml", "target": "startmenu", "source": src("startmenu.qml")})
        c.send({"action": "set_start_menu", "items": [
            {"type": "item", "id": "a", "label": "Alpha"}, {"type": "item", "id": "b", "label": "Beta"},
            {"type": "submenu", "label": "Group", "items": [{"type": "item", "id": "g", "label": "Gamma"}]}]})
        time.sleep(0.5)

        def open_menu():
            c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "start", "method": "click"})
            return wait_for(lambda: q("current") is not None)

        check(open_menu(), "the menu opens")
        s.x("xdotool", "mousemove", "800", "400")
        time.sleep(0.2)
        s.x("xdotool", "click", "1")
        check(wait_for(lambda: q("current") is None), "an outside click closes the menu")

        check(open_menu(), "the menu opens again")
        s.x("xdotool", "key", "Down")
        check(wait_for(lambda: q("current") == 1), "arrow down moves the selection (a real X11 key)", q("current"))
        s.x("xdotool", "type", "gam")
        check(wait_for(lambda: q("query") == "gam"), "typing sets the search", q("query"))
        s.x("xdotool", "key", "BackSpace")
        check(wait_for(lambda: q("query") == "ga"), "Backspace removes a character", q("query"))
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("query") == ""), "Esc clears the search", q("query"))
        check(q("current") is not None, "the menu stayed open")
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("current") is None), "a second Esc closes the menu")

        check(open_menu(), "the menu opens a third time")
        s.x("xdotool", "type", "beta")
        wait_for(lambda: q("query") == "beta")
        s.x("xdotool", "key", "Return")
        e = c.expect("menu_action", 3)
        check(e and e["id"] == "b", "Enter chooses the search result and sends the action", e)

        # a context menu with a right click: all rows show (the window's height follows the content) and the arrow moves the selection
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
        c.send({"action": "set_shell_qml", "target": "iconpane", "source": src("iconpane.qml")})
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png", "menu": [
            {"type": "item", "id": "open", "label": "Open"}, {"type": "item", "id": "x", "label": "Second"}, {"type": "separator"},
            {"type": "item", "id": "y", "label": "Third"}, {"type": "item", "id": "z", "label": "Fourth"}]})
        c.send({"action": "item_add", "item_id": "a", "type": "t", "name": "Start", "x": 20, "y": 20})
        time.sleep(0.8)
        s.x("xdotool", "mousemove", "50", "45")
        time.sleep(0.3)
        s.x("xdotool", "click", "3")
        check(wait_for(lambda: (q("height", "@contextmenu") or 0) > 120), "the context menu's height contains all rows", q("height", "@contextmenu"))
        s.x("xdotool", "key", "Down")
        check(wait_for(lambda: q("current", "@contextmenu") == 1), "arrow down moves the context menu's selection", q("current", "@contextmenu"))
        s.x("xdotool", "key", "Escape")
        check(wait_for(lambda: q("current", "@contextmenu") is None), "Esc closes the context menu")
    finally:
        s.close()
    return R.summary()


sys.exit(main())
