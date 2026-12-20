#!/usr/bin/env python3
"""The new object's name prompt as QML (protocol 13.6, target newname): opening from the creation entry, the texts, OK disabled with an empty name,
Enter/OK sends item_create_request, Esc/Cancel sends nothing, forbidden QML is rejected. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_newname.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@newname", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def closed(c):
    return wait(lambda: qget(c, "field", "text") is None)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("nameprompt")
        c.send({"action": "define_type", "type": "product", "label": "Product", "creatable": True})
        c.send({"action": "set_shell_qml", "target": "newname", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "forbidden QML is rejected")
        with open(os.path.join(SPEC, "qml", "newname.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "newname", "source": f.read()})
        check(c.expect("error", 0.5) is None, "newname.qml is accepted")

        def open_dialog():
            c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 30, "y": 40, "dialog": True})
            return wait(lambda: qget(c, "field", "text") is not None)

        check(open_dialog(), "the prompt opens from the creation entry")
        check(qget(c, "title", "text") == "New Product" and qget(c, "label", "text") == "Name:", "the title and the hint from the language pack")
        check(qget(c, "btn:ok", "text") == "OK" and qget(c, "btn:cancel", "text") == "Cancel", "the buttons' texts")
        check(qget(c, "btn:ok", "enabled") is False, "OK is disabled with an empty name")
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:ok", "method": "click"})
        check(c.expect("item_create_request", 0.6) is None, "an empty name is not sent")

        # Enter
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "  Coffee  "})
        check(wait(lambda: qget(c, "btn:ok", "enabled") is True), "OK becomes enabled from a name")
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "return"})
        e = c.expect("item_create_request", 2)
        check(e and e["type"] == "product" and e["name"] == "Coffee" and e["parent_id"] == "desktop" and e["x"] == 30 and e["y"] == 40,
              "Enter sends a creation request (the name trimmed, the position included)", e)
        check(closed(c), "the prompt closes")

        # the OK button
        open_dialog()
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "Tea"})
        wait(lambda: qget(c, "btn:ok", "enabled") is True)
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:ok", "method": "click"})
        e = c.expect("item_create_request", 2)
        check(e and e["name"] == "Tea", "the OK button sends a creation request", e)
        check(closed(c), "the prompt closes from OK")

        # Esc and Cancel
        open_dialog()
        c.send({"action": "debug_qml_type", "window_id": "@newname", "object": "field", "text": "Ei"})
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        check(closed(c) and c.expect("item_create_request", 0.6) is None, "Esc cancels")
        open_dialog()
        c.send({"action": "debug_qml_invoke", "window_id": "@newname", "object": "btn:cancel", "method": "click"})
        check(closed(c) and c.expect("item_create_request", 0.6) is None, "Cancel cancels")

        # a second opening does not make two prompts
        open_dialog()
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 1, "y": 1, "dialog": True})
        time.sleep(0.3)
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        check(closed(c), "one prompt at a time")

        # when the connection is lost the QML goes away (the host would go back to QInputDialog)
        c.sock.close()
        time.sleep(0.4)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
