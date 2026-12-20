#!/usr/bin/env python3
"""Dragging a desktop icon with a real mouse (xdotool): the icon stays at the drop position. Regression: the view was not updated when the move did not change the name
or the image, so the icon jumped back to the old position, although the module had saved the new position.

Usage (from the examples/pkdesktop folder):  python3 tests/test_dragdrop.py
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from test_wm import Session, wait_for
from testlib import Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def main():
    if not os.path.exists(JAR):
        print("SKIPPED (ant jar missing)")
        return 0
    try:
        from PIL import Image
    except ImportError:
        print("SKIPPED (PIL missing)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkdrag")
    home = os.path.join(tmp, "home")
    desk = os.path.join(home, "Desktop")
    os.makedirs(desk)
    for n in ("a.txt", "b.txt", "c.txt"):
        with open(os.path.join(desk, n), "w") as f:
            f.write("x")
    extra = dict(HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=os.path.join(home, ".local", "share"), LANG="fi_FI.UTF-8",
                 PKDESKTOP_USER_SPEC=os.path.join(tmp, "no-own"))
    s = Session()
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock, **extra), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        s.procs.append(mod)

        def item(name):
            s.c.send({"action": "debug_scene"})
            sc = s.c.expect("debug_scene", 2)
            return next((i for i in (sc or {"items": []})["items"] if i["name"] == name and i["client_id"] != 1), None)

        check(wait_for(lambda: item("c.txt"), 25) is not None, "the desktop's files appear")
        time.sleep(1.5)
        s.x("xdotool", "mousemove", "400", "400", "click", "1")   # skipping the splash screen
        time.sleep(0.5)

        def shot():
            path = os.path.join(tmp, "k.png")
            s.x("import", "-window", "root", path)
            return Image.open(path).convert("RGB")

        def bright(im, x, y):
            return sum(im.getpixel((x, y))) > 600

        check(not bright(shot(), 500, 295), "the drop position is empty at first")
        s.x("xdotool", "mousemove", "148", "45", "mousedown", "1")   # a.txt is the first file after Roskakori
        for i in range(1, 12):
            s.x("xdotool", "mousemove", str(148 + i * 32), str(45 + i * 23))
            time.sleep(0.04)
        s.x("xdotool", "mouseup", "1")
        moved = wait_for(lambda: (lambda a: a and a.get("x", 0) > 300)(item("a.txt")), 8)
        check(moved, "the module saves the new position", item("a.txt"))
        time.sleep(0.8)
        im = shot()
        check(bright(im, 500, 295), "the icon shows at the drop position (the view was updated)")
        check(bright(im, 148, 45), "the old position was filled by other icons (b.txt)")
        check(not bright(im, 332, 45), "the third position was freed")
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
