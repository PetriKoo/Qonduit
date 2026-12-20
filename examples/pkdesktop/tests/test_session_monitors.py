#!/usr/bin/env python3
"""An ordinary desktop environment on several displays: each non-primary display has its own desktop (the folder .PKDesktop/monitor-<name> in the desktop folder),
the primary display can be chosen from the empty-spot menu, the choice is remembered and the desktops swap places. On a Xephyr display, a temporary home folder. Needs ant jar.

Usage (from the examples/pkdesktop folder):  python3 tests/test_session_monitors.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import HOST, Client, Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)
from test_wm import Session, wait_for

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if not shutil.which("Xephyr") or not os.path.exists(HOST) or not os.path.exists(JAR):
        print("SKIPPED (Xephyr, the host or the jar missing)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkm")
    home = os.path.join(tmp, "home")
    desk = os.path.join(home, "Desk")
    write(os.path.join(home, ".config", "user-dirs.dirs"), 'XDG_DESKTOP_DIR="$HOME/Desk"\n')
    write(os.path.join(desk, "primary.txt"))
    write(os.path.join(desk, ".PKDesktop", "monitor-M2", "onsecond.txt"))
    env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=os.path.join(home, ".local", "share"),
               XDG_DATA_DIRS=os.path.join(tmp, "share"), XDG_CONFIG_DIRS=os.path.join(tmp, "etc"), PKSESSION_AUTOSTART="0",
               PKSESSION_MOUNTINFO=os.path.join(tmp, "mi"), LANG="de_DE.UTF-8")
    write(env["PKSESSION_MOUNTINFO"])
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    mod = None
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"], env=dict(env, QONDUIT_SOCKET=s.sock),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        c = Client(s.sock)
        c.hello("tester")

        def scene():
            c.send({"action": "debug_scene"})
            return c.expect("debug_scene", 2)

        def find(name):
            return next((i for i in scene()["items"] if i["name"] == name and i["client_id"] != 1), None)

        check(wait_for(lambda: find("primary.txt"), 15) is not None, "the main desktop shows the desktop folder")
        d2 = wait_for(lambda: find("M2"), 8)
        check(d2 is not None and d2["type"] == "monitor", "the second display gets its own (hidden) desktop container", d2)
        M = d2["client_id"] if d2 else None
        check(find("M1") is None, "no separate container is created for the primary display")

        def pane_total(cid):
            c.send({"action": "debug_pane_info", "container_id": cid, "client_id": M})
            m = c.expect("debug_pane_info", 2)
            return m["total"] if m else None

        # the container's contents come from the second display's folder and do not show on the main desktop
        check(wait_for(lambda: find("onsecond.txt")) is not None, "a file in the second display's folder appears")
        check(find("onsecond.txt")["parent_id"] == d2["item_id"], "and it belongs to the second display's container")
        check(wait_for(lambda: pane_total(d2["item_id"]) == 1), "the second display's pane has that one file", pane_total(d2["item_id"]))
        c.send({"action": "debug_pane_info", "client_id": M})
        check(c.expect("debug_pane_info", 2)["total"] == 2, "on the main desktop: the file, the trash (the hidden container does not show)")

        # choosing the primary display from the menu
        c.send({"action": "debug_background_menu", "client_id": M, "container_id": "desktop"})
        m = c.expect("debug_menu", 2)
        ids = [i.get("id") for i in (m["items"] if m else [])]
        check("primary:M2" in ids and "primary:M1" not in ids, "the desktop menu has only the choices of non-primary displays", ids)
        c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "primary:M2"})
        check(wait_for(lambda: find("M1") is not None and find("M2") is None, 8), "changing the primary display: M1 gets its own desktop, M2's container goes away")
        check(wait_for(lambda: os.path.isdir(os.path.join(desk, ".PKDesktop", "monitor-M1"))), "M1's folder is created")
        check(os.path.exists(os.path.join(desk, ".PKDesktop", "monitor-M2", "onsecond.txt")), "M2's files stay on the disk")
        check(find("onsecond.txt") is None, "M2's file goes out of view when the primary display changes")
        settings = os.path.join(home, ".config", "pkdesktop", "settings.properties")
        check(wait_for(lambda: os.path.exists(settings) and "primary.monitor=M2" in open(settings, encoding="utf-8").read()), "the primary display is remembered in the settings")
        # creating a file on the second display's desktop
        d1 = find("M1")
        c.send({"action": "debug_request_create", "client_id": M, "parent_id": d1["item_id"], "type": "file", "name": "new.txt", "x": 40, "y": 40})
        check(wait_for(lambda: os.path.exists(os.path.join(desk, ".PKDesktop", "monitor-M1", "new.txt"))), "New file creates the file in the display's own folder")
    finally:
        if mod:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("The module's error output:\n" + err[:1500])
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
