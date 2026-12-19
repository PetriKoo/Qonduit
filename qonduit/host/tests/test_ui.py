#!/usr/bin/env python3
"""Qonduitin teema ja tekstit (qonduit/protocol.md luku 9): oletukset, osittaiset päivitykset, validointi, kerrokset,
päivitys lennossa avoimiin näkymiin sekä se, että spec/theme.xml ja spec/strings.xml vastaavat sisäänrakennettuja oletuksia.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_ui.py     (moduuli-osa vaatii ant jar)
"""
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def png(path, w=8, h=8, rgb=(200, 30, 30)):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Probe:
    def __init__(self, client):
        self.c = client

    def theme(self):
        self.c.send({"action": "debug_theme"})
        return self.c.expect("debug_theme")

    def ui(self):
        self.c.send({"action": "debug_ui"})
        return self.c.expect("debug_ui")

    def send_and_error(self, msg):
        """Lähettää komennon ja palauttaa mahdollisen error-tapahtuman (tai None)."""
        self.c.send(msg)
        self.c.send({"action": "debug_ui"})
        while True:
            m = self.c.recv()
            if m is None:
                return None
            if m.get("event") == "debug_ui":
                return None
            if m.get("event") == "error":
                self.c.expect("debug_ui")
                return m


def main():
    with running_host() as (sock, cache, run):
        a = Client(sock)
        a.hello("a")
        pa = Probe(a)
        base = pa.theme()
        defaults_theme, defaults_strings = base["theme"], base["strings"]

        # --- oletukset ---
        check(defaults_theme["colors"]["accent"] == "#4F7CFFFF" and defaults_theme["metrics"]["taskbar_height"] == 48
              and defaults_theme["timing"]["drop_timeout"] == 10000 and defaults_theme["wallpaper"]["type"] == "gradient",
              "oletusteema", defaults_theme["colors"]["accent"])
        check(defaults_strings["taskbar.start"] == "Käynnistä" and defaults_strings["button.ok"] == "OK"
              and "login.title" not in defaults_strings and len(defaults_strings) >= 20, "oletustekstit")
        ui = pa.ui()
        check(ui["taskbar"]["start"] == "Käynnistä" and ui["taskbar"]["height"] == 48, "tehtäväpalkki käyttää oletuksia", ui["taskbar"])

        # --- osittainen teema, päivitys lennossa ---
        err = pa.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#E11D48"}, "metrics": {"taskbar_height": 64}}})
        check(err is None, "kelvollinen teema ei anna virhettä", err)
        t = pa.theme()["theme"]
        check(t["colors"]["accent"] == "#E11D48FF" and t["metrics"]["taskbar_height"] == 64, "arvot vaihtuvat", t["metrics"]["taskbar_height"])
        check(t["colors"]["text"] == defaults_theme["colors"]["text"] and t["metrics"]["card_radius"] == 28, "muut arvot pysyvät oletuksina")
        check(pa.ui()["taskbar"]["height"] == 64, "tehtäväpalkin korkeus päivittyy heti")
        err = pa.send_and_error({"action": "set_theme", "theme": {"metrics": {"card_radius": 20}}})
        t = pa.theme()["theme"]
        check(t["metrics"]["taskbar_height"] == 64 and t["metrics"]["card_radius"] == 20 and t["colors"]["accent"] == "#E11D48FF",
              "osittaiset päivitykset kertyvät")

        # --- värimuodot ---
        pa.send_and_error({"action": "set_theme", "theme": {"colors": {"text": "rgb(1,2,3)", "text_muted": "rgba(10,20,30,0.5)",
                                                                       "error": "#abc", "notice": "red", "panel_bg": "#11223344"}}})
        cl = pa.theme()["theme"]["colors"]
        check(cl["text"] == "#010203FF" and cl["text_muted"] == "#0A141E80" and cl["error"] == "#AABBCCFF"
              and cl["notice"] == "#FF0000FF" and cl["panel_bg"] == "#11223344", "värimuodot normalisoituvat", cl)

        # --- validointi: virheellinen arvo hylkää koko viestin ---
        before = pa.theme()["theme"]
        for name, payload in [
            ("virheellinen väri", {"colors": {"accent": "ei-väri", "text": "#000000"}}),
            ("liian suuri mitta", {"metrics": {"taskbar_height": 5000, "card_radius": 20}}),
            ("liukuluku mittana", {"metrics": {"taskbar_height": 50.5}}),
            ("aika alueen ulkopuolella", {"timing": {"drop_timeout": 5}}),
            ("fontin koko", {"font": {"size": 99}}),
            ("taustakuvan tyyppi", {"wallpaper": {"type": "video"}}),
            ("taustakuvan polku", {"wallpaper": {"file": "../salainen.png"}}),
            ("tyhjä taustakuvan nimi", {"wallpaper": {"file": ""}}),
            ("hehkun alue", {"wallpaper": {"glows": [{"x": 2, "y": 0, "radius": 1, "color": "#fff"}]}}),
            ("liikaa hehkuja", {"wallpaper": {"glows": [{"x": .5, "y": .5, "radius": 1, "color": "#fff"}] * 9}}),
            ("osa ei ole objekti", {"colors": "punainen"}),
        ]:
            e = pa.send_and_error({"action": "set_theme", "theme": payload})
            check(e is not None and e["code"] == "bad_theme", f"virhe: {name}", e)
        check(pa.theme()["theme"] == before, "hylätty viesti ei muuta mitään (atomisuus)")
        e = pa.send_and_error({"action": "set_theme", "theme": "ei objekti"})
        check(e and e["code"] == "bad_theme", "theme ei ole objekti", e)

        # --- tuntemattomat avaimet: tunnetut sovelletaan ---
        e = pa.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#112233", "ei_ole": "#fff"}, "uusi_osa": {}}})
        check(e and e["code"] == "unknown_theme_keys" and "colors.ei_ole" in e["message"] and "uusi_osa" in e["message"],
              "tuntemattomat avaimet ilmoitetaan", e)
        check(pa.theme()["theme"]["colors"]["accent"] == "#112233FF", "tunnetut avaimet sovelletaan silti")

        # --- tekstit ---
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "Start"}})
        check(e is None, "kelvolliset tekstit", e)
        ui = pa.ui()
        check(ui["taskbar"]["start"] == "Start", "tehtäväpalkin teksti päivittyy heti", ui["taskbar"])
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": 5}})
        check(e and e["code"] == "bad_strings", "teksti ei ole merkkijono", e)
        e = pa.send_and_error({"action": "set_strings", "strings": {"ei.ole": "x", "taskbar.start": "Aloita"}})
        check(e and e["code"] == "unknown_string_keys" and pa.theme()["strings"]["taskbar.start"] == "Aloita",
              "tuntematon tekstiavain ilmoitetaan, tunnetut sovelletaan", e)
        e = pa.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "x" * 501}})
        check(e and e["code"] == "bad_strings", "liian pitkä teksti", e)

        # --- kerrokset: uudempi voittaa, päättyminen peruu ---
        b = Client(sock)
        b.hello("b")
        pb = Probe(b)
        pb.send_and_error({"action": "set_theme", "theme": {"colors": {"accent": "#00FF00"}}})
        pb.send_and_error({"action": "set_strings", "strings": {"taskbar.start": "B-alku"}})
        check(pa.theme()["theme"]["colors"]["accent"] == "#00FF00FF" and pa.theme()["strings"]["taskbar.start"] == "B-alku",
              "uudemman moduulin kerros voittaa")
        check(pa.theme()["theme"]["metrics"]["card_radius"] == 20, "vanhemman moduulin muut asetukset säilyvät")
        b.sock.close()
        time.sleep(0.4)
        check(pa.theme()["theme"]["colors"]["accent"] == "#112233FF" and pa.theme()["strings"]["taskbar.start"] == "Aloita",
              "moduulin päättyessä sen kerros peruuntuu")
        # taustakuva ja fontti
        os.makedirs(os.path.join(cache, "wallpapers"), exist_ok=True)
        png(os.path.join(cache, "wallpapers", "taivas.png"))
        e = pa.send_and_error({"action": "set_theme", "theme": {"wallpaper": {"type": "image", "file": "taivas.png", "mode": "tile"},
                                                                 "font": {"family": "DejaVu Sans", "size": 14}}})
        ui = pa.ui()
        check(e is None and ui["wallpaper"] == "image" and ui["wallpaper_loaded"] is True, "taustakuva ladataan välimuistikansiosta", (e, ui))
        check(ui["font_size"] == 14, "fontin koko päivittyy", ui["font_size"])
        pa.send_and_error({"action": "set_theme", "theme": {"wallpaper": {"file": "puuttuu.png"}}})
        ui = pa.ui()
        check(ui["wallpaper"] == "image" and ui["wallpaper_loaded"] is False, "puuttuva kuva ei kaada (liukuväri tilalle)", ui)

        # --- kaikkien päättyessä oletukset palaavat ---
        a.sock.close()
        time.sleep(0.4)
        c = Client(sock)
        c.hello("c")
        pc = Probe(c)
        t = pc.theme()
        check(t["theme"] == defaults_theme and t["strings"] == defaults_strings, "kaikkien moduulien päätyttyä oletukset palaavat")
        check(pc.ui()["font_size"] != 14, "fontti palautuu")

    # --- määrittelytiedostot vastaavat sisäänrakennettuja oletuksia ---
    if not os.path.exists(JAR):
        print("Jar puuttuu (ant jar): ohitetaan spec/theme.xml-vertailu")
        return R.summary()
    tmp = tempfile.mkdtemp(prefix="pkx")
    with running_host() as (sock, cache, run):
        probe = Client(sock)
        probe.hello("vertailu")
        pp = Probe(probe)
        builtin = pp.theme()
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, XDG_CONFIG_HOME=os.path.join(tmp, "cfg")),   # ei käyttäjän omia spec-tiedostoja
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            end = time.time() + 20
            while time.time() < end:
                probe.send({"action": "debug_scene"})
                if probe.expect("debug_scene")["items"]:
                    break
                time.sleep(0.2)
            after = pp.theme()
            check(after["theme"] == builtin["theme"], "spec/theme.xml vastaa sisäänrakennettua teemaa",
                  [k for k in builtin["theme"] if builtin["theme"][k] != after["theme"][k]])
            named = {"menu.host_name", "shutdown.question"}   # PKDesktop käyttää omaa nimeään, isännän oletus on Qonduit
            check({k: v for k, v in after["strings"].items() if k not in named} == {k: v for k, v in builtin["strings"].items() if k not in named},
                  "spec/strings.xml vastaa sisäänrakennettuja tekstejä (paitsi nimi)",
                  [k for k in builtin["strings"] if k not in named and builtin["strings"][k] != after["strings"].get(k)])
            check(after["strings"]["menu.host_name"] == "PKDesktop" and after["strings"]["shutdown.question"] == "Sammutetaanko PKDesktop?",
                  "PKDesktop antaa isännälle oman nimensä", [after["strings"].get(k) for k in sorted(named)])
            err = mod.poll()
            check(err is None, "moduuli on käynnissä ilman virheitä")
        finally:
            mod.terminate()
            mod.wait(5)
            msg = mod.stderr.read().decode().strip()
            if msg:
                print("Moduulin stderr:\n  " + "\n  ".join(msg.splitlines()[:8]))
    return R.summary()


sys.exit(main())
