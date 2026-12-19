#!/usr/bin/env python3
"""Ilmoitusalue (system tray, StatusNotifierItem): isäntä toimii StatusNotifierWatcherina ja -isäntänä omalla testiväylällään, kuvakkeet tulevat tehtäväpalkin
QML:ään, klikkaukset ja dbusmenu-valikko kulkevat ohjelmalle, tilan ja katoamisen muutokset päivittävät listan, toinen isäntä toimii asiakkaana.
Ohjelmat ovat testissä Python-simulaatioita (Gio). Vaatii dbus-daemonin ja python3-gi:n.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_tray.py
"""
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

R = Results()
check = R.check

def _png(w, h, rgba):
    import struct, zlib
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


PNG_RED = list(_png(8, 8, (255, 0, 0, 255)))

ITEM_XML = """<node><interface name="org.kde.StatusNotifierItem">
<property name="Id" type="s" access="read"/><property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="IconName" type="s" access="read"/><property name="IconThemePath" type="s" access="read"/><property name="Menu" type="o" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/><property name="ToolTip" type="(sa(iiay)ss)" access="read"/><property name="IconPixmap" type="a(iiay)" access="read"/><property name="OverlayIconPixmap" type="a(iiay)" access="read"/><property name="Category" type="s" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
<signal name="NewStatus"><arg type="s"/></signal><signal name="NewIcon"/><signal name="NewTitle"/>
</interface></node>"""
MENU_XML = """<node><interface name="com.canonical.dbusmenu">
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
</interface></node>"""


class Bus:
    """Oma istuntobussi testille."""
    def __init__(self):
        self.proc = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"], stdout=subprocess.PIPE, text=True)
        self.address = self.proc.stdout.readline().strip()

    def close(self):
        self.proc.terminate()
        self.proc.wait(3)


class FakeApp:
    """StatusNotifierItem-ohjelman simulaatio omalla yhteydellä ja GLib-silmukalla."""
    def __init__(self, address, name, title, menu=True, status="Active", item_is_menu=False, overlay=False, tip_text="", category=""):
        self.category = category
        self.name, self.title, self.status = name, title, status
        self.overlay, self.tip_text = overlay, tip_text
        self.has_menu, self.item_is_menu = menu, item_is_menu
        self.calls = []
        self.conn = Gio.DBusConnection.new_for_address_sync(
            address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        self.conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                            GLib.Variant("(su)", (name, 0)), None, Gio.DBusCallFlags.NONE, -1, None)
        info = Gio.DBusNodeInfo.new_for_xml(ITEM_XML).interfaces[0]
        self.conn.register_object("/StatusNotifierItem", info, self._call, self._get, None)
        if menu:
            self.conn.register_object("/MenuBar", Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0], self._menu_call, None, None)
        self.loop = GLib.MainLoop()
        threading.Thread(target=self.loop.run, daemon=True).start()

    def _get(self, conn, sender, path, iface, prop):
        pix = bytes([255, 255, 0, 0] * 4)   # 2x2 punainen ARGB
        return {
            "Id": GLib.Variant("s", self.name), "Title": GLib.Variant("s", self.title), "Status": GLib.Variant("s", self.status),
            "IconName": GLib.Variant("s", ""), "IconThemePath": GLib.Variant("s", ""),
            "Menu": GLib.Variant("o", "/MenuBar" if self.has_menu else "/"), "ItemIsMenu": GLib.Variant("b", self.item_is_menu),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], "Vihje " + self.title, self.tip_text)),
            "Category": GLib.Variant("s", self.category),
            "OverlayIconPixmap": GLib.Variant("a(iiay)", [(2, 2, bytes([255, 0, 0, 255] * 4))] if self.overlay else []),
            "IconPixmap": GLib.Variant("a(iiay)", [(2, 2, pix)]),
        }[prop]

    def _call(self, conn, sender, path, iface, method, params, inv):
        self.calls.append((method, params.unpack()))
        inv.return_value(None)

    def _menu_call(self, conn, sender, path, iface, method, params, inv):
        self.calls.append((method, params.unpack()))
        if method == "GetLayout":
            def node(i, props, kids):
                return (i, props, [GLib.Variant("(ia{sv}av)", k) for k in kids])
            sub = (5, {"label": GLib.Variant("s", "_Alikohta"), "toggle-type": GLib.Variant("s", "radio"), "toggle-state": GLib.Variant("i", 0)}, [])
            tree = (0, {"children-display": GLib.Variant("s", "submenu")}, [
                (1, {"label": GLib.Variant("s", "_Avaa"), "icon-data": GLib.Variant("ay", PNG_RED), "shortcut": GLib.Variant("aas", [["Control", "o"]])}, []),
                (2, {"type": GLib.Variant("s", "separator")}, []),
                (3, {"label": GLib.Variant("s", "Lopeta"), "enabled": GLib.Variant("b", False), "toggle-type": GLib.Variant("s", "checkmark"), "toggle-state": GLib.Variant("i", 1)}, []),
                (4, {"label": GLib.Variant("s", "Lisää"), "children-display": GLib.Variant("s", "submenu")}, [sub]),
                (6, {"label": GLib.Variant("s", "Piilotettu"), "visible": GLib.Variant("b", False)}, []),
            ])
            def build(n):
                return (n[0], n[1], [GLib.Variant("(ia{sv}av)", build(k)) for k in n[2]])
            inv.return_value(GLib.Variant("(u(ia{sv}av))", (1, build(tree))))
        elif method == "AboutToShow":
            inv.return_value(GLib.Variant("(b)", (False,)))
        else:
            inv.return_value(None)

    def register(self, address=None):
        self.conn.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                            "RegisterStatusNotifierItem", GLib.Variant("(s)", (self.name,)), None, Gio.DBusCallFlags.NONE, 3000, None)

    def emit(self, signal, *args, sig=""):
        self.conn.emit_signal(None, "/StatusNotifierItem", "org.kde.StatusNotifierItem", signal, GLib.Variant("(" + sig + ")", args) if sig else None)

    def layout_updated(self):
        self.conn.emit_signal(None, "/MenuBar", "com.canonical.dbusmenu", "LayoutUpdated", GLib.Variant("(ui)", (2, 0)))

    def called(self, method):
        return [c for c in self.calls if c[0] == method]

    def close(self):
        self.conn.close_sync(None)
        self.loop.quit()


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def tray(c):
    c.send({"action": "debug_tray"})
    return c.expect("debug_tray", 2)


def items(c):
    t = tray(c)
    return t["items"] if t else []


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def invoke(c, win, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})


def src(name):
    with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
        return f.read()


def main():
    bus = Bus()
    apps = []
    try:
        with running_host(bus=bus.address) as (sock, cache, run):
            c = Client(sock)
            c.hello("tray")
            t = tray(c)
            check(t and t["running"] and t["mode"] == "watcher", "isäntä on StatusNotifierWatcher", t)
            # --- varapalkki: ilman QML-palkkia kuvakkeet ovat widget-painikkeita ---
            early = FakeApp(bus.address, "org.test.Early", "Aikainen", menu=False)
            apps.append(early)
            early.register()
            check(wait(lambda: len(items(c)) == 1), "kuvake rekisteröityy ilman QML-palkkia")
            def ui_buttons():
                c.send({"action": "debug_ui"})
                return c.expect("debug_ui", 2)["taskbar"]
            check(wait(lambda: ui_buttons()["tray_buttons"] == 1 and ui_buttons()["qml"] is False), "varapalkissa on tray-painike", ui_buttons())
            eid = items(c)[0]["id"]
            c.send({"action": "debug_tray_click", "id": eid, "button": "left"})
            check(wait(lambda: early.called("Activate")), "varapalkin vasen painike kutsuu Activate")
            c.send({"action": "debug_tray_click", "id": eid, "button": "scroll", "delta": 120})
            c.send({"action": "debug_tray_click", "id": eid, "button": "hscroll", "delta": -120})
            check(wait(lambda: len(early.called("Scroll")) == 2), "pyörä ja vaakapyörä kutsuvat Scrollia")
            sc = [x[1] for x in early.called("Scroll")]
            check((120, "vertical") in sc and (-120, "horizontal") in sc, "Scroll: delta ja suunta", sc)
            early.close(); apps.remove(early)
            check(wait(lambda: len(items(c)) == 0 and ui_buttons()["tray_buttons"] == 0), "kuvake poistuu myös varapalkista")

            c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
            c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
            check(c.expect("error", 0.5) is None, "taskbar.qml ja contextmenu.qml hyväksytään")

            probe = FakeApp(bus.address, "org.test.Probe", "Probe", menu=False)
            apps.append(probe)
            reply = probe.conn.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                                         GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "IsStatusNotifierHostRegistered")), None, Gio.DBusCallFlags.NONE, 3000, None)
            check(reply.unpack()[0] is True, "watcher kertoo, että isäntä on rekisteröitynä")
            probe.register()
            check(wait(lambda: len(items(c)) == 1), "rekisteröity kuvake tulee listaan")
            reply = probe.conn.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                                         GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")), None, Gio.DBusCallFlags.NONE, 3000, None)
            check(len(reply.unpack()[0]) == 1 and reply.unpack()[0][0].startswith("org.test.Probe"), "RegisteredStatusNotifierItems", reply.unpack())
            probe.close(); apps.remove(probe)
            check(wait(lambda: len(items(c)) == 0), "ohjelman päättyessä kuvake poistuu")

            a = FakeApp(bus.address, "org.test.Alfa", "Alfa", tip_text="<b>Teksti</b> tässä")
            apps.append(a)
            a.register()
            check(wait(lambda: len(items(c)) == 1), "ohjelma A rekisteröityy")
            it = items(c)[0]
            check(it["title"] == "Alfa" and it["tip"] == "Vihje Alfa\nTeksti tässä" and it["hasMenu"] and it["icon"].startswith("data:image/png;base64,"),
                  "otsikko, vihje, valikko ja IconPixmap-kuvake", {k: v for k, v in it.items() if k != "icon"})
            from base64 import b64decode
            import io
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(b64decode(it["icon"].split(",", 1)[1]))).convert("RGBA")
                check(im.size == (32, 32) and im.getpixel((16, 16))[:3] == (255, 0, 0), "kuvan värit ja koko (ARGB → PNG)", im.getpixel((16, 16)))
            except ImportError:
                pass

            # QML-palkki saa kuvakkeen
            tid = it["id"]
            check(wait(lambda: qget(c, "@taskbar", f"tray:{tid}", "width") == 30), "kuvake näkyy tehtäväpalkin QML:ssä")

            # vihje ei saa peittää kuvaketta eikä ottaa hiiritapahtumia (muuten kuvakkeen valikko ei aukea vihjeen alta)
            check(qget(c, "@taskbar", f"tip:{tid}", "enabled") is False, "vihje ei ota hiiritapahtumia")
            tx, tw = qget(c, "@taskbar", f"tip:{tid}", "x"), qget(c, "@taskbar", f"tip:{tid}", "width")
            check(tx is not None and tw is not None and (tx + tw <= 0 or tx >= 30), "vihje on kuvakkeen vieressä, ei sen päällä", (tx, tw))

            # vasen klikkaus -> Activate
            invoke(c, "@taskbar", f"tray:{tid}", "click")
            check(wait(lambda: a.called("Activate")), "vasen klikkaus kutsuu Activate")
            xy = a.called("Activate")[0][1]
            check(len(xy) == 2 and xy[1] > 0, "Activate saa ruutukoordinaatit", xy)
            invoke(c, "@taskbar", f"tray:{tid}", "middleClick")
            check(wait(lambda: a.called("SecondaryActivate")), "keskipainike kutsuu SecondaryActivate")

            # oikea klikkaus -> dbusmenu
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            check(wait(lambda: a.called("GetLayout")), "oikea klikkaus hakee dbusmenun asettelun")
            check(wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True), "dbusmenu näkyy kontekstivalikkona")
            c.send({"action": "debug_popup"})
            p = c.expect("debug_popup", 2)
            check(p["items"] == ["Avaa", "Lopeta", "Lisää"], "rivit: mnemoniikka pois, erotin ja piilotettu pois", p)
            rows = {r["label"]: r for r in p["rows"]}
            check(rows["Avaa"]["has_icon"] is True and rows["Avaa"]["shortcut"] == "Ctrl+O", "dbusmenu: kuvake (icon-data) ja pikanäppäin (Control+o → Ctrl+O)", rows["Avaa"])
            check(rows["Lopeta"]["check"] == "check" and rows["Lopeta"]["checked"] is True, "dbusmenu: valintamerkki (toggle-type checkmark, tila 1)", rows["Lopeta"])
            check(qget(c, "@contextmenu", "item:1", "enabled") is False, "harmaa kohta on pois käytöstä")
            invoke(c, "@contextmenu", "item:0")
            check(wait(lambda: a.called("Event")), "valinta lähettää Eventin ohjelmalle")
            ev = a.called("Event")[-1][1]
            check(ev[0] == 1 and ev[1] == "clicked", "Event: kohdan numero ja clicked", ev)
            # alivalikko
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)   # edellinen valikko on kokonaan poissa
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            wait(lambda: len(a.called("GetLayout")) == 2)
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            invoke(c, "@contextmenu", "sub:/3")   # Avaa, erotin, Lopeta, Lisää
            wait(lambda: qget(c, "@contextmenu", "item:2", "enabled") is True)
            invoke(c, "@contextmenu", "item:2")
            check(wait(lambda: len(a.called("Event")) == 2 and a.called("Event")[-1][1][0] == 5), "alivalikon kohta lähtee ohjelmalle", a.called("Event"))

            # dbusmenu: LayoutUpdated päivittää avoimen valikon, mutta ei sulkeutunutta
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            wait(lambda: len(a.called("GetLayout")) == 3)
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            n = len(a.called("GetLayout"))
            a.layout_updated()
            check(wait(lambda: len(a.called("GetLayout")) == n + 1), "LayoutUpdated hakee avoimen valikon uudelleen")
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            time.sleep(0.3)
            n = len(a.called("GetLayout"))
            a.layout_updated()
            time.sleep(0.6)
            check(len(a.called("GetLayout")) == n, "suljetun valikon päivitys ei avaa sitä uudelleen")

            # peitekuvake
            ov = FakeApp(bus.address, "org.test.Peite", "Peite", menu=False, overlay=True)
            apps.append(ov)
            ov.register()
            check(wait(lambda: any(i["title"] == "Peite" for i in items(c))), "peitekuvakkeellinen ohjelma rekisteröityy")
            oicon = next(i for i in items(c) if i["title"] == "Peite")["icon"]
            from base64 import b64decode
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(b64decode(oicon.split(",", 1)[1]))).convert("RGBA")
            check(im.getpixel((28, 28))[:3] == (0, 0, 255) or im.getpixel((28, 28))[0] == 255, "peitekuvake on oikeassa alakulmassa", im.getpixel((28, 28)))
            check(im.getpixel((4, 4))[:3] == (255, 0, 0), "pääkuvake säilyy muualla", im.getpixel((4, 4)))
            ov.close(); apps.remove(ov)
            wait(lambda: not any(i["title"] == "Peite" for i in items(c)))

            # järjestys luokan mukaan, piilotus ja järjestys moduulin datalla, näppäimistö
            lap = FakeApp(bus.address, "org.test.Laite", "Laite", menu=False, category="Hardware")
            sov = FakeApp(bus.address, "org.test.Sovellus", "Sovellus", menu=True, category="ApplicationStatus")
            apps += [lap, sov]
            lap.register()
            sov.register()
            check(wait(lambda: len(items(c)) == 3), "luokalliset ohjelmat rekisteröityvät")
            check([i["title"] for i in items(c)] == ["Sovellus", "Laite", "Alfa"], "järjestys luokan mukaan (ApplicationStatus, Hardware, muut)", [i["title"] for i in items(c)])
            check(items(c)[0]["appId"] == "org.test.Sovellus" and items(c)[1]["category"] == "Hardware", "appId ja category mallissa")
            sid = items(c)[0]["id"]
            def shown():   # näkyvät kuvakkeet vasemmalta oikealle (QML-kohteiden x-paikasta)
                found = []
                for it2 in items(c):
                    x = qget(c, "@taskbar", f"tray:{it2['id']}", "x")
                    if x is not None:
                        found.append((x, it2["appId"]))
                return [a for _, a in sorted(found)]
            check(wait(lambda: shown() == ["org.test.Sovellus", "org.test.Laite", "org.test.Alfa"]), "QML näyttää kuvakkeet järjestyksessä", shown())
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayHidden": ["org.test.Laite"]}})
            check(wait(lambda: shown() == ["org.test.Sovellus", "org.test.Alfa"]), "trayHidden piilottaa kuvakkeen")
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayHidden": [], "trayOrder": ["org.test.Alfa", "org.test.Laite"]}})
            check(wait(lambda: shown() == ["org.test.Alfa", "org.test.Laite", "org.test.Sovellus"]), "trayOrder asettaa järjestyksen (loput perään)", shown())
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayOrder": []}})
            wait(lambda: (shown() or [None])[0] == "org.test.Sovellus")
            # näppäimistö
            for k in ("return", "space"):
                c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": k})
            check(wait(lambda: len(sov.called("Activate")) == 2), "Enter ja Väli aktivoivat kuvakkeen")
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "menu"})
            check(wait(lambda: sov.called("GetLayout")), "Menu-näppäin avaa valikon")
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            n = len(sov.called("GetLayout"))
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "shift+f10"})
            check(wait(lambda: len(sov.called("GetLayout")) == n + 1), "Shift+F10 avaa valikon")
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "right"})
            time.sleep(0.2)
            c.send({"action": "debug_qml", "window_id": "@taskbar", "object": f"tray:{sid}", "property": "activeFocus"})
            check(c.expect("debug_qml", 2)["value"] is False, "oikea nuoli siirtää kohdistuksen seuraavaan kuvakkeeseen")
            lap.close(); sov.close(); apps.remove(lap); apps.remove(sov)
            check(wait(lambda: len(items(c)) == 1), "luokalliset ohjelmat poistuvat")

            # ohjelma ilman dbusmenua: ContextMenu
            b = FakeApp(bus.address, "org.test.Beeta", "Beeta", menu=False)
            apps.append(b)
            b.register()
            check(wait(lambda: len(items(c)) == 2), "ohjelma B rekisteröityy")
            bid = next(i["id"] for i in items(c) if i["title"] == "Beeta")
            invoke(c, "@taskbar", f"tray:{bid}", "rightClick")
            check(wait(lambda: b.called("ContextMenu")), "ilman dbusmenua kutsutaan ohjelman ContextMenu")

            # tila ja otsikko
            b.status = "Passive"
            b.emit("NewStatus", "Passive", sig="s")
            check(wait(lambda: len(items(c)) == 1), "Passive piilottaa kuvakkeen")
            b.status = "NeedsAttention"
            b.title = "Beeta!"
            b.emit("NewStatus", "NeedsAttention", sig="s")
            b.emit("NewTitle")
            check(wait(lambda: any(i["title"] == "Beeta!" and i["status"] == "NeedsAttention" for i in items(c))), "NeedsAttention ja uusi otsikko päivittyvät")

            # toinen isäntä samalla väylällä: asiakastila, näkee olemassa olevat kuvakkeet
            with running_host(bus=bus.address) as (sock2, cache2, run2):
                d = Client(sock2)
                d.hello("tray2")
                t2 = tray(d)
                check(t2 and t2["running"] and t2["mode"] == "client", "toinen isäntä toimii asiakkaana", t2)
                check(wait(lambda: len(items(d)) == 2), "asiakas näkee jo rekisteröidyt kuvakkeet", items(d))
                a.close(); apps.remove(a)
                check(wait(lambda: len(items(d)) == 1) and wait(lambda: len(items(c)) == 1), "kuvake poistuu molemmista isännistä")
    finally:
        for x in apps:
            try:
                x.close()
            except Exception:
                pass
        bus.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
