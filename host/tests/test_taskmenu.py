#!/usr/bin/env python3
"""The taskbar's window menu (protocol 14): a right click on a window button. The host's minimal menu without a subscriber, task_menu_subscribe ->
task_menu_request, popup_menu -> menu_action, task_command (minimize, restore, maximize, snap, close), errors and the QML bar's right click.
Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_taskmenu.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def src(name):
    with open(os.path.join(SPEC, "qml", name), encoding="utf-8") as f:
        return f.read()


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("tasks")

        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def pick(i):
            c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:%d" % i, "method": "click"})

        def right(row=0):
            c.send({"action": "debug_task_menu", "row": row})

        def request():
            right()
            return c.expect("task_menu_request", 3)

        def err(msg):
            c.send(msg)
            return c.expect("error", 1)

        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
        check(c.expect("error", 0.5) is None, "contextmenu.qml is accepted")
        c.send({"action": "create_window", "window_id": "w1", "title": "Test", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.5)

        # --- without a subscriber: the host's minimal menu ---
        right()
        check(wait(lambda: popup()["open"]), "a right click opens the menu (fallback bar)")
        check(popup()["items"] == ["Minimize", "Maximize", "Always on top", "Close"], "the minimal menu's rows", popup())
        pick(1)   # Maximize
        check(wait(lambda: popup()["open"] is False), "choosing closes the menu")
        check(err({"action": "debug_task_menu", "row": 5})["code"] == "not_found", "no such row -> not_found")

        # --- subscription: the module gets the request ---
        c.send({"action": "task_menu_subscribe"})
        e = request()
        check(e is not None, "task_menu_request arrives at the subscriber")
        if e is None:
            return R.summary()
        check(e["title"] == "Test" and e["owner"] == "module" and e["maximized"] is True and e["minimized"] is False,
              "the request's data (the module's maximized window)", e)
        check("xid" not in e and isinstance(e["task_id"], int) and "x" in e and "y" in e, "the module's window has no xid", e)
        tid = e["task_id"]
        check(popup()["open"] is False, "while there is a subscriber the host does not open its own menu")

        # --- popup_menu and menu_action ---
        items = [{"type": "item", "id": "a", "label": "Alpha"}, {"type": "separator"},
                 {"type": "submenu", "label": "Move", "items": [{"type": "item", "id": "snap_left", "label": "Left"}]},
                 {"type": "item", "id": "g", "label": "Grey", "enabled": False}]
        check(err({"action": "popup_menu", "menu": "task", "ref": tid, "items": items}) is None, "popup_menu is accepted")
        check(wait(lambda: popup()["open"]), "the menu opens")
        check(popup()["items"] == ["Alpha", "Move", "Grey"], "the module's rows", popup())
        pick(0)
        a = c.expect("menu_action", 2)
        check(a and a["menu"] == "task" and a["ref"] == tid and a["id"] == "a", "the choice comes to the module", a)
        check(wait(lambda: popup()["open"] is False), "choosing closes the menu")

        # --- task_command ---
        def state(key):
            e = request()
            return e[key] if e else None

        c.send({"action": "task_command", "task_id": tid, "command": "minimize"})
        check(wait(lambda: state("minimized") is True), "minimize minimizes")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("minimized") is False), "restore restores")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("maximized") is False), "restore undoes maximizing")
        c.send({"action": "task_command", "task_id": tid, "command": "maximize"})
        check(wait(lambda: state("maximized") is True), "maximize maximizes")
        c.send({"action": "task_command", "task_id": tid, "command": "snap_left"})
        check(wait(lambda: state("maximized") is False), "snap_left undoes maximizing")
        c.send({"action": "task_command", "task_id": tid, "command": "activate"})
        check(wait(lambda: state("active") is True), "activate activates")

        # --- always on top, moving and resizing ---
        c.send({"action": "task_command", "task_id": tid, "command": "above"})
        check(wait(lambda: state("above") is True), "above turns the state on (without the on field)")
        c.send({"action": "task_command", "task_id": tid, "command": "above", "on": False})
        check(wait(lambda: state("above") is False), "above on=false removes the state")
        c.send({"action": "task_command", "task_id": tid, "command": "above", "on": True})
        check(wait(lambda: state("above") is True), "above on=true sets the state")

        def geom():
            c.send({"action": "debug_state"})
            w = next(x for x in c.expect("debug_state")["windows"] if x["title"] == "Test")
            return w["x"], w["y"], w["width"], w["height"]

        x0, y0, w0, h0 = geom()
        c.send({"action": "task_command", "task_id": tid, "command": "move_by", "dx": 40, "dy": 25})
        check(wait(lambda: geom()[:2] == (x0 + 40, y0 + 25)), "move_by moves the window", (geom(), (x0, y0)))
        c.send({"action": "task_command", "task_id": tid, "command": "resize_by", "dw": 60, "dh": 30})
        check(wait(lambda: geom()[2:] == (w0 + 60, h0 + 30)), "resize_by resizes", (geom(), (w0, h0)))
        c.send({"action": "task_command", "task_id": tid, "command": "move_by", "dx": -100000, "dy": 100000})
        x1, y1, w1, h1 = geom()
        check(wait(lambda: geom()[0] <= -(w1 - 60) + 1 and geom()[1] > 0), "move_by does not take the window completely off the desktop", geom())
        c.send({"action": "task_command", "task_id": tid, "command": "resize_by", "dw": -100000, "dh": -100000})
        check(wait(lambda: geom()[2] >= 140 and geom()[3] >= 80 and geom()[2] < w1), "resize_by does not shrink below the minimum size", geom())
        c.send({"action": "task_command", "task_id": tid, "command": "maximize"})
        wait(lambda: state("maximized") is True)
        check(err({"action": "task_command", "task_id": tid, "command": "move_by", "dx": 5, "dy": 5})["code"] == "bad_command", "a maximized window cannot be moved")
        c.send({"action": "task_command", "task_id": tid, "command": "restore"})
        check(wait(lambda: state("maximized") is False), "restore undoes maximizing")

        # --- errors ---
        check(err({"action": "task_command", "task_id": 9999, "command": "close"})["code"] == "not_found", "an unknown window -> not_found")
        check(err({"action": "task_command", "task_id": tid, "command": "dance"})["code"] == "bad_command", "an unknown command -> bad_command")
        check(err({"action": "task_command", "task_id": tid, "command": "to_workspace", "workspace": 1})["code"] == "bad_command",
              "to_workspace requires another program's window")
        check(err({"action": "task_command", "task_id": tid, "command": "kill"})["code"] == "bad_command", "kill requires another program's window")
        check(err({"action": "task_command", "task_id": tid, "command": "sticky"})["code"] == "bad_command", "sticky requires another program's window")
        check(err({"action": "task_command", "command": "close"})["code"] == "bad_request", "task_id missing -> bad_request")
        check(err({"action": "popup_menu", "menu": "task", "ref": 9999, "items": items})["code"] == "not_found", "popup_menu: unknown window")
        check(err({"action": "popup_menu", "menu": "other", "ref": tid, "items": items})["code"] == "bad_request", "popup_menu: unknown menu")
        check(err({"action": "popup_menu", "menu": "task", "ref": tid, "items": [{"type": "item", "label": "without an id"}]})["code"] == "bad_menu",
              "popup_menu: invalid menu")

        # --- the QML bar's right click ---
        data = {"locale": "en", "timeFormat": "HH:mm", "dateFormat": "yyyy-MM-dd"}
        c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": data})
        check(c.expect("error", 0.5) is None, "taskbar.qml is accepted")
        time.sleep(0.5)
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "task:0", "method": "rightClick"})
        e = c.expect("task_menu_request", 3)
        check(e is not None and e["task_id"] == tid and e["title"] == "Test", "the QML button's right click sends the request", e)

        # --- the title bar's right click ---
        c.send({"action": "set_shell_qml", "target": "windowframe", "source": src("windowframe.qml")})
        check(c.expect("error", 0.5) is None, "windowframe.qml is accepted")
        c.send({"action": "create_window", "window_id": "w2", "title": "Frame", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.6)
        c.send({"action": "debug_qml_invoke", "window_id": "@frame:Frame", "object": "titlebar-menu", "method": "rightClick"})
        e = c.expect("task_menu_request", 3)
        check(e is not None and e["title"] == "Frame", "the title bar's right click sends the same request", e)

        # --- the taskbar QML's own events go to the module ---
        c.send({"action": "set_shell_qml", "target": "taskbar", "source": "import QtQuick\nItem { objectName: 'probe'\n  function fire() { host.send('launch', { id: 'xterm' }) }\n  function fireStart() { host.send('start', { x: 0 }) } }"})
        check(c.expect("error", 0.5) is None, "our own taskbar QML is accepted")
        time.sleep(0.3)
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "probe", "method": "fire"})
        e = c.expect("shell_qml_event", 3)
        check(e is not None and e["target"] == "taskbar" and e["name"] == "launch" and e["value"] == {"id": "xterm"}, "an unknown QML event is passed to the module", e)

        # --- cancelling the subscription: back to the minimal menu ---
        c.send({"action": "task_menu_unsubscribe"})
        right()
        check(wait(lambda: popup()["open"]), "after the subscription the host shows its own menu")
        check(popup()["items"] == ["Minimize", "Maximize", "Always on top", "Close"], "the minimal menu comes back", popup())
        pick(3)   # Close
        check(wait(lambda: (lambda x: x and x["code"] == "not_found")(err({"action": "debug_task_menu", "row": 1}))), "the close choice closed the window (the taskbar has only one row left)")

    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
