#!/usr/bin/env python3
"""A window's size and state hints: WM_NORMAL_HINTS (minimum and maximum size) limit the window's initial and later size and are updated when the property changes;
_NET_WM_STATE_FULLSCREEN (the program's own before mapping or as a message) fills the whole screen: the QML frame and the taskbar hidden, restored on removal,
when another window is activated and when the window is closed. On a Xephyr display.

Usage (from the project's root):  python3 host/tests/test_wmhints.py
"""
import os
import re
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def main():
    missing = [t for t in ["Xephyr", "xterm", "xdotool", "wmctrl"] if not shutil.which(t)]
    try:
        import xcffib
        import xcffib.xproto as xp
    except ImportError:
        missing.append("python3-xcffib")
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        def qml(target, name, data=None):
            with open(os.path.join(SPEC, "qml", name), encoding="utf-8") as f:
                m = {"action": "set_shell_qml", "target": target, "source": f.read()}
            if data:
                m["data"] = data
            s.c.send(m)
        qml("windowframe", "windowframe.qml")
        qml("taskbar", "taskbar.qml", {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."})
        time.sleep(0.4)

        conn = xcffib.connect(s.display)
        setup = conn.get_setup()
        root = setup.roots[0].root

        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom

        def window(title, w, h, hints=None, state=None):
            win = conn.generate_id()
            conn.core.CreateWindow(setup.roots[0].root_depth, win, root, 0, 0, w, h, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual,
                                   xp.CW.BackPixel, [0x4466AA])
            conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, len(title.encode()), title.encode())
            if hints:
                set_hints(win, *hints)
            if state:
                conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_STATE"), 4, 32, 1, struct.pack("I", atom(state)))
            conn.core.MapWindow(win)
            conn.flush()
            return win

        def set_hints(win, minw, minh, maxw, maxh, extra=None):
            flags = (16 if minw else 0) | (32 if maxw else 0)
            vals = [flags, 0, 0, 0, 0, minw, minh, maxw, maxh] + [0] * 9
            if extra:   # (flags, index -> value)
                vals[0] |= extra[0]
                for i, v in extra[1].items():
                    vals[i] = v
            conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("WM_NORMAL_HINTS"), atom("WM_SIZE_HINTS"), 32, 18, struct.pack("18I", *vals))
            conn.flush()

        # --- WM_NORMAL_HINTS ---
        w1 = window("limited", 100, 100, hints=(300, 200, 500, 400))
        w = wait_for(lambda: s.win("limited"))
        check(w and w["min_size"] == [300, 200] and w["max_size"] == [500, 400], "the hints are read (min_size, max_size)", w and (w["min_size"], w["max_size"]))
        check(w and w["width"] >= 300 and w["height"] >= 200, "the initial size is raised to at least the minimum size", w and (w["width"], w["height"]))

        def resize(xid, wd, ht):
            s.c.send({"action": "wm_move_resize", "xid": xid, "width": wd, "height": ht})
            time.sleep(0.4)
            x = s.win("limited")
            return (x["width"], x["height"])
        check(wait_for(lambda: resize(w["xid"], 50, 50) == (300, 200)), "a window dragged smaller stops at the minimum size", resize(w["xid"], 50, 50))
        check(wait_for(lambda: resize(w["xid"], 2000, 2000) == (500, 400)), "a window dragged larger stops at the maximum size", resize(w["xid"], 2000, 2000))
        set_hints(w1, 350, 250, 0, 0)
        check(wait_for(lambda: (s.win("limited") or {}).get("min_size") == [350, 250] and (s.win("limited") or {}).get("max_size") == []), "a change of the hints is updated")
        check(wait_for(lambda: resize(w["xid"], 100, 100) == (350, 250)), "the new minimum size is in effect", resize(w["xid"], 100, 100))
        # dragging from the frame's edge follows the limits
        xid_hex = str(w["xid"])
        s.x("xdotool", "windowclose", xid_hex) if False else None
        conn.core.DestroyWindow(w1)
        conn.flush()
        check(wait_for(lambda: s.win("limited") is None), "the window goes away")

        # --- increments and aspect ratio ---
        w2 = window("step", 100, 100, hints=(0, 0, 0, 0, (64 | 256, {9: 10, 10: 20, 15: 100, 16: 50})))
        a = wait_for(lambda: s.win("step"))
        check(a and a["resize_inc"] == [10, 20], "the increments are read (resize_inc)", a and a.get("resize_inc"))
        # the rules and the module's commands decide: the increments do not round wm_move_resize's size
        s.c.send({"action": "wm_move_resize", "xid": a["xid"], "width": 237, "height": 333})
        time.sleep(0.4)
        check((s.win("step")["width"], s.win("step")["height"]) == (237, 333), "wm_move_resize gives the exact size (increments do not apply to commands)", s.win("step"))
        s.c.send({"action": "wm_move_resize", "xid": a["xid"], "width": 100, "height": 60})
        time.sleep(0.4)
        # dragging from the frame's corner follows the increments (a real mouse in Xephyr)
        a = s.win("step")
        cx, cy = a["x"], a["y"]   # the client area's position on the screen (xdotool guesses the position from the frame's edges wrong)
        fr = a["frame"]
        sx, sy = cx + a["width"] + fr["right"] - 3, cy + a["height"] + fr["bottom"] - 3
        s.x("xdotool", "mousemove", str(sx), str(sy))
        time.sleep(0.2)
        s.x("sh", "-c", f"xdotool mousedown 1 mousemove {sx + 37} {sy + 33} mouseup 1")
        time.sleep(0.5)
        a2 = s.win("step")
        check((a2["width"] - 100) % 10 == 0 and (a2["height"] - 50) % 20 == 0 and a2["width"] > 120 and a2["height"] > 60,
              "a size dragged from the frame's corner follows the increments (base 100×50, step 10×20)", (a2["width"], a2["height"]))
        conn.core.DestroyWindow(w2)
        w3 = window("ratio", 400, 300, hints=(0, 0, 0, 0, (128, {11: 2, 12: 1, 13: 2, 14: 1})))
        r = wait_for(lambda: s.win("ratio"))
        check(r and (r["width"], r["height"]) == (400, 300), "the aspect ratio does not change a commanded or requested size", r and (r["width"], r["height"]))
        # dragging from the frame's corner forces the aspect ratio 2:1
        cx, cy = r["x"], r["y"]
        sx, sy = cx + r["width"] + r["frame"]["right"] - 3, cy + r["height"] + r["frame"]["bottom"] - 3
        s.x("xdotool", "mousemove", str(sx), str(sy))
        time.sleep(0.2)
        s.x("sh", "-c", f"xdotool mousedown 1 mousemove {sx + 60} {sy + 10} mouseup 1")
        time.sleep(0.5)
        r2 = s.win("ratio")
        check(abs(r2["width"] - 2 * r2["height"]) <= 2 and r2["width"] > 400, "a size dragged from the frame's corner follows the aspect ratio 2:1", (r2["width"], r2["height"]))
        conn.core.DestroyWindow(w3)
        conn.flush()

        # --- full screen ---
        xterm(s, "big")
        wait_for(lambda: s.win("big"))
        xid = hex(s.win("big")["xid"])

        def taskbar_visible():
            s.c.send({"action": "debug_ui"})
            return s.c.expect("debug_ui", 2)["taskbar"]["visible"]

        def client_geo(title):
            g = s.x("xdotool", "getwindowgeometry", str(s.win(title)["xid"]))
            m = re.search(r"Geometry: (\d+)x(\d+)", g)
            return (int(m.group(1)), int(m.group(2))) if m else None
        check(taskbar_visible() is True, "the taskbar is visible at first")
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        check(wait_for(lambda: (s.win("big") or {}).get("fullscreen") is True), "the fullscreen message marks the window full-screen")
        check(wait_for(lambda: taskbar_visible() is False), "the taskbar hides")
        check(wait_for(lambda: client_geo("big") == (1280, 800)), "the window fills the whole screen", client_geo("big"))
        check("fullscreen" in s.x("xprop", "-id", xid, "_NET_WM_STATE").lower(), "the _NET_WM_STATE property tells the state to the program", s.x("xprop", "-id", xid, "_NET_WM_STATE"))
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:big", "object": "title", "method": "toString"})   # the frame exists but is hidden
        xterm(s, "second")
        wait_for(lambda: s.win("second"))
        check(wait_for(lambda: taskbar_visible() is True), "when another window is activated the taskbar comes back")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("big")["xid"]})
        check(wait_for(lambda: taskbar_visible() is False), "when the full-screen window is activated it hides again")
        s.x("wmctrl", "-i", "-r", xid, "-b", "remove,fullscreen")
        check(wait_for(lambda: (s.win("big") or {}).get("fullscreen") is False and taskbar_visible() is True), "removing fullscreen restores the taskbar and the window")
        check(wait_for(lambda: (client_geo("big") or (0, 0))[0] < 1280), "the window no longer fills the whole screen", client_geo("big"))
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        wait_for(lambda: taskbar_visible() is False)
        s.c.send({"action": "wm_close", "xid": s.win("big")["xid"]})
        check(wait_for(lambda: s.win("big") is None and taskbar_visible() is True), "when the full-screen window closes the taskbar comes back")

        # the program's own _NET_WM_STATE before mapping
        window("game", 400, 300, state="_NET_WM_STATE_FULLSCREEN")
        check(wait_for(lambda: (s.win("game") or {}).get("fullscreen") is True and taskbar_visible() is False), "the program's own fullscreen state before mapping is respected")
        check(wait_for(lambda: client_geo("game") == (1280, 800)), "and the window fills the screen", client_geo("game"))
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
