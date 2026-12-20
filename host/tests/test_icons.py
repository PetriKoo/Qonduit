#!/usr/bin/env python3
"""The modules' own icons (protocol.md chapter 7.10): define_icon, the type's and the object's `icon`, replacing, limits, isolation and
cleanup. Runs the host without a display; the pixels are read from the host's screenshot (debug_screenshot).

Usage (from the project's root):  python3 host/tests/test_icons.py
"""
import base64
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from testlib import QONDUIT_JAR, running_host, Client, Results

R = Results()
check = R.check


def png(w, h, rgba):
    """A single-colored RGBA PNG."""
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def b64(b):
    return base64.b64encode(b).decode()


def scene(c):
    c.send({"action": "debug_scene"})
    return {i["item_id"]: i for i in c.expect("debug_scene")["items"]}


SCALE = int(float(os.environ.get("QT_SCALE_FACTOR", "1")))   # the screenshot is in device pixels (HiDPI run)


def pixel(c, x, y):
    """A pixel of the host's display (r, g, b)."""
    path = os.path.join(tempfile.gettempdir(), f"pkicon{os.getpid()}.png")
    c.send({"action": "debug_screenshot", "path": path})
    for _ in range(50):
        if os.path.exists(path) and os.path.getsize(path) > 0:
            break
        time.sleep(0.1)
    time.sleep(0.2)
    out = subprocess.run(["convert", path, "-crop", "1x1+%d+%d" % (x * SCALE, y * SCALE), "txt:-"], capture_output=True, text=True).stdout
    os.remove(path)
    import re
    m = re.search(r"srgba?\((\d+),(\d+),(\d+)", out)
    return tuple(int(v) for v in m.groups()) if m else (0, 0, 0)


def err(c, **msg):
    c.send(msg)
    return c.expect("error")


def near(rgb, want, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(rgb, want))


# the icon's center on the display: the entry's position + (cell width/2, 8 + image size/2)
def center(x, y):
    return x + 46, y + 8 + 24


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("icons")
        RED, BLUE, GREEN = png(64, 64, (220, 20, 20, 255)), png(64, 64, (20, 20, 220, 255)), png(48, 48, (20, 220, 20, 255))

        # --- definition and use ---
        c.send({"action": "define_icon", "icon": "red", "data": b64(RED)})
        c.send({"action": "define_icon", "icon": "blue.png", "data": b64(BLUE)})
        c.send({"action": "define_icon", "icon": "crème-brûlée-ö_1.v2", "data": b64(GREEN)})   # non-ASCII letters are accepted
        check(c.expect("error", 0.3) is None, "valid images are accepted")
        c.send({"action": "define_type", "type": "product", "icon": "red"})
        c.send({"action": "item_add", "item_id": "a", "type": "product", "name": "Type's image", "x": 20, "y": 30})
        c.send({"action": "item_add", "item_id": "b", "type": "product", "name": "Own image", "x": 200, "y": 30, "icon": "blue.png"})
        c.send({"action": "item_add", "item_id": "c", "type": "product", "name": "Missing", "x": 380, "y": 30, "icon": "missing"})
        c.send({"action": "item_add", "item_id": "d", "type": "product", "name": "File", "x": 560, "y": 30, "icon": "user.png"})
        time.sleep(0.4)
        sc = scene(c)
        check([sc[i]["icon_source"] for i in "abcd"] == ["module", "module", "module", "file"], "the icon's source: type, object, a missing one falls back to the type, the host's file", [sc[i]["icon_source"] for i in "abcd"])
        check(sc["b"]["icon"] == "blue.png" and sc["a"]["icon"] == "", "the object's icon shows in the state")
        check(near(pixel(c, *center(20, 30)), (220, 20, 20)), "the type's icon is drawn on the screen (red)", pixel(c, *center(20, 30)))
        check(near(pixel(c, *center(200, 30)), (20, 20, 220)), "the object's own icon wins over the type's icon (blue)", pixel(c, *center(200, 30)))
        check(near(pixel(c, *center(380, 30)), (220, 20, 20)), "an unknown object icon: the type's icon")

        # --- replacing updates the icons at once ---
        c.send({"action": "define_icon", "icon": "red", "data": b64(GREEN)})
        time.sleep(0.4)
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "replacing an image updates the icons that use it (green)", pixel(c, *center(20, 30)))
        check(near(pixel(c, *center(200, 30)), (20, 20, 220)), "the other image does not change")

        # --- item_update ---
        c.send({"action": "item_update", "item_id": "a", "icon": "blue.png"})
        time.sleep(0.3)
        check(near(pixel(c, *center(20, 30)), (20, 20, 220)), "item_update icon changes the icon")
        c.send({"action": "item_update", "item_id": "a", "icon": ""})
        time.sleep(0.3)
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "an empty icon brings back the type's icon")

        # --- errors ---
        for name, msg in [("name missing", {"action": "define_icon", "data": b64(RED)}),
                          ("a path in the name", {"action": "define_icon", "icon": "../x.png", "data": b64(RED)}),
                          ("a dot at the start", {"action": "define_icon", "icon": ".hidden", "data": b64(RED)}),
                          ("too long name", {"action": "define_icon", "icon": "a" * 65, "data": b64(RED)}),
                          ("data not a string", {"action": "define_icon", "icon": "x", "data": 5}),
                          ("invalid base64", {"action": "define_icon", "icon": "x", "data": "@@@@"}),
                          ("empty data", {"action": "define_icon", "icon": "x", "data": ""}),
                          ("not an image", {"action": "define_icon", "icon": "x", "data": b64("this is not an image".encode())}),
                          ("svg not supported", {"action": "define_icon", "icon": "x", "data": b64(b"<svg xmlns='http://www.w3.org/2000/svg' width='8' height='8'/>")}),
                          ("too big an image", {"action": "define_icon", "icon": "x", "data": b64(png(1100, 4, (1, 2, 3, 255)))}),
                          ("too large a file", {"action": "define_icon", "icon": "x", "data": b64(png(700, 700, (1, 2, 3, 255)) + os.urandom(600 * 1024))})]:
            e = err(c, **msg)
            check(e and e["code"] == "bad_icon", f"error: {name}", e)
        e = err(c, action="item_add", item_id="z", type="product", name="Z", icon="../bad")
        check(e and e["code"] == "bad_item", "an invalid icon name of an object is rejected", e)
        e = err(c, action="item_update", item_id="a", icon=5)
        check(e and e["code"] == "bad_item", "item_update: icon not a string")
        check(scene(c)["a"]["icon_source"] == "module", "the errors change nothing")

        # --- limits: the number of images ---
        for i in range(500):
            c.send({"action": "define_icon", "icon": f"n{i}", "data": b64(png(2, 2, (i % 256, 0, 0, 255)))})
        e = c.expect("error", 3)
        check(e is not None and e["code"] == "bad_icon" and "too many" in e["message"], "at most 500 icons per module", e)

        # --- isolation and cleanup ---
        b = Client(sock_path)
        b.hello("second")
        b.send({"action": "define_type", "type": "product", "icon": "red"})
        b.send({"action": "item_add", "item_id": "x", "type": "product", "name": "B's product", "x": 20, "y": 200, "icon": "blue.png"})
        time.sleep(0.4)
        sb = scene(b)
        check(sb["x"]["icon_source"] == "placeholder", "another module's icons do not show (separate namespaces)", sb["x"])
        b.send({"action": "define_icon", "icon": "red", "data": b64(png(32, 32, (250, 250, 20, 255)))})
        time.sleep(0.4)
        check(near(pixel(c, *center(20, 200)), (250, 250, 20)), "B's own image with the same name (yellow)")
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "A's image does not change by B's definition")
        b.sock.close()
        time.sleep(0.5)
        check("x" not in scene(c), "when the module ends its objects go away")
        b2 = Client(sock_path)
        b2.hello("third")
        b2.send({"action": "define_type", "type": "product", "icon": "red"})
        b2.send({"action": "item_add", "item_id": "x", "type": "product", "name": "New", "x": 20, "y": 200})
        time.sleep(0.4)
        check(scene(b2)["x"]["icon_source"] == "placeholder", "the ended module's icons have been cleaned up")

    # --- a Java module sends icons drawn with Java2D (IconDemo) ---
    jar = QONDUIT_JAR
    if os.path.exists(jar):
        with running_host() as (sock_path, cache, run):
            c = Client(sock_path)
            c.hello("observer")
            demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.IconDemo"],
                                    env=dict(os.environ, QONDUIT_SOCKET=sock_path), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                end = time.time() + 15
                sc = {}
                while time.time() < end and "p-Apple" not in sc:
                    time.sleep(0.3)
                    sc = scene(c)
                time.sleep(0.5)
                sc = scene(c)
                check({sc[i]["icon_source"] for i in sc} == {"module"}, "IconDemo: all icons come from the module", {i: sc[i]["icon_source"] for i in sc})
                check(len(sc) == 6 and sc["p-Apple"]["icon"] == "product-Apple", "IconDemo: the products have their own icons", len(sc))
                cx, cy = center(140, 20)
                check(near(pixel(c, cx - 16, cy + 10), (224, 68, 62), 45), "IconDemo: Apple is red", pixel(c, cx - 16, cy + 10))
                cx, cy = center(250, 20)
                check(near(pixel(c, cx - 16, cy + 10), (124, 181, 24), 45), "IconDemo: Pear is green", pixel(c, cx - 16, cy + 10))
            finally:
                demo.terminate()
                err_out = demo.stderr.read().decode().strip()
                check("error" not in err_out.lower(), "IconDemo gets no errors from the host", err_out[:200])
    return R.summary()


sys.exit(main())
