#!/usr/bin/env python3
"""The PKDesktop module's menus on top of Qonduit (spec/menus.xml and types.xml): the Start menu before and after
logging in, starting a module from the menu, the icons' menus and logging out. Needs ant jar.

Usage (from the examples/pkdesktop folder):  python3 tests/test_menus_module.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, login_do, login_state, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def dbg_menu(c, action, **kw):
    c.send({"action": action, **kw})
    m = c.expect("debug_menu")
    return m["items"] if m else None


def sub(items):
    """The entries in a short form: (type, id/title)."""
    return [(i["type"], i.get("id") or i.get("label", "")) for i in items]


def module_tests():
    if not os.path.exists(JAR):
        print("SKIPPED (missing: the jar, run ant jar): the module's menu tests")
        return
    tmp = tempfile.mkdtemp(prefix="pkm")
    cfg = os.path.join(tmp, "config")
    os.makedirs(os.path.join(cfg, "qonduit", "modules"))
    marker = os.path.join(tmp, "launched.txt")
    open(os.path.join(cfg, "qonduit", "modules", "tester.json"), "w", encoding="utf-8").write(
        '{"name":"Test module","command":["sh","-c","echo $QONDUIT_SOCKET > ' + marker + '"]}')
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--users-dir", os.path.join(tmp, "users")],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, XDG_CONFIG_HOME=cfg), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            c.hello("watcher")
            end = time.time() + 20
            while time.time() < end:
                c.send({"action": "debug_state"})
                if login_state(c)["visible"]:
                    break
                time.sleep(0.2)
            before = dbg_menu(c, "debug_start_menu")
            names = [(i["type"], i.get("id") or i.get("label")) for i in before]
            check([i.get("id") for i in before if i["type"] == "item"] == ["launch:0", ""] and before[-1]["action"] == "shutdown"
                  and not any(i["type"] == "header" for i in before) and not any(i.get("id") == "logout" for i in before),
                  "before logging in: the modules and Shut down, no header and no log-out", names)
            # log in
            check(login_do(c, "create", "tester", "password1", "password1"), "the login screen answers")
            end = time.time() + 15
            after = []
            while time.time() < end:
                after = dbg_menu(c, "debug_start_menu")
                if any(i["type"] == "header" for i in after):
                    break
                time.sleep(0.2)
            check(after and after[0]["type"] == "header" and after[0]["label"] == "tester" and any(i.get("id") == "logout" for i in after),
                  "for a logged-in user: the header {user} and Log out", [(i["type"], i.get("label")) for i in after])
            check(sub(after)[:2] == [("header", "tester"), ("separator", "")] and after[-1]["action"] == "shutdown", "the menu's order follows menus.xml", sub(after))
            # starting a module from the menu
            c.send({"action": "debug_start_click", "id": "launch:0"})
            end = time.time() + 5
            while time.time() < end and not os.path.exists(marker):
                time.sleep(0.1)
            check(os.path.exists(marker) and open(marker).read().strip() == sock, "the start menu starts the module and gives QONDUIT_SOCKET")
            # the icon menus from types.xml
            c.send({"action": "debug_scene"})
            items = {i["name"]: i for i in c.expect("debug_scene")["items"]}
            M = items["Report"]["client_id"]
            rep = dbg_menu(c, "debug_item_menu", client_id=M, item_id=items["Report"]["item_id"])
            check([(i["id"], i["label"]) for i in rep] == [("open", "Run"), ("rename", "Rename…"), ("delete", "Delete…")], "the subprogram's menu from types.xml (Run)", rep)
            per = dbg_menu(c, "debug_item_menu", client_id=M, item_id=items["Petri"]["item_id"])
            check([(i["id"], i["label"]) for i in per] == [("open", "Open"), ("rename", "Rename…"), ("delete", "Delete…")], "the person's menu from types.xml", per)
            # logging out from the menu
            c.send({"action": "debug_start_click", "id": "logout"})
            end = time.time() + 10
            st = None
            while time.time() < end:
                st = login_state(c)
                if st["visible"]:
                    break
                time.sleep(0.2)
            check(st and st["visible"], "the Log out entry ends the session")
            end = time.time() + 5   # the old login screen may still show below the welcome screen: wait for the menu to come back
            while True:
                back = dbg_menu(c, "debug_start_menu")
                if not any(i["type"] == "header" for i in back) or time.time() > end:
                    break
                time.sleep(0.1)
            check(not any(i["type"] == "header" for i in back) and not any(i.get("id") == "logout" for i in back), "no session entries for a logged-out user")
        finally:
            mod.terminate()
            mod.wait(5)
            err = mod.stderr.read().decode().strip()
            if err:
                print("The module's stderr:\n  " + "\n  ".join(err.splitlines()[:8]))
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    module_tests()
    return R.summary()


sys.exit(main())
