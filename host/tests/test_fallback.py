#!/usr/bin/env python3
"""The host's fallbacks when the module has not sent QML: the new object's name prompt (QInputDialog) and the shutdown confirmation (QMessageBox).
The other fallbacks (QMenu, the widget taskbar, QLineEdit renaming, Qt's window frame) are covered in the test_selection, test_menus, test_ui, test_rename
and test_frame tests. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_fallback.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def modal(c, **kw):
    c.send(dict({"action": "debug_modal"}, **kw))
    return c.expect("debug_modal", 2)


def wait_modal(c, want=True, timeout=4):
    end = time.time() + timeout
    m = None
    while time.time() < end:
        m = modal(c)
        if m and m["open"] == want:
            return m
        time.sleep(0.1)
    return m


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("fallbacks")
        c.send({"action": "define_type", "type": "product", "label": "Product", "creatable": True})

        # --- the new object's name prompt: QInputDialog ---
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 11, "y": 22, "dialog": True})
        m = wait_modal(c)
        check(m["open"] and m["kind"] == "input" and m["title"] == "New Product" and m["label"] == "Name:", "the name prompt opens as a QInputDialog with the language pack's texts", m)
        modal(c, **{"text": "  Coffee  ", "do": "accept"})
        e = c.expect("item_create_request", 3)
        check(e and e["type"] == "product" and e["name"] == "Coffee" and e["x"] == 11 and e["y"] == 22, "OK sends a creation request (the name trimmed)", e)
        check(wait_modal(c, False)["open"] is False, "the prompt closes")

        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 1, "y": 2, "dialog": True})
        wait_modal(c)
        modal(c, **{"text": "No", "do": "reject"})
        check(c.expect("item_create_request", 0.8) is None and wait_modal(c, False)["open"] is False, "Cancel sends nothing")

        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 1, "y": 2, "dialog": True})
        wait_modal(c)
        modal(c, **{"text": "   ", "do": "accept"})
        check(c.expect("item_create_request", 0.8) is None, "an empty name is not sent")

        # --- the shutdown confirmation: QMessageBox ---
        c.send({"action": "request_shutdown", "confirm": True})
        m = wait_modal(c)
        check(m["open"] and m["kind"] == "message" and m["title"] == "Shut down" and m["text"] == "Shut down Qonduit?" and m["buttons"] == ["Yes", "No"],
              "the shutdown confirmation is a QMessageBox with the language pack's texts", m)
        modal(c, **{"do": "click", "button": "No"})
        check(wait_modal(c, False)["open"] is False and c.expect("shutdown", 0.6) is None, "No keeps running")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_modal(c)
        modal(c, **{"do": "click", "button": "Yes"})
        check(c.expect("shutdown", 3) is not None, "Yes shuts down (the shutdown event)")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
