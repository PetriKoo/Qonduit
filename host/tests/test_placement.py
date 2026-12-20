#!/usr/bin/env python3
"""Window placement: the position the program asks for (WM_NORMAL_HINTS USPosition/PPosition) is respected instead of cascading, and
a notification window (_NET_WM_WINDOW_TYPE_NOTIFICATION) is by default frameless, without a taskbar button and focus, at the requested position.

Usage (from the project's root):  python3 host/tests/test_placement.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_wm import Session, wait_for
from testlib import Results

R = Results()
check = R.check

TK = ("import tkinter as t, time\nr = t.Tk()\nr.withdraw()\nd = t.Toplevel(r)\nd.title('{title}')\n{extra}d.geometry('{geom}')\nd.update()\ntime.sleep(30)")


def main():
    s = Session()
    try:
        # an ordinary window with a position (tk sets USPosition): respected
        s.app("python3", "-c", TK.format(title="placed", extra="", geom="300x200+400+250"))
        w = wait_for(lambda: s.win("placed"), 20)
        check(w and abs(w["x"] - 400) <= 2 and abs(w["y"] - 250) <= 2, "the position the program asks for is respected (no cascading)", w)
        # a position outside the screen is limited to the work area
        s.app("python3", "-c", TK.format(title="outside", extra="", geom="300x200+5000+5000"))
        o = wait_for(lambda: s.win("outside"), 20)
        check(o and o["x"] < 1280 - 90 and o["y"] < 800 - 30, "a position outside the screen is limited to be visible", o)
        # a notification window
        before = next((x for x in s.windows() if x.get("active")), None)
        s.app("python3", "-c", TK.format(title="notice", extra="d.attributes('-type', 'notification')\n", geom="200x80+1000+20"))
        n = wait_for(lambda: s.win("notice"), 20)
        check(n and n["type"] == "notification", "the notification is recognized", n)
        check(n and n["decorated"] is False and n["taskbar"] is False, "the notification has no frame and no taskbar button", n)
        check(n and abs(n["x"] - 1000) <= 2 and abs(n["y"] - 20) <= 2, "the notification is at the requested position", n)
        check(n and n["active"] is False, "the notification does not take the focus", n)
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
