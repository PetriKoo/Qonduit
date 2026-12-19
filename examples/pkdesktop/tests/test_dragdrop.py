#!/usr/bin/env python3
"""Työpöydän ikonin raahaus oikealla hiirellä (xdotool): ikoni jää pudotuspaikkaan. Regressio: näkymä ei päivittynyt, kun siirto ei muuttanut nimeä
tai kuvaa, joten ikoni hyppäsi takaisin vanhaan paikkaan, vaikka moduuli oli tallentanut uuden paikan.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_dragdrop.py
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from test_wm import Session, wait_for
from testlib import Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def main():
    if not os.path.exists(JAR):
        print("OHITETAAN (ant jar puuttuu)")
        return 0
    try:
        from PIL import Image
    except ImportError:
        print("OHITETAAN (PIL puuttuu)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkdrag")
    home = os.path.join(tmp, "home")
    desk = os.path.join(home, "Desktop")
    os.makedirs(desk)
    for n in ("a.txt", "b.txt", "c.txt"):
        with open(os.path.join(desk, n), "w") as f:
            f.write("x")
    extra = dict(HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=os.path.join(home, ".local", "share"), LANG="fi_FI.UTF-8",
                 PKDESKTOP_USER_SPEC=os.path.join(tmp, "eiomaa"))
    s = Session()
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock, **extra), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        s.procs.append(mod)

        def item(name):
            s.c.send({"action": "debug_scene"})
            sc = s.c.expect("debug_scene", 2)
            return next((i for i in (sc or {"items": []})["items"] if i["name"] == name and i["client_id"] != 1), None)

        check(wait_for(lambda: item("c.txt"), 25) is not None, "työpöydän tiedostot ilmestyvät")
        time.sleep(1.5)
        s.x("xdotool", "mousemove", "400", "400", "click", "1")   # aloitusruudun ohitus
        time.sleep(0.5)

        def shot():
            path = os.path.join(tmp, "k.png")
            s.x("import", "-window", "root", path)
            return Image.open(path).convert("RGB")

        def bright(im, x, y):
            return sum(im.getpixel((x, y))) > 600

        check(not bright(shot(), 500, 295), "pudotuspaikka on aluksi tyhjä")
        s.x("xdotool", "mousemove", "148", "45", "mousedown", "1")   # a.txt on ensimmäinen tiedosto Roskakorin jälkeen
        for i in range(1, 12):
            s.x("xdotool", "mousemove", str(148 + i * 32), str(45 + i * 23))
            time.sleep(0.04)
        s.x("xdotool", "mouseup", "1")
        moved = wait_for(lambda: (lambda a: a and a.get("x", 0) > 300)(item("a.txt")), 8)
        check(moved, "moduuli tallentaa uuden paikan", item("a.txt"))
        time.sleep(0.8)
        im = shot()
        check(bright(im, 500, 295), "ikoni näkyy pudotuspaikassa (näkymä päivittyi)")
        check(bright(im, 148, 45), "vanha paikka täyttyi muista ikoneista (b.txt)")
        check(not bright(im, 332, 45), "kolmas paikka vapautui")
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
