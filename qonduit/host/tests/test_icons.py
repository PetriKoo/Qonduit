#!/usr/bin/env python3
"""Moduulien omat kuvakkeet (qonduit/protocol.md luku 7.10): define_icon, tyypin ja olion `icon`, korvaus, rajat, eristys ja
siivous. Ajaa isännän ilman näyttöä; pikselit luetaan isännän näyttökuvasta (debug_screenshot).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_icons.py
"""
import base64
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def png(w, h, rgba):
    """Yksivärinen RGBA-PNG."""
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def b64(b):
    return base64.b64encode(b).decode()


def scene(c):
    c.send({"action": "debug_scene"})
    return {i["item_id"]: i for i in c.expect("debug_scene")["items"]}


SCALE = int(float(os.environ.get("QT_SCALE_FACTOR", "1")))   # näyttökuva on laitepikseleinä (HiDPI-ajo)


def pixel(c, x, y):
    """Isännän näytön pikseli (r, g, b)."""
    path = os.path.join(tempfile.gettempdir(), f"pkicon{os.getpid()}.png")
    c.send({"action": "debug_screenshot", "path": path})
    for _ in range(50):
        if os.path.exists(path) and os.path.getsize(path) > 0:
            break
        time.sleep(0.1)
    time.sleep(0.2)
    out = subprocess.run(["convert", path, "-crop", "1x1+%d+%d" % (x * SCALE, y * SCALE), "txt:-"], capture_output=True, text=True).stdout
    os.remove(path)
    import re
    m = re.search(r"srgba?\((\d+),(\d+),(\d+)", out)
    return tuple(int(v) for v in m.groups()) if m else (0, 0, 0)


def err(c, **msg):
    c.send(msg)
    return c.expect("error")


def near(rgb, want, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(rgb, want))


# ikonin keskipiste näytöllä: kohdan paikka + (solun leveys/2, 8 + kuvan koko/2)
def center(x, y):
    return x + 46, y + 8 + 24


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("kuvakkeet")
        RED, BLUE, GREEN = png(64, 64, (220, 20, 20, 255)), png(64, 64, (20, 20, 220, 255)), png(48, 48, (20, 220, 20, 255))

        # --- määrittely ja käyttö ---
        c.send({"action": "define_icon", "icon": "punainen", "data": b64(RED)})
        c.send({"action": "define_icon", "icon": "sininen.png", "data": b64(BLUE)})
        c.send({"action": "define_icon", "icon": "päärynä-ö_1.v2", "data": b64(GREEN)})   # suomalaiset kirjaimet kelpaavat
        check(c.expect("error", 0.3) is None, "kelvolliset kuvat hyväksytään")
        c.send({"action": "define_type", "type": "tuote", "icon": "punainen"})
        c.send({"action": "item_add", "item_id": "a", "type": "tuote", "name": "Tyypin kuva", "x": 20, "y": 30})
        c.send({"action": "item_add", "item_id": "b", "type": "tuote", "name": "Oma kuva", "x": 200, "y": 30, "icon": "sininen.png"})
        c.send({"action": "item_add", "item_id": "c", "type": "tuote", "name": "Puuttuva", "x": 380, "y": 30, "icon": "ei-ole"})
        c.send({"action": "item_add", "item_id": "d", "type": "tuote", "name": "Tiedosto", "x": 560, "y": 30, "icon": "user.png"})
        time.sleep(0.4)
        sc = scene(c)
        check([sc[i]["icon_source"] for i in "abcd"] == ["module", "module", "module", "file"], "kuvakkeen lähde: tyyppi, olio, puuttuva palaa tyyppiin, isännän tiedosto", [sc[i]["icon_source"] for i in "abcd"])
        check(sc["b"]["icon"] == "sininen.png" and sc["a"]["icon"] == "", "olion icon näkyy tilassa")
        check(near(pixel(c, *center(20, 30)), (220, 20, 20)), "tyypin kuvake piirtyy ruudulle (punainen)", pixel(c, *center(20, 30)))
        check(near(pixel(c, *center(200, 30)), (20, 20, 220)), "olion oma kuvake voittaa tyypin kuvakkeen (sininen)", pixel(c, *center(200, 30)))
        check(near(pixel(c, *center(380, 30)), (220, 20, 20)), "tuntematon olion kuvake: tyypin kuvake")

        # --- korvaus päivittää ikonit heti ---
        c.send({"action": "define_icon", "icon": "punainen", "data": b64(GREEN)})
        time.sleep(0.4)
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "kuvan korvaus päivittää sitä käyttävät ikonit (vihreä)", pixel(c, *center(20, 30)))
        check(near(pixel(c, *center(200, 30)), (20, 20, 220)), "toinen kuva ei muutu")

        # --- item_update ---
        c.send({"action": "item_update", "item_id": "a", "icon": "sininen.png"})
        time.sleep(0.3)
        check(near(pixel(c, *center(20, 30)), (20, 20, 220)), "item_update icon vaihtaa kuvakkeen")
        c.send({"action": "item_update", "item_id": "a", "icon": ""})
        time.sleep(0.3)
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "tyhjä icon palauttaa tyypin kuvakkeen")

        # --- virheet ---
        for name, msg in [("nimi puuttuu", {"action": "define_icon", "data": b64(RED)}),
                          ("polku nimessä", {"action": "define_icon", "icon": "../x.png", "data": b64(RED)}),
                          ("piste alussa", {"action": "define_icon", "icon": ".piilo", "data": b64(RED)}),
                          ("liian pitkä nimi", {"action": "define_icon", "icon": "a" * 65, "data": b64(RED)}),
                          ("data ei merkkijono", {"action": "define_icon", "icon": "x", "data": 5}),
                          ("virheellinen base64", {"action": "define_icon", "icon": "x", "data": "@@@@"}),
                          ("tyhjä data", {"action": "define_icon", "icon": "x", "data": ""}),
                          ("ei kuva", {"action": "define_icon", "icon": "x", "data": b64("tämä ei ole kuva".encode())}),
                          ("svg ei tuettu", {"action": "define_icon", "icon": "x", "data": b64(b"<svg xmlns='http://www.w3.org/2000/svg' width='8' height='8'/>")}),
                          ("liian iso kuva", {"action": "define_icon", "icon": "x", "data": b64(png(1100, 4, (1, 2, 3, 255)))}),
                          ("liian suuri tiedosto", {"action": "define_icon", "icon": "x", "data": b64(png(700, 700, (1, 2, 3, 255)) + os.urandom(600 * 1024))})]:
            e = err(c, **msg)
            check(e and e["code"] == "bad_icon", f"virhe: {name}", e)
        e = err(c, action="item_add", item_id="z", type="tuote", name="Z", icon="../paha")
        check(e and e["code"] == "bad_item", "olion virheellinen icon-nimi hylätään", e)
        e = err(c, action="item_update", item_id="a", icon=5)
        check(e and e["code"] == "bad_item", "item_update: icon ei merkkijono")
        check(scene(c)["a"]["icon_source"] == "module", "virheet eivät muuta mitään")

        # --- rajat: kuvien määrä ---
        for i in range(500):
            c.send({"action": "define_icon", "icon": f"n{i}", "data": b64(png(2, 2, (i % 256, 0, 0, 255)))})
        e = c.expect("error", 3)
        check(e is not None and e["code"] == "bad_icon" and "liikaa" in e["message"], "enintään 500 kuvaketta moduulia kohden", e)

        # --- eristys ja siivous ---
        b = Client(sock_path)
        b.hello("toinen")
        b.send({"action": "define_type", "type": "tuote", "icon": "punainen"})
        b.send({"action": "item_add", "item_id": "x", "type": "tuote", "name": "B:n tuote", "x": 20, "y": 200, "icon": "sininen.png"})
        time.sleep(0.4)
        sb = scene(b)
        check(sb["x"]["icon_source"] == "placeholder", "toisen moduulin kuvakkeet eivät näy (omat nimiavaruudet)", sb["x"])
        b.send({"action": "define_icon", "icon": "punainen", "data": b64(png(32, 32, (250, 250, 20, 255)))})
        time.sleep(0.4)
        check(near(pixel(c, *center(20, 200)), (250, 250, 20)), "B:n oma kuva samalla nimellä (keltainen)")
        check(near(pixel(c, *center(20, 30)), (20, 220, 20)), "A:n kuva ei muutu B:n määrittelystä")
        b.sock.close()
        time.sleep(0.5)
        check("x" not in scene(c), "moduulin päättyessä sen oliot poistuvat")
        b2 = Client(sock_path)
        b2.hello("kolmas")
        b2.send({"action": "define_type", "type": "tuote", "icon": "punainen"})
        b2.send({"action": "item_add", "item_id": "x", "type": "tuote", "name": "Uusi", "x": 20, "y": 200})
        time.sleep(0.4)
        check(scene(b2)["x"]["icon_source"] == "placeholder", "päättyneen moduulin kuvakkeet on siivottu")

    # --- Java-moduuli lähettää Java2D:llä piirretyt kuvakkeet (IconDemo) ---
    jar = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "dist", "PKDesktop.jar")
    if os.path.exists(jar):
        with running_host() as (sock_path, cache, run):
            c = Client(sock_path)
            c.hello("tarkkailija")
            demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.IconDemo"],
                                    env=dict(os.environ, QONDUIT_SOCKET=sock_path), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                end = time.time() + 15
                sc = {}
                while time.time() < end and "p-Omena" not in sc:
                    time.sleep(0.3)
                    sc = scene(c)
                time.sleep(0.5)
                sc = scene(c)
                check({sc[i]["icon_source"] for i in sc} == {"module"}, "IconDemo: kaikki kuvakkeet tulevat moduulilta", {i: sc[i]["icon_source"] for i in sc})
                check(len(sc) == 6 and sc["p-Omena"]["icon"] == "tuote-Omena", "IconDemo: tuotteilla omat kuvakkeet", len(sc))
                cx, cy = center(140, 20)
                check(near(pixel(c, cx - 16, cy + 10), (224, 68, 62), 45), "IconDemo: Omena on punainen", pixel(c, cx - 16, cy + 10))
                cx, cy = center(250, 20)
                check(near(pixel(c, cx - 16, cy + 10), (124, 181, 24), 45), "IconDemo: Päärynä on vihreä", pixel(c, cx - 16, cy + 10))
            finally:
                demo.terminate()
                err_out = demo.stderr.read().decode().strip()
                check("virhe" not in err_out.lower(), "IconDemo ei saa virheitä isännältä", err_out[:200])
    return R.summary()


sys.exit(main())
