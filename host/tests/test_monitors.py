#!/usr/bin/env python3
"""Support for several displays: the shell covers the whole desktop and maximizing fills only the display the window is on (restoring remembers the position and size), snapping to an edge works
at the display's edges and wm_state/wm_move_resize follow the same. The displays are given with the --monitors option (one Xephyr screen split into two "displays"). On a Xephyr display.

Usage (from the project's root):  python3 host/tests/test_monitors.py
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def main():
    missing = [t for t in ["Xephyr", "xterm"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    try:
        with open(os.path.join(SPEC, "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        xterm(s, "machine")
        w = wait_for(lambda: s.win("machine"))
        xid = w["xid"]
        fr = w["frame"]

        def win():
            return s.win("machine")

        def frame_invoke(obj, method="click", args=None):
            m = {"action": "debug_qml_invoke", "window_id": "@frame:machine", "object": obj, "method": method}
            if args:
                m["args"] = args
            s.c.send(m)

        def outer(w_):   # the frame's outer size in desktop-area coordinates
            return (w_["x"] - w_["frame"]["left"], w_["y"] - w_["frame"]["top"], w_["width"] + w_["frame"]["left"] + w_["frame"]["right"],
                    w_["height"] + w_["frame"]["top"] + w_["frame"]["bottom"])

        # the right display
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 700, "y": 120, "width": 300, "height": 200})
        time.sleep(0.4)
        before = outer(win())
        frame_invoke("btn:maximize")
        check(wait_for(lambda: win()["state"] == "maximized"), "the maximize button: state maximized")
        o = outer(win())
        check(o[0] == 640 and o[2] == 640 and o[1] == 0 and o[3] == 800, "maximizing fills only the right display (640..1280); a non-primary display has no taskbar", o)
        frame_invoke("btn:maximize")
        check(wait_for(lambda: win()["state"] == "normal") and outer(win()) == before, "a new press restores the previous size and position", (outer(win()), before))

        # the left display
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 100, "y": 100})
        time.sleep(0.3)
        s.c.send({"action": "wm_state", "xid": xid, "state": "maximized"})
        check(wait_for(lambda: win()["state"] == "maximized"), "wm_state maximized")
        o = outer(win())
        check(o[0] == 0 and o[2] == 640 and o[3] == 752, "on the left (primary) display maximizing fills the display above the taskbar (0..640)", o)
        s.c.send({"action": "wm_state", "xid": xid, "state": "normal"})
        wait_for(lambda: win()["state"] == "normal")

        # wm_move_resize removes the display fill
        s.c.send({"action": "wm_state", "xid": xid, "state": "maximized"})
        wait_for(lambda: win()["state"] == "maximized")
        s.c.send({"action": "wm_move_resize", "xid": xid, "width": 300, "height": 200})
        check(wait_for(lambda: win()["state"] == "normal" and win()["width"] == 300), "setting the size with a command removes the display fill")

        # snapping by display: at the left edge of the right display (x = 640) the window fills the left half of this display
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 900, "y": 150})
        time.sleep(0.3)
        o = outer(win())
        frame_invoke("titlebar", "release", [641 - o[0], 300 - o[1]])
        check(wait_for(lambda: outer(win())[0] == 640 and outer(win())[2] == 320), "dragging to the right display's left edge: this display's left half", outer(win()))
        frame_invoke("titlebar", "release", [1279 - outer(win())[0], 300 - outer(win())[1]])
        check(wait_for(lambda: outer(win())[0] == 960 and outer(win())[2] == 320), "to the right edge: this display's right half", outer(win()))
        s.c.send({"action": "wm_move_resize", "xid": xid, "x": 100, "y": 150})
        time.sleep(0.3)
        o = outer(win())
        frame_invoke("titlebar", "release", [200 - o[0], 0 - o[1]])
        check(wait_for(lambda: win()["state"] == "maximized"), "dragging to the top edge maximizes the window")
        check(outer(win())[0] == 0 and outer(win())[2] == 640, "and it fills the left display", outer(win()))
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
