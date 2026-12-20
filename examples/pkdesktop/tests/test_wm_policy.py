#!/usr/bin/env python3
"""The PKDesktop module on top of Qonduit's window management (Xephyr): window rules (spec/windows.xml) and workspaces,
shortcuts and layouts (spec/keys.xml, WmPolicy). Needs ant jar and the tools of test_wm.py.

Usage (from the examples/pkdesktop folder):  python3 tests/test_wm_policy.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import HOST, Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)
from test_wm import TOOLS, Session, drain, of, overlap, wait_for, xterm

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def window_rules():
    """The PKDesktop module reads windows.xml: a dialog and a splash image to the center."""
    jar = JAR
    s = Session()
    tmp = tempfile.mkdtemp(prefix="pkwj")
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock, PKDESKTOP_USER_SPEC=os.path.join(tmp, "no-own")), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)   # the user's own spec folder does not affect the test
        s.procs.append(mod)
        time.sleep(4)
        script = ("import tkinter as t, time\nr = t.Tk()\nr.title('tkroot')\nr.geometry('300x200+10+10')\nr.update()\n"
                  "d = t.Toplevel(r)\nd.title('tkdialog')\nd.transient(r)\nd.geometry('300x200+10+10')\nd.update()\ntime.sleep(30)")
        s.app("python3", "-c", script)
        d = wait_for(lambda: s.win("tkdialog"), 25)
        check(d and d["type"] == "dialog", "a transient window is recognized as a dialog", d)
        check(d and abs(d["x"] + d["width"] / 2 - 640) <= 3 and abs(d["y"] + d["height"] / 2 - 376) <= 3,
              "windows.xml: a dialog is centered (the PKDesktop module's rules)", d)
        r = s.win("tkroot")
        check(r and r["type"] == "normal" and (r["x"], r["y"]) != (d["x"], d["y"]), "an ordinary window is not centered", r)
        # a splash image (_NET_WM_WINDOW_TYPE_SPLASH): recognized, centered, without a frame and a taskbar button (windows.xml)
        sscript = ("import tkinter as t, time\nr = t.Tk()\nr.withdraw()\nd = t.Toplevel(r)\nd.title('tksplash')\nd.attributes('-type', 'splash')\n"
                   "d.geometry('400x250+10+10')\nd.update()\ntime.sleep(30)")
        s.app("python3", "-c", sscript)
        sp = wait_for(lambda: s.win("tksplash"), 25)
        check(sp and sp["type"] == "splash", "the splash image is recognized (splash)", sp)
        check(sp and abs(sp["x"] + sp["width"] / 2 - 640) <= 3 and abs(sp["y"] + sp["height"] / 2 - 376) <= 3, "the splash image is centered", sp)
        check(sp and sp["decorated"] is False and sp["taskbar"] is False, "the splash image has no frame and no taskbar button", sp)
        mod.terminate()
        err = mod.stderr.read().decode().strip()
        check("Reading the window rules" not in err and "no_wm" not in err and "error" not in err.lower(), "the module does not complain about the window rules", err[:200])
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)


def phase_e():
    """The PKDesktop module's policy (spec/keys.xml): workspaces, shortcuts and layouts in Java."""
    jar = JAR
    s = Session()
    tmp = tempfile.mkdtemp(prefix="pkwp")
    try:
        c = s.c
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        s.procs.append(mod)
        c.send({"action": "wm_subscribe"})
        ws = None
        end = time.time() + 12
        while time.time() < end and not (ws and ws["count"] == 4):
            c.send({"action": "wm_list"})
            msgs = drain(c, 0.4)
            ws = (of(msgs, "wm_workspace") or [ws])[-1]
        check(ws and ws["count"] == 4 and ws["names"] == ["1", "2", "3", "4"], "keys.xml: four workspaces", ws)
        time.sleep(0.5)

        def key(k):
            s.x("xdotool", "key", k)
            time.sleep(0.5)

        for n in range(3):
            xterm(s, f"p{n}")
            wait_for(lambda: s.win(f"p{n}"))
            time.sleep(0.3)
        check(all(s.win(f"p{n}")["workspace"] == 0 for n in range(3)), "windows open on the current workspace")

        key("super+2")
        drain(c, 0.3)
        check(not any(s.win(f"p{n}")["visible"] for n in range(3)), "Super+2: workspace 2, the first workspace's windows hidden", s.windows())
        key("super+1")
        check(all(s.win(f"p{n}")["visible"] for n in range(3)), "Super+1: the windows back")
        act = next(w for w in s.windows() if w["active"])
        key("super+shift+2")
        check(s.win(act["title"])["workspace"] == 1 and not s.win(act["title"])["visible"], "Super+Shift+2: the active window moves to workspace 2", s.win(act["title"]))
        key("super+Right")
        check(s.win(act["title"])["visible"], "Super+Right: the next workspace shows the moved window")
        key("super+Left")
        key("alt+Tab")
        a1 = next(w["title"] for w in s.windows() if w["active"])
        key("alt+Tab")
        a2 = next(w["title"] for w in s.windows() if w["active"])
        check(a1 != a2, "Alt+Tab cycles the current workspace's windows", (a1, a2))

        # --- layouts ---
        key("super+t")
        time.sleep(0.8)
        ws0 = [w for w in s.windows() if w["workspace"] == 0 and w["visible"]]
        check(len(ws0) == 2 and not overlap(ws0[0], ws0[1]) and ws0[0]["width"] > 400, "Super+t: a grid (two windows side by side)", [(w["x"], w["y"], w["width"], w["height"]) for w in ws0])
        key("super+t")
        time.sleep(0.8)
        ws0 = sorted([w for w in s.windows() if w["workspace"] == 0 and w["visible"]], key=lambda w: w["x"])
        check(len(ws0) == 2 and not overlap(ws0[0], ws0[1]) and ws0[0]["width"] > ws0[1]["width"], "Super+t: master + stack (the master window wider)", [(w["x"], w["width"]) for w in ws0])
        key("super+t")
        w = next(w for w in s.windows() if w["active"])
        key("super+Up")
        check(s.win(w["title"])["state"] == "maximized", "Super+Up maximizes the active window", s.win(w["title"]))
        key("super+Up")
        check(s.win(w["title"])["state"] == "normal", "Super+Up restores the window")
        key("super+Down")
        check(s.win(w["title"])["state"] == "minimized", "Super+Down minimizes the window", s.win(w["title"]))
        s.c.send({"action": "wm_state", "xid": s.win(w["title"])["xid"], "state": "normal"})
        time.sleep(0.5)
        w = next(w for w in s.windows() if w["active"])
        key("super+q")
        check(wait_for(lambda: s.win(w["title"]) is None), "Super+q closes the active window", s.windows())
        mod.terminate()
        err = mod.stderr.read().decode().strip()
        check("already used by another program" not in err and "settings failed" not in err and "Starting the program failed" not in err, "the module does not complain", err[:300])
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing or not os.path.exists(HOST) or not os.path.exists(JAR):
        print("SKIPPED (missing: " + ", ".join(missing or [p for p in (HOST, JAR) if not os.path.exists(p)]) + ")")
        return 0
    window_rules()
    phase_e()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
