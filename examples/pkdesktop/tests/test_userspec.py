#!/usr/bin/env python3
"""Käyttäjän oma spec-kansio (~/.config/pkdesktop/spec): `--init-user-spec` kopioi muokattavat tiedostot, käyttäjän theme.xml ohittaa jarin oman, ja ilman omaa
tiedostoa oletus pysyy. Väliaikainen kotikansio; ajaa isännän ilman näyttöä. Vaatii ant jar.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_userspec.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def main():
    if not os.path.exists(JAR):
        print("Jar puuttuu (aja: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pku")
    home = os.path.join(tmp, "koti")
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
          "--init-user-spec kopioi theme.xml ja windowframe.qml", r.stdout + r.stderr)
    with open(os.path.join(spec, "theme.xml"), encoding="utf-8") as f:
        text = f.read()
    check('frame_active="#308CC6FF"' in text, "kopio on oletusarvoinen")
    with open(os.path.join(spec, "theme.xml"), "w", encoding="utf-8") as f:
        f.write(text.replace('frame_active="#308CC6FF"', 'frame_active="#FF0000FF"'))
    r2 = subprocess.run(["java", "-cp", JAR, "pkdesktop.PKDesktop", "--init-user-spec"], env=env, capture_output=True, text=True)
    with open(os.path.join(spec, "theme.xml"), encoding="utf-8") as f:
        check('frame_active="#FF0000FF"' in f.read() and "Kopioitu: " not in r2.stdout.replace(os.path.join(spec, "qml"), ""), "toinen ajo ei ylikirjoita muokattua tiedostoa")

    def frame_color(with_user):
        with running_host() as (sock, cache, run):
            mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"], env=dict(env, QONDUIT_SOCKET=sock),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                c = Client(sock)
                c.hello("testaaja")
                for _ in range(60):
                    c.send({"action": "debug_theme"})
                    th = c.expect("debug_theme", 2)
                    col = th["theme"]["colors"].get("frame_active") if th else None
                    if col and col.upper() != "#FF308CC6" and not with_user:
                        pass
                    if th and th["theme"]["colors"]:
                        time.sleep(1.0)   # moduulin teema ehtii perille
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
    check(col is not None and col.lower() in ("#ff0000", "#ffff0000", "#ff0000ff"), "käyttäjän theme.xml ohittaa jarin värin (frame_active punainen)", col)
    check("Käytetään käyttäjän omaa tiedostoa" in err and "theme.xml" in err, "moduuli ilmoittaa käyttävänsä omaa tiedostoa", err[:300])
    os.remove(os.path.join(spec, "theme.xml"))
    col, mod = frame_color(False)
    check(col is not None and "ff0000" not in col.lower(), "oman tiedoston poisto palauttaa oletuksen", col)
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
