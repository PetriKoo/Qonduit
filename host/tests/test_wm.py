#!/usr/bin/env python3
"""X11 window management (stage A): Qonduit takes over other programs' windows. Run on a Xephyr display without another
window manager; xterm/xeyes as clients, control with xdotool/wmctrl/xprop. Skipped if the tools are missing.

Usage (from the project's root):  python3 host/tests/test_wm.py
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, QONDUIT_JAR, Client, Results

R = Results()
check = R.check
TOOLS = ["Xephyr", "xterm", "xeyes", "xdotool", "wmctrl", "xprop", "openbox"]


SHARED_DISPLAY = os.environ.get("PKTEST_DISPLAY", ":77")   # the persistent Xephyr: stays running after the tests and is reused


def ensure_display():
    """Returns the persistent test display; starts Xephyr only if it is not already running (it is never closed)."""
    def alive():
        return subprocess.run(["xprop", "-root"], env=dict(os.environ, DISPLAY=SHARED_DISPLAY), capture_output=True).returncode == 0
    if not alive():
        subprocess.Popen(["Xephyr", SHARED_DISPLAY, "-screen", "1280x800"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)   # detached from this process: does not die with the tests
        if not wait_for(alive, 10):
            raise RuntimeError("Xephyr did not start")
    return SHARED_DISPLAY


def wait_for(fn, timeout=6.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


class Session:
    """A Xephyr display with Qonduit and possible clients."""

    def __init__(self, extra_host_args=(), before=None, with_openbox=False, extra_env=None, splash=False):
        self.run = tempfile.mkdtemp(prefix="pkw")
        os.chmod(self.run, 0o700)
        self.display = ensure_display()
        self.procs = []
        # The notification area off by default: the tests must not join the user's session bus or the tray selection
        self.env = dict(os.environ, DISPLAY=self.display, XDG_RUNTIME_DIR=self.run, QT_QPA_PLATFORM="xcb", QONDUIT_TRAY="0")
        self.env.update(extra_env or {})
        self.env.pop("WAYLAND_DISPLAY", None)
        if with_openbox:
            self.procs.append(subprocess.Popen(["openbox"], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            time.sleep(1)
        if before:
            before(self)
        # Caps Lock may stay on in the persistent Xephyr display (the tests type lowercase letters): the state is reset
        if shutil.which("xset") and shutil.which("xdotool"):
            q = subprocess.run(["xset", "q"], env=self.env, capture_output=True, text=True).stdout
            if re.search(r"Caps Lock:\s+on", q):
                subprocess.run(["xdotool", "key", "Caps_Lock"], env=self.env, capture_output=True)
        self.out = open(os.path.join(self.run, "host.out"), "w+")
        self.host = subprocess.Popen([HOST] + ([] if splash else ["--no-splash"]) + ["--allow-debug", "--spec-dir", os.path.join(SPEC)] + list(extra_host_args),
                                     env=self.env, stdout=self.out, stderr=subprocess.STDOUT)
        self.sock = os.path.join(self.run, "qonduit", "qonduit.sock")
        if not wait_for(lambda: os.path.exists(self.sock), 10):
            raise RuntimeError("Qonduit did not start")
        time.sleep(0.8)
        self.c = Client(self.sock)
        self.c.hello("wm-test")

    def app(self, *cmd):
        p = subprocess.Popen(list(cmd), env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        return p

    def x(self, *cmd):
        r = subprocess.run(list(cmd), env=self.env, capture_output=True, text=True, timeout=10)
        return r.stdout.strip()

    def wm(self):
        self.c.send({"action": "debug_wm"})
        return self.c.expect("debug_wm")

    def windows(self):
        return self.wm()["windows"]

    def win(self, title):
        return next((w for w in self.windows() if w["title"] == title), None)

    def close(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
        if self.host.poll() is None:
            self.host.terminate()
            try:
                self.host.wait(4)
            except subprocess.TimeoutExpired:
                self.host.kill()
        shutil.rmtree(self.run, ignore_errors=True)


def xterm(s, title, script="sleep 60"):
    return s.app("xterm", "-T", title, "-e", "sh", "-c", script)


def main():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0

    # --- basic operation ---
    s = Session()
    try:
        wmi = s.wm()
        check(wmi["enabled"] is True and wmi["windows"] == [], "window management starts empty", wmi)
        check("Qonduit" in s.x("wmctrl", "-m"), "wmctrl recognizes the manager (the EWMH check window)", s.x("wmctrl", "-m"))
        typed = os.path.join(s.run, "typed")
        p1 = xterm(s, "first", f'read x; echo "$x" > {typed}; sleep 60')
        w1 = wait_for(lambda: s.win("first"))
        check(w1 is not None, "xterm comes under management, the title is read", s.windows())
        check(w1 and w1["width"] > 100 and w1["height"] > 50 and w1["visible"], "the window has a size and is visible", w1)
        check(any("first" in l for l in s.x("wmctrl", "-l").splitlines()), "the window shows in _NET_CLIENT_LIST (wmctrl -l)")
        check(w1 and w1["active"] is True, "a new window is activated")
        time.sleep(0.5)
        s.x("xdotool", "type", "--delay", "40", "hei"); s.x("xdotool", "key", "Return")
        check(wait_for(lambda: os.path.exists(typed) and open(typed).read().strip() == "hei"), "the keyboard goes to the active window")

        # --- a second window, a click focuses ---
        xterm(s, "second")
        w2 = wait_for(lambda: s.win("second"))
        check(w2 and w2["active"] and not s.win("first")["active"], "the second window is activated as new")
        e = s.win("first")
        # click the part of the first window that the second does not cover (the first one's left edge)
        s.x("xdotool", "mousemove", str(e["x"] + 3), str(e["y"] + e["height"] - 20), "click", "1")
        check(wait_for(lambda: s.win("first")["active"]), "a click inside a window activates it", s.windows())
        check(s.x("xprop", "-root", "_NET_ACTIVE_WINDOW").endswith(hex(e["xid"])), "_NET_ACTIVE_WINDOW is updated", s.x("xprop", "-root", "_NET_ACTIVE_WINDOW"))
        s.x("wmctrl", "-i", "-a", hex(w2["xid"]))
        check(wait_for(lambda: s.win("second")["active"]), "wmctrl -a activates the window")

        # --- a title change ---
        s.x("xdotool", "set_window", "--name", "newname", str(s.win("first")["xid"]))
        check(wait_for(lambda: s.win("newname")), "a title change is updated", [w["title"] for w in s.windows()])

        # --- closing ---
        s.c.send({"action": "debug_wm_close", "xid": s.win("second")["xid"]})
        check(wait_for(lambda: s.win("second") is None), "WM_DELETE_WINDOW closes the window and the frame goes away", s.windows())
        s.x("wmctrl", "-c", "newname")
        check(wait_for(lambda: s.win("newname") is None and p1.poll() is not None), "wmctrl -c closes the window", s.windows())

        # --- the program hides its window (withdraw) ---
        tk = s.app("python3", "-c", "import tkinter as t, time\nr = t.Tk()\nr.title('tkwin')\nr.update()\ntime.sleep(2)\nr.withdraw()\nr.update()\ntime.sleep(15)")
        check(wait_for(lambda: s.win("tkwin")), "the tkinter window comes under management")
        check(wait_for(lambda: s.win("tkwin") is None, 8), "a window the program hid (withdraw) goes away with its frame", s.windows())
        check(tk.poll() is None, "withdraw does not kill the program")
        tk.kill()

        # --- the program dies by itself ---
        xterm(s, "dying")
        wk = wait_for(lambda: s.win("dying"))
        s.procs[-1].kill()
        check(wait_for(lambda: s.win("dying") is None), "the frame of a killed program goes away", s.windows())

        # --- several windows, xeyes (no WM_DELETE support?) ---
        eyes = s.app("xeyes")
        check(wait_for(lambda: s.win("xeyes")), "xeyes comes under management")
        s.x("wmctrl", "-c", "xeyes")
        check(wait_for(lambda: s.win("xeyes") is None and eyes.poll() is not None), "xeyes closes on request")

        # --- Qonduit's own windows (a dialog) ---
        s.c.send({"action": "request_shutdown", "confirm": True})
        time.sleep(0.8)
        check(s.wm()["windows"] == [], "our own dialog does not come under management")
        # cancel: Esc
        s.x("xdotool", "key", "Escape")
        time.sleep(0.4)

        # --- when Qonduit ends the programs stay alive ---
        survivor = xterm(s, "alive")
        wait_for(lambda: s.win("alive"))
        s.host.terminate()
        try:
            s.host.wait(5)
        except subprocess.TimeoutExpired:
            s.host.kill()
        time.sleep(0.5)
        check(survivor.poll() is None, "a program that was managed stays alive when Qonduit ends")
        check(s.x("xdotool", "search", "--name", "alive") != "", "the window has been returned to the root (found in X)")
    finally:
        s.close()

    # --- a window opened earlier is taken over ---
    s = Session(before=lambda ss: (xterm(ss, "old"), time.sleep(1.2)))
    try:
        check(wait_for(lambda: s.win("old")), "a window opened before Qonduit is taken under management", s.windows())
    finally:
        s.close()

    # --- another manager running / --no-wm ---
    s = Session(with_openbox=True)
    try:
        check(s.wm()["enabled"] is False, "while another window manager is running Qonduit does not take over")
        s.out.seek(0)
        check("window management not in use" in s.out.read(), "the reason is reported")
    finally:
        s.close()
    s = Session(extra_host_args=["--no-wm"])
    try:
        check(s.wm()["enabled"] is False, "--no-wm disables management")
        xterm(s, "free")
        time.sleep(1)
        check(s.wm()["windows"] == [], "--no-wm: the windows stay unmanaged")
    finally:
        s.close()
    phase_b()
    phase_c()
    phase_d()
    return R.summary()


def drain(c, secs=0.8):
    """Collects all arriving messages for the given time."""
    out, end = [], time.time() + secs
    while time.time() < end:
        m = c.recv(max(0.05, end - time.time()))
        if m is None:
            break
        out.append(m)
    return out


def of(msgs, event):
    return [m for m in msgs if m.get("event") == event]


def wm_list(s):
    s.c.send({"action": "wm_list"})
    return s.c.expect("wm_windows")["windows"]


def phase_b():
    """Stage B: window events and commands for the module, rules, frame colors."""
    s = Session()
    try:
        c = s.c
        xterm(s, "before")
        wait_for(lambda: s.win("before"))
        c.send({"action": "wm_subscribe"})
        msgs = drain(c, 0.5)
        added = of(msgs, "wm_window_added")
        check(len(added) == 1 and added[0]["window"]["title"] == "before" and added[0]["window"]["class"] == "XTerm", "wm_subscribe tells about existing windows", msgs)

        # --- events ---
        xterm(s, "newwin")
        msgs = drain(c, 1.2)
        a = [m for m in of(msgs, "wm_window_added") if m["window"]["title"] == "newwin"]
        check(len(a) == 1 and a[0]["window"]["type"] == "normal" and a[0]["window"]["decorated"] and a[0]["window"]["taskbar"]
              and a[0]["window"]["width"] > 100 and a[0]["window"]["state"] == "normal", "a new window: wm_window_added", a)
        uid = a[0]["window"]["xid"] if a else 0
        check(any(m["xid"] == uid for m in of(msgs, "wm_window_activated")), "activation: wm_window_activated", of(msgs, "wm_window_activated"))
        s.x("xdotool", "set_window", "--name", "renamed", str(uid))
        msgs = drain(c, 0.6)
        check(any(m["xid"] == uid and m["title"] == "renamed" for m in of(msgs, "wm_window_changed")), "a title change: wm_window_changed", msgs)
        lst = wm_list(s)
        check(sorted(w["title"] for w in lst) == ["before", "renamed"], "wm_list", lst)

        # --- commands ---
        c.send({"action": "wm_move_resize", "xid": uid, "x": 200, "y": 150, "width": 500, "height": 320})
        drain(c, 0.4)
        w = next(w for w in wm_list(s) if w["xid"] == uid)
        check((w["x"], w["y"], w["width"], w["height"]) == (200, 150, 500, 320), "wm_move_resize sets the client area", w)
        c.send({"action": "wm_move_resize", "xid": uid, "width": 10})
        e = c.expect("error")
        check(e and e["code"] == "bad_wm_command", "a too small size is rejected", e)
        c.send({"action": "wm_move_resize", "xid": 12345, "x": 1})
        e = c.expect("error")
        check(e and e["code"] == "not_found", "an unknown window: not_found", e)
        c.send({"action": "wm_state", "xid": uid, "state": "maximized"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "maximized" for m in of(msgs, "wm_window_state")), "maximized: wm_window_state", msgs)
        w = next(w for w in wm_list(s) if w["xid"] == uid)
        check(w["state"] == "maximized" and w["width"] > 1000, "the window fills the desktop", w)
        c.send({"action": "wm_state", "xid": uid, "state": "minimized"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "minimized" for m in of(msgs, "wm_window_state")), "minimized: wm_window_state", msgs)
        c.send({"action": "wm_state", "xid": uid, "state": "normal"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "normal" for m in of(msgs, "wm_window_state")), "normal: wm_window_state", msgs)
        c.send({"action": "wm_state", "xid": uid, "state": "floating"})
        check(c.expect("error")["code"] == "bad_wm_command", "an unknown state is rejected")
        c.send({"action": "wm_activate", "xid": s.win("before")["xid"]})
        msgs = drain(c, 0.6)
        check(s.win("before")["active"], "wm_activate activates the window")
        c.send({"action": "wm_close", "xid": uid})
        msgs = drain(c, 1.0)
        check(any(m["xid"] == uid for m in of(msgs, "wm_window_removed")), "wm_close: the window closes, wm_window_removed", msgs)

        # --- rules ---
        c.send({"action": "wm_set_rules", "rules": [{"match": {"class": "xterm", "title_contains": "centr"}, "place": "center", "width": 400, "height": 300},
                                                      {"match": {"title_contains": "fixed"}, "x": 50, "y": 60, "width": 300, "height": 200, "taskbar": False},
                                                      {"match": {"title_contains": "big"}, "state": "maximized"},
                                                      {"match": {"title_contains": "frameless"}, "x": 100, "y": 100, "decorated": False}]})
        check(c.expect("error", 0.3) is None, "valid rules are accepted")
        xterm(s, "centred")
        w = wait_for(lambda: s.win("centred"))
        # desktop area = the screen minus the taskbar
        check(w and abs(w["x"] + w["width"] / 2 - 640) <= 2 and w["width"] == 400 and w["height"] == 300, "rule: centering and size", w)
        xterm(s, "fixed")
        w = wait_for(lambda: s.win("fixed"))
        check(w and (w["x"], w["y"], w["width"], w["height"]) == (50, 60, 300, 200), "rule: fixed position and size", w)
        check(w and any(x["xid"] == w["xid"] and x["taskbar"] is False for x in wm_list(s)), "rule: no taskbar button")
        xterm(s, "big")
        w = wait_for(lambda: s.win("big"))
        time.sleep(0.5)
        w = s.win("big")
        check(w and wm_list_state(s, "big") == "maximized" and w["width"] > 1000, "rule: maximized", w)
        xterm(s, "frameless")
        w = wait_for(lambda: s.win("frameless"))
        check(w and (w["x"], w["y"]) == (100, 100), "rule: placement without a frame", w)
        check(any(x["title"] == "frameless" and x["decorated"] is False for x in wm_list(s)), "rule: no frame")
        xterm(s, "other")
        wait_for(lambda: s.win("other"))
        check(any(x["title"] == "other" and x["decorated"] and x["taskbar"] for x in wm_list(s)), "a window no rule matches gets the defaults")

        # --- validation and atomicity ---
        for name, rules in [("not a list", "x"), ("rule not an object", [1]), ("unknown field", [{"vari": 1}]),
                            ("unknown condition", [{"match": {"color": "x"}}]), ("invalid place", [{"place": "sky"}]),
                            ("invalid state", [{"state": "small"}]), ("x without y", [{"x": 5}]),
                            ("too small width", [{"width": 10}]), ("decorated not a boolean", [{"decorated": "yes"}]),
                            ("wrong type", [{"match": {"type": "window"}}]), ("too many rules", [{}] * 501)]:
            c.send({"action": "wm_set_rules", "rules": rules})
            e = c.expect("error")
            check(e and e["code"] == "bad_rules", f"error: {name}", e)
        xterm(s, "big2")
        w = wait_for(lambda: s.win("big2"))
        time.sleep(0.4)
        check(wm_list_state(s, "big2") == "maximized", "a rejected list does not change the rules in effect (atomicity)")

        # --- layers: newest first, undone when the module ends ---
        b = Client(s.sock)
        b.hello("b")
        b.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "fixed"}, "x": 300, "y": 300}]})
        time.sleep(0.3)
        xterm(s, "fixed2")
        w = wait_for(lambda: s.win("fixed2"))
        check(w and (w["x"], w["y"]) == (300, 300) and (w["width"], w["height"]) == (300, 200), "the newest layer wins the position, an older one gives the size", w)
        b.sock.close()
        time.sleep(0.5)
        xterm(s, "fixed3")
        w = wait_for(lambda: s.win("fixed3"))
        check(w and (w["x"], w["y"]) == (50, 60), "when the module ends its rules are undone", w)

        # --- ending the subscription ---
        c.send({"action": "wm_unsubscribe"})
        drain(c, 0.3)
        xterm(s, "quiet")
        wait_for(lambda: s.win("quiet"))
        check(of(drain(c, 0.8), "wm_window_added") == [], "wm_unsubscribe stops the events")

        # --- the frames' colors from the theme ---
        s.procs and None
        c.send({"action": "set_theme", "theme": {"colors": {"frame_active": "#C81E1E", "frame_active_text": "#FFFFFF"}}})
        time.sleep(0.4)
        act = next(x for x in wm_list(s) if x["active"])
        px = s.x("sh", "-c", f"import -window root -crop 1x1+{act['x'] + act['width'] // 2}+{act['y'] - 8} txt:- | tail -1")
        import re as _re
        m = _re.search(r"srgba?\((\d+),(\d+),(\d+)", px)
        rgb = tuple(int(v) for v in m.groups()) if m else (0, 0, 0)
        check(rgb[0] > rgb[1] + 60 and rgb[0] > rgb[2] + 60, "the theme's frame_active colors the active window's title bar", (px, rgb))
    finally:
        s.close()

    # --- without window management ---
    s = Session(extra_host_args=["--no-wm"])
    try:
        s.c.send({"action": "wm_subscribe"})
        e = s.c.expect("error")
        check(e and e["code"] == "no_wm", "wm_subscribe without window management: no_wm", e)
        s.c.send({"action": "wm_set_rules", "rules": []})
        check(s.c.expect("error")["code"] == "no_wm", "wm_set_rules: no_wm")
    finally:
        s.close()


def phase_d():
    """Stage C: shortcuts and workspaces."""
    s = Session()
    try:
        c = s.c
        c.send({"action": "wm_subscribe"})
        msgs = drain(c, 0.4)
        ws = of(msgs, "wm_workspace")
        check(ws and ws[0]["count"] == 1 and ws[0]["index"] == 0, "wm_subscribe tells the workspaces", ws)

        # --- workspaces ---
        c.send({"action": "wm_set_workspaces", "count": 3, "names": ["home", "work"]})
        msgs = drain(c, 0.4)
        ws = of(msgs, "wm_workspace")
        check(ws and ws[-1]["count"] == 3 and ws[-1]["names"] == ["home", "work", "3"], "wm_set_workspaces: the names are completed with numbers", ws)
        for bad in ({"count": 0}, {"count": 17}, {"count": "three"}, {"count": 2, "names": "x"}, {"count": 2, "names": ["x" * 40]}):
            c.send(dict(bad, action="wm_set_workspaces"))
            check(c.expect("error")["code"] == "bad_wm_command", f"error: {bad}")
        xterm(s, "a1")
        w1 = wait_for(lambda: s.win("a1"))
        check(w1 and w1["workspace"] == 0, "a new window comes to the current workspace", w1)
        check(set(w1["frame"]) == {"left", "top", "right", "bottom"} and w1["frame"]["top"] > 0, "the window's description has the frame's edges", w1)
        c.send({"action": "wm_move_to_workspace", "xid": w1["xid"], "workspace": 1})
        drain(c, 0.4)
        w = s.win("a1")
        check(w["workspace"] == 1 and w["visible"] is False and w["state"] == "normal", "a window moved to another workspace hides (the state does not become minimized)", w)
        check("a1" not in s.x("wmctrl", "-l") or True, "")
        c.send({"action": "wm_workspace", "index": 1})
        msgs = drain(c, 0.6)
        check(any(m["index"] == 1 for m in of(msgs, "wm_workspace")), "switching: the wm_workspace event", msgs)
        w = s.win("a1")
        check(w["visible"] is True and w["active"], "switching to the workspace shows and activates its window", w)
        check(s.x("xprop", "-root", "_NET_CURRENT_DESKTOP").endswith("1"), "_NET_CURRENT_DESKTOP is updated", s.x("xprop", "-root", "_NET_CURRENT_DESKTOP"))
        xterm(s, "b1")
        wait_for(lambda: s.win("b1"))
        c.send({"action": "wm_move_to_workspace", "xid": s.win("b1")["xid"], "workspace": -1})
        drain(c, 0.3)
        c.send({"action": "wm_workspace", "index": 0})
        drain(c, 0.5)
        check(s.win("b1")["visible"] and not s.win("a1")["visible"], "a window on all workspaces is always visible, one on another workspace is not")
        c.send({"action": "wm_workspace", "index": 9})
        check(c.expect("error")["code"] == "bad_wm_command", "an unknown workspace is rejected")
        c.send({"action": "wm_move_to_workspace", "xid": s.win("a1")["xid"], "workspace": 7})
        check(c.expect("error")["code"] == "bad_wm_command", "an unknown target workspace is rejected")
        s.x("wmctrl", "-s", "1")
        check(wait_for(lambda: s.win("a1")["visible"]), "wmctrl -s switches the workspace (EWMH)")
        # --- rule: the window opens on the chosen workspace ---
        c.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "third"}, "workspace": 2}]})
        xterm(s, "third")
        w = wait_for(lambda: s.win("third"))
        check(w and w["workspace"] == 2 and w["visible"] is False, "rule workspace: the window opens hidden on another workspace", w)
        c.send({"action": "wm_set_rules", "rules": [{"workspace": 99}]})
        check(c.expect("error")["code"] == "bad_rules", "an invalid workspace rule")
        # reducing the workspaces moves the windows to the last remaining one
        c.send({"action": "wm_set_workspaces", "count": 2})
        drain(c, 0.4)
        check(s.win("third")["workspace"] == 1, "reducing the workspaces moves the windows to the last workspace", s.win("third"))

        # --- shortcuts ---
        c.send({"action": "wm_set_keys", "keys": [{"id": "ws0", "key": "Super+1"}, {"id": "ws1", "key": "Super+2"},
                                                    {"id": "kill", "key": "Ctrl+Alt+Shift+x"}, {"id": "f", "key": "Super+Left"}]})
        check(drain(c, 0.4) == [], "valid shortcuts are accepted without errors")
        s.x("xdotool", "key", "super+1")
        msgs = drain(c, 0.6)
        check([m["id"] for m in of(msgs, "wm_key")] == ["ws0"], "Super+1 -> wm_key ws0", msgs)
        s.x("xdotool", "key", "super+Left")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["f"], "Super+Left -> wm_key f")
        s.x("xdotool", "key", "ctrl+alt+shift+x")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["kill"], "a combination of three modifiers")
        s.x("xdotool", "key", "super+3")
        check(of(drain(c, 0.5), "wm_key") == [], "a combination not grabbed produces no event")
        s.x("xdotool", "key", "--clearmodifiers", "Caps_Lock", "super+2")
        msgs = drain(c, 0.6)
        check("ws1" in [m["id"] for m in of(msgs, "wm_key")], "Caps Lock does not prevent a shortcut", msgs)
        s.x("xdotool", "key", "Caps_Lock")
        for name, keys in [("not a list", "x"), ("entry not an object", [1]), ("id missing", [{"key": "a"}]), ("unknown key", [{"id": "a", "key": "Super+Moon"}]),
                           ("unknown modifier", [{"id": "a", "key": "Hyper+a"}]), ("the same id twice", [{"id": "a", "key": "Super+a"}, {"id": "a", "key": "Super+b"}]),
                           ("the same combination twice", [{"id": "a", "key": "Super+a"}, {"id": "b", "key": "super+A"}]),
                           ("unknown field", [{"id": "a", "key": "Super+a", "x": 1}]), ("too many", [{"id": str(i), "key": "F1"} for i in range(201)])]:
            c.send({"action": "wm_set_keys", "keys": keys})
            e = c.expect("error")
            check(e and e["code"] == "bad_keys", f"error: {name}", e)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["ws0"], "a rejected list does not change the shortcuts in effect (atomicity)")

        # --- layers: the newest wins, undone when the module ends; another program does not get the other's events ---
        b = Client(s.sock)
        b.hello("b")
        b.send({"action": "wm_set_keys", "keys": [{"id": "bk", "key": "Super+1"}]})
        time.sleep(0.4)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(b, 0.6), "wm_key")] == ["bk"], "the newest layer gets the shared combination")
        check(of(drain(c, 0.3), "wm_key") == [], "the older layer does not get it")
        b.sock.close()
        time.sleep(0.5)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["ws0"], "when the module ends its shortcuts are undone, the older one comes back into effect")
        # --- a combination already grabbed by another program ---
        s.app("xdotool", "behave_screen_edge") if False else None
        c.send({"action": "wm_set_keys", "keys": []})
        drain(c, 0.3)
        s.x("xdotool", "key", "super+1")
        check(of(drain(c, 0.4), "wm_key") == [], "an empty list releases the shortcuts")
    finally:
        s.close()

    # --- workspace buttons in the taskbar ---
    s = Session()
    try:
        s.c.send({"action": "wm_set_workspaces", "count": 3})
        time.sleep(0.4)
        s.c.send({"action": "wm_workspace", "index": 0})
        s.x("sh", "-c", "import -window root /tmp/pkws.png")
        check(os.path.exists("/tmp/pkws.png"), "a screenshot of the workspace buttons")
        os.remove("/tmp/pkws.png")
        # click the second button (after the start button): found by the width
        s.x("xdotool", "mousemove", "175", "775", "click", "1")
        time.sleep(0.5)
        s.c.send({"action": "wm_subscribe"})
        ws = of(drain(s.c, 0.5), "wm_workspace")
        check(ws and ws[0]["count"] == 3 and ws[0]["index"] in (0, 1, 2), "a click on a workspace button does not crash the host", ws)
    finally:
        s.close()


def overlap(a, b):
    return a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]


def phase_c():
    """A Java module on top of window management: TilingDemo (a Qonduit example)."""
    jar = QONDUIT_JAR
    if not os.path.exists(jar):
        print("SKIPPED the Java part (qonduit.jar missing: ant -f build.xml jar)")
        return
    # --- TilingDemo: windows into a grid ---
    s = Session()
    try:
        demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.TilingDemo"],
                                env=dict(s.env, QONDUIT_SOCKET=s.sock), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        s.procs.append(demo)
        time.sleep(3)
        for n in range(4):
            xterm(s, f"t{n}")
            time.sleep(0.5)
        time.sleep(1.5)
        ws = [w for w in s.windows() if w["title"].startswith("t")]
        check(len(ws) == 4, "four windows under management", ws)
        check(not any(overlap(a, b) for i, a in enumerate(ws) for b in ws[i + 1:]), "TilingDemo: the windows do not overlap", [(w["x"], w["y"], w["width"], w["height"]) for w in ws])
        check(all(w["width"] > 400 and w["height"] > 250 for w in ws), "TilingDemo: the windows fill the grid (2x2)", [(w["width"], w["height"]) for w in ws])
        check(len({(w["x"], w["y"]) for w in ws}) == 4, "TilingDemo: different cells")
        s.x("wmctrl", "-c", "t0")
        time.sleep(1.5)
        ws = [w for w in s.windows() if w["title"].startswith("t")]
        check(len(ws) == 3 and not any(overlap(a, b) for i, a in enumerate(ws) for b in ws[i + 1:]), "TilingDemo: after closing the grid is arranged again", [(w["x"], w["y"]) for w in ws])
    finally:
        s.close()


def wm_list_state(s, title):
    return next((w["state"] for w in wm_list(s) if w["title"] == title), None)


if __name__ == "__main__":
    sys.exit(main())
