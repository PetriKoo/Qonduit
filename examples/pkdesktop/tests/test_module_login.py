#!/usr/bin/env python3
"""Logging in to the PKDesktop module against a real host: creating users, a wrong password, per-user
desktops, logging out and restoring. Needs a prebuilt jar (ant jar).

Usage (from the examples/pkdesktop folder):  python3 tests/test_module_login.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, dialog_answer, login_do, login_state, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene")


def state(c):
    c.send({"action": "debug_state"})
    st = c.expect("debug_state")
    st["login"] = login_state(c)   # the login screen is the module's full-screen view
    return st


def wait(c, pred, what, timeout=10):
    end = time.time() + timeout
    sc = st = None
    while time.time() < end:
        sc, st = scene(c), state(c)
        if pred(sc, st):
            return sc, st
        time.sleep(0.15)
    check(False, "timeout: " + what, str(st and st["login"]))
    return sc, st


def find(sc, name, parent=None):
    r = [i for i in sc["items"] if i["name"] == name and (parent is None or i["parent_id"] == parent)]
    return r[0] if r else None


def main():
    if not os.path.exists(JAR):
        print("The jar is missing (run: ant jar):", JAR)
        return 1
    base = tempfile.mkdtemp(prefix="pku")
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--users-dir", base],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, PKDESKTOP_USER_SPEC=os.path.join(base, "no-own")), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            c.hello("tester")

            def login(mode, user, pw, confirm=""):
                check(login_do( c, mode, user, pw, confirm ), "the login screen answers: " + mode)

            def items_of_module(sc):
                return [i for i in sc["items"]]

            # --- the first start: no users, creation mode ---
            sc, st = wait(c, lambda s, t: t["login"]["visible"], "the login screen becomes visible", 20)
            check(st["login"]["mode"] == "create", "no users: creation mode", st["login"])
            check(not items_of_module(sc), "before logging in the desktop is empty", len(sc["items"]))

            login("create", "tester", "password1", "other-password")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "error: the passwords do not match")
            check(st["login"]["error"] == "The passwords do not match.", "the passwords do not match", st["login"]["error"])
            login("create", "tester", "abc", "abc")
            _, st = wait(c, lambda s, t: t["login"]["error"] not in ("", "The passwords do not match."), "error: too short")
            check("at least" in st["login"]["error"], "too short a password is rejected", st["login"]["error"])
            login("create", "../evil", "password1", "password1")
            _, st = wait(c, lambda s, t: "A user name may contain" in t["login"]["error"], "error: an invalid user name")
            check("A user name may contain" in st["login"]["error"], "a user name trying a path is rejected", st["login"]["error"])
            check(st["login"]["visible"] is True, "after an error the screen stays open")

            # --- creation succeeds: logs in at once, gets the example desktop ---
            login("create", "tester", "password1", "password1")
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Report"), "logged in and the desktop arrived")
            check(st["login"]["visible"] is False, "logging in closes the screen", st["login"])
            check({"Petri", "users", "Order 1", "Coffee"} <= {i["name"] for i in sc["items"]}, "a new user gets the example desktop")
            M = find(sc, "Coffee")["client_id"]
            users_xml = open(os.path.join(base, "users.xml"), encoding="utf-8").read()
            check("password1" not in users_xml and "<user " in users_xml, "the password is not stored as plain text")

            # --- a change is saved in the user's own file ---
            users_id = find(sc, "users")["item_id"]
            petri = find(sc, "Petri")["item_id"]
            c.send({"action": "debug_drop", "client_id": M, "item_id": petri, "target_id": users_id, "x": 77, "y": 88, "copy": False})
            check(dialog_answer(c, M, "Manager"), "the prompt shows (a QML window)")
            wait(c, lambda s, t: (find(s, "Petri") or {}).get("parent_id") == users_id, "Petri moved")
            time.sleep(0.4)
            f1 = os.path.join(base, "users", "tester", "desktop.xml")
            check(os.path.exists(f1), "the desktop is saved in the user's own folder", f1)
            check('x="77"' in open(f1, encoding="utf-8").read(), "the position is saved")

            # --- logging out empties the desktop ---
            c.send({"action": "debug_start_click", "id": "logout"})
            sc, st = wait(c, lambda s, t: t["login"]["visible"] and not s["items"], "logging out empties and shows the screen")
            check(st["login"]["mode"] == "login", "logging out: login mode", st["login"])
            check(not sc["items"] and not sc["open_containers"], "the objects and container windows go away", len(sc["items"]))

            # --- a wrong password, a wrong user name ---
            login("login", "tester", "wrong-password")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "error: a wrong password")
            check(st["login"]["error"] == "Wrong user name or password.", "a wrong password", st["login"]["error"])
            time.sleep(1.2)
            login("login", "nobody", "password1")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "error: an unknown user name")
            check(st["login"]["error"] == "Wrong user name or password.", "an unknown user name gives the same message (does not reveal whether the user exists)")
            check(not scene(c)["items"], "a failed login does not bring the desktop")
            time.sleep(1.2)

            # --- the right password: the own desktop is restored ---
            login("login", "TESTER", "password1")    # the user name is case-insensitive
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Petri"), "a new login brought the desktop")
            p = find(sc, "Petri")
            check(p["parent_id"] == find(sc, "users")["item_id"] and p["x"] == 77 and p["y"] == 88, "the own desktop and positions are restored", p)

            # --- a second user gets a separate desktop of their own ---
            c.send({"action": "debug_start_click", "id": "logout"})
            wait(c, lambda s, t: t["login"]["visible"], "the screen")
            login("create", "second", "password2", "password2")
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Petri"), "the second user logged in")
            check(find(sc, "Petri")["parent_id"] == "desktop", "the second user's desktop is separate (Petri is on the desktop)")
            check(len(os.listdir(os.path.join(base, "users"))) >= 1, "the user folders")
            check(open(os.path.join(base, "users.xml"), encoding="utf-8").read().count("<user ") == 2, "two users saved")

            # --- shutting down saves ---
            c.send({"action": "debug_start_click", "id": "logout"})
            wait(c, lambda s, t: t["login"]["visible"], "the screen")
        finally:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("The module's stderr:\n  " + "\n  ".join(err.strip().splitlines()[:10]))
    shutil.rmtree(base, ignore_errors=True)
    return R.summary()


sys.exit(main())
