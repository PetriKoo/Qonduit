#!/usr/bin/env python3
"""Other programs' X11 windows with the module's QML frame (windowframe): xterm gets a QML title bar, the title and activity are updated, the frame's dimensions
show in the wm description, the maximize/minimize/close buttons work (closing sends WM_DELETE_WINDOW), a frameless rule overrides the frame. On a Xephyr display.

Usage (from the project's root):  python3 host/tests/test_xframe.py
"""
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def main():
    missing = [t for t in ["Xephyr", "xterm", "xdotool", "wmctrl", "xprop"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        with open(os.path.join(SPEC, "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        p = xterm(s, "framed")
        w = wait_for(lambda: s.win("framed"))
        check(w is not None and w["decorated"] is True, "xterm comes under management and is framed", w)
        check(w and w["frame"]["top"] > 20 and w["frame"]["left"] > 0, "the frame's dimensions show (title bar + border)", w and w["frame"])
        check(wait_for(lambda: qget(s.c, "@frame:framed", "title", "text") == "framed"), "the QML title bar shows the window's title")
        check(qget(s.c, "@frame:framed", "", "d")["active"] is True, "a new window is active")

        s.x("xdotool", "search", "--name", "framed", "set_window", "--name", "new title")
        check(wait_for(lambda: qget(s.c, "@frame:new title", "title", "text") == "new title"), "a title change updates the bar")

        # the program resizes its own window itself (e.g. a GTK terminal fitting to characters): the frame follows, and no empty area is left below the client.
        # xterm fits the size to the character grid, so the final size can differ from the requested one: the frame's and the client's size must still match.
        time.sleep(1.3)   # the layout after taking under management (about a second) must not get mixed with the program's own resize
        s.x("xdotool", "search", "--name", "new title", "windowsize", "520", "330")

        def client_size():
            m = re.search(r"Geometry: (\d+)x(\d+)", s.x("xdotool", "search", "--name", "new title", "getwindowgeometry"))
            return (int(m.group(1)), int(m.group(2))) if m else None

        def synced():
            w_ = s.win("new title")
            return w_ is not None and client_size() == (w_["width"], w_["height"]) and w_["width"] > 400
        check(wait_for(synced, 5), "the program's own resize: the frame and the client window stay the same size", (client_size(), {k: (s.win("new title") or {}).get(k) for k in ("width", "height")}))

        # maximize and restore
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:new title", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "maximized"), "the maximize button maximizes the X11 window")
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:new title", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "normal"), "a new press restores it")

        # minimize
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:new title", "object": "btn:minimize", "method": "click"})
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "minimized"), "the minimize button minimizes the window")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("new title")["xid"]})
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "normal"), "activation restores a minimized one")

        # attention request (_NET_WM_STATE_DEMANDS_ATTENTION) and full screen (_NET_WM_STATE_FULLSCREEN)
        with open(os.path.join(SPEC, "qml", "taskbar.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "taskbar", "source": f.read(), "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
        xterm(s, "second")
        wait_for(lambda: s.win("second"))
        # 1) WM_HINTS urgency: xterm sets it on the bell (bellIsUrgent)
        s.app("xterm", "-T", "bell", "-xrm", "XTerm*bellIsUrgent: true", "-e", "sh", "-c", "sleep 1.5; printf '\\a'; sleep 60")
        wait_for(lambda: s.win("bell"))
        xterm(s, "covering")   # the newest window is active, so bell is not
        wait_for(lambda: s.win("covering"))
        check(wait_for(lambda: (s.win("bell") or {}).get("urgent") is True, 8), "WM_HINTS urgency marks the window (urgent)")
        def task_urgent(title):
            s.c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "tasks"})
            m = s.c.expect("debug_qml", 1.5)
            return [t["urgent"] for t in (m or {}).get("value") or [] if t["title"] == title]
        check(wait_for(lambda: task_urgent("bell") == [True]), "the taskbar button gets the urgent state")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("bell")["xid"]})
        check(wait_for(lambda: (s.win("bell") or {}).get("urgent") is False and task_urgent("bell") == [False]), "activation acknowledges the attention request")
        # 2) _NET_WM_STATE_DEMANDS_ATTENTION (a ClientMessage to the root)
        import xcffib, xcffib.xproto as xp, struct
        conn = xcffib.connect(s.display)
        root = conn.get_setup().roots[0].root
        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom
        target = s.win("new title")["xid"]
        def state_msg(action, name):
            ev = struct.pack("BBHII", 33, 32, 0, target, atom("_NET_WM_STATE")) + struct.pack("5I", action, atom(name), 0, 1, 0)
            conn.core.SendEvent(False, root, xp.EventMask.SubstructureRedirect | xp.EventMask.SubstructureNotify, ev)
            conn.flush()
        state_msg(1, "_NET_WM_STATE_DEMANDS_ATTENTION")
        check(wait_for(lambda: (s.win("new title") or {}).get("urgent") is True), "_NET_WM_STATE_DEMANDS_ATTENTION marks the window")
        state_msg(0, "_NET_WM_STATE_DEMANDS_ATTENTION")
        check(wait_for(lambda: (s.win("new title") or {}).get("urgent") is False), "removing acknowledges it")
        xid = hex(target)
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "maximized"), "fullscreen fills the desktop area (maximize)")
        s.x("wmctrl", "-i", "-r", xid, "-b", "remove,fullscreen")
        check(wait_for(lambda: (s.win("new title") or {}).get("state") == "normal"), "removing fullscreen restores the window")

        # a frameless rule
        s.c.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "bare"}, "decorated": False}]})
        s.c.expect("wm_rules", 1)
        xterm(s, "bare")
        w2 = wait_for(lambda: s.win("bare"))
        check(w2 is not None and w2["decorated"] is False and qget(s.c, "@frame:bare", "title", "text") is None, "the rule decorated=false overrides the QML frame", w2)

        # closing sends WM_DELETE_WINDOW: xterm ends
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:new title", "object": "btn:close", "method": "click"})
        check(wait_for(lambda: s.win("new title") is None, 6) and wait_for(lambda: p.poll() is not None, 6), "the close button closes the window and the program gets WM_DELETE_WINDOW")
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
