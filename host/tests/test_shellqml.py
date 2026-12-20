#!/usr/bin/env python3
"""The QML of the host's own views (set_shell_qml) as a whole: all shipped QML files load and work without errors (shell_qml_error),
the layers work per module (the newest wins, the previous one comes back, the fallback at the end), runtime errors go to the module that set the source
and changing the window frame's QML also updates the open windows. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_shellqml.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check
TARGETS = {"taskbar": "taskbar.qml", "startmenu": "startmenu.qml", "shutdown": "shutdown.qml", "rename": "rename.qml", "newname": "newname.qml",
           "contextmenu": "contextmenu.qml", "windowframe": "windowframe.qml", "iconpane": "iconpane.qml", "statusbar": "statusbar.qml", "dragghost": "dragghost.qml",
           "tooltip": "tooltip.qml", "wallpaper": "wallpaper.qml", "dialog": "dialog.qml"}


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


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def drain(c, seconds=0.8):
    """Collects all arrived events."""
    out = []
    end = time.time() + seconds
    while time.time() < end:
        m = c.recv(0.1)
        if m:
            out.append(m)
    return out


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("whole")
        c.send({"action": "set_shell_qml", "target": "knob", "source": "Item {}"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml" and "taskbar" in e["message"], "an unknown target is rejected and the targets are listed", e)

        # --- all shipped QMLs, use and error-free running ---
        c.send({"action": "define_type", "type": "product", "icon": "subprogram.png", "label": "Product", "creatable": True,
                "menu": [{"type": "item", "id": "show", "label": "Show"}]})
        c.send({"action": "define_type", "type": "folder", "container": True, "icon": "group.png", "creatable": True})
        for t, f in TARGETS.items():
            data = {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."} if t == "taskbar" else None
            m = {"action": "set_shell_qml", "target": t, "source": src(f)}
            if data:
                m["data"] = data
            c.send(m)
        c.send({"action": "set_start_menu", "items": [{"type": "item", "id": "a", "label": "Alpha"}]})
        for i in range(60):
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "product", "name": f"Object {i}", "x": 20 + 100 * (i % 6), "y": 20 + 100 * (i // 6)})
        c.send({"action": "item_add", "item_id": "k", "type": "folder", "name": "Folder", "x": 700, "y": 20})
        c.send({"action": "create_window", "window_id": "w", "title": "Window", "width": 300, "height": 200, "layout": "vbox", "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.8)
        # use: the Start menu, the context menu, shutdown, renaming, the name prompt, scrolling, selection
        c.send({"action": "debug_qml_invoke", "window_id": "@taskbar", "object": "start", "method": "click"})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 200}}})
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "press", "x": 40, "y": 40, "item_id": "a0"})
        wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "release", "x": 40, "y": 40, "item_id": "a0"})
        c.send({"action": "debug_popup", "close": True})
        c.expect("debug_popup", 2)
        c.send({"action": "debug_rename_edit", "item_id": "a1", "text": "New", "finish": "none"})
        time.sleep(0.3)
        c.send({"action": "debug_qml_key", "window_id": "@rename", "object": "field", "key": "escape"})
        c.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "new:product", "x": 5, "y": 5, "dialog": True})
        wait(lambda: qget(c, "@newname", "field", "text") is not None)
        c.send({"action": "debug_qml_key", "window_id": "@newname", "object": "field", "key": "escape"})
        c.send({"action": "debug_select", "item_ids": ["a2", "a3"]})
        c.send({"action": "debug_scroll", "y": 80})
        c.send({"action": "debug_shutdown_dialog", "answer": ""})
        c.send({"action": "request_shutdown", "confirm": True})
        wait(lambda: (c.send({"action": "debug_shutdown_dialog", "answer": ""}) or True) and (c.expect("debug_shutdown_dialog", 1) or {}).get("open"))
        c.send({"action": "debug_shutdown_dialog", "answer": "no"})
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.5)
        c.send({"action": "item_add", "item_id": "ks", "type": "product", "name": "Inside", "parent_id": "k"})
        c.send({"action": "item_update", "item_id": "k", "status": "Status"})   # the container's status line
        c.send({"action": "debug_tooltip", "item_id": "a2"})                   # tooltip
        time.sleep(0.3)
        c.send({"action": "debug_tooltip", "hide": True})
        c.send({"action": "debug_select", "item_ids": ["a2", "a3"]})
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "press", "x": 40, "y": 40, "item_id": "a2"})   # the drag ghost
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "move", "x": 90, "y": 90, "item_id": "a2"})
        time.sleep(0.3)
        c.send({"action": "debug_mouse", "container_id": "desktop", "type": "release", "x": 90, "y": 90, "item_id": "a2"})
        c.send({"action": "set_theme", "theme": {"wallpaper": {"from": "#223344FF", "to": "#112233FF"}}})   # wallpaper
        c.send({"action": "message_box", "message_id": "mb", "title": "Title", "text": "Text", "buttons": ["yes", "no"]})   # the host's message box
        time.sleep(0.4)
        c.send({"action": "debug_answer_box", "button": "yes"})
        errors = [m for m in drain(c, 1.2) if m.get("event") == "shell_qml_error"]
        check(not errors, "the shipped QMLs work without errors (shell_qml_error)", [(e["target"], e["message"]) for e in errors][:5])

        # --- layers: the newest wins, the previous one comes back, finally the fallback ---
        def probe_rename(client_for_items=c):
            client_for_items.send({"action": "debug_rename_edit", "item_id": "a5", "text": "Trial", "finish": "none"})
            time.sleep(0.25)
            who = qget(client_for_items, "@rename", "", "who")
            client_for_items.send({"action": "debug_qml_key", "window_id": "@rename", "object": "", "key": "escape"}) if who is not None else None
            time.sleep(0.15)
            return who

        a = Client(sock); a.iconpane = False; a.hello("A")
        b = Client(sock); b.iconpane = False; b.hello("B")
        layer = lambda who: f'import QtQuick\nItem {{ property string who: "{who}" }}'
        a.send({"action": "set_shell_qml", "target": "rename", "source": layer("A")})
        time.sleep(0.2)
        b.send({"action": "set_shell_qml", "target": "rename", "source": layer("B")})
        time.sleep(0.2)
        check(probe_rename() == "B", "the newest module's QML is in effect")
        b.sock.close()
        time.sleep(0.5)
        check(probe_rename() == "A", "when the newest goes away the previous module's QML comes back")
        a.sock.close()
        time.sleep(0.5)
        c.send({"action": "set_shell_qml", "target": "rename", "source": src("rename.qml")})   # c's own layer is the lowest
        check(c.expect("error", 0.4) is None, "its own layer is accepted")
        # c's layer existed already before A and B; A and B are gone now. c's layer is removed: the fallback
        c2 = Client(sock); c2.iconpane = False; c2.hello("C2")
        c.sock.close()
        time.sleep(0.5)
        c2.send({"action": "define_type", "type": "product", "icon": "subprogram.png"})
        c2.send({"action": "item_add", "item_id": "z", "type": "product", "name": "Z"})
        time.sleep(0.2)
        c2.send({"action": "debug_rename_edit", "item_id": "z", "text": "x", "finish": "none"})
        time.sleep(0.2)
        check(qget(c2, "@rename", "", "who") is None, "when all layers are gone the editor is the fallback (QLineEdit)")
        c2.send({"action": "debug_pane_key", "key": "escape"})

        # --- a runtime error goes to the module that set the source ---
        bad = 'import QtQuick\nItem { property string who: "bad"; property int x2: nope.value }'
        c2.send({"action": "set_shell_qml", "target": "rename", "source": bad})
        time.sleep(0.2)
        c2.send({"action": "debug_rename_edit", "item_id": "z", "text": "x", "finish": "none"})
        e = c2.expect("shell_qml_error", 3)
        check(e and e["target"] == "rename" and "nope" in e["message"], "a runtime error in QML goes to the module that set it", e)

        # --- changing the window frame updates the open windows ---
        f1 = 'import QtQuick\nRectangle { property string tag: "v1"; readonly property var d: host.data }'
        f2 = 'import QtQuick\nRectangle { property string tag: "v2"; readonly property var d: host.data }'
        c2.send({"action": "set_shell_qml", "target": "windowframe", "source": f1})
        c2.send({"action": "create_window", "window_id": "w2", "title": "Framed", "width": 300, "height": 200, "layout": "vbox", "components": [{"type": "label", "id": "l", "text": "x"}]})
        time.sleep(0.4)
        check(qget(c2, "@frame:Framed", "", "tag") == "v1", "a new window gets the frame")
        c2.send({"action": "set_shell_qml", "target": "windowframe", "source": f2})
        check(wait(lambda: qget(c2, "@frame:Framed", "", "tag") == "v2"), "changing the frame's QML also updates the open window")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
