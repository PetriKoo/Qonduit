#!/usr/bin/env python3
"""Window menu commands for other programs' (X11) windows (protocol 14): task_menu_request gives the xid and the workspace, to_workspace and sticky move
the window to a workspace, above keeps the window on top (also the program's own _NET_WM_STATE_ABOVE request), close closes and kill cuts the program off (a hung
program is ended with SIGKILL). On a Xephyr display (the persistent :77).

Usage (from the project's root):  python3 host/tests/test_taskmenu_x11.py
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check
TOOLS = ["Xephyr", "xterm", "xdotool", "wmctrl", "xprop"]

# A hung program: opens a window, tells its pid and machine, and never reads its X connection (so XKillClient does not end it)
STUBBORN = r'''
import os, socket, struct, sys, time
import xcffib, xcffib.xproto as xp
conn = xcffib.connect(os.environ["DISPLAY"])
setup = conn.get_setup(); root = setup.roots[0].root
def atom(n): return conn.core.InternAtom(False, len(n), n).reply().atom
win = conn.generate_id()
conn.core.CreateWindow(setup.roots[0].root_depth, win, root, 0, 0, 200, 120, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual, xp.CW.BackPixel, [0x884422])
t = b"hung"
conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, len(t), t)
conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_PID"), 6, 32, 1, struct.pack("I", os.getpid()))
h = socket.gethostname().encode()
conn.core.ChangeProperty(xp.PropMode.Replace, win, 36, 31, 8, len(h), h)   # WM_CLIENT_MACHINE
conn.core.MapWindow(win); conn.flush()
print("ready", flush=True)
while True:
    time.sleep(0.2)
'''


def main():
    missing = [t for t in TOOLS if not shutil.which(t)]
    try:
        import xcffib
        import xcffib.xproto as xp
    except ImportError:
        missing.append("python3-xcffib")
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    tmp = tempfile.mkdtemp(prefix="pkk")
    try:
        c = s.c
        c.send({"action": "wm_set_workspaces", "count": 3, "names": ["1", "2", "3"]})
        c.send({"action": "task_menu_subscribe"})
        conn = xcffib.connect(s.display)
        root = conn.get_setup().roots[0].root

        def top_of(xid):
            w = xid
            while True:
                tree = conn.core.QueryTree(w).reply()
                if tree.parent == root:
                    return w
                w = tree.parent

        def stack_pos(xid):
            return list(conn.core.QueryTree(root).reply().children).index(top_of(xid))

        a = xterm(s, "window-a")
        b = xterm(s, "window-b")
        wa = wait_for(lambda: s.win("window-a"))
        wb = wait_for(lambda: s.win("window-b"))
        check(wa is not None and wb is not None, "two program windows appear")
        if not (wa and wb):
            return R.summary()

        def request(title):
            """The order of the taskbar's rows is the windows' mapping order (not fixed): the row is looked up by title."""
            for row in range(6):
                c.send({"action": "debug_task_menu", "row": row})
                e = c.expect("task_menu_request", 2)
                if e is None or e["title"] == title:
                    return e
            return None

        ea = request("window-a")
        eb = request("window-b")
        check(ea and ea["owner"] == "x11" and ea["xid"] == wa["xid"] and ea["workspace"] == 0 and ea["above"] is False and ea["sticky"] is False,
              "the request has the xid, workspace, above and sticky", ea)
        ta, tb = ea["task_id"], eb["task_id"]

        # --- workspace and all workspaces ---
        c.send({"action": "task_command", "task_id": ta, "command": "to_workspace", "workspace": 1})
        check(wait_for(lambda: (s.win("window-a") or {}).get("workspace") == 1), "to_workspace moves the window to workspace 2")
        c.send({"action": "task_command", "task_id": ta, "command": "to_workspace", "workspace": 9})
        check((c.expect("error", 1) or {}).get("code") == "bad_command", "an invalid workspace -> bad_command")
        c.send({"action": "task_command", "task_id": ta, "command": "sticky"})
        check(wait_for(lambda: (s.win("window-a") or {}).get("workspace") == -1), "sticky puts the window on all workspaces")
        c.send({"action": "task_command", "task_id": ta, "command": "sticky"})
        check(wait_for(lambda: (s.win("window-a") or {}).get("workspace") == 0), "sticky again returns the window to the current workspace")

        # --- always on top ---
        s.c.send({"action": "wm_activate", "xid": wa["xid"]})
        time.sleep(0.3)
        c.send({"action": "task_command", "task_id": ta, "command": "above", "on": True})
        check(wait_for(lambda: (s.win("window-a") or {}).get("above") is True), "above = true in the wm_window data")
        check("_NET_WM_STATE_ABOVE" in s.x("xprop", "-id", str(wa["xid"]), "_NET_WM_STATE"), "the program's _NET_WM_STATE contains ABOVE")
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.4)
        check(stack_pos(wa["xid"]) > stack_pos(wb["xid"]), "an activated ordinary window stays below the topmost one", (stack_pos(wa["xid"]), stack_pos(wb["xid"])))
        c.send({"action": "task_command", "task_id": ta, "command": "above", "on": False})
        check(wait_for(lambda: (s.win("window-a") or {}).get("above") is False), "above off")
        check("_NET_WM_STATE_ABOVE" not in s.x("xprop", "-id", str(wa["xid"]), "_NET_WM_STATE"), "ABOVE goes away from the program's _NET_WM_STATE")
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.3)
        s.c.send({"action": "wm_activate", "xid": wa["xid"]})
        time.sleep(0.3)
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.4)
        check(stack_pos(wb["xid"]) > stack_pos(wa["xid"]), "without the above state the last activated one is topmost")
        # the program's own request (wmctrl sends a _NET_WM_STATE message as e.g. a media player does)
        s.x("wmctrl", "-i", "-r", hex(wa["xid"]), "-b", "add,above")
        check(wait_for(lambda: (s.win("window-a") or {}).get("above") is True), "the program's _NET_WM_STATE_ABOVE request sets the state")
        s.x("wmctrl", "-i", "-r", hex(wa["xid"]), "-b", "remove,above")
        check(wait_for(lambda: (s.win("window-a") or {}).get("above") is False), "remove,above removes the state")

        # --- closing ---
        c.send({"action": "task_command", "task_id": ta, "command": "close"})
        check(wait_for(lambda: s.win("window-a") is None), "close closes the program's window politely")
        check(wait_for(lambda: a.poll() is not None, 4), "the program ended")

        # --- forced close ---
        c.send({"action": "task_command", "task_id": tb, "command": "kill"})
        check(wait_for(lambda: s.win("window-b") is None), "kill removes the window")
        check(wait_for(lambda: b.poll() is not None, 4), "kill cuts the program's connection and the program ends")

        script = os.path.join(tmp, "stubborn.py")
        with open(script, "w") as f:
            f.write(STUBBORN)
        p = subprocess.Popen([sys.executable, script], env=s.env, stdout=subprocess.PIPE)
        s.procs.append(p)
        check(p.stdout.readline().strip() == b"ready", "the hung test program started")
        w = wait_for(lambda: s.win("hung"))
        check(w is not None, "the hung program's window appears")
        if w:
            e = request("hung")
            c.send({"action": "task_command", "task_id": e["task_id"], "command": "kill"})
            check(wait_for(lambda: s.win("hung") is None), "kill removes the hung window")
            check(wait_for(lambda: p.poll() is not None, 6) and p.returncode == -9, "cutting the connection is not enough: the process is ended with SIGKILL", p.returncode)
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
