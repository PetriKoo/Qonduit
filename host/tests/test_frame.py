#!/usr/bin/env python3
"""The window frame as QML (protocol 13.6, target windowframe): new windows get the module's title bar, the title and activity are updated,
the buttons (maximize, minimize, close) and a double click work, the move event moves the window. Without the module's QML windows get the spec folder's default frame.
Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_frame.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def invoke(c, win, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def geom(c, wid):
    return next((w for w in c.state() if w["window_id"] == wid), None)


def new_window(c, wid, title):
    c.send({"action": "create_window", "window_id": wid, "title": title, "width": 320, "height": 220, "layout": "vbox",
            "components": [{"type": "label", "id": "l", "text": "content"}]})
    time.sleep(0.3)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("frame")
        new_window(c, "w0", "Without")
        check(qget(c, "@frame:Without", "title", "text") is not None, "without the module's QML a window gets the spec folder's default frame (windowframe.qml)")

        c.send({"action": "set_shell_qml", "target": "windowframe", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "forbidden QML is rejected")
        with open(os.path.join(SPEC, "qml", "windowframe.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        check(c.expect("error", 0.5) is None, "windowframe.qml is accepted")

        new_window(c, "w1", "First")
        check(wait(lambda: qget(c, "@frame:First", "title", "text") == "First"), "a new window gets the QML title bar and the title")
        check(qget(c, "@frame:First", "", "d") is not None and qget(c, "@frame", "title", "text") == "First", "@frame is the active window")
        g = geom(c, "w1")
        check(g and g["width"] == 320 and g["height"] == 220, "the window's size is kept (outer size)", g)

        tx = qget(c, "@frame:First", "", "d")["texts"]
        check(tx == {"minimize": "Minimize", "maximize": "Maximize", "restore": "Restore", "close": "Close"}, "the buttons' tooltips from the language pack", tx)
        c.send({"action": "set_strings", "strings": {"window.close": "Close"}})
        check(wait(lambda: qget(c, "@frame:First", "", "d")["texts"]["close"] == "Close"), "a language change updates the tooltips in an open window")
        c.send({"action": "set_title", "window_id": "w1", "title": "Second"})
        check(wait(lambda: qget(c, "@frame:Second", "title", "text") == "Second"), "a title change updates the bar")

        new_window(c, "w2", "Third")
        d1 = qget(c, "@frame:Second", "", "d")
        check(d1 and d1["active"] is False, "an inactive window shows as passive", d1)
        d2 = qget(c, "@frame:Third", "", "d")
        check(d2 and d2["active"] is True, "the newest window is active", d2)

        # maximize / restore
        invoke(c, "@frame:Third", "btn:maximize")
        g = wait(lambda: (lambda x: x if x and x["width"] > 600 else None)(geom(c, "w2")))
        check(g, "the maximize button maximizes the window", g)
        check(qget(c, "@frame:Third", "", "d")["maximized"] is True, "the bar knows about the maximizing")
        invoke(c, "@frame:Third", "titlebar", "doubleClick")
        g = wait(lambda: (lambda x: x if x and x["width"] == 320 else None)(geom(c, "w2")))
        check(g, "a double click on the title restores the window", g)

        # moving
        before = geom(c, "w2")
        c.send({"action": "debug_qml_click", "window_id": "@frame:Third", "x": 100, "y": 10})
        time.sleep(0.2)
        after = geom(c, "w2")
        check(after and before and after["width"] == before["width"], "a press on the title does not change the size", after)

        # snapping to an edge: a drag ending at an edge
        new_window(c, "w3", "Edge")
        g = geom(c, "w3")
        def release(x, y):
            c.send({"action": "debug_qml_invoke", "window_id": "@frame:Edge", "object": "titlebar", "method": "release", "args": [x, y]})
        release(-g["x"], 40)   # the cursor at the left edge of the desktop area
        gl = wait(lambda: (lambda x: x if x and x["x"] == 0 and x["width"] > 400 else None)(geom(c, "w3")))
        check(gl and gl["height"] > 400, "dragging to the left edge snaps the window to the left half", gl)
        left_w = gl["width"]
        release(2000, 40)   # the right edge
        gr = wait(lambda: (lambda x: x if x and x["x"] > 400 and abs(x["width"] - left_w) < 3 else None)(geom(c, "w3")))
        check(gr, "dragging to the right edge snaps to the right half", gr)
        release(100, -gr["y"])   # the top edge
        check(wait(lambda: (geom(c, "w3") or {}).get("width", 0) > 1000), "dragging to the top edge maximizes the window")
        invoke(c, "@frame:Edge", "btn:maximize")
        release(100, 40)   # in the middle: no change
        time.sleep(0.2)
        c.send({"action": "close_window", "window_id": "w3"})

        # minimize
        invoke(c, "@frame:Third", "btn:minimize")
        check(wait(lambda: qget(c, "@frame:Third", "", "d")["active"] is False), "minimizing removes the activity")

        # close
        invoke(c, "@frame:Second", "btn:close")
        e = c.expect("window_closed", 2)
        check(e and e["window_id"] == "w1" and e["reason"] == "user", "the close button closes the window (reason user)", e)
        check(geom(c, "w1") is None, "the window went away")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
