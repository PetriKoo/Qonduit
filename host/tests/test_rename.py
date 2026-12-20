#!/usr/bin/env python3
"""Renaming objects in the host (protocol.md chapter 7.9): the menu, F2, the edit field (Enter, Esc, losing
the focus), item_rename_request and the name changing only on the module's confirmation. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_rename.py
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
    return c.expect("debug_scene")


def name_of(c, item_id):
    return next((i["name"] for i in scene(c)["items"] if i["item_id"] == item_id), None)


def main():
    for qml in (True, False):   # the QML editor sent by the module and the host's fallback QLineEdit
        print("--- editor:", "QML" if qml else "QLineEdit (fallback)")
        run_all(qml)
    return R.summary()


def run_all(qml):
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("rename")
        if qml:
            with open(os.path.join(SPEC, "qml", "rename.qml"), encoding="utf-8") as f:
                c.send({"action": "set_shell_qml", "target": "rename", "source": f.read()})
            check(c.expect("error", 0.5) is None, "rename.qml is accepted")
        c.send({"action": "define_type", "type": "product", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "folder", "container": True})
        c.send({"action": "item_add", "item_id": "a", "type": "product", "name": "Start", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "b", "type": "product", "name": "Second", "x": 140, "y": 20})
        c.send({"action": "item_add", "item_id": "k", "type": "folder", "name": "Folder", "x": 260, "y": 20})
        c.send({"action": "item_add", "item_id": "s", "type": "product", "name": "Inside", "parent_id": "k"})
        time.sleep(0.3)

        # --- the default menu ---
        c.send({"action": "debug_item_menu", "item_id": "a"})
        m = c.expect("debug_menu")
        check([i["id"] for i in m["items"]] == ["open", "rename", "delete"] and m["items"][1]["label"] == "Rename…", "the default menu has Rename…", m)

        # --- the edit field: Enter sends a request, the name does not change before confirmation ---
        c.send({"action": "debug_rename_edit", "item_id": "a", "text": "  New name  ", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "a" and r["name"] == "New name", "Enter: item_rename_request trimmed", r)
        check(name_of(c, "a") == "Start", "the host does not change the name itself")
        c.send({"action": "item_update", "item_id": "a", "name": "New name"})
        time.sleep(0.2)
        check(name_of(c, "a") == "New name", "the name changes when the module confirms it with item_update")

        # Enter must not open the object (QLineEdit lets Enter through)
        c.send({"action": "debug_rename_edit", "item_id": "k", "text": "Folder", "finish": "enter"})
        time.sleep(0.3)
        check(scene(c)["open_containers"] == [], "Enter while renaming does not open the container")

        # --- cancel, empty, unchanged ---
        for how, text, label in [("escape", "Something else", "Esc cancels"), ("enter", "   ", "an empty name is not sent"), ("enter", "New name", "an unchanged name is not sent")]:
            c.send({"action": "debug_rename_edit", "item_id": "a", "text": text, "finish": how})
            check(c.expect("item_rename_request", 0.5) is None, label)
        # losing the focus confirms
        c.send({"action": "debug_rename_edit", "item_id": "b", "text": "Blur", "finish": "blur"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "b" and r["name"] == "Blur", "losing the focus confirms", r)
        c.send({"action": "item_update", "item_id": "b", "name": "Second"})

        # --- the menu and F2 open the edit field ---
        check(scene(c)["rename_editors"] == [], "no editing at first")
        c.send({"action": "debug_item_menu_click", "item_id": "a", "id": "rename"})
        time.sleep(0.2)
        check(scene(c)["rename_editors"] == ["a"], "the menu's Rename… opens the edit field")
        c.send({"action": "debug_select", "item_ids": ["b"]})
        c.expect("debug_selection")
        c.send({"action": "debug_pane_key", "key": "f2"})
        c.expect("debug_selection")
        time.sleep(0.2)
        check(scene(c)["rename_editors"] == ["b"], "F2 opens editing for the selected icon (the earlier one closes)", scene(c)["rename_editors"])
        c.send({"action": "debug_select", "item_ids": ["a", "b"]})
        c.expect("debug_selection")
        c.send({"action": "debug_pane_key", "key": "escape"})
        c.expect("debug_selection")

        # --- in the container's window ---
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.4)
        c.send({"action": "debug_rename_edit", "item_id": "s", "text": "Inside new", "finish": "enter"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "s" and r["name"] == "Inside new", "renaming works in the container's window", r)
        c.send({"action": "debug_rename", "item_id": "b", "name": "Direct"})
        r = c.expect("item_rename_request")
        check(r and r["item_id"] == "b" and r["name"] == "Direct", "debug_rename sends a request", r)
        c.send({"action": "item_update", "item_id": "k", "name": "Folder 2"})
        time.sleep(0.2)
        check(name_of(c, "k") == "Folder 2", "renaming the container updates it")
        if qml:   # the QML editor's own use: the field, Enter and Esc straight into the QML
            c.send({"action": "debug_rename_edit", "item_id": "a", "text": "Unfinished", "finish": "none"})
            time.sleep(0.2)
            c.send({"action": "debug_qml", "window_id": "@rename", "object": "field", "property": "text"})
            e = c.expect("debug_qml", 2)
            check(e and e["value"] == "Unfinished", "the editor is a QML view and the field contains the text", e)
            c.send({"action": "debug_qml", "window_id": "@rename", "object": "field", "property": "maximumLength"})
            e = c.expect("debug_qml", 2)
            check(e and e["value"] == 128, "the host gives the maximum length", e)
            c.send({"action": "debug_qml_key", "window_id": "@rename", "object": "field", "key": "return"})
            r = c.expect("item_rename_request", 2)
            check(r and r["item_id"] == "a" and r["name"] == "Unfinished", "Enter in the QML sends a request", r)
            time.sleep(0.2)
            check(scene(c)["rename_editors"] == [], "the editor closes")
            c.send({"action": "set_shell_qml", "target": "rename", "source": "import os\nItem { }"})
            e = c.expect("error", 1)
            check(e and e["code"] == "bad_qml", "forbidden QML is rejected")
    return None


sys.exit(main())
