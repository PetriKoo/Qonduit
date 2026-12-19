#!/usr/bin/env python3
"""QML-komponentti (qonduit/protocol.md luku 13): lataus, host.data-sidonta, host.send-tapahtumat, virheet, hiekkalaatikko
(importit, kielletyt tunnisteet, ei verkkoa eikä tiedostoja), uudelleenlataus ja rajat. Ajaa isännän ilman näyttöä (ohjelmistopiirto).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_qml.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check

BASIC = """import QtQuick
Rectangle {
    id: root
    color: "#223344"
    property string shown: host.data.title ? host.data.title : "ei"
    property int count: host.data.count !== undefined ? host.data.count : -1
    Text { anchors.centerIn: parent; text: root.shown; color: "white" }
    MouseArea { anchors.fill: parent; onClicked: host.send("klik", {x: 5, lista: [1, 2], teksti: "ä"}) }
}"""


def window(c, qml, wid="w", extra=None, **comp):
    comps = [dict({"type": "qml", "id": "q", "source": qml}, **comp)] + (extra or [])
    c.send({"action": "create_window", "window_id": wid, "title": "QML", "width": 320, "height": 240, "layout": "vbox", "components": comps})


def prop(c, name, wid="w", target="q"):
    c.send({"action": "debug_qml", "window_id": wid, "target_id": target, "property": name})
    m = c.expect("debug_qml")
    return m["value"] if m else None


def click(c, x=20, y=20, wid="w", target="q"):
    c.send({"action": "debug_qml_click", "window_id": wid, "target_id": target, "x": x, "y": y})


def windows(c):
    c.send({"action": "debug_state"})
    return [w["window_id"] for w in c.expect("debug_state")["windows"]]


def error_for(c, qml, **comp):
    window(c, qml, wid="e", **comp)
    e = c.expect("error")
    return e


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("qml")

        # --- perustoiminta ---
        window(c, BASIC, data={"title": "Alku"})
        time.sleep(0.8)
        check(c.recv(0.2) is None and "w" in windows(c), "QML-ikkuna syntyy ilman virhettä")
        check(prop(c, "shown") == "Alku", "host.data-alkuarvo näkyy QML:ssä", prop(c, "shown"))
        click(c)
        e = c.expect("user_action")
        check(e and e["action_type"] == "qml_event" and e["target_id"] == "q" and e["name"] == "klik"
              and e["value"] == {"x": 5, "lista": [1, 2], "teksti": "ä"} and e["window_id"] == "w", "host.send: tapahtuma ja JSON-arvo moduulille", e)

        # --- data: yhdistäminen, yksittäinen avain, poisto ---
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data", "value": {"title": "Uusi", "count": 3}})
        time.sleep(0.3)
        check(prop(c, "shown") == "Uusi" and prop(c, "count") == 3, "set_property data päivittää sitomukset", (prop(c, "shown"), prop(c, "count")))
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data.count", "value": 7})
        time.sleep(0.2)
        check(prop(c, "count") == 7 and prop(c, "shown") == "Uusi", "data.<avain> asettaa yhden arvon, muut säilyvät")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data.title", "value": None})
        time.sleep(0.2)
        check(prop(c, "shown") == "ei", "null poistaa avaimen")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data", "value": "ei objekti"})
        check(c.expect("error")["code"] == "bad_qml", "data pitää olla objekti")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "text", "value": "x"})
        check(c.expect("error")["code"] == "bad_property", "muita ominaisuuksia ei voi asettaa")

        # --- uudelleenlataus ---
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "source",
                "value": "import QtQuick\nItem { property string shown: 'toinen' }"})
        time.sleep(0.5)
        check(c.recv(0.2) is None and prop(c, "shown") == "toinen", "source korvaa QML:n", prop(c, "shown"))
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "source", "value": "import QtQuick\nItem { rikki: }"})
        e = c.expect("error")
        check(e and e["code"] == "bad_qml" and prop(c, "shown") == "toinen", "virheellinen source hylätään, vanha jää voimaan", e)

        # --- QML-virheet luonnissa ---
        for name, qml, extra in [("syntaksivirhe", "import QtQuick\nRectangle { color: }", {}),
                                 ("tuntematon tyyppi", "import QtQuick\nOlematonTyyppi { }", {}),
                                 ("juuri ei ole Item", "import QtQml\nQtObject { }", {}),
                                 ("ei QtQuick-importtia", "Rectangle { }", {}),
                                 ("sallimaton import", "import QtQuick\nimport QtWebEngine\nItem { }", {}),
                                 ("tiedostoimport", "import QtQuick\nimport \"polku\"\nItem { }", {}),
                                 ("työkalumoduuli", "import QtQuick\nimport Qt.labs.platform\nItem { }", {}),
                                 ("Dialogs-moduuli", "import QtQuick\nimport QtQuick.Dialogs\nItem { }", {}),
                                 ("pragma", "pragma Singleton\nimport QtQuick\nItem { }", {}),
                                 ("XMLHttpRequest", "import QtQuick\nItem { Component.onCompleted: { var r = new XMLHttpRequest() } }", {}),
                                 ("createQmlObject", "import QtQuick\nItem { Component.onCompleted: Qt.createQmlObject('import QtQuick; Item {}', this) }", {}),
                                 ("openUrlExternally", "import QtQuick\nItem { Component.onCompleted: Qt.openUrlExternally('http://x') }", {}),
                                 ("eval", "import QtQuick\nItem { Component.onCompleted: eval('1') }", {}),
                                 ("liian pitkä", "import QtQuick\nItem { property string s: '" + "x" * 300000 + "' }", {})]:
            e = error_for(c, qml)
            check(e and e["code"] == "bad_qml", f"virhe: {name}", e)
        check("e" not in windows(c), "virheellistä ikkunaa ei jää näkyviin")
        window(c, "ei merkkijono", wid="e")
        e = c.expect("error")
        check(e["code"] in ("bad_qml", "bad_window"), "source ei QML-teksti", e)
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "id": "q"}]})
        check(c.expect("error")["code"] == "bad_qml", "source puuttuu")
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "source": BASIC}]})
        check(c.expect("error")["code"] == "bad_window", "id puuttuu")
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "id": "q", "source": BASIC, "data": "x"}]})
        check(c.expect("error")["code"] == "bad_qml", "data ei objekti luonnissa")

        # --- sallitut importit ja Controls ---
        ok = """import QtQuick 2.15
import QtQuick.Controls
import QtQuick.Layouts as L
import QtQml.Models
// kommentti ja tyhjä rivi ennen koodia

/* lohko */
Item {
    Button { id: b; text: "Paina"; anchors.fill: parent; onClicked: host.send("nappi") }
}"""
        window(c, ok, wid="c")
        time.sleep(1.0)
        check(c.recv(0.2) is None and "c" in windows(c), "sallitut importit (versio, as, Controls, Layouts, Models) kelpaavat")
        click(c, 30, 20, wid="c")
        e = c.expect("user_action")
        check(e and e["name"] == "nappi", "Controls-painike toimii", e)

        # --- hiekkalaatikko: ei verkkoa, ei tiedostoja ---
        sandbox = """import QtQuick
Item {
    Image { source: "http://127.0.0.1:9/x.png"; onStatusChanged: if (status === Image.Error) host.send("img", "verkko") }
    Image { source: "file:///etc/hostname"; onStatusChanged: if (status === Image.Error) host.send("img", "tiedosto") }
    Image { source: "file:///usr/share/pixmaps/ei-ole.png"; onStatusChanged: if (status === Image.Error) host.send("img", "tiedosto2") }
}"""
        window(c, sandbox, wid="s")
        seen = set()
        end = time.time() + 5
        while time.time() < end and len(seen) < 3:
            m = c.recv(0.5)
            if m and m.get("event") == "user_action" and m.get("name") == "img":
                seen.add(m["value"])
        check(seen == {"verkko", "tiedosto", "tiedosto2"}, "verkko- ja tiedosto-osoitteet estetty (Image.status = Error)", seen)

        # data:-osoite (upotettu kuva) toimii verkon estosta huolimatta
        import base64
        png = base64.b64encode(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "spec", "logo-mark.png"), "rb").read()).decode()
        window(c, "import QtQuick\nItem { Image { source: 'data:image/png;base64," + png + "'; onStatusChanged: if (status === Image.Ready) host.send('data-kuva') } }", wid="d")
        seen = None
        end = time.time() + 4
        while time.time() < end and seen is None:
            m = c.recv(0.5)
            if m and m.get("name") == "data-kuva": seen = m
        check(seen is not None, "data:-osoitteesta ladattu kuva toimii (Image.Ready)")

        # --- tapahtumien rajat ja ajonaikaiset virheet ---
        limits = """import QtQuick
Item {
    MouseArea { anchors.fill: parent; onClicked: {
        host.send("liian-iso", "x".repeat(70000));
        host.send("", 1);
        host.send("a".repeat(65), 1);
        host.send("ok", {a: 1});
    } }
    Component.onCompleted: { host.send("ajo", 1); nonExistingFunction() }
}"""
        window(c, limits, wid="l")
        msgs = []
        end = time.time() + 2
        while time.time() < end:
            m = c.recv(0.3)
            if m: msgs.append(m)
        errs = [m for m in msgs if m.get("action_type") == "qml_error"]
        check(errs and "nonExistingFunction" in errs[0]["message"], "ajonaikainen virhe: qml_error moduulille", errs)
        click(c, wid="l")
        names = []
        end = time.time() + 2
        while time.time() < end:
            m = c.recv(0.3)
            if m and m.get("action_type") == "qml_event": names.append(m["name"])
        check(names == ["ok"], "liian suuri arvo ja virheelliset nimet pudotetaan, kelvollinen lähtee", names)

        # --- useita komponentteja samassa ikkunassa, yhteiset kentät ---
        c.send({"action": "create_window", "window_id": "m", "title": "Moni", "width": 400, "height": 300, "layout": "vbox", "components": [
            {"type": "text_input", "id": "kentta", "text": "arvo"},
            {"type": "qml", "id": "a", "source": BASIC, "data": {"title": "A"}},
            {"type": "qml", "id": "b", "source": BASIC, "data": {"title": "B"}},
            {"type": "button", "id": "nappi", "text": "Paina"}]})
        time.sleep(1.0)
        check(prop(c, "shown", "m", "a") == "A" and prop(c, "shown", "m", "b") == "B", "kaksi QML-komponenttia, kummallakin omat tietonsa")
        c.send({"action": "set_property", "window_id": "m", "target_id": "b", "property": "data", "value": {"title": "B2"}})
        time.sleep(0.3)
        check(prop(c, "shown", "m", "a") == "A" and prop(c, "shown", "m", "b") == "B2", "data-päivitys koskee vain kohdetta")
        c.send({"action": "debug_click", "window_id": "m", "target_id": "nappi"})
        e = c.expect("user_action")
        check(e and e["form_state"] == {"kentta": "arvo"}, "form_state sisältää vain syöttökentät (ei QML:ää)", e)

        # --- täysruudun näkymä ---
        c.send({"action": "create_screen", "screen_id": "scr", "layout": "vbox", "components": [{"type": "qml", "id": "q", "source": BASIC, "data": {"title": "Ruutu"}}]})
        time.sleep(1.0)
        check(c.recv(0.2) is None and prop(c, "shown", "scr") == "Ruutu", "QML toimii myös täysruudun näkymässä")
        c.send({"action": "close_window", "window_id": "scr"})

        # --- center: ikkuna avautuu työpöytäalueen keskelle ---
        c.send({"action": "debug_pane_info", "container_id": "desktop"})
        area = c.expect("debug_pane_info")
        c.send({"action": "create_window", "window_id": "mid", "title": "Keskellä", "width": 300, "height": 200, "layout": "vbox", "center": True,
                "components": [{"type": "qml", "id": "q", "source": "import QtQuick\nItem { }"}]})
        time.sleep(0.5)
        c.send({"action": "debug_state"})
        mid = next(w for w in c.expect("debug_state")["windows"] if w["window_id"] == "mid")
        check(abs(mid["x"] + mid["width"] / 2 - area["view_width"] / 2) <= 2 and abs(mid["y"] + mid["height"] / 2 - area["view_height"] / 2) <= 2,
              "center: ikkuna keskitetään työpöytäalueelle", (mid, area["view_width"], area["view_height"]))
        c.send({"action": "create_window", "window_id": "nomid", "title": "Porrastus", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "qml", "id": "q", "source": "import QtQuick\nItem { }"}]})
        time.sleep(0.4)
        c.send({"action": "debug_state"})
        nomid = next(w for w in c.expect("debug_state")["windows"] if w["window_id"] == "nomid")
        check(nomid["x"] % 10 == 0 and (abs(nomid["x"] + nomid["width"] / 2 - area["view_width"] / 2) > 2 or abs(nomid["y"] + nomid["height"] / 2 - area["view_height"] / 2) > 2),
              "ilman center-valintaa ikkuna porrastetaan (ei keskelle)", nomid)

        # --- sulkeminen ja siivous ---
        c.send({"action": "close_window", "window_id": "w"})
        time.sleep(0.3)
        check("w" not in windows(c), "QML-ikkunan sulkeminen toimii")
        b = Client(sock_path)
        b.hello("toinen")
        window(b, BASIC, wid="x", data={"title": "T"})
        time.sleep(0.8)
        b.sock.close()
        time.sleep(0.5)
        check("x" not in windows(c), "moduulin päättyessä sen QML-ikkunat poistuvat")
        c.send({"action": "debug_state"})
        check(c.expect("debug_state", 5) is not None, "isäntä vastaa edelleen")

    # --- Java-moduuli: QML-ulkoasu, Java-logiikka (QmlDemo) ---
    jar = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "dist", "PKDesktop.jar")
    if os.path.exists(jar):
        with running_host() as (sock_path, cache, run):
            c = Client(sock_path)
            c.hello("tarkkailija")
            demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.QmlDemo"],
                                    env=dict(os.environ, QONDUIT_SOCKET=sock_path), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                end = time.time() + 15
                while time.time() < end and "main" not in windows(c):
                    time.sleep(0.3)
                time.sleep(1.0)
                cid = None
                c.send({"action": "debug_state"})
                for w in c.expect("debug_state")["windows"]:
                    if w["window_id"] == "main":
                        cid = w["client_id"]
                check(cid is not None, "QmlDemo avasi ikkunan")
                def dprop(name):
                    c.send({"action": "debug_qml", "client_id": cid, "window_id": "main", "target_id": "ui", "property": name})
                    return c.expect("debug_qml")["value"]
                check(dprop("count") == 0, "alkuarvo Javasta (host.data.count)", dprop("count"))
                for i in range(3):
                    c.send({"action": "debug_qml_click", "client_id": cid, "window_id": "main", "target_id": "ui", "x": 5, "y": 5})
                    time.sleep(0.4)
                check(dprop("count") == 3, "QML-napsaukset kulkevat Javalle ja takaisin (3 napsausta)", dprop("count"))
                check(demo.poll() is None, "QmlDemo pysyy käynnissä")
            finally:
                demo.terminate()
                err = demo.stderr.read().decode().strip()
                check("virhe" not in err.lower(), "QmlDemo ei saa virheitä", err[:300])
    return R.summary()


sys.exit(main())
