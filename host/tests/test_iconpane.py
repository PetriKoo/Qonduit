#!/usr/bin/env python3
"""The icon pane as QML (protocol 13.6, target iconpane): the module's QML draws the icons, the selection, the selection band and the highlights; the host gives the state
(visible icons, selection, scrolling, band, drop state, the theme's colors and dimensions) and handles the input. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_iconpane.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def d(c, win="@iconpane"):
    c.send({"action": "debug_qml", "window_id": win, "object": "", "property": "d"})
    m = c.expect("debug_qml", 2)
    return m["value"] if m and "value" in m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def src():
    with open(os.path.join(SPEC, "qml", "iconpane.qml"), encoding="utf-8") as f:
        return f.read()


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("iconpane")
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "", "property": "width"})
        check(c.expect("error", 1)["code"] == "not_found", "without the module's QML the pane has no QML view")

        c.send({"action": "set_shell_qml", "target": "iconpane", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "forbidden QML is rejected")
        c.send({"action": "set_shell_qml", "target": "iconpane", "data": {"x": 1}})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "data without a source is rejected")

        c.send({"action": "define_type", "type": "product", "icon": "subprogram.png", "label": "Product"})
        c.send({"action": "define_type", "type": "folder", "container": True, "icon": "group.png"})
        for i in range(3):
            c.send({"action": "item_add", "item_id": f"a{i}", "type": "product", "name": f"Item {i}", "x": 20 + 100 * i, "y": 20})
        c.send({"action": "item_add", "item_id": "k", "type": "folder", "name": "Folder", "x": 20, "y": 200})
        c.send({"action": "set_shell_qml", "target": "iconpane", "source": src(), "data": {"own": 42}})
        check(c.expect("error", 0.5) is None, "iconpane.qml is accepted")
        check(wait(lambda: (d(c) or {}).get("items") and len(d(c)["items"]) == 4), "the pane gets the icons for the QML", (d(c) or {}).get("items"))
        s = d(c)
        names = sorted(i["name"] for i in s["items"])
        check(names == ["Folder", "Item 0", "Item 1", "Item 2"] and all(i["icon"].startswith("data:image/png;base64,") for i in s["items"]),
              "names and images (data URL)", names)
        check(s["cellW"] > 0 and s["cellH"] > 0 and s["iconSize"] > 0 and s["onDark"] is True and s["isRoot"] is True, "dimensions and state", {k: s[k] for k in ("cellW", "cellH", "iconSize", "onDark", "isRoot")})
        check(s["colors"]["accent"].lower() == "#ff4f7cff", "the theme's colors (accent)", s["colors"])
        check(s.get("own") == 42, "the module's data is merged into the host.data values", s.get("own"))

        # the images are drawn: the QML items are found
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "name", "property": "text"})
        check(c.expect("debug_qml", 2).get("value") in ("Item 0", "Item 1", "Item 2", "Folder"), "the icon's name is drawn in the QML")

        # selection
        c.send({"action": "debug_select", "item_ids": ["a0", "a2"]})
        c.expect("debug_selection")
        check(wait(lambda: len((d(c) or {}).get("selected", {})) == 2), "the selection shows to the QML")
        c.send({"action": "debug_select", "item_ids": []})
        c.expect("debug_selection")
        check(wait(lambda: len((d(c) or {}).get("selected", {"x": 1})) == 0), "clearing the selection")

        # the selection band
        def mouse(kind, x, y):
            c.send({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y})
        mouse("press", 600, 400)
        mouse("move", 700, 480)
        check(wait(lambda: (d(c) or {}).get("band", {}).get("active") is True), "the selection band shows while dragging")
        b = d(c)["band"]
        check(b["w"] >= 90 and b["h"] >= 70, "the band's size", b)
        mouse("release", 700, 480)
        check(wait(lambda: (d(c) or {}).get("band", {}).get("active") is False), "the band disappears on release")

        # updating the name and the image
        c.send({"action": "item_update", "item_id": "a1", "name": "New name"})
        check(wait(lambda: "New name" in [i["name"] for i in (d(c) or {}).get("items", [])]), "a name change is updated in the QML")

        # the container's pane
        c.send({"action": "item_add", "item_id": "s", "type": "product", "name": "Inside", "parent_id": "k"})
        c.send({"action": "debug_open", "item_id": "k"})
        time.sleep(0.5)
        sk = d(c, "@iconpane:k")
        check(sk and [i["name"] for i in sk["items"]] == ["Inside"] and sk["isRoot"] is False and sk["onDark"] is False, "the container window's pane is QML too", sk and sk["items"])

        # the container window's status bar as QML
        with open(os.path.join(SPEC, "qml", "statusbar.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "statusbar", "source": f.read()})
        c.send({"action": "item_update", "item_id": "k", "status": "Products: 2   Total: 9.00 €"})
        def status_text():
            c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "text", "property": "text"})
            m = c.expect("debug_qml", 1.5)
            return m["value"] if m and "value" in m else None
        check(wait(lambda: status_text() == "Products: 2   Total: 9.00 €"), "the container's status bar is QML and shows the object's status text")
        c.send({"action": "item_update", "item_id": "k", "status": "Changed"})
        check(wait(lambda: status_text() == "Changed"), "the status bar's text is updated")
        c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "", "property": "height"})
        check(c.expect("debug_qml", 2)["value"] == 26, "the status line's height (default 26)")
        c.send({"action": "item_update", "item_id": "k", "status": ""})
        def status_widget_visible():
            c.send({"action": "debug_qml", "window_id": "@statusbar:k", "object": "", "property": "width"})
            return c.expect("debug_qml", 1.5)["widget_visible"]
        check(wait(lambda: status_widget_visible() is False), "an empty text hides the status bar")

        # the tooltip and the drag ghost as QML
        for tgt in ("tooltip", "dragghost"):
            with open(os.path.join(SPEC, "qml", tgt + ".qml"), encoding="utf-8") as f:
                c.send({"action": "set_shell_qml", "target": tgt, "source": f.read()})
        def qv(win, obj, prop):
            c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
            m = c.expect("debug_qml", 1.5)
            return m["value"] if m and "value" in m else None
        c.send({"action": "debug_tooltip", "item_id": "a0"})
        check(wait(lambda: qv("@tooltip", "label", "text") == "product: Item 0"), "the tooltip is QML and shows the object's type and name")
        c.send({"action": "debug_qml", "window_id": "@tooltip", "object": "", "property": "width"})
        check(c.expect("debug_qml", 2)["width"] > 40, "the tooltip's size comes from its content")
        c.send({"action": "debug_tooltip", "hide": True})

        def gone(win):   # the view no longer exists: debug_qml answers not_found
            c.send({"action": "debug_qml", "window_id": win, "object": "", "property": "width"})
            e = c.expect("error", 1.0)
            return bool(e and e["code"] == "not_found")
        check(wait(lambda: gone("@tooltip")), "the tooltip is hidden and removed")
        def mouse2(kind, x, y, item):
            c.send({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y, "item_id": item})
        c.send({"action": "debug_select", "item_ids": ["a0", "a1"]})
        c.expect("debug_selection")
        mouse2("press", 40, 40, "a0")
        mouse2("move", 90, 90, "a0")
        check(wait(lambda: qv("@dragghost", "name", "text") == "Item 0"), "the drag ghost is QML and shows the object's name")
        check(qv("@dragghost", "badge", "visible") is True, "when dragging several objects the count shows")
        mouse2("release", 90, 90, "a0")
        check(wait(lambda: gone("@dragghost")), "the ghost goes away after the drop")

        # virtualization and scrolling
        for i in range(400):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "product", "name": f"Bulk {i}"})
        time.sleep(0.8)
        s = d(c)
        check(0 < len(s["items"]) < 150, "the QML gets only the visible icons", len(s["items"]))
        n0 = s["itemsNonce"]
        c.send({"action": "debug_scroll", "y": 1500})
        c.expect("debug_pane_info")
        check(wait(lambda: (d(c) or {}).get("scrollY") == 1500), "the scrolling is passed on")
        check(d(c)["itemsNonce"] > n0, "the visible set of icons changed")
        sb = d(c)["scrollbar"]
        check(sb["visible"] and sb["w"] > 0 and 24 <= sb["thumbH"] < sb["h"] and sb["thumbY"] > 0 and sb["thumbY"] + sb["thumbH"] <= sb["h"],
              "the scroll bar's thumb shows to the QML and is in the right place", sb)
        check(sb["pressed"] is False and sb["hover"] is False, "the bar is not pressed and the pointer is not over it")
        c.send({"action": "debug_scroll", "y": 0})
        c.expect("debug_pane_info")
        check(wait(lambda: d(c)["scrollbar"]["thumbY"] == 0), "the thumb returns to the start when scrolling up")
        c.send({"action": "debug_scroll", "y": 100000})
        info = c.expect("debug_pane_info")
        sb = d(c)["scrollbar"]
        check(wait(lambda: (lambda b: b["thumbY"] + b["thumbH"] >= b["h"] - 1)(d(c)["scrollbar"])), "the thumb reaches the end when scrolling down", d(c)["scrollbar"])
        c.send({"action": "debug_scroll", "y": 1500})
        c.expect("debug_pane_info")

        # the scroll bar's hover and pressed states
        c.send({"action": "debug_scrollbar", "hover": True, "pressed": False})
        check(wait(lambda: d(c)["scrollbar"]["hover"] is True and d(c)["scrollbar"]["pressed"] is False), "the pointer over the bar is passed to the QML")
        c.send({"action": "debug_scrollbar", "hover": True, "pressed": True})
        check(wait(lambda: d(c)["scrollbar"]["pressed"] is True), "the pressed state is passed to the QML")
        c.send({"action": "debug_scrollbar", "hover": False, "pressed": False})
        check(wait(lambda: d(c)["scrollbar"]["hover"] is False and d(c)["scrollbar"]["pressed"] is False), "the states return to rest")

        # the drop highlight in a container window and on the desktop
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "accept"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "accept"), "the container's drop state accept is passed to the QML")
        c.send({"action": "debug_qml", "window_id": "@iconpane:k", "object": "dropBorder", "property": "visible"})
        check(c.expect("debug_qml", 2)["value"] is True, "the drop border shows in the container window")
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "deny"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "deny"), "deny is passed on")
        c.send({"action": "debug_drop_state", "container_id": "k", "state": "none"})
        check(wait(lambda: (d(c, "@iconpane:k") or {}).get("dropState") == "none"), "none removes the highlight")
        c.send({"action": "debug_drop_state", "container_id": "desktop", "state": "accept"})
        time.sleep(0.2)
        c.send({"action": "debug_qml", "window_id": "@iconpane", "object": "dropBorder", "property": "visible"})
        check(c.expect("debug_qml", 2)["value"] is False, "no drop border is drawn on the desktop")
        c.send({"action": "debug_drop_state", "container_id": "desktop", "state": "none"})

        # a file drop highlight over an icon (accepts_files)
        c.send({"action": "define_type", "type": "pictured", "accepts_files": True, "icon": "group.png"})
        c.send({"action": "item_add", "item_id": "kv", "type": "pictured", "name": "Pictures", "x": 400, "y": 20})
        time.sleep(0.3)
        c.send({"action": "debug_scroll", "y": 0})
        c.expect("debug_pane_info")
        c.send({"action": "debug_drop_files", "item_id": "kv", "files": ["/tmp/a.png"], "hold": True})
        c.expect("debug_file_drop", 2)
        check(wait(lambda: (d(c) or {}).get("fileHover", "") != ""), "a file over an icon: the fileHover key is passed to the QML", (d(c) or {}).get("fileHover"))
        c.send({"action": "debug_drop_files", "item_id": "kv", "files": ["/tmp/a.png"], "leave": True})
        c.expect("debug_file_drop", 2)
        check(wait(lambda: (d(c) or {}).get("fileHover", "x") == ""), "leaving removes the fileHover highlight")

        # a theme change
        c.send({"action": "set_theme", "theme": {"colors": {"accent": "#FF0000FF"}, "metrics": {"icon_size": 40}}})
        check(wait(lambda: (d(c) or {}).get("colors", {}).get("accent", "").lower() == "#ffff0000" and d(c)["iconSize"] == 40), "the theme's color and dimensions are updated", d(c)["colors"])

        # when the connection is lost the panes return to the fallback drawing
        c.sock.close()
        time.sleep(0.5)
        e2 = Client(sock)
        e2.iconpane = False
        e2.hello("second")
        e2.send({"action": "debug_qml", "window_id": "@iconpane", "object": "", "property": "width"})
        check(e2.expect("error", 1)["code"] == "not_found", "when the module ends the pane returns to the fallback drawing")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
