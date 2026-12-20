#!/usr/bin/env python3
"""The user's own spec folder (~/.config/pkdesktop/spec): `--init-user-spec` copies the editable files, the user's theme.xml overrides the jar's own, and without an own
file the default stays. A temporary home folder; runs the host without a display. Needs ant jar.

Usage (from the examples/pkdesktop folder):  python3 tests/test_userspec.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def main():
    if not os.path.exists(JAR):
        print("The jar is missing (run: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pku")
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    spec = os.path.join(home, ".config", "pkdesktop", "spec")
    env = dict(os.environ, HOME=home, PKSESSION_AUTOSTART="0", PKSESSION_MOUNTINFO=os.path.join(tmp, "mi"), XDG_DATA_DIRS=os.path.join(tmp, "share"),
               XDG_CONFIG_DIRS=os.path.join(tmp, "etc"))
    env.pop("XDG_CONFIG_HOME", None)
    env.pop("PKDESKTOP_USER_SPEC", None)
    env.pop("QONDUIT_BIN", None)
    env.pop("QONDUIT_SPEC", None)
    open(env["PKSESSION_MOUNTINFO"], "w").close()

    r = subprocess.run(["java", "-cp", JAR, "pkdesktop.PKDesktop", "--init-user-spec"], env=env, capture_output=True, text=True)
    check(r.returncode == 0 and os.path.isfile(os.path.join(spec, "theme.xml")) and os.path.isfile(os.path.join(spec, "qml", "windowframe.qml")),
          "--init-user-spec copies theme.xml and windowframe.qml", r.stdout + r.stderr)
    with open(os.path.join(spec, "theme.xml"), encoding="utf-8") as f:
        text = f.read()
    check('frame_active="#308CC6FF"' in text, "the copy has the default values")
    with open(os.path.join(spec, "theme.xml"), "w", encoding="utf-8") as f:
        f.write(text.replace('frame_active="#308CC6FF"', 'frame_active="#FF0000FF"'))
    r2 = subprocess.run(["java", "-cp", JAR, "pkdesktop.PKDesktop", "--init-user-spec"], env=env, capture_output=True, text=True)
    with open(os.path.join(spec, "theme.xml"), encoding="utf-8") as f:
        check('frame_active="#FF0000FF"' in f.read() and "Copied: " not in r2.stdout.replace(os.path.join(spec, "qml"), ""), "a second run does not overwrite an edited file")

    def frame_color(with_user):
        with running_host() as (sock, cache, run):
            mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"], env=dict(env, QONDUIT_SOCKET=sock),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                c = Client(sock)
                c.hello("tester")
                for _ in range(60):
                    c.send({"action": "debug_theme"})
                    th = c.expect("debug_theme", 2)
                    col = th["theme"]["colors"].get("frame_active") if th else None
                    if col and col.upper() != "#FF308CC6" and not with_user:
                        pass
                    if th and th["theme"]["colors"]:
                        time.sleep(1.0)   # the module's theme has time to arrive
                        c.send({"action": "debug_theme"})
                        th = c.expect("debug_theme", 2)
                        return th["theme"]["colors"].get("frame_active"), mod
                    time.sleep(0.3)
            finally:
                mod.terminate()
                mod.wait(5)
        return None, mod

    col, mod = frame_color(True)
    err = mod.stderr.read().decode()
    check(col is not None and col.lower() in ("#ff0000", "#ffff0000", "#ff0000ff"), "the user's theme.xml overrides the jar's color (frame_active red)", col)
    check("Using the user's own file" in err and "theme.xml" in err, "the module reports that it uses the own file", err[:300])
    os.remove(os.path.join(spec, "theme.xml"))
    col, mod = frame_color(False)
    check(col is not None and "ff0000" not in col.lower(), "removing the own file restores the default", col)

    # An own screens.xml with only some keys: the missing ones come from the jar's file (not the bare key)
    with open(os.path.join(spec, "screens.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<pkdesktop-screens version="1">\n  <string key="session.trash_name">Bin</string>\n</pkdesktop-screens>\n')
    os.makedirs(os.path.join(home, "Desktop"), exist_ok=True)
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"], env=dict(env, QONDUIT_SOCKET=sock),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            c.hello("tester")
            trash = None
            for _ in range(60):
                c.send({"action": "debug_scene"})
                trash = next((i for i in c.expect("debug_scene")["items"] if i["name"] == "Bin"), None)
                if trash:
                    break
                time.sleep(0.3)
            check(trash is not None, "the own screens.xml's text is used (the trash is called Bin)")
            end = None
            for _ in range(30):
                c.send({"action": "debug_start_menu"})
                m = c.expect("debug_menu", 2)
                end = next((i for i in (m["items"] if m else []) if i.get("action") == "shutdown"), None)
                if end:
                    break
                time.sleep(0.3)
            check(end is not None and end.get("label") == "End session", "a key missing from the own file gets the jar's text (not the bare key)", end)
        finally:
            mod.terminate()
            mod.wait(5)
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
