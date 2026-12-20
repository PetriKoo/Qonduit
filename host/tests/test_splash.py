#!/usr/bin/env python3
"""A transparent (ARGB) splash image: without a compositor the alpha would show black, so the host cuts the transparent spots away (XShape) by the alpha channel.
The client is pkprobe --splash-argb: the left half alpha 0, the right one opaque. The rules (type=splash) come over the protocol.

Usage (from the project's root):  python3 host/tests/test_splash.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from test_wm import Session, wait_for
from testlib import HOST, ROOT, Results

R = Results()
check = R.check


def shape_rects(s, xid):
    """The bounding shape of the window's (xid) parent (the container) as rectangles; None if there is no shape."""
    import xcffib
    import xcffib.shape
    import xcffib.xproto
    conn = xcffib.connect(s.display)
    conn.shape = conn(xcffib.shape.key)
    top = conn.core.QueryTree(xid).reply().parent   # the top-level frame (the shape is on it)
    r = conn.shape.GetRectangles(top, xcffib.shape.SK.Bounding).reply()
    return [(q.x, q.y, q.width, q.height) for q in r.rectangles], top


def main():
    probe = os.path.join(os.path.dirname(HOST), "pkprobe")
    if not os.path.exists(probe):
        print("SKIPPED (pkprobe missing)")
        return 0
    s = Session()
    try:
        s.c.send({"action": "wm_set_rules", "rules": [{"match": {"type": "splash"}, "place": "center", "decorated": False, "taskbar": False}]})
        check(s.c.expect("error", 0.3) is None, "the splash rule is accepted")
        s.app(probe, "--splash-argb", "--title", "alpha", "--width", "300", "--height", "200", "--exit-after", "20", "--log", "/dev/null")
        w = wait_for(lambda: s.win("alpha"), 15)
        check(w and w["type"] == "splash", "the ARGB splash image is recognized", w)
        check(w and w["decorated"] is False and w["taskbar"] is False, "the splash image is frameless and without a taskbar button", w)
        time.sleep(1.2)
        rects, parent = shape_rects(s, w["xid"])
        xs = [r[0] for r in rects]
        check(rects and min(xs) >= 148 and sum(r[2] * r[3] for r in rects) in range(150 * 200 - 400, 150 * 200 + 400),
              "the transparent left half is cut away, only the right half stays", rects[:4])
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
