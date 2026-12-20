#!/usr/bin/env python3
"""Full-screen views (protocol chapter 8): create_screen, components (clock, image, style), closing (hold,
click, key, module), errors, cleanup when the connection is lost and request_shutdown.

Usage (from the project's root):  python3 host/tests/test_screens.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def screens(c):
    c.send({"action": "debug_state"})
    return [w["window_id"] for w in c.expect("debug_state")["windows"] if w.get("screen")]


def widgets(c, sid):
    c.send({"action": "debug_widgets", "window_id": sid})
    r = c.expect("debug_widgets")
    return r["widgets"] if r else None


def error_of(c, msg):
    """Sends a command and returns a possible error (or None)."""
    c.send(msg)
    c.send({"action": "debug_state"})
    while True:
        m = c.recv()
        if m is None:
            return None
        if m["event"] == "debug_state":
            return None
        if m["event"] == "error":
            c.expect("debug_state")
            return m


def wait_gone(c, sid, timeout=3):
    end = time.time() + timeout
    while time.time() < end:
        if sid not in screens(c):
            return True
        time.sleep(0.05)
    return False


def dismiss(c, sid, kind):
    """Simulates a click or a key; returns (closed, the window_closed event or None)."""
    c.send({"action": "debug_screen_dismiss", "window_id": sid, "kind": kind})
    closed, ev = None, None
    end = time.time() + 2
    while time.time() < end:
        m = c.recv(max(0.1, end - time.time()))
        if m is None:
            break
        if m["event"] == "debug_dismiss":
            closed = m["closed"]
            if not closed:
                break
        elif m["event"] == "window_closed":
            ev = m
            if closed is not None:
                break
        if closed and ev:
            break
    return closed, ev


def screen(sid, **extra):
    m = {"action": "create_screen", "screen_id": sid, "layout": "vbox", "components": [
        {"type": "label", "id": "t", "text": "Hello", "style": "title", "text_align": "center"},
        {"type": "spacer", "size": 12},
        {"type": "button", "id": "b", "text": "Press", "style": "primary", "autofocus": True}]}
    m.update(extra)
    return m


def main():
    with running_host() as (sock, cache, run):
        a = Client(sock)
        a.hello("a")

        # --- creation ---
        check(error_of(a, screen("s1")) is None, "creating a view succeeds")
        check(screens(a) == ["s1"], "the view shows in debug_state", screens(a))
        check(widgets(a, "s1")["t"] == "Hello", "the components are built as in a window")
        e = error_of(a, screen("s1"))
        check(e and e["code"] == "duplicate_window", "the same identifier twice is rejected", e)
        a.send({"action": "set_property", "window_id": "s1", "target_id": "t", "property": "text", "value": "Hi"})
        check(widgets(a, "s1")["t"] == "Hi", "set_property works in a view")
        a.send({"action": "close_window", "window_id": "s1"})
        check(wait_gone(a, "s1"), "close_window closes the view")
        check(a.expect("window_closed", 0.5) is None, "the module's own closing gives no window_closed event")

        # --- errors ---
        for name, msg in [
            ("identifier missing", {"action": "create_screen", "layout": "vbox", "components": []}),
            ("unknown dismiss", screen("e1", dismiss="maybe")),
            ("invalid background", screen("e2", background="not-a-color")),
            ("negative hold", screen("e3", hold=-1)),
            ("hold too large", screen("e4", hold=99999999)),
            ("wrong margins", screen("e5", margins=[1, 2, 3])),
            ("fade not a number", screen("e6", fade_in="fast")),
            ("unknown image", {"action": "create_screen", "screen_id": "e7", "layout": "vbox",
                                 "components": [{"type": "image", "file": "missing.png"}]}),
            ("unknown component", {"action": "create_screen", "screen_id": "e8", "layout": "vbox",
                                        "components": [{"type": "hologram"}]}),
        ]:
            e = error_of(a, msg)
            check(e is not None and e["code"] in ("bad_window", "bad_component"), f"error: {name}", e)
        check(screens(a) == [], "invalid views do not stay visible", screens(a))

        # --- clock and image ---
        m = {"action": "create_screen", "screen_id": "k", "background": "#102030", "layout": "vbox", "margins": [10, 20, 10, 20],
             "components": [{"type": "clock", "id": "c", "format": "HH:mm", "style": "clock_big"},
                            {"type": "image", "id": "i", "file": "logo-mark.png", "width": "20%"}]}
        check(error_of(a, m) is None, "the clock and the image (an image from the spec folder) are accepted")
        txt = widgets(a, "k")["c"]
        check(len(txt) == 5 and txt[2] == ":" and txt[:2].isdigit(), "the clock shows the time", txt)
        a.send({"action": "close_window", "window_id": "k"})
        wait_gone(a, "k")

        # --- closing: dismiss ---
        error_of(a, screen("d0"))
        check(dismiss(a, "d0", "click")[0] is False and screens(a) == ["d0"], "dismiss none: a click does not close")
        a.send({"action": "close_window", "window_id": "d0"})
        wait_gone(a, "d0")

        error_of(a, screen("d1", dismiss="click"))
        check(dismiss(a, "d1", "key")[0] is False, "dismiss click: a key does not close")
        _, e = dismiss(a, "d1", "click")
        check(e and e["window_id"] == "d1" and e["reason"] == "dismissed", "a click closes and tells the reason", e)
        check(wait_gone(a, "d1"), "the view goes away on a click")

        error_of(a, screen("d2", dismiss="key"))
        check(dismiss(a, "d2", "click")[0] is False, "dismiss key: a click does not close")
        _, e = dismiss(a, "d2", "key")
        check(e and e["reason"] == "dismissed", "a key closes", e)

        error_of(a, screen("d3", dismiss="any"))
        closed, e = dismiss(a, "d3", "key")
        check(closed is True and e is not None, "dismiss any: a key closes")

        e = error_of(a, {"action": "debug_screen_dismiss", "window_id": "missing"})
        check(e and e["code"] == "not_found", "an unknown view in a debug action", e)

        # --- closing: hold ---
        t0 = time.time()
        error_of(a, screen("h", fade_in=100, hold=300, fade_out=100))
        e = a.expect("window_closed", 3)
        dt = time.time() - t0
        check(e and e["window_id"] == "h" and e["reason"] == "timeout", "after the hold the view closes by itself (timeout)", e)
        check(0.4 < dt < 2.0, "the timing matches the fades and the hold", round(dt, 2))
        check("h" not in screens(a), "the view has gone away")

        # --- the user's click on the view's button ---
        error_of(a, screen("p"))
        a.send({"action": "debug_click", "window_id": "p", "target_id": "b"})
        e = a.expect("user_action")
        check(e and e["window_id"] == "p" and e["target_id"] == "b" and e["action_type"] == "button_click", "a button in the view sends a user_action", e)

        # --- cleanup when the connection is lost ---
        b = Client(sock)
        b.hello("b")
        error_of(b, screen("bs"))
        check("bs" in screens(a), "the other module's view shows")
        b.sock.close()
        check(wait_gone(a, "bs"), "the view goes away when the module's connection is lost")
        a.send({"action": "close_window", "window_id": "p"})
        wait_gone(a, "p")

        # --- shutdown at once ---
        a.send({"action": "request_shutdown", "confirm": False})
        e = a.expect("shutdown", 3)
        check(e is not None, "request_shutdown without confirmation sends the shutdown event")
    return R.summary()


sys.exit(main())
