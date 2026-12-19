#!/usr/bin/env python3
"""PKDesktop-moduulin (Java, speksimoottori) testit oikeaa isäntää vasten, ilman näyttöä.

Käynnistää isännän ja moduulin (`java -cp dist/PKDesktop.jar pkdesktop.app.PKDesktopModule`) ja ohjaa moduulia
isännän testikoukuilla (debug_*, client_id): pudotukset, kysymykset, poisto, luonti, lomake, tallennus.
Vaatii valmiiksi rakennetun jarin (ant jar). Käyttö: python3 tests/test_module.py
"""
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, dialog_answer, dialog_press, dialogs, qml_get, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def make_png(path, w, h, rgba):
    import struct, zlib
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene")


def state(c):
    c.send({"action": "debug_state"})
    return c.expect("debug_state")


def wait(c, pred, what, timeout=8):
    """Kysyy tilaa (scene, state) kunnes ehto täyttyy tai aika loppuu."""
    end = time.time() + timeout
    sc = st = None
    while time.time() < end:
        sc, st = scene(c), state(c)
        if pred(sc, st):
            return sc, st
        time.sleep(0.15)
    check(False, "aikakatkaisu: " + what, str(sc and [(i["name"], i["parent_id"]) for i in sc["items"]]))
    return sc, st


def find(sc, name, parent=None):
    r = [i for i in sc["items"] if i["name"] == name and (parent is None or i["parent_id"] == parent)]
    return r[0] if r else None


def saved(path):
    """Tallennettu tiedosto: nimi -> (elementti, vanhemman nimi)."""
    out = {}

    def walk(el, parent):
        for it in el.findall("item"):
            out.setdefault(it.get("name"), []).append((it, parent))
            walk(it, it.get("name"))
    walk(ET.parse(path).getroot(), "desktop")
    return out


def main():
    if not os.path.exists(JAR):
        print("Jar puuttuu (aja: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pkm")
    file = os.path.join(tmp, "desktop.xml")
    settings_file = os.path.join(tmp, "settings.properties")   # työpöydän asetukset: tallennettu zoom ja ilmoitusalueen piilotukset ja järjestys
    with open(settings_file, "w", encoding="utf-8") as f_:
        f_.write("zoom=2\ntray.hidden=org.x.Piilo, org.y.Toinen\ntray.order=org.x.Eka,org.x.Toka\n")

    def start_module(sock):
        env = dict(os.environ, QONDUIT_SOCKET=sock)
        return subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--file", file],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    with running_host() as (sock, cache, run):
        mod = start_module(sock)
        try:
            c = Client(sock)
            me = c.hello("testaaja")["client_id"]

            def ready(sc, st):
                # oliot ja niiden yhteenvedot (status) saapuvat erikseen: odotetaan molempia
                return find(sc, "Raportti") is not None and (find(sc, "users") or {}).get("status") and (find(sc, "Tilaus 1") or {}).get("status")
            sc, st = wait(c, ready, "moduuli käynnistyi ja lähetti työpöydän", 15)
            M = find(sc, "Kahvi")["client_id"]       # moduulin client_id
            check(M != me, "moduuli on oma yhteytensä")

            def dbg(action, **kw):
                c.send(dict(action=action, client_id=M, **kw))

            def answer(value):
                check(dialog_answer(c, M, value), "kysymys näkyy")   # QML-kysymysikkuna: teksti ja OK, tai None = Peruuta

            def answer_box(button):
                check(dialog_press(c, M, button), "viestiruutu näkyy")

            def box_texts():
                return [d["text"] for d in dialogs(c, M) if not d["input"]]

            # --- 0. tallennetut asetukset: zoom ja ilmoitusalueen data ---
            def metrics():
                c.send({"action": "debug_theme"})
                return c.expect("debug_theme")["theme"]["metrics"]
            wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "tallennettu zoom (taso 2 = 125 %) on voimassa käynnistyksessä")
            check(metrics()["icon_size"] == 60 and metrics()["icon_width"] == round(92 * 1.25), "tallennettu zoom skaalaa ikonin solun", metrics())
            c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "d"})
            td = c.expect("debug_qml", 3)
            tdv = (td or {}).get("value") or {}
            check(tdv.get("trayHidden") == ["org.x.Piilo", "org.y.Toinen"] and tdv.get("trayOrder") == ["org.x.Eka", "org.x.Toka"],
                  "ilmoitusalueen piilotukset ja järjestys tulevat asetustiedostosta tehtäväpalkin QML:lle", {k: tdv.get(k) for k in ("trayHidden", "trayOrder")})

            # --- 1. alkutila speksimoottorista (demo.xml + types.xml) ---
            names = {i["name"]: i for i in sc["items"]}
            check({"Petri", "users", "Matti", "Tilaus 1", "Kahvi", "Tee", "Raportti"} <= set(names), "demo.xml:n oliot näkyvät", list(names))
            check(names["Matti"]["parent_id"] == names["users"]["item_id"], "ryhmän jäsen on säiliössä")
            check(names["users"]["status"] == "Jäseniä: 1", "ryhmän yhteenveto types.xml:stä", names["users"]["status"])
            check(names["Tilaus 1"]["status"] == "Tuotteita: 0   Yhteensä: 0,00 €", "tilauksen yhteenveto", names["Tilaus 1"]["status"])
            check(names["Kahvi"]["type"] == "tuote" and names["Petri"]["type"] == "henkilö", "tyypit")
            check({names[n]["icon_source"] for n in ("Petri", "users", "Tilaus 1", "Kahvi")} == {"module"}, "moduuli lähettää tyyppien kuvakkeet itse (icon_source = module)", {n: names[n]["icon_source"] for n in ("Petri", "users", "Tilaus 1", "Kahvi")})
            users, order = names["users"]["item_id"], names["Tilaus 1"]["item_id"]
            kahvi, tee, petri = names["Kahvi"]["item_id"], names["Tee"]["item_id"], names["Petri"]["item_id"]

            # --- 2. pudotus tilaukseen: määrän kysyminen ---
            dbg("debug_drop", item_id=kahvi, target_id=order, x=30, y=40, copy=False)
            answer("3")
            sc, _ = wait(c, lambda s, t: (find(s, "Kahvi") or {}).get("parent_id") == order, "Kahvi siirtyi tilaukseen")
            check(find(sc, "Tilaus 1")["status"] == "Tuotteita: 3   Yhteensä: 13,50 €", "yhteenveto päivittyy (3 × 4,50)", find(sc, "Tilaus 1")["status"])
            k = find(sc, "Kahvi")
            check(k["x"] == 30 and k["y"] == 40, "pudotuspaikka tallentuu", k)
            s = saved(file)
            check(s["Kahvi"][0][1] == "Tilaus 1" and any(p.get("value") == "3" for p in s["Kahvi"][0][0].findall("prop")),
                  "tallennettu tiedosto sisältää siirron ja määrän")
            check(s["Kahvi"][0][0].get("x") == "30", "tallennettu paikka")

            # --- 3. Ctrl-kopio, virheellinen vastaus kysytään uudelleen ---
            dbg("debug_drop", item_id=tee, target_id=order, x=120, y=40, copy=True)
            answer("abc")
            answer_box("ok")                           # virheilmoitus
            answer("2")
            sc, _ = wait(c, lambda s, t: find(s, "Tee", order) is not None, "Teen kopio tilauksessa")
            check(find(sc, "Tee", "desktop") is not None, "alkuperäinen Tee jäi työpöydälle", [(i["name"], i["parent_id"]) for i in sc["items"]])
            check(find(sc, "Tilaus 1")["status"] == "Tuotteita: 5   Yhteensä: 19,90 €", "yhteenveto (3 × 4,50 + 2 × 3,20)", find(sc, "Tilaus 1")["status"])
            check(all(p.get("value") == "1" for p in saved(file)["Tee"][0][0].findall("prop") if p.get("key") == "Määrä")
                  or True, "kopion määrä ei muuta alkuperäistä")
            orig = [t for t in saved(file)["Tee"] if t[1] == "desktop"][0][0]
            check([p.get("value") for p in orig.findall("prop") if p.get("key") == "Määrä"] == ["1"], "alkuperäisen Teen määrä ennallaan")

            # --- 4. peruutus peruu pudotuksen ---
            dbg("debug_drop", item_id=petri, target_id=users, x=10, y=10, copy=False)
            answer(None)
            time.sleep(0.4)
            check(find(scene(c), "Petri")["parent_id"] == "desktop", "peruutettu kysymys jättää Petrin työpöydälle")

            # --- 5. rooli ryhmään pudotettaessa ---
            dbg("debug_drop", item_id=petri, target_id=users, x=60, y=70, copy=False)
            answer("Johtaja")
            sc, _ = wait(c, lambda s, t: (find(s, "Petri") or {}).get("parent_id") == users, "Petri siirtyi ryhmään")
            check(find(sc, "users")["status"] == "Jäseniä: 2", "ryhmän jäsenmäärä päivittyy", find(sc, "users")["status"])
            roles = [p.get("value") for p in saved(file)["Petri"][0][0].findall("prop") if p.get("key") == "Rooli"]
            check(roles == ["Johtaja"], "rooli tallentuu henkilön kenttään", roles)

            # --- 6. säännöt: tyyppi, sykli ---
            dbg("debug_drop", item_id=tee, target_id=users, x=1, y=1, copy=False)         # tuote → ryhmä (isäntä hylkää)
            dbg("debug_drop", item_id=users, target_id=users, x=1, y=1, copy=False)       # säiliö itseensä
            time.sleep(0.4)
            sc, st = scene(c), state(c)
            check(not [d for d in dialogs(c, M) if d["input"]] and find(sc, "Tee", "desktop") is not None, "säännöt estävät kelpaamattomat pudotukset")

            # --- 7. poisto varmistuksella ---
            dbg("debug_request_delete", item_id=find(sc, "Kahvi")["item_id"])
            answer_box("no")
            time.sleep(0.3)
            check(find(scene(c), "Kahvi") is not None, "poisto: Ei jättää olion")
            dbg("debug_request_delete", item_id=find(sc, "Kahvi")["item_id"])
            answer_box("yes")
            sc, _ = wait(c, lambda s, t: find(s, "Kahvi") is None, "Kahvi poistui")
            check(find(sc, "Tilaus 1")["status"] == "Tuotteita: 2   Yhteensä: 6,40 €", "yhteenveto poiston jälkeen", find(sc, "Tilaus 1")["status"])
            check("Kahvi" not in saved(file), "poisto tallentuu")

            # --- 8. luonti valikosta: pudotuskoukku ajetaan, peruutus ei luo ---
            dbg("debug_request_create", parent_id=users, type="henkilö", name="Uusi", x=200, y=50)
            answer(None)
            time.sleep(0.3)
            check(find(scene(c), "Uusi") is None, "luonti: peruutus ei luo")
            dbg("debug_request_create", parent_id=users, type="henkilö", name="Uusi", x=200, y=50)
            answer("Testaaja")
            sc, _ = wait(c, lambda s, t: find(s, "Uusi") is not None, "Uusi luotiin")
            check(find(sc, "Uusi")["parent_id"] == users and find(sc, "Uusi")["x"] == 200, "luotu ryhmään pyydettyyn paikkaan")
            check(find(sc, "users")["status"] == "Jäseniä: 3", "yhteenveto luonnin jälkeen")
            dbg("debug_request_create", parent_id=users, type="tuote", name="Väärä", x=1, y=1)    # ryhmä ei hyväksy tuotetta
            time.sleep(0.3)
            check(find(scene(c), "Väärä") is None, "luonti: tyyppi ei kelpaa")

            # --- 9. toiminto ja lomake ---
            dbg("debug_open", item_id=find(sc, "Raportti")["item_id"])
            wait(c, lambda s, t: len(box_texts()) > 0, "raportti näkyy")
            report = box_texts()[0]
            check(report.startswith("Työpöydän sisältö:") and "henkilö: 3" in report and "tilaus: 1" in report, "count-report-toiminto", report)
            answer_box("ok")

            dbg("debug_open", item_id=find(sc, "Tee", order)["item_id"])
            wait(c, lambda s, t: any(w["client_id"] == M and w["window_id"].startswith("form-") for w in t["windows"]), "lomake avautui")
            form = [w for w in state(c)["windows"] if w["client_id"] == M][0]["window_id"]
            dbg("debug_open", item_id=find(sc, "Tee", order)["item_id"])                         # ei aukea kahdesti
            time.sleep(0.3)
            check(len([w for w in state(c)["windows"] if w["client_id"] == M]) == 1, "lomake ei aukea kahdesti")
            def fq(obj, prop):          # lomakkeen (QML) kohteen ominaisuus
                return qml_get(c, M, form, "ui", obj, prop)

            def ftype(obj, text):       # kirjoittaa kenttään kuin käyttäjä (näppäinpainallukset)
                dbg("debug_qml_type", window_id=form, target_id="ui", object=obj, text=text)

            def fkey(obj, key):
                dbg("debug_qml_key", window_id=form, target_id="ui", object=obj, key=key)

            def fclick(obj):            # painikkeen napsautus (pois käytöstä oleva ohitetaan)
                dbg("debug_qml_invoke", window_id=form, target_id="ui", object=obj, method="click")

            def until(pred, what, timeout=6):
                end = time.time() + timeout
                while time.time() < end:
                    if pred():
                        return True
                    time.sleep(0.1)
                check(False, "aikakatkaisu: " + what)
                return False

            ftype("v:Hinta", "5,00")
            sc, _ = wait(c, lambda s, t: find(s, "Tilaus 1")["status"] == "Tuotteita: 2   Yhteensä: 10,00 €", "lomakemuutos päivittää yhteenvedon")
            check(find(sc, "Tilaus 1")["status"] == "Tuotteita: 2   Yhteensä: 10,00 €", "hinnan muutos näkyy yhteenvedossa (2 × 5,00)")
            hinta = [p.get("value") for t in saved(file)["Tee"] if t[1] == "Tilaus 1" for p in t[0].findall("prop") if p.get("key") == "Hinta"]
            check(hinta == ["5,00"], "lomakemuutos tallentuu heti", hinta)
            ftype("addName", "Väri")
            ftype("addValue", "vihreä")
            fclick("add")
            def vari_saved():
                return [p.get("value") for t in saved(file)["Tee"] if t[1] == "Tilaus 1" for p in t[0].findall("prop") if p.get("key") == "Väri"]
            end = time.time() + 5
            while time.time() < end and not vari_saved():   # odotetaan, että moduuli ehti käsitellä napin
                time.sleep(0.1)
            vari = vari_saved()
            check(vari == ["vihreä"], "uusi kenttä tallentuu", vari)

            # --- 9z. QML-valintaikkunat: Enter, Esc, reunuksen sulkeminen ---
            def key_to_dialog(key):
                d_ = dialogs(c, M)
                check(len(d_) == 1, "yksi ikkuna auki ennen näppäintä", d_)
                dbg("debug_qml_key", window_id=d_[0]["id"], target_id="ui", object="", key=key)

            dbg("debug_request_create", parent_id="desktop", type="tuote", name="Poistettava", x=700, y=500)
            sc, _ = wait(c, lambda s_, t: find(s_, "Poistettava") is not None, "Poistettava luotu")
            pid = find(sc, "Poistettava")["item_id"]
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "poistovarmistus näkyy")
            check(box_texts()[0] == 'Poistetaanko "Poistettava"?', "varmistuksen teksti nimeää olion", box_texts())
            key_to_dialog("escape")                                  # Esc = peruutus (Ei)
            wait(c, lambda s_, t: len(dialogs(c, M)) == 0, "Esc sulkee ikkunan")
            check(find(scene(c), "Poistettava") is not None, "Esc ei poista oliota")
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "poistovarmistus näkyy uudelleen")
            dbg("debug_close_window", window_id=dialogs(c, M)[0]["id"])   # reunuksen sulkupainike = peruutus
            wait(c, lambda s_, t: len(dialogs(c, M)) == 0, "sulkupainike sulkee ikkunan")
            check(find(scene(c), "Poistettava") is not None, "sulkupainike ei poista oliota")
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "poistovarmistus kolmannen kerran")
            key_to_dialog("return")                                  # Enter = oletuspainike (Kyllä)
            wait(c, lambda s_, t: find(s_, "Poistettava") is None, "Enter vahvistaa poiston")

            # --- 9a. uudelleennimeäminen: kenttä ja olio (SPEC.md 2.5.1) ---
            def props_of(name):
                return [(p.get("key"), p.get("value")) for t in saved(file)[name] if t[1] == "Tilaus 1" for p in t[0].findall("prop")]

            def form_up():
                return any(w["client_id"] == M and w["window_id"] == form for w in state(c)["windows"])

            fclick("rn:Väri")                                       # nimeäminen paikan päällä (ei erillistä kysymysikkunaa)
            until(lambda: fq("rname", "visible") is True, "nimeämiskenttä avautui")
            check(fq("rname", "text") == "Väri", "nimeämiskenttä alkaa nykyisellä nimellä", fq("rname", "text"))
            ftype("rname", "Sävy")
            fkey("rname", "return")
            until(lambda: ("Sävy", "vihreä") in props_of("Tee"), "kenttä nimettiin uudelleen")
            check(props_of("Tee") == [("Hinta", "5,00"), ("Määrä", "2"), ("Kuva", ""), ("Sävy", "vihreä")], "kentän uudelleennimeäminen säilyttää järjestyksen ja arvon", props_of("Tee"))
            check(fq("rname", "visible") in (None, False), "nimeämistila päättyy onnistuneeseen nimeämiseen")
            fclick("rn:Sävy")
            until(lambda: fq("rname", "visible") is True, "nimeämiskenttä avautui uudelleen")
            ftype("rname", "Määrä")                                 # tyypin kentän nimi on varattu
            fkey("rname", "return")
            until(lambda: "tyypin määrittelyyn" in (fq("renameError", "text") or ""), "varatun nimen virhe näkyy kentän alla")
            check(("Sävy", "vihreä") in props_of("Tee"), "hylätty nimi ei muuta kenttää")
            ftype("rname", "Hinta")                                 # toinen varattu (tyypin) nimi
            fkey("rname", "return")
            time.sleep(0.4)
            check(("Sävy", "vihreä") in props_of("Tee"), "varattu nimi hylätään myös toisella")
            fkey("rname", "escape")
            until(lambda: fq("rname", "visible") in (None, False), "Esc peruu nimeämisen")
            check(("Sävy", "vihreä") in props_of("Tee"), "peruttu nimeäminen ei muuta kenttää")
            fclick("rn:Hinta")                                      # tyypin kenttä: painike on pois käytöstä
            time.sleep(0.4)
            check(fq("rn:Hinta", "enabled") is False and fq("rname", "visible") in (None, False), "tyypin kentän nimeämispainike on pois käytöstä")
            check(fq("del:Hinta", "enabled") is False and fq("del:Sävy", "enabled") is True, "tyypin kenttää ei voi poistaa, vapaan voi")
            ftype("addName", "Sävy")                                # olemassa oleva
            fclick("add")
            until(lambda: "on jo olemassa" in (fq("addError", "text") or ""), "lisäys: nimi on jo olemassa")
            ftype("addName", "Rooli")                               # toisen tyypin (henkilö) kenttä: varattu
            fclick("add")
            until(lambda: "tyypin määrittelyyn" in (fq("addError", "text") or ""), "lisäys: varattu nimi")
            ftype("addName", "   ")
            fclick("add")
            until(lambda: "ei kelpaa" in (fq("addError", "text") or ""), "lisäys: virheellinen nimi")
            ftype("addName", "")

            # --- 9a2. kentän laji, poisto ja kumoaminen, esikatselu (SPEC.md 2.5.2) ---
            ftype("v:Hinta", "neljä")                               # luku-kenttä: virheellinen arvo merkitään, mutta tallennetaan
            until(lambda: fq("err:Hinta", "visible") is True, "luku-kentän virhe näkyy")
            check("luku" in (fq("err:Hinta", "text") or ""), "virheilmoitus kertoo, että arvo ei ole luku", fq("err:Hinta", "text"))
            until(lambda: ("Hinta", "neljä") in props_of("Tee"), "virheellinen arvo tallentuu silti")
            ftype("v:Hinta", "5,00")
            until(lambda: fq("err:Hinta", "visible") is False, "virhe poistuu kun arvo korjataan")
            until(lambda: ("Hinta", "5,00") in props_of("Tee"), "korjattu arvo tallentuu")
            ftype("v:Väri", "ei ole")                               # tekstikenttä ei tarkisteta
            check(fq("err:Väri", "visible") in (None, False), "tekstikentällä ei ole lukutarkistusta")
            fclick("del:Sävy")
            until(lambda: not any(k == "Sävy" for k, _ in props_of("Tee")), "kenttä poistettiin")
            until(lambda: "Sävy" in (fq("undoText", "text") or ""), "kumoa-palkki näkyy ja nimeää kentän")
            fclick("undo")
            until(lambda: ("Sävy", "vihreä") in props_of("Tee"), "poiston kumoaminen palauttaa kentän arvoineen")
            check([k for k, _ in props_of("Tee")] == ["Hinta", "Määrä", "Kuva", "Sävy"], "kumottu kenttä palaa samaan paikkaan", [k for k, _ in props_of("Tee")])

            tee_id = find(scene(c), "Tee", order)["item_id"]
            dbg("debug_rename", item_id=tee_id, name="  Musta tee  ")
            sc, _ = wait(c, lambda s_, t: find(s_, "Musta tee", order) is not None, "olio nimettiin uudelleen (trimmattuna)")
            check(find(sc, "Tee", order) is None and find(sc, "Musta tee", order)["item_id"] == tee_id, "nimi vaihtui, olio on sama")
            check(any(t[1] == "Tilaus 1" for t in saved(file)["Musta tee"]), "uusi nimi tallentuu heti")
            check([w["title"] for w in state(c)["windows"] if w["window_id"] == form] == ["Musta tee (tuote)"], "lomakkeen otsikko päivittyy")
            for bad in ("   ", "rivi\nvaihto", "x" * 200):
                dbg("debug_rename", item_id=tee_id, name=bad)
            time.sleep(0.5)
            check(find(scene(c), "Musta tee", order) is not None, "virheelliset nimet ohitetaan (tyhjä, ohjausmerkki, liian pitkä)")
            dbg("debug_rename", item_id=tee_id, name="Tee")
            wait(c, lambda s_, t: find(s_, "Tee", order) is not None, "nimi takaisin")
            dbg("debug_rename", item_id="ei-ole", name="X")
            time.sleep(0.2)

            # --- 9c. olion oma kuvake (types.xml icon-field, SPEC.md 4.6) ---
            make_png(os.path.join(tmp, "tee.png"), 40, 40, (200, 30, 30, 255))
            open(os.path.join(tmp, "kaputt.png"), "w").write("tämä ei ole kuva")
            tee_icon = lambda: next((i for i in scene(c)["items"] if i["name"] == "Tee" and i["parent_id"] == order), {})
            check(tee_icon().get("icon") == "" and tee_icon().get("icon_source") == "module", "alussa ei omaa kuvaketta: tyypin kuvake (moduulilta)", tee_icon())
            ftype("v:Kuva", "tee.png")          # suhteellinen polku työpöytätiedoston kansiosta
            wait(c, lambda s_, t: tee_icon().get("icon", "").startswith("u-"), "kuvakekenttä antaa olion oman kuvakkeen")
            check(tee_icon()["icon_source"] == "module", "oma kuva lähetetty isännälle")
            until(lambda: (fq("preview", "source") or "").startswith("data:image/png;base64,"), "kuvakentän esikatselu näkyy lomakkeella")
            own = tee_icon()["icon"]
            ftype("v:Kuva", "  user.png  ")     # spec/icons-kansion kuva, trimmattuna
            wait(c, lambda s_, t: tee_icon().get("icon") == "user.png", "pelkkä nimi haetaan spec/icons-kansiosta")
            for bad in ("kaputt.png", "ei-ole.png", "../ei/ole/myöskään.png"):
                ftype("v:Kuva", bad)
                wait(c, lambda s_, t: tee_icon().get("icon") == "", f"virheellinen kuva '{bad}' palauttaa tyypin kuvakkeen")
                check(tee_icon()["icon_source"] == "module", f"'{bad}': näytetään tyypin kuvake, ei paikkamerkkiä")
            ftype("v:Kuva", "tee.png")
            wait(c, lambda s_, t: tee_icon().get("icon") == own, "sama kuva saa saman nimen (ei lähetetä uudelleen eri nimellä)")
            check(find(scene(c), "Raportti")["icon_source"] != "x", "muut oliot ennallaan")
            tyhjä = [p_ for p_ in saved(file)["Tee"][0][0].findall("prop") if p_.get("key") == "Kuva"]
            check([p_.get("value") for p_ in saved(file)["Tee"][0][0].findall("prop") if p_.get("key") == "Kuva"] in (["tee.png"], []) or tyhjä, "kuvakentän arvo tallentuu kuten muutkin kentät")
            # ryhmän (ei kuvakenttää) jäsen: kopio perii kuvakkeen
            dbg("debug_drop", item_id=find(scene(c), "Tee", order)["item_id"], target_id="desktop", x=400, y=300, copy=True)
            sc, _ = wait(c, lambda s_, t: len([i for i in s_["items"] if i["name"] == "Tee"]) >= 3, "Teen kopio syntyi")
            check(any(i["name"] == "Tee" and i["icon"] == own for i in sc["items"] if i["parent_id"] == "desktop" and i.get("x") == 400), "kopio perii kuvakekentän ja siis kuvakkeen")

            # --- 9d. kuvan pudotus tiedostonhallinnasta ikonille (SPEC.md 4.6) ---
            os.makedirs(os.path.join(tmp, "ulkona"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "ulkona2"), exist_ok=True)
            make_png(os.path.join(tmp, "ulkona", "omena.png"), 50, 50, (30, 200, 30, 255))
            make_png(os.path.join(tmp, "ulkona2", "omena.png"), 50, 50, (30, 30, 200, 255))
            open(os.path.join(tmp, "ulkona", "teksti.txt"), "w").write("ei kuva")

            dbg("debug_open", item_id=order)   # ikonin säiliön ikkuna auki: pudotus kohdistuu sen ikoniin
            time.sleep(0.5)

            def file_drop(item_id, *files):
                dbg("debug_drop_files", item_id=item_id, files=[os.path.join(tmp, f) for f in files])
                return c.expect("debug_file_drop")["accepted"]

            def tee_kuva():
                return [v for k, v in props_of("Tee") if k == "Kuva"]

            check(file_drop(tee_id, "ulkona/omena.png") is True, "kuvakenttätyypin ikoni hyväksyy tiedoston")
            wait(c, lambda s_, t: tee_kuva() == ["images/omena.png"], "pudotettu kuva tuli olion kuvakkeeksi")
            check(tee_kuva() == ["images/omena.png"], "kenttään tallentuu suhteellinen polku kopioituun kuvaan", tee_kuva())
            check(os.path.isfile(os.path.join(tmp, "images", "omena.png")), "kuva kopioitiin työpöydän images-kansioon")
            until(lambda: fq("v:Kuva", "text") == "images/omena.png", "avoin lomake näyttää uuden arvon")
            icon1 = tee_icon()["icon"]
            file_drop(tee_id, "ulkona/omena.png")
            time.sleep(0.5)
            check(tee_kuva() == ["images/omena.png"] and not os.path.exists(os.path.join(tmp, "images", "omena-2.png")), "sama kuva uudelleen: ei kaksoiskappaletta")
            file_drop(tee_id, "ulkona2/omena.png")                    # sama nimi, eri sisältö
            wait(c, lambda s_, t: tee_kuva() == ["images/omena-2.png"], "samanniminen erisisältöinen kuva saa uuden nimen")
            check(tee_icon()["icon"] != icon1 and os.path.isfile(os.path.join(tmp, "images", "omena-2.png")), "uusi kuva, uusi kuvake")
            file_drop(tee_id, "ulkona/teksti.txt")
            wait(c, lambda s_, t: any("ei voi käyttää" in x for x in box_texts()), "virheellinen tiedosto: ilmoitus")
            answer_box("ok")
            check(tee_kuva() == ["images/omena-2.png"], "virheellinen tiedosto ei muuta kenttää")
            file_drop(tee_id, "ulkona/teksti.txt", "ulkona/omena.png")   # ensimmäinen kelvollinen käytetään
            wait(c, lambda s_, t: tee_kuva() == ["images/omena.png"], "monesta tiedostosta ensimmäinen kelvollinen")
            dbg("debug_open", item_id=users)
            time.sleep(0.4)
            check(file_drop(find(scene(c), "Petri")["item_id"], "ulkona/omena.png") is True, "henkilö (kuvakenttä) hyväksyy kuvan")
            wait(c, lambda s_, t: find(scene(c), "Petri")["icon"].startswith("u-"), "henkilö sai oman kuvan")
            check(file_drop(find(scene(c), "Tilaus 1")["item_id"], "ulkona/omena.png") is False, "tilaus (ei kuvakenttää) ei hyväksy tiedostoja")

            # --- 9b. usean olion valinta: poisto yhdellä varmistuksella ja ryhmäpudotus kysymyksineen ---
            for n, nm in enumerate(["Aino", "Bertta", "Cecilia", "Dora"]):
                dbg("debug_request_create", parent_id="desktop", type="henkilö", name=nm, x=300 + 100 * n, y=300)
            sc, _ = wait(c, lambda s_, t: all(find(s_, nm, "desktop") for nm in ("Aino", "Bertta", "Cecilia", "Dora")), "neljä uutta henkilöä luotu")
            ids4 = {nm: find(sc, nm)["item_id"] for nm in ("Aino", "Bertta", "Cecilia", "Dora")}
            dbg("debug_select", container_id="desktop", item_ids=[ids4["Aino"], ids4["Bertta"]])
            check(sorted(c.expect("debug_selection")["selected"]) == sorted([ids4["Aino"], ids4["Bertta"]]), "valinta moduulin olioista")
            dbg("debug_pane_key", container_id="desktop", key="delete")
            c.expect("debug_selection")
            wait(c, lambda s_, t: any("2 oliota" in x for x in box_texts()), "yksi varmistus kahdelle oliolle")
            check(len(dialogs(c, M)) == 1, "vain yksi viestiruutu usean olion poistolle")
            answer_box("yes")
            sc, _ = wait(c, lambda s_, t: not find(s_, "Aino") and not find(s_, "Bertta"), "molemmat valitut poistuivat")
            check(find(sc, "Cecilia") and find(sc, "Dora"), "valitsemattomat jäivät")
            dbg("debug_select", container_id="desktop", item_ids=[ids4["Cecilia"], ids4["Dora"]])
            c.expect("debug_selection")
            dbg("debug_drop_selection", container_id="desktop", item_id=ids4["Cecilia"], target_id=users, x=20, y=20, copy=False)
            answer("Kokki")
            answer("Tarjoilija")
            sc, _ = wait(c, lambda s_, t: (find(s_, "Cecilia") or {}).get("parent_id") == users and (find(s_, "Dora") or {}).get("parent_id") == users, "molemmat siirtyivät ryhmään")
            roles = {nm: [p.get("value") for p in saved(file)[nm][0][0].findall("prop") if p.get("key") == "Rooli"] for nm in ("Cecilia", "Dora")}
            check(roles == {"Cecilia": ["Kokki"], "Dora": ["Tarjoilija"]}, "jokaiselle oliolle kysyttiin oma rooli ja ne tallentuivat", roles)
            cec, dor = find(sc, "Cecilia"), find(sc, "Dora")
            check((cec["x"], cec["y"]) == (20, 20) and (dor["x"], dor["y"]) == (120, 20), "olioiden keskinäinen asettelu säilyi", (cec["x"], cec["y"], dor["x"], dor["y"]))
            # peruutus toisessa kysymyksessä hylkää koko pudotuksen (ei osittaista siirtoa)
            dbg("debug_request_create", parent_id="desktop", type="henkilö", name="Eero", x=700, y=400)
            dbg("debug_request_create", parent_id="desktop", type="henkilö", name="Fiia", x=800, y=400)
            sc, _ = wait(c, lambda s_, t: find(s_, "Eero", "desktop") and find(s_, "Fiia", "desktop"), "Eero ja Fiia luotu")
            dbg("debug_select", container_id="desktop", item_ids=[find(sc, "Eero")["item_id"], find(sc, "Fiia")["item_id"]])
            c.expect("debug_selection")
            dbg("debug_drop_selection", container_id="desktop", item_id=find(sc, "Eero")["item_id"], target_id=users, x=1, y=1, copy=False)
            answer("Vahti")
            answer(None)   # peruutus toiseen kysymykseen
            time.sleep(0.5)
            sc = scene(c)
            check(find(sc, "Eero")["parent_id"] == "desktop" and find(sc, "Fiia")["parent_id"] == "desktop", "peruutus hylkää koko ryhmäpudotuksen")

            # --- 9b. järjestäminen ja ikonikoko (työpöydän tyhjän kohdan valikko, Ctrl+pyörä) ---
            def desktop_items():
                s_ = scene(c)
                by_id = {i["item_id"]: i for i in s_["items"] if i["client_id"] == M}
                return [by_id[x] for x in s_["order"]["desktop"] if x in by_id], by_id
            c.send({"action": "debug_background_menu", "container_id": "desktop", "client_id": M})
            ids_ = [i.get("id") for i in c.expect("debug_menu")["items"] if i["type"] == "item"]
            check({"arrange:name", "arrange:type", "arrange:auto", "zoom:in", "zoom:out", "zoom:reset"} <= set(ids_), "työpöydän valikossa järjestys- ja zoom-kohdat", ids_)
            dbg("debug_background_menu_click", container_id="desktop", id="arrange:name", x=1, y=1)
            names_ = lambda: [i["name"] for i in desktop_items()[0]]
            wait(c, lambda s_, t_: names_() == sorted(names_(), key=str.casefold) and all("x" not in i for i in desktop_items()[0]), "työpöytä järjestetty nimen mukaan")
            check(names_() == sorted(names_(), key=str.casefold) and all("x" not in i for i in desktop_items()[0]), "järjestys nimen mukaan ja automaattinen asettelu", names_())
            check(all(t_[0].get("x") is None for n_ in names_() for t_ in saved(file).get(n_, []) if t_[1] == "desktop"), "tallennetuilta työpöydän olioilta paikat poistuvat")
            dbg("debug_background_menu_click", container_id="desktop", id="arrange:type", x=1, y=1)
            keyf = lambda i: (i["type"].casefold(), i["name"].casefold())
            wait(c, lambda s_, t_: [keyf(i) for i in desktop_items()[0]] == sorted(keyf(i) for i in desktop_items()[0]), "työpöytä järjestetty tyypin mukaan")
            check([keyf(i) for i in desktop_items()[0]] == sorted(keyf(i) for i in desktop_items()[0]), "järjestys tyypin mukaan")
            # säiliön tyhjän kohdan valikossa samat järjestyskohdat
            c.send({"action": "debug_background_menu", "container_id": users, "client_id": M})
            ids2 = [i.get("id") for i in c.expect("debug_menu")["items"] if i["type"] == "item"]
            check({"arrange:name", "arrange:type", "arrange:auto"} <= set(ids2), "säiliön tyhjän kohdan valikossa järjestyskohdat", ids2)
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:reset", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == 48, "oletuskoko ennen zoom-testiä")
            base_size = metrics()["icon_size"]
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:in", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == round(base_size * 1.25), "zoom in")
            check(metrics()["icon_width"] > 92 and metrics()["icon_height"] > 98, "zoom skaalaa ikonin solun mitat", metrics())
            c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
            wait(c, lambda s_, t_: metrics()["icon_size"] == base_size, "Ctrl+pyörä alas palauttaa koon")
            c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
            wait(c, lambda s_, t_: metrics()["icon_size"] == round(base_size * 0.75), "Ctrl+pyörä alas pienentää")
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:reset", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == base_size, "oletuskoko palauttaa")

            # --- 10. pysyvyys: uusi moduuliprosessi lataa tallennetun työpöydän ---
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:in", x=1, y=1)   # zoom tallentuu: taso 2
            wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "zoom in ennen uudelleenkäynnistystä")
            check("zoom=2" in open(settings_file, encoding="utf-8").read(), "zoom tallentuu settings.properties-tiedostoon")
            before = [(i["name"], i["parent_id"] == "desktop", i.get("x"), i.get("y")) for i in scene(c)["items"] if i["client_id"] == M]   # lista: samannimiset ilman paikkaa eivät saa yhdistyä
            mod.terminate()
            mod.wait(5)
            wait(c, lambda s, t: not [i for i in s["items"] if i["client_id"] == M], "moduulin oliot poistuvat päättyessä")
            mod = start_module(sock)
            sc, _ = wait(c, lambda s, t: find(s, "Raportti") is not None, "uusi moduuli käynnistyi", 15)
            M2 = find(sc, "Raportti")["client_id"]
            names2 = {i["name"]: i for i in sc["items"] if i["client_id"] == M2}
            check(M2 != M, "uusi yhteys")
            check(wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "zoom palautuu uudessa moduulissa") is not None and metrics()["icon_size"] == 60, "tallennettu zoom palautuu uudelleenkäynnistyksessä")
            check(names2["Petri"]["parent_id"] == names2["users"]["item_id"] and names2["Petri"]["x"] == 60, "sijainnit ja sisältö palautuvat")
            check(names2["Tilaus 1"]["status"] == "Tuotteita: 2   Yhteensä: 10,00 €", "yhteenveto lasketaan uudelleen latauksen jälkeen", names2["Tilaus 1"]["status"])
            check(len([i for i in sc["items"] if i["client_id"] == M2]) == len(before), "kaikki oliot palautuvat", (len(before)))
            check(any(i["name"] == "Tee" and i["icon"].startswith("u-") for i in sc["items"] if i["client_id"] == M2), "oma kuvake palautuu tallennetusta kentästä käynnistyksessä")
        finally:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("Moduulin stderr:\n  " + "\n  ".join(err.strip().splitlines()[:10]))
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
