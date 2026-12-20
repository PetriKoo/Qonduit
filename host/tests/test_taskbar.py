#!/usr/bin/env python3
"""The taskbar and the start menu as QML (protocol 13.6, set_shell_qml): the QML and the data come from the module over the socket, the host does not read
them itself. Checks errors, the clock, the window buttons, opening and choosing in the start menu and the return to the widgets when the connection is lost.

Usage (from the project's root):  python3 host/tests/test_taskbar.py
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def src(name):
    with open(os.path.join(SPEC, "qml", name), encoding="utf-8") as f:
        return f.read()


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 2)
    return m["value"] if m else None


def invoke(c, win, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})


def ui(c):
    c.send({"action": "debug_ui"})
    return c.expect("debug_ui")["taskbar"]


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def err_of(c, msg):
    c.send(msg)
    return c.expect("error", 1)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("bar")
        check(ui(c)["qml"] is False, "without the module's QML the widgets are used")
        c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "width"})
        check(c.expect("error", 1)["code"] == "not_found", "there is no QML bar before it is sent")

        # --- errors ---
        check(err_of(c, {"action": "set_shell_qml", "target": "button", "source": "x"})["code"] == "bad_qml", "an unknown target is rejected")
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "data": {"a": 1}})["code"] == "bad_qml", "data without QML is rejected")
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "source": "import Qt.labs.platform\nItem { }"})["code"] == "bad_qml",
              "a forbidden import is rejected")
        check(ui(c)["qml"] is False, "a rejected QML changes nothing")

        # --- the taskbar ---
        data = {"locale": "en", "timeFormat": "HH:mm", "dateFormat": "yyyy-MM-dd"}
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": data}) is None, "taskbar.qml is accepted")
        check(wait(lambda: ui(c)["qml"]), "the bar is QML")
        t = ui(c)
        check(t["start"] == "Start" and t["height"] == 48, "the start text and the height", t)
        check(wait(lambda: re.fullmatch(r"\d\d:\d\d \d{4}-\d\d-\d\d", ui(c)["clock"])), "the clock comes from the module's formats", ui(c)["clock"])

        c.send({"action": "create_window", "window_id": "w1", "title": "Test", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") == "Test"), "the window shows in the taskbar")
        check(qget(c, "@taskbar", "task:0", "active") is True, "a new window is active")
        invoke(c, "@taskbar", "task:0")
        check(wait(lambda: qget(c, "@taskbar", "task:0", "active") is False), "the button minimizes the active window")
        invoke(c, "@taskbar", "task:0")
        check(wait(lambda: qget(c, "@taskbar", "task:0", "active") is True), "the button restores the window")
        c.send({"action": "set_title", "window_id": "w1", "title": "New"})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") == "New"), "a title change is updated")
        c.send({"action": "close_window", "window_id": "w1"})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") is None), "a closed window goes away")

        # --- the start menu ---
        check(err_of(c, {"action": "set_shell_qml", "target": "startmenu", "source": src("startmenu.qml")}) is None, "startmenu.qml is accepted")
        check(err_of(c, {"action": "set_start_menu", "items": [
            {"type": "header", "label": "Hello"}, {"type": "item", "id": "a", "label": "Alpha"}, {"type": "separator"},
            {"type": "submenu", "label": "Below", "items": [{"type": "item", "id": "b", "label": "Beta"}, {"type": "item", "id": "g", "label": "Grey", "enabled": False}]},
            {"type": "item", "action": "shutdown", "label": "Shut down"}]}) is None, "the menu is set")
        invoke(c, "@taskbar", "start")
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "the menu opens as QML")
        check(qget(c, "@startmenu", "", "width") == 320, "the menu's width")
        invoke(c, "@taskbar", "start")
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "the Start button closes an open menu")
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        invoke(c, "@startmenu", "item:0")
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "a", "the choice comes to the module", e)
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "choosing closes the menu")
        # a submenu opens in place
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        invoke(c, "@startmenu", "sub:/3")
        check(wait(lambda: qget(c, "@startmenu", "item:1", "enabled") is True), "the submenu expands")
        check(qget(c, "@startmenu", "item:2", "enabled") is False, "a greyed entry is disabled")
        invoke(c, "@startmenu", "item:1")
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "b", "a submenu entry comes to the module", e)
        # search: typing filters all entries (submenus too), Enter chooses, Esc clears the search
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "bet", "replace": False})
        check(wait(lambda: qget(c, "@startmenu", "item:1", "enabled") is True and qget(c, "@startmenu", "item:0", "enabled") is None), "the search shows only the matching entries (Beta from the submenu)")
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "Backspace restores the whole menu")
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "alpha", "replace": False})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "return"})
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "a", "Enter chooses the search's first result", e)
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "xyz", "replace": False})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "Esc clears the search and does not close the menu")
        # Esc closes
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "Esc closes the menu")

        # --- when the connection is lost the widgets come back ---
        c.sock.close()
        d = Client(sock)
        d.hello("second")
        check(wait(lambda: ui(d)["qml"] is False), "when the module ends the bar returns to the widgets")
        t = ui(d)
        check(t["start"] == "Start" and t["start_visible"] and t["windows_visible"], "the widget bar works", t)

    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
