#!/usr/bin/env python3
"""The desktop wallpaper as QML (protocol 13.6, target wallpaper): a gradient with glows and an image (fill, tile, center) are drawn the same as the host's own drawing
(the pixels are compared with each other), a theme change updates the background and when the module goes away the host's own drawing comes back. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_wallpaper.py
"""
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def png(path, w, h, rgb):
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def pixels(c, points):
    path = os.path.join(tempfile.gettempdir(), f"pkwall{os.getpid()}.png")
    if os.path.exists(path):
        os.remove(path)
    c.send({"action": "debug_screenshot", "path": path})
    for _ in range(50):
        if os.path.exists(path) and os.path.getsize(path) > 0:
            break
        time.sleep(0.1)
    time.sleep(0.2)
    out = []
    for x, y in points:
        t = subprocess.run(["convert", path, "-crop", "1x1+%d+%d" % (x, y), "txt:-"], capture_output=True, text=True).stdout
        m = re.search(r"srgba?\((\d+),(\d+),(\d+)", t)
        out.append(tuple(int(v) for v in m.groups()) if m else (0, 0, 0))
    os.remove(path)
    return out


def close(a, b, tol=14):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("wallpaper")
        pts = [(8, 8), (640, 370), (1270, 740), (200, 600)]
        theme = {"wallpaper": {"type": "gradient", "mode": "fill", "from": "#FF0000FF", "to": "#0000FFFF",
                               "glows": [{"x": 0.5, "y": 0.5, "radius": 0.4, "color": "#00FF0080"}]}}
        c.send({"action": "set_theme", "theme": theme})
        time.sleep(0.6)
        own = pixels(c, pts)
        check(own[0][0] > 200 and own[2][2] > 200, "the host's own drawing: a gradient from red to blue", own)

        with open(os.path.join(SPEC, "qml", "wallpaper.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "wallpaper", "source": f.read()})
        check(c.expect("error", 0.5) is None, "wallpaper.qml is accepted")
        time.sleep(0.8)
        c.send({"action": "debug_qml", "window_id": "@wallpaper", "object": "", "property": "width"})
        check(c.expect("debug_qml", 2)["value"] > 600, "the QML wallpaper is in use")
        qml = pixels(c, pts)
        check(all(close(a, b) for a, b in zip(own, qml)), "the QML wallpaper matches the host's own drawing (gradient and glow)", (own, qml))

        # a theme change updates
        c.send({"action": "set_theme", "theme": {"wallpaper": {"from": "#00FF00FF", "to": "#FFFF00FF", "glows": []}}})
        time.sleep(0.8)
        q2 = pixels(c, [(8, 8), (1270, 740)])
        check(q2[0][1] > 200 and q2[0][0] < 60 and q2[1][0] > 200 and q2[1][1] > 200, "a theme change updates the QML wallpaper", q2)

        # image: fill, center and tile
        os.makedirs(os.path.join(cache, "wallpapers"), exist_ok=True)
        png(os.path.join(cache, "wallpapers", "green.png"), 16, 16, (20, 200, 60))
        c.send({"action": "set_theme", "theme": {"wallpaper": {"type": "image", "mode": "fill", "file": "green.png"}}})
        time.sleep(1.0)
        fill = pixels(c, [(8, 8), (640, 370), (1270, 740)])
        check(all(close(p, (20, 200, 60), 10) for p in fill), "image fill: the whole background has the image's color", fill)
        c.send({"action": "set_theme", "theme": {"wallpaper": {"mode": "center"}}})
        time.sleep(0.8)
        cen = pixels(c, [(8, 8), (640, 370)])
        check(close(cen[1], (20, 200, 60), 10) and not close(cen[0], (20, 200, 60), 30), "image center: only the middle has the image's color", cen)
        c.send({"action": "set_theme", "theme": {"wallpaper": {"mode": "tile"}}})
        time.sleep(0.8)
        til = pixels(c, [(8, 8), (640, 370), (1270, 740)])
        check(all(close(p, (20, 200, 60), 10) for p in til), "image tile: the whole background", til)

        # the QML goes away: the own drawing comes back
        c.sock.close()
        time.sleep(0.6)
        d = Client(sock)
        d.iconpane = False
        d.hello("second")
        d.send({"action": "debug_qml", "window_id": "@wallpaper", "object": "", "property": "width"})
        check(d.expect("error", 1)["code"] == "not_found", "when the module ends the wallpaper returns to the host's own drawing")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
