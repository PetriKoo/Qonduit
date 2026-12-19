#!/usr/bin/env python3
"""Ikkunan valikon käskyt muiden ohjelmien (X11) ikkunoille (protokolla 14): task_menu_request antaa xid:n ja työtilan, to_workspace ja sticky siirtävät
ikkunan työtilaan, above pitää ikkunan päällimmäisenä (myös ohjelman oma _NET_WM_STATE_ABOVE-pyyntö), close sulkee ja kill katkaisee ohjelman (jumittunut
ohjelma lopetetaan SIGKILL:lla). Xephyr-näytöllä (pysyvä :77).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_taskmenu_x11.py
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

# Jumittunut ohjelma: avaa ikkunan, kertoo pid:nsä ja koneensa, eikä koskaan lue X-yhteyttään (XKillClient ei siis lopeta sitä)
STUBBORN = r'''
import os, socket, struct, sys, time
import xcffib, xcffib.xproto as xp
conn = xcffib.connect(os.environ["DISPLAY"])
setup = conn.get_setup(); root = setup.roots[0].root
def atom(n): return conn.core.InternAtom(False, len(n), n).reply().atom
win = conn.generate_id()
conn.core.CreateWindow(setup.roots[0].root_depth, win, root, 0, 0, 200, 120, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual, xp.CW.BackPixel, [0x884422])
t = b"jumittunut"
conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, len(t), t)
conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_PID"), 6, 32, 1, struct.pack("I", os.getpid()))
h = socket.gethostname().encode()
conn.core.ChangeProperty(xp.PropMode.Replace, win, 36, 31, 8, len(h), h)   # WM_CLIENT_MACHINE
conn.core.MapWindow(win); conn.flush()
print("valmis", flush=True)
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
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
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

        a = xterm(s, "ikkuna-a")
        b = xterm(s, "ikkuna-b")
        wa = wait_for(lambda: s.win("ikkuna-a"))
        wb = wait_for(lambda: s.win("ikkuna-b"))
        check(wa is not None and wb is not None, "kaksi ohjelman ikkunaa ilmestyy")
        if not (wa and wb):
            return R.summary()

        def request(title):
            """Tehtäväpalkin rivien järjestys on ikkunoiden kartoitusjärjestys (ei määrätty): etsitään rivi otsikolla."""
            for row in range(6):
                c.send({"action": "debug_task_menu", "row": row})
                e = c.expect("task_menu_request", 2)
                if e is None or e["title"] == title:
                    return e
            return None

        ea = request("ikkuna-a")
        eb = request("ikkuna-b")
        check(ea and ea["owner"] == "x11" and ea["xid"] == wa["xid"] and ea["workspace"] == 0 and ea["above"] is False and ea["sticky"] is False,
              "pyynnössä on xid, työtila, above ja sticky", ea)
        ta, tb = ea["task_id"], eb["task_id"]

        # --- työtila ja kaikki työtilat ---
        c.send({"action": "task_command", "task_id": ta, "command": "to_workspace", "workspace": 1})
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("workspace") == 1), "to_workspace siirtää ikkunan työtilaan 2")
        c.send({"action": "task_command", "task_id": ta, "command": "to_workspace", "workspace": 9})
        check((c.expect("error", 1) or {}).get("code") == "bad_command", "virheellinen työtila -> bad_command")
        c.send({"action": "task_command", "task_id": ta, "command": "sticky"})
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("workspace") == -1), "sticky asettaa ikkunan kaikkiin työtiloihin")
        c.send({"action": "task_command", "task_id": ta, "command": "sticky"})
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("workspace") == 0), "sticky uudelleen palauttaa ikkunan nykyiseen työtilaan")

        # --- aina päällimmäisenä ---
        s.c.send({"action": "wm_activate", "xid": wa["xid"]})
        time.sleep(0.3)
        c.send({"action": "task_command", "task_id": ta, "command": "above", "on": True})
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("above") is True), "wm_window-tiedoissa above = true")
        check("_NET_WM_STATE_ABOVE" in s.x("xprop", "-id", str(wa["xid"]), "_NET_WM_STATE"), "ohjelman _NET_WM_STATE sisältää ABOVE:n")
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.4)
        check(stack_pos(wa["xid"]) > stack_pos(wb["xid"]), "aktivoitu tavallinen ikkuna jää päällimmäisen alle", (stack_pos(wa["xid"]), stack_pos(wb["xid"])))
        c.send({"action": "task_command", "task_id": ta, "command": "above", "on": False})
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("above") is False), "above pois")
        check("_NET_WM_STATE_ABOVE" not in s.x("xprop", "-id", str(wa["xid"]), "_NET_WM_STATE"), "ABOVE poistuu ohjelman _NET_WM_STATE:sta")
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.3)
        s.c.send({"action": "wm_activate", "xid": wa["xid"]})
        time.sleep(0.3)
        s.c.send({"action": "wm_activate", "xid": wb["xid"]})
        time.sleep(0.4)
        check(stack_pos(wb["xid"]) > stack_pos(wa["xid"]), "ilman above-tilaa viimeksi aktivoitu on päällimmäinen")
        # ohjelman oma pyyntö (wmctrl lähettää _NET_WM_STATE-viestin kuten esim. mediasoitin)
        s.x("wmctrl", "-i", "-r", hex(wa["xid"]), "-b", "add,above")
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("above") is True), "ohjelman _NET_WM_STATE_ABOVE-pyyntö asettaa tilan")
        s.x("wmctrl", "-i", "-r", hex(wa["xid"]), "-b", "remove,above")
        check(wait_for(lambda: (s.win("ikkuna-a") or {}).get("above") is False), "remove,above poistaa tilan")

        # --- sulkeminen ---
        c.send({"action": "task_command", "task_id": ta, "command": "close"})
        check(wait_for(lambda: s.win("ikkuna-a") is None), "close sulkee ohjelman ikkunan kohteliaasti")
        check(wait_for(lambda: a.poll() is not None, 4), "ohjelma päättyi")

        # --- pakotettu sulkeminen ---
        c.send({"action": "task_command", "task_id": tb, "command": "kill"})
        check(wait_for(lambda: s.win("ikkuna-b") is None), "kill poistaa ikkunan")
        check(wait_for(lambda: b.poll() is not None, 4), "kill katkaisee ohjelman yhteyden ja ohjelma päättyy")

        script = os.path.join(tmp, "stubborn.py")
        with open(script, "w") as f:
            f.write(STUBBORN)
        p = subprocess.Popen([sys.executable, script], env=s.env, stdout=subprocess.PIPE)
        s.procs.append(p)
        check(p.stdout.readline().strip() == b"valmis", "jumittunut koeohjelma käynnistyi")
        w = wait_for(lambda: s.win("jumittunut"))
        check(w is not None, "jumittuneen ohjelman ikkuna ilmestyy")
        if w:
            e = request("jumittunut")
            c.send({"action": "task_command", "task_id": e["task_id"], "command": "kill"})
            check(wait_for(lambda: s.win("jumittunut") is None), "kill poistaa jumittuneen ikkunan")
            check(wait_for(lambda: p.poll() is not None, 6) and p.returncode == -9, "yhteyden katkaisu ei riitä: prosessi lopetetaan SIGKILL:lla", p.returncode)
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
