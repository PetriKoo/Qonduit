#!/usr/bin/env python3
"""Qonduit's theme and texts (protocol.md chapter 9): defaults, partial updates, validation, layers,
updating open views on the fly. The comparison with PKDesktop's spec/theme.xml and strings.xml: tests/test_spec_defaults.py.

Usage (from the project's root):  python3 host/tests/test_ui.py
"""
import os
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def png(path, w=8, h=8, rgb=(200, 30, 30)):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Probe:
    def __init__(self, client):
        self.c = client

    def theme(self):
        self.c.send({"action": "debug_theme"})
        return self.c.expect("debug_theme")

    def ui(self):
        self.c.send({"action": "debug_ui"})
        return self.c.expect("debug_ui")

    def send_and_error(self, msg):
        """Sends a command and returns a possible error event (or None)."""
        self.c.send(msg)
        self.c.send({"action": "debug_ui"})
        while True:
            m = self.c.recv()
            if m is None:
                return None
            if m.get("event") == "debug_ui":
                return None
            if m.get("event") == "error":
                self.c.expect("debug_ui")
                return m


def main():
    with running_host() as (sock, cache, run):
        a = Client(sock)
        a.hello("a")
        pa = Probe(a)
        base = pa.theme()
        defaults_theme, defaults_strings = base["theme"], base["strings"]

        # --- defaults ---
        check(defaults_theme["colors"]["accent"] == "#4F7CFFFF" and defaults_theme["metrics"]["taskbar_height"] == 48
              and defaults_theme["timing"]["drop_timeout"] == 10000 and defaults_theme["wallpaper"]["type"] == "gradient",
              "the default theme", defaults_theme["colors"]["accent"])
        check(defaults_strings["taskbar.start"] == "Start" and defaults_strings["button.ok"] == "OK"
              and "login.title" not in defaults_strings and len(defaults_strings) >= 20, "the default texts")
        ui = pa.ui()
        check(ui["taskbar"]["start"] == "Start" and ui["taskbar"]["height"] == 48, "the taskbar uses the defaults", ui["taskbar"])

        # --- a partial theme, updating on the fly ---
        err = pa.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#E11D48"}, "metrics": {"taskbar_height": 64}}})
        check(err is None, "a valid theme gives no error", err)
        t = pa.theme()["theme"]
        check(t["colors"]["accent"] == "#E11D48FF" and t["metrics"]["taskbar_height"] == 64, "the values change", t["metrics"]["taskbar_height"])
        check(t["colors"]["text"] == defaults_theme["colors"]["text"] and t["metrics"]["card_radius"] == 28, "the other values stay at their defaults")
        check(pa.ui()["taskbar"]["height"] == 64, "the taskbar's height is updated at once")
        err = pa.send_and_error({"action": "set_theme", "theme": {"metrics": {"card_radius": 20}}})
        t = pa.theme()["theme"]
        check(t["metrics"]["taskbar_height"] == 64 and t["metrics"]["card_radius"] == 20 and t["colors"]["accent"] == "#E11D48FF",
              "partial updates accumulate")

        # --- color formats ---
        pa.send_and_error({"action": "set_theme", "theme": {"colors": {"text": "rgb(1,2,3)", "text_muted": "rgba(10,20,30,0.5)",
                                                                       "error": "#abc", "notice": "red", "panel_bg": "#11223344"}}})
        cl = pa.theme()["theme"]["colors"]
        check(cl["text"] == "#010203FF" and cl["text_muted"] == "#0A141E80" and cl["error"] == "#AABBCCFF"
              and cl["notice"] == "#FF0000FF" and cl["panel_bg"] == "#11223344", "the color formats are normalized", cl)

        # --- validation: an invalid value rejects the whole message ---
        before = pa.theme()["theme"]
        for name, payload in [
            ("invalid color", {"colors": {"accent": "not-a-color", "text": "#000000"}}),
            ("too large a dimension", {"metrics": {"taskbar_height": 5000, "card_radius": 20}}),
            ("a float as a dimension", {"metrics": {"taskbar_height": 50.5}}),
            ("a time out of range", {"timing": {"drop_timeout": 5}}),
            ("font size", {"font": {"size": 99}}),
            ("wallpaper type", {"wallpaper": {"type": "video"}}),
            ("wallpaper path", {"wallpaper": {"file": "../secret.png"}}),
            ("empty wallpaper name", {"wallpaper": {"file": ""}}),
            ("glow range", {"wallpaper": {"glows": [{"x": 2, "y": 0, "radius": 1, "color": "#fff"}]}}),
            ("too many glows", {"wallpaper": {"glows": [{"x": .5, "y": .5, "radius": 1, "color": "#fff"}] * 9}}),
            ("a part is not an object", {"colors": "red"}),
        ]:
            e = pa.send_and_error({"action": "set_theme", "theme": payload})
            check(e is not None and e["code"] == "bad_theme", f"error: {name}", e)
        check(pa.theme()["theme"] == before, "a rejected message changes nothing (atomicity)")
        e = pa.send_and_error({"action": "set_theme", "theme": "not an object"})
        check(e and e["code"] == "bad_theme", "theme is not an object", e)

        # --- unknown keys: the known ones are applied ---
        e = pa.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#112233", "missing": "#fff"}, "new_part": {}}})
        check(e and e["code"] == "unknown_theme_keys" and "colors.missing" in e["message"] and "new_part" in e["message"],
              "unknown keys are reported", e)
        check(pa.theme()["theme"]["colors"]["accent"] == "#112233FF", "known keys are applied anyway")

        # --- texts ---
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "Go"}})
        check(e is None, "valid texts", e)
        ui = pa.ui()
        check(ui["taskbar"]["start"] == "Go", "the taskbar's text is updated at once", ui["taskbar"])
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": 5}})
        check(e and e["code"] == "bad_strings", "a text is not a string", e)
        e = pa.send_and_error({"action": "set_strings", "strings": {"no.such": "x", "taskbar.start": "Begin"}})
        check(e and e["code"] == "unknown_string_keys" and pa.theme()["strings"]["taskbar.start"] == "Begin",
              "an unknown text key is reported, the known ones are applied", e)
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "x" * 501}})
        check(e and e["code"] == "bad_strings", "too long a text", e)

        # --- layers: a newer one wins, ending undoes ---
        b = Client(sock)
        b.hello("b")
        pb = Probe(b)
        pb.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#00FF00"}}})
        pb.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "B-start"}})
        check(pa.theme()["theme"]["colors"]["accent"] == "#00FF00FF" and pa.theme()["strings"]["taskbar.start"] == "B-start",
              "the newer module's layer wins")
        check(pa.theme()["theme"]["metrics"]["card_radius"] == 20, "the older module's other settings stay")
        b.sock.close()
        time.sleep(0.4)
        check(pa.theme()["theme"]["colors"]["accent"] == "#112233FF" and pa.theme()["strings"]["taskbar.start"] == "Begin",
              "when the module ends its layer is undone")
        # wallpaper and font
        os.makedirs(os.path.join(cache, "wallpapers"), exist_ok=True)
        png(os.path.join(cache, "wallpapers", "sky.png"))
        e = pa.send_and_error({"action": "set_theme", "theme": {"wallpaper": {"type": "image", "file": "sky.png", "mode": "tile"},
                                                                 "font": {"family": "DejaVu Sans", "size": 14}}})
        ui = pa.ui()
        check(e is None and ui["wallpaper"] == "image" and ui["wallpaper_loaded"] is True, "the wallpaper is loaded from the cache directory", (e, ui))
        check(ui["font_size"] == 14, "the font size is updated", ui["font_size"])
        pa.send_and_error({"action": "set_theme", "theme": {"wallpaper": {"file": "missing.png"}}})
        ui = pa.ui()
        check(ui["wallpaper"] == "image" and ui["wallpaper_loaded"] is False, "a missing image does not crash (a gradient instead)", ui)

        # --- when all end the defaults come back ---
        a.sock.close()
        time.sleep(0.4)
        c = Client(sock)
        c.hello("c")
        pc = Probe(c)
        t = pc.theme()
        check(t["theme"] == defaults_theme and t["strings"] == defaults_strings, "when all modules have ended the defaults come back")
        check(pc.ui()["font_size"] != 14, "the font is restored")

    return R.summary()


sys.exit(main())
