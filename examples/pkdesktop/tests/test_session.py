#!/usr/bin/env python3
"""Tavallinen työpöytäympäristö (SessionModule): asennetut ohjelmat (.desktop) Käynnistä-valikossa, työpöytäkansion (XDG_DESKTOP_DIR) sisältö
työpöydän ikoneina ja niiden toiminta (avaus, nimeäminen, roskakori, raahaus, pudotus, luonti, levyn seuranta, paikkojen muisti, autostart).
Käyttää väliaikaista kotikansiota; käyttäjän oikeisiin kansioihin ei kosketa. Vaatii ant jar.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_session.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, dialog_answer, dialog_press, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)


def desktop_entry(name, exec_, extra=""):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_}\n{extra}"


def wait_for(fn, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return fn()


def daily(c, M, dbg, scene, find, iid, tmp, home, desk, data_home, launch_out, lines, cache, media, mountinfo, png, run, fm_out):
    trash_files = os.path.join(data_home, "Trash", "files")

    def icon_of(name):
        i = find(name)
        return i["icon"] if i else None

    # roskakori: täysi/tyhjä, sisältö, palautus, pysyvä poisto, tyhjennys, pudotus roskakoriin
    check(icon_of("Roskakori") in ("theme:user-trash", "theme:user-trash-full"), "roskakorilla on teeman kuvake", icon_of("Roskakori"))
    write(os.path.join(desk, "roskaan.txt"), "r")
    wait_for(lambda: find("roskaan.txt"))
    dbg("debug_drop", item_id=iid("roskaan.txt"), target_id=iid("Roskakori"), x=5, y=5)
    check(wait_for(lambda: os.path.exists(os.path.join(trash_files, "roskaan.txt"))), "pudotus roskakorin ikonille siirtää tiedoston roskakoriin")
    check(wait_for(lambda: icon_of("Roskakori") == "theme:user-trash-full"), "täysi roskakori vaihtaa kuvakkeen", icon_of("Roskakori"))
    dbg("debug_open", item_id=iid("Roskakori"))
    it = wait_for(lambda: find("roskaan.txt") if find("roskaan.txt") and find("roskaan.txt")["type"] == "roskattu" else None)
    check(it is not None, "roskakorin avaus näyttää sisällön (tyyppi roskattu)")
    dbg("debug_item_menu_click", item_id=iid("roskaan.txt"), id="restore")
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "roskaan.txt")) and not os.path.exists(os.path.join(trash_files, "roskaan.txt"))), "Palauta vie tiedoston takaisin alkuperäiseen paikkaan")
    check(wait_for(lambda: not os.path.exists(os.path.join(data_home, "Trash", "info", "roskaan.txt.trashinfo"))), "trashinfo poistuu palautuksessa")
    dbg("debug_request_delete", item_id=iid("roskaan.txt"))
    wait_for(lambda: os.path.exists(os.path.join(trash_files, "roskaan.txt")))
    it = wait_for(lambda: find("roskaan.txt") if find("roskaan.txt") and find("roskaan.txt")["type"] == "roskattu" else None)
    dbg("debug_item_menu_click", item_id=iid("roskaan.txt"), id="purge")
    check(dialog_press(c, M, "no"), "pysyvä poisto kysyy varmistuksen")
    time.sleep(0.4)
    check(os.path.exists(os.path.join(trash_files, "roskaan.txt")), "Ei jättää kohteen paikalleen")
    dbg("debug_item_menu_click", item_id=iid("roskaan.txt"), id="purge")
    check(dialog_press(c, M, "yes"), "varmistus näkyy uudelleen")
    check(wait_for(lambda: not os.path.exists(os.path.join(trash_files, "roskaan.txt"))), "Kyllä poistaa pysyvästi")
    write(os.path.join(desk, "tyhjennys.txt"), "t")
    wait_for(lambda: find("tyhjennys.txt"))
    dbg("debug_request_delete", item_id=iid("tyhjennys.txt"))
    wait_for(lambda: os.path.exists(os.path.join(trash_files, "tyhjennys.txt")))
    dbg("debug_item_menu_click", item_id=iid("Roskakori"), id="emptytrash")
    check(dialog_press(c, M, "yes"), "roskakorin tyhjennys kysyy varmistuksen")
    check(wait_for(lambda: os.listdir(trash_files) == []), "Tyhjennä roskakori poistaa kaiken")
    check(wait_for(lambda: icon_of("Roskakori") == "theme:user-trash"), "tyhjä roskakori palauttaa kuvakkeen", icon_of("Roskakori"))

    # leikepöytä: kopioi ja liitä, leikkaa ja liitä kansioon
    write(os.path.join(desk, "kopioitava.txt"), "k")
    write(os.path.join(desk, "Luotu2", "x"), "")
    wait_for(lambda: find("kopioitava.txt") and find("Luotu2"))
    dbg("debug_select", item_ids=[iid("kopioitava.txt")])
    c.expect("debug_selection", 1)
    dbg("debug_pane_key", key="ctrl+c")
    c.expect("debug_selection", 1)
    time.sleep(0.3)
    dbg("debug_pane_key", key="ctrl+v")
    c.expect("debug_selection", 1)
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "kopioitava (2).txt")) and os.path.exists(os.path.join(desk, "kopioitava.txt"))), "Ctrl+C ja Ctrl+V kopioivat tiedoston")
    dbg("debug_select", item_ids=[iid("kopioitava (2).txt")] if wait_for(lambda: find("kopioitava (2).txt")) else [])
    c.expect("debug_selection", 1)
    dbg("debug_pane_key", key="ctrl+x")
    c.expect("debug_selection", 1)
    time.sleep(0.3)
    dbg("debug_open", item_id=iid("Luotu2"))
    time.sleep(0.5)
    dbg("debug_pane_key", key="ctrl+v", container_id=iid("Luotu2"))
    c.expect("debug_selection", 1)
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "Luotu2", "kopioitava (2).txt")) and not os.path.exists(os.path.join(desk, "kopioitava (2).txt"))), "Ctrl+X ja Ctrl+V siirtävät tiedoston kansioon")

    # ominaisuudet ja Avaa ohjelmalla
    dbg("debug_item_menu_click", item_id=iid("kopioitava.txt"), id="props")
    d = wait_for(lambda: dialog_text(c, M))
    check(d is not None and "Nimi:" in d and "kopioitava.txt" in d and "Koko:" in d and "Oikeudet:" in d, "Ominaisuudet-ikkuna näyttää tiedot", d)
    dialog_press(c, M, "ok")
    before = len(lines(launch_out))
    dbg("debug_item_menu_click", item_id=iid("kopioitava.txt"), id="openwith")
    check(dialog_answer(c, M, "toimisto suomeksi"), "Avaa ohjelmalla kysyy ohjelman")
    check(wait_for(lambda: len(lines(launch_out)) > before and "kopioitava.txt" in lines(launch_out)[-1] and "toimisto" in lines(launch_out)[-1]), "tiedosto avautuu valitussa ohjelmassa", lines(launch_out)[-2:])

    # piilotetut tiedostot
    write(os.path.join(desk, ".salainen"), "s")
    time.sleep(0.6)
    check(find(".salainen") is None, "piilotiedosto ei näy")
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "hidden"})
    check(wait_for(lambda: find(".salainen")), "Näytä piilotetut tuo ne esiin")
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "hidden"})
    check(wait_for(lambda: find(".salainen") is None), "toinen valinta piilottaa ne taas")

    # liitetyt levyt
    os.makedirs(os.path.join(media, "DISKI"))
    write(os.path.join(media, "DISKI", "levyn.txt"), "l")
    with open(mountinfo, "w") as f:
        f.write("36 35 8:17 / %s/DISKI rw,nosuid - vfat /dev/sdb1 rw\n25 1 8:1 / /boot rw - ext4 /dev/sda1 rw\n" % media)
    v = wait_for(lambda: find("DISKI"), 8)
    check(v is not None and v["type"] == "levy" and v["icon"] == "theme:drive-removable-media", "liitetty levy ilmestyy työpöydälle", v)
    check(find("boot") is None, "muut liitokset eivät näy")
    dbg("debug_open", item_id=iid("DISKI"))
    check(wait_for(lambda: find("levyn.txt")), "levyn avaus näyttää sisällön")
    with open(mountinfo, "w") as f:
        f.write("")
    check(wait_for(lambda: find("DISKI") is None and find("levyn.txt") is None, 8), "irrotettu levy katoaa sisältöineen")

    # taustakuva
    dbg("debug_item_menu_click", item_id=iid("kuvatesti.png"), id="wallpaper")
    wp = os.path.join(cache, "wallpapers")
    check(wait_for(lambda: os.path.isdir(wp) and any(n.startswith("taustakuva-") for n in os.listdir(wp))), "Aseta taustakuvaksi kopioi kuvan isännän välimuistiin")
    c.send({"action": "debug_theme"})
    th = c.expect("debug_theme", 2)
    check(th and th["theme"]["wallpaper"]["type"] == "image" and th["theme"]["wallpaper"]["file"].startswith("taustakuva-"), "teeman taustakuva on kuva", th and th["theme"].get("wallpaper"))
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "wallpaper:reset"})
    time.sleep(0.5)
    c.send({"action": "debug_theme"})
    th = c.expect("debug_theme", 2)
    check(th and th["theme"]["wallpaper"]["type"] == "gradient", "Oletustaustakuva palauttaa liukuvärin")

    # Kotikansio ja "Avaa tiedostonhallinnassa" käyttävät tiedostonhallintaa (ei oletussovellusta, joka voi olla esim. levynkäyttöanalysaattori)
    c.send({"action": "debug_start_click", "id": "home"})
    check(wait_for(lambda: lines(fm_out) == [home]), "Kotikansio avautuu tiedostonhallinnassa", lines(fm_out))
    dbg("debug_item_menu_click", item_id=iid("Luotu2"), id="inmanager")
    check(wait_for(lambda: lines(fm_out) == [home, os.path.join(desk, "Luotu2")]), "Avaa tiedostonhallinnassa avaa kansion tiedostonhallinnassa", lines(fm_out))

    # Suorita komento ja virta
    marker = os.path.join(tmp, "run.out")
    c.send({"action": "debug_start_click", "id": "power:run"})
    check(dialog_answer(c, M, "touch " + marker), "Suorita komento kysyy komennon")
    check(wait_for(lambda: os.path.exists(marker)), "komento suoritetaan kotikansiossa")
    c.send({"action": "debug_start_click", "id": "power:poweroff"})
    check(dialog_press(c, M, "no"), "sammutus kysyy varmistuksen")


def dialog_text(c, cid):
    from testlib import dialogs
    for d in dialogs(c, cid):
        if not d["input"]:
            return d["text"]
    return None


def main():
    if not os.path.exists(JAR):
        print("Jar puuttuu (aja: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pks")
    home = os.path.join(tmp, "koti")
    desk = os.path.join(home, "Työpöytä")
    share = os.path.join(tmp, "share")
    apps = os.path.join(share, "applications")
    data_home = os.path.join(home, ".local", "share")
    outside = os.path.join(tmp, "ulkona.txt")
    write(os.path.join(home, ".config", "user-dirs.dirs"), 'XDG_DESKTOP_DIR="$HOME/Työpöytä"\nXDG_DOCUMENTS_DIR="$HOME/Asiakirjat"\n')
    write(os.path.join(desk, "muistio.txt"), "hei\n")
    write(os.path.join(desk, ".piilotettu"), "x")
    write(os.path.join(desk, "Kansio", "sisalla.txt"), "sisus\n")
    write(outside, "ulkoa\n")
    launch_out = os.path.join(tmp, "launch.out")
    script = os.path.join(tmp, "ohjelma.sh")
    write(script, f'#!/bin/sh\necho "$@" >> "{launch_out}"\n', 0o755)
    opener = os.path.join(tmp, "avaaja.sh")
    opener_out = os.path.join(tmp, "opener.out")
    write(opener, f'#!/bin/sh\necho "$1" >> "{opener_out}"\n', 0o755)
    write(os.path.join(desk, "oma.desktop"), desktop_entry("Työpöytäohjelma", f"{script} desk %F", "Comment=Kuvaus\nIcon=text-editor\n"))
    write(os.path.join(apps, "toimisto.desktop"), desktop_entry("Toimistoohjelma", f"{script} toimisto %U", "Categories=Office;Utility;\nName[fi]=Toimisto suomeksi\nIcon=accessories-text-editor\n"))
    write(os.path.join(apps, "piilossa.desktop"), desktop_entry("Piilossa", script, "NoDisplay=true\n"))
    write(os.path.join(apps, "gnome.desktop"), desktop_entry("VainGnome", script, "OnlyShowIn=GNOME;\n"))
    write(os.path.join(apps, "puuttuu.desktop"), desktop_entry("TryExecPuuttuu", script, "TryExec=/ei/ole/olemassa\n"))
    write(os.path.join(apps, "muu.desktop"), desktop_entry("Aaa muu ohjelma", script, "Categories=Foo;\n"))
    autostart_marker = os.path.join(tmp, "autostart.out")
    write(os.path.join(home, ".config", "autostart", "auto.desktop"), desktop_entry("Auto", f"{script} autostart"))
    write(os.path.join(home, ".config", "autostart", "ei.desktop"), desktop_entry("Ei", f"{script} ei", "Hidden=true\n"))

    media = os.path.join(tmp, "media", "kayttaja")
    mountinfo = os.path.join(tmp, "mountinfo")
    write(mountinfo, "")
    png = os.path.join(ROOT, "spec", "icons", "user.png")
    shutil.copy(png, os.path.join(desk, "kuvatesti.png"))
    fm = os.path.join(tmp, "tiedostonhallinta.sh")
    fm_out = os.path.join(tmp, "fm.out")
    write(fm, f'#!/bin/sh\necho "$1" >> "{fm_out}"\n', 0o755)
    env = dict(os.environ, HOME=home, PKSESSION_FILEMANAGER=fm, PKSESSION_MOUNTINFO=mountinfo, PKSESSION_MEDIA_PREFIXES=media + "/", XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=data_home, XDG_DATA_DIRS=share,
               XDG_CONFIG_DIRS=os.path.join(tmp, "etc"), LANG="fi_FI.UTF-8", PKSESSION_OPENER=opener)
    for k in ("LC_ALL", "LC_MESSAGES"):
        env.pop(k, None)

    def start_module(sock):
        return subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"],
                                env=dict(env, QONDUIT_SOCKET=sock), stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def lines(path):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().split("\n")[:-1]
        except OSError:
            return []

    with running_host() as (sock, cache, run):
        mod = start_module(sock)
        try:
            c = Client(sock)
            c.hello("testaaja")

            def scene():
                c.send({"action": "debug_scene"})
                return c.expect("debug_scene", 2)

            def find(name, sc=None):
                return next((i for i in (sc or scene())["items"] if i["name"] == name and i["client_id"] != 1), None)

            sc = wait_for(lambda: (lambda s: s if s and find("muistio.txt", s) else None)(scene()), 15)
            check(sc is not None, "työpöytäkansion tiedostot ilmestyvät työpöydälle")
            if sc is None:
                print(mod.stderr.read(2000).decode() if mod.poll() is not None else "")
                return R.summary()
            M = find("muistio.txt", sc)["client_id"]
            names = sorted(i["name"] for i in sc["items"] if i["client_id"] == M)
            check(names == ["Kansio", "Roskakori", "Työpöytäohjelma", "kuvatesti.png", "muistio.txt"], "työpöydällä on tiedosto, kansio, ohjelma ja roskakori (piilotiedosto ei)", names)
            check(find("muistio.txt", sc)["type"] == "tiedosto" and find("Kansio", sc)["type"] == "kansio" and find("Työpöytäohjelma", sc)["type"] == "sovellus", "tyypit")
            check(find("sisalla.txt", sc) is None, "kansion sisältöä ei lueta ennen avaamista")

            def dbg(action, **kw):
                c.send(dict(action=action, client_id=M, **kw))

            def iid(name):
                return find(name)["item_id"]

            # --- kansion avaus lukee sisällön ---
            dbg("debug_open", item_id=iid("Kansio"))
            sc = wait_for(lambda: (lambda s: s if find("sisalla.txt", s) else None)(scene()))
            check(sc is not None and find("sisalla.txt", sc)["parent_id"] == iid("Kansio"), "kansion avaus täyttää sisällön")

            # --- tiedoston ja ohjelman avaus ---
            dbg("debug_open", item_id=iid("muistio.txt"))
            check(wait_for(lambda: lines(opener_out)) == [os.path.join(desk, "muistio.txt")], "tiedosto avautuu oletusohjelmalla", lines(opener_out))
            dbg("debug_open", item_id=iid("Työpöytäohjelma"))
            check(wait_for(lambda: lines(launch_out) and "desk" in lines(launch_out)[-1]), "työpöydän .desktop-ohjelma käynnistyy", lines(launch_out))

            # --- autostart ---
            check(wait_for(lambda: any(l.strip() == "autostart" for l in lines(launch_out))), "autostart-ohjelma käynnistyi", lines(launch_out))
            check(not any("ei" == l.strip() for l in lines(launch_out)), "Hidden=true -autostart ohitetaan")

            # --- Käynnistä-valikko ---
            def start_menu():
                c.send({"action": "debug_start_menu"})
                m = c.expect("debug_menu", 2)
                return m["items"] if m else []

            def menu_has_apps():
                return [i for i in start_menu() if i.get("type") == "submenu"]

            subs = wait_for(menu_has_apps)
            labels = {s["label"]: s for s in subs}
            check("Toimisto" in labels and "Muut" in labels, "ohjelmat luokittain (Toimisto, Muut)", list(labels))
            office = [i["label"] for i in labels.get("Toimisto", {}).get("items", [])]
            check("Toimisto suomeksi" in office, "nimi kielen mukaan", office)
            alln = [i["label"] for s in subs for i in s["items"]]
            check("Piilossa" not in alln and "VainGnome" not in alln and "TryExecPuuttuu" not in alln, "NoDisplay, OnlyShowIn ja TryExec suodattavat", alln)
            top = start_menu()
            ids = [i.get("id") or i.get("action") for i in top]
            check(ids[-6:] == ["power:run", "power:lock", "shutdown", "power:suspend", "power:reboot", "power:poweroff"], "valikon lopussa suoritus, lukitus, istunnon lopetus ja virta", ids)
            app_item = labels["Toimisto"]["items"][0]
            check(str(app_item.get("icon", "")).startswith("theme:") or app_item.get("icon") is None, "ohjelman kuvake teemasta", app_item)
            before = len(lines(launch_out))
            c.send({"action": "debug_start_click", "id": app_item["id"]})
            check(wait_for(lambda: len(lines(launch_out)) > before and "toimisto" in lines(launch_out)[-1]), "valikosta käynnistys", lines(launch_out))
            write(os.path.join(apps, "uusi.desktop"), desktop_entry("Uusi asennus", script, "Categories=Game;\n"))
            check(wait_for(lambda: any(s["label"] == "Pelit" for s in menu_has_apps()), 6), "uusi asennus ilmestyy valikkoon ilman uudelleenkäynnistystä")

            # --- nimeäminen ---
            dbg("debug_rename", item_id=iid("muistio.txt"), name="muistio2.txt")
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "muistio2.txt")) and not os.path.exists(os.path.join(desk, "muistio.txt"))), "nimeäminen nimeää tiedoston")
            check(wait_for(lambda: find("muistio2.txt")), "ikonin nimi päivittyy")
            write(os.path.join(desk, "toinen.txt"), "x")
            wait_for(lambda: find("toinen.txt"))
            dbg("debug_rename", item_id=iid("muistio2.txt"), name="toinen.txt")
            check(dialog_press(c, M, "ok"), "olemassa olevan nimen valinta näyttää virheen")
            check(os.path.exists(os.path.join(desk, "muistio2.txt")), "tiedostoa ei kirjoitettu päälle")
            dbg("debug_rename", item_id=iid("Kansio"), name="Kansio2")
            check(wait_for(lambda: os.path.isdir(os.path.join(desk, "Kansio2", ))), "kansio nimettiin")
            wait_for(lambda: find("Kansio2"))
            sc = scene()
            check(find("sisalla.txt", sc) is not None and find("sisalla.txt", sc)["parent_id"] == iid("Kansio2"), "uudelleennimetyn kansion sisältö säilyy")
            write(os.path.join(desk, "Kansio2", "uusi_levylla.txt"), "y")
            check(wait_for(lambda: find("uusi_levylla.txt")), "nimetyn kansion seuranta jatkuu")

            # --- roskakori ---
            dbg("debug_request_delete", item_id=iid("toinen.txt"))
            trash_files = os.path.join(data_home, "Trash", "files")
            check(wait_for(lambda: os.path.exists(os.path.join(trash_files, "toinen.txt"))), "poisto siirtää roskakoriin")
            check(os.path.exists(os.path.join(data_home, "Trash", "info", "toinen.txt.trashinfo")), "roskakorin trashinfo")
            check(wait_for(lambda: find("toinen.txt") is None), "poistettu ikoni katoaa")
            check(not os.path.exists(os.path.join(desk, "toinen.txt")), "tiedosto lähti työpöydältä")

            # --- luonti ---
            dbg("debug_request_create", parent_id="desktop", type="kansio", name="Luotu", x=300, y=200)
            check(wait_for(lambda: os.path.isdir(os.path.join(desk, "Luotu"))), "Uusi kansio luo kansion")
            ic = wait_for(lambda: find("Luotu"))
            check(ic and ic.get("x") == 300 and ic.get("y") == 200, "uusi ikoni valittuun paikkaan", ic)
            dbg("debug_request_create", parent_id="desktop", type="tiedosto", name="tyhja.txt", x=10, y=300)
            check(wait_for(lambda: os.path.isfile(os.path.join(desk, "tyhja.txt"))), "Uusi tiedosto luo tiedoston")
            dbg("debug_request_create", parent_id="desktop", type="tiedosto", name="tyhja.txt", x=10, y=300)
            check(dialog_press(c, M, "ok"), "olemassa olevan luonti näyttää virheen")
            dbg("debug_request_create", parent_id="desktop", type="tiedosto", name="a/b", x=10, y=300)
            check(dialog_press(c, M, "ok"), "kelpaamaton nimi näyttää virheen")
            check(not os.path.exists(os.path.join(desk, "a")), "polkua ei luotu")

            # --- raahaus ---
            wait_for(lambda: find("muistio2.txt"))
            dbg("debug_drop", item_id=iid("muistio2.txt"), target_id=iid("Luotu"), x=20, y=20)
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Luotu", "muistio2.txt")) and not os.path.exists(os.path.join(desk, "muistio2.txt"))), "kansioon raahaus siirtää tiedoston")
            check(wait_for(lambda: find("muistio2.txt") is None or find("muistio2.txt")["parent_id"] == iid("Luotu")), "ikoni siirtyy")
            dbg("debug_drop", item_id=iid("tyhja.txt"), target_id=iid("Luotu"), x=20, y=20, copy=True)
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Luotu", "tyhja.txt")) and os.path.exists(os.path.join(desk, "tyhja.txt"))), "Ctrl-raahaus kopioi")
            dbg("debug_drop", item_id=iid("Luotu"), target_id=iid("Luotu"), x=20, y=20)
            time.sleep(0.4)
            check(os.path.isdir(os.path.join(desk, "Luotu")) and not os.path.exists(os.path.join(desk, "Luotu", "Luotu")), "kansio itsensä päälle ei tee mitään")
            dbg("debug_drop", item_id=iid("tyhja.txt"), target_id="desktop", x=444, y=111)
            ic = wait_for(lambda: (lambda i: i if i and i.get("x") == 444 else None)(find("tyhja.txt")))
            check(ic and ic["y"] == 111, "saman säiliön raahaus vaihtaa vain paikkaa", ic)
            pos_file = os.path.join(home, ".config", "pkdesktop", "positions.properties")
            check(wait_for(lambda: os.path.exists(pos_file) and "444,111" in open(pos_file, encoding="utf-8").read()), "paikka tallentuu")

            # --- tiedostojen pudotus ulkoa ---
            dbg("debug_drop_files", item_id=iid("Luotu"), files=[outside])
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Luotu", "ulkona.txt"))), "kansion ikonille pudotettu tiedosto kopioituu")
            dbg("debug_drop_files", item_id=iid("Luotu"), files=[outside], background=True, container_id="desktop")
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "ulkona.txt"))), "työpöydän taustalle pudotettu tiedosto kopioituu")
            check(wait_for(lambda: find("ulkona.txt")), "kopio näkyy työpöydällä")
            before = len(lines(launch_out))
            dbg("debug_drop_files", item_id=iid("Työpöytäohjelma"), files=[outside])
            check(wait_for(lambda: len(lines(launch_out)) > before and outside in lines(launch_out)[-1]), "ohjelman ikonille pudotettu tiedosto avautuu ohjelmassa", lines(launch_out))

            # --- levyn muutokset ---
            write(os.path.join(desk, "levylta.txt"), "z")
            check(wait_for(lambda: find("levylta.txt")), "levylle ilmestyvä tiedosto ilmestyy työpöydälle")
            os.remove(os.path.join(desk, "levylta.txt"))
            check(wait_for(lambda: find("levylta.txt") is None), "levyltä poistuva tiedosto katoaa")
            shutil.rmtree(os.path.join(desk, "Kansio2"))
            check(wait_for(lambda: find("Kansio2") is None and find("sisalla.txt") is None), "levyltä poistuva kansio ja sen sisältö katoavat")


            # --- arkipäivän ominaisuudet ---
            daily(c, M, dbg, scene, find, iid, tmp, home, desk, data_home, launch_out, lines, cache, media, mountinfo, png, run, fm_out)

            # --- paikkojen muisti uudessa istunnossa ---
            mod.terminate()
            mod.wait(5)
            time.sleep(0.5)
            mod = start_module(sock)
            sc = wait_for(lambda: (lambda s: s if find("tyhja.txt", s) else None)(scene()), 15)
            ic = find("tyhja.txt", sc) if sc else None
            check(ic and ic.get("x") == 444 and ic.get("y") == 111, "ikonin paikka säilyy istunnosta toiseen", ic)
        finally:
            if mod.poll() is None:
                mod.terminate()
                try:
                    mod.wait(5)
                except subprocess.TimeoutExpired:
                    mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("Moduulin virhetuloste:\n" + err[:1500])
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
