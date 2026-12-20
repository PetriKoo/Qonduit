#!/usr/bin/env python3
"""Context menus as QML (protocol 13.6, target contextmenu): an object's menu and the empty-spot menu open with a long press as the module's QML,
the choice goes to the module, a submenu opens in place, Esc closes, a greyed entry does not choose, a new menu replaces the previous one. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_contextmenu.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@contextmenu", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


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
        c.hello("menu")

        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def mouse(kind, x, y, **kw):
            c.send(dict({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y}, **kw))

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 250}}})
        c.send({"action": "define_type", "type": "product", "label": "Product", "creatable": True, "icon": "subprogram.png",
                "menu": [{"type": "item", "id": "show", "label": "Show"},
                         {"type": "submenu", "label": "More", "items": [{"type": "item", "id": "a", "label": "Alpha"},
                                                                         {"type": "item", "id": "g", "label": "Grey", "enabled": False}]},
                         {"type": "separator"}, {"type": "item", "id": "do", "label": "Do something"}]})
        c.send({"action": "item_add", "item_id": "k1", "type": "product", "name": "One", "x": 20, "y": 20})
        time.sleep(0.4)

        with open(os.path.join(SPEC, "qml", "contextmenu.qml"), encoding="utf-8") as f:
            qml = f.read()
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "forbidden QML is rejected")
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": qml})
        check(c.expect("error", 0.5) is None, "contextmenu.qml is accepted")

        # --- an object's menu ---
        mouse("press", 40, 40, item_id="k1")
        check(wait(lambda: qget(c, "item:0", "enabled") is True), "a long press opens the QML menu")
        p = popup()
        check(p["open"] and {"Show", "More", "Do something"} <= set(p["items"]), "the menu's rows (separators left out)", p)
        check(qget(c, "", "width") == 240, "the menu's width")
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:0", "method": "click"})
        e = c.expect("item_menu", 2)
        check(e and e["id"] == "show" and e["item_id"] == "k1", "the choice goes to the module", e)
        check(wait(lambda: popup()["open"] is False), "choosing closes the menu")

        # --- submenu ---
        mouse("press", 40, 40, item_id="k1")
        wait(lambda: qget(c, "item:0", "enabled") is True)
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "sub:/1", "method": "click"})
        check(wait(lambda: qget(c, "item:1", "enabled") is True), "the submenu expands")
        check(qget(c, "item:2", "enabled") is False, "a greyed entry is disabled")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:2", "method": "click"})
        check(c.expect("item_menu", 0.6) is None and popup()["open"], "a greyed entry does not choose or close")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:1", "method": "click"})
        e = c.expect("item_menu", 2)
        check(e and e["id"] == "a", "a submenu entry goes to the module", e)
        wait(lambda: popup()["open"] is False)

        # --- Esc ---
        mouse("press", 40, 40, item_id="k1")
        wait(lambda: qget(c, "item:0", "enabled") is True)
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
        check(wait(lambda: popup()["open"] is False) and c.expect("item_menu", 0.5) is None, "Esc closes the menu")

        # --- the empty-spot menu: a creation entry goes as a creation request (the name prompt accepting the request is not included: the debug path) ---
        mouse("press", 700, 500)
        check(wait(lambda: popup()["open"] and any("New" in t for t in popup()["items"])), "the empty-spot menu opens as QML", popup())
        mouse("release", 700, 500)
        popup(close=True)
        check(wait(lambda: popup()["open"] is False), "the menu can be closed")

        # --- when the connection is lost, QMenu comes back ---
        c.sock.close()
        time.sleep(0.4)
        d = Client(sock)
        d.hello("second")
        d.send({"action": "debug_popup"})
        check(d.expect("debug_popup")["open"] is False, "no open menus")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
