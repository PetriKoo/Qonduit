#!/usr/bin/env python3
"""The notification area (system tray, StatusNotifierItem): the host acts as the StatusNotifierWatcher and host on a test bus of its own, the icons come into the taskbar's
QML, clicks and the dbusmenu menu go to the program, changes of state and disappearing update the list, a second host acts as a client.
The programs in the test are Python simulations (Gio). Requires dbus-daemon and python3-gi.

Usage (from the project's root):  python3 host/tests/test_tray.py
"""
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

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
    """A session bus of its own for the test."""
    def __init__(self):
        self.proc = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"], stdout=subprocess.PIPE, text=True)
        self.address = self.proc.stdout.readline().strip()

    def close(self):
        self.proc.terminate()
        self.proc.wait(3)


class FakeApp:
    """A simulation of a StatusNotifierItem program with its own connection and GLib loop."""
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
        pix = bytes([255, 255, 0, 0] * 4)   # 2x2 red ARGB
        return {
            "Id": GLib.Variant("s", self.name), "Title": GLib.Variant("s", self.title), "Status": GLib.Variant("s", self.status),
            "IconName": GLib.Variant("s", ""), "IconThemePath": GLib.Variant("s", ""),
            "Menu": GLib.Variant("o", "/MenuBar" if self.has_menu else "/"), "ItemIsMenu": GLib.Variant("b", self.item_is_menu),
            "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], "Tip " + self.title, self.tip_text)),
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
                (1, {"label": GLib.Variant("s", "_Open"), "icon-data": GLib.Variant("ay", PNG_RED), "shortcut": GLib.Variant("aas", [["Control", "o"]])}, []),
                (2, {"type": GLib.Variant("s", "separator")}, []),
                (3, {"label": GLib.Variant("s", "Quit"), "enabled": GLib.Variant("b", False), "toggle-type": GLib.Variant("s", "checkmark"), "toggle-state": GLib.Variant("i", 1)}, []),
                (4, {"label": GLib.Variant("s", "More"), "children-display": GLib.Variant("s", "submenu")}, [sub]),
                (6, {"label": GLib.Variant("s", "Hidden"), "visible": GLib.Variant("b", False)}, []),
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
    with open(os.path.join(SPEC, "qml", name), encoding="utf-8") as f:
        return f.read()


def main():
    bus = Bus()
    apps = []
    try:
        with running_host(bus=bus.address) as (sock, cache, run):
            c = Client(sock)
            c.hello("tray")
            t = tray(c)
            check(t and t["running"] and t["mode"] == "watcher", "the host is the StatusNotifierWatcher", t)
            # --- the fallback bar: without the QML bar the icons are widget buttons ---
            early = FakeApp(bus.address, "org.test.Early", "Early", menu=False)
            apps.append(early)
            early.register()
            check(wait(lambda: len(items(c)) == 1), "an icon registers without the QML bar")
            def ui_buttons():
                c.send({"action": "debug_ui"})
                return c.expect("debug_ui", 2)["taskbar"]
            check(wait(lambda: ui_buttons()["tray_buttons"] == 1 and ui_buttons()["qml"] is False), "the fallback bar has a tray button", ui_buttons())
            eid = items(c)[0]["id"]
            c.send({"action": "debug_tray_click", "id": eid, "button": "left"})
            check(wait(lambda: early.called("Activate")), "the fallback bar's left button calls Activate")
            c.send({"action": "debug_tray_click", "id": eid, "button": "scroll", "delta": 120})
            c.send({"action": "debug_tray_click", "id": eid, "button": "hscroll", "delta": -120})
            check(wait(lambda: len(early.called("Scroll")) == 2), "the wheel and the horizontal wheel call Scroll")
            sc = [x[1] for x in early.called("Scroll")]
            check((120, "vertical") in sc and (-120, "horizontal") in sc, "Scroll: delta and direction", sc)
            early.close(); apps.remove(early)
            check(wait(lambda: len(items(c)) == 0 and ui_buttons()["tray_buttons"] == 0), "the icon goes away from the fallback bar too")

            c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
            c.send({"action": "set_shell_qml", "target": "contextmenu", "source": src("contextmenu.qml")})
            check(c.expect("error", 0.5) is None, "taskbar.qml and contextmenu.qml are accepted")

            probe = FakeApp(bus.address, "org.test.Probe", "Probe", menu=False)
            apps.append(probe)
            reply = probe.conn.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                                         GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "IsStatusNotifierHostRegistered")), None, Gio.DBusCallFlags.NONE, 3000, None)
            check(reply.unpack()[0] is True, "the watcher tells that a host is registered")
            probe.register()
            check(wait(lambda: len(items(c)) == 1), "a registered icon comes into the list")
            reply = probe.conn.call_sync("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.freedesktop.DBus.Properties", "Get",
                                         GLib.Variant("(ss)", ("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")), None, Gio.DBusCallFlags.NONE, 3000, None)
            check(len(reply.unpack()[0]) == 1 and reply.unpack()[0][0].startswith("org.test.Probe"), "RegisteredStatusNotifierItems", reply.unpack())
            probe.close(); apps.remove(probe)
            check(wait(lambda: len(items(c)) == 0), "when the program ends the icon goes away")

            a = FakeApp(bus.address, "org.test.Alpha", "Alpha", tip_text="<b>Text</b> here")
            apps.append(a)
            a.register()
            check(wait(lambda: len(items(c)) == 1), "program A registers")
            it = items(c)[0]
            check(it["title"] == "Alpha" and it["tip"] == "Tip Alpha\nText here" and it["hasMenu"] and it["icon"].startswith("data:image/png;base64,"),
                  "title, tooltip, menu and IconPixmap icon", {k: v for k, v in it.items() if k != "icon"})
            from base64 import b64decode
            import io
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(b64decode(it["icon"].split(",", 1)[1]))).convert("RGBA")
                check(im.size == (32, 32) and im.getpixel((16, 16))[:3] == (255, 0, 0), "the image's colors and size (ARGB → PNG)", im.getpixel((16, 16)))
            except ImportError:
                pass

            # the QML bar gets the icon
            tid = it["id"]
            check(wait(lambda: qget(c, "@taskbar", f"tray:{tid}", "width") == 30), "the icon shows in the taskbar's QML")

            # the tooltip must not cover the icon or take mouse events (otherwise the icon's menu does not open from under the tooltip)
            check(qget(c, "@taskbar", f"tip:{tid}", "enabled") is False, "the tooltip does not take mouse events")
            tx, tw = qget(c, "@taskbar", f"tip:{tid}", "x"), qget(c, "@taskbar", f"tip:{tid}", "width")
            check(tx is not None and tw is not None and (tx + tw <= 0 or tx >= 30), "the tooltip is beside the icon, not on top of it", (tx, tw))

            # a left click -> Activate
            invoke(c, "@taskbar", f"tray:{tid}", "click")
            check(wait(lambda: a.called("Activate")), "a left click calls Activate")
            xy = a.called("Activate")[0][1]
            check(len(xy) == 2 and xy[1] > 0, "Activate gets screen coordinates", xy)
            invoke(c, "@taskbar", f"tray:{tid}", "middleClick")
            check(wait(lambda: a.called("SecondaryActivate")), "the middle button calls SecondaryActivate")

            # right click -> dbusmenu
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            check(wait(lambda: a.called("GetLayout")), "a right click fetches the dbusmenu's layout")
            check(wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True), "the dbusmenu shows as a context menu")
            c.send({"action": "debug_popup"})
            p = c.expect("debug_popup", 2)
            check(p["items"] == ["Open", "Quit", "More"], "rows: mnemonics removed, the separator and the hidden entry removed", p)
            rows = {r["label"]: r for r in p["rows"]}
            check(rows["Open"]["has_icon"] is True and rows["Open"]["shortcut"] == "Ctrl+O", "dbusmenu: icon (icon-data) and shortcut (Control+o → Ctrl+O)", rows["Open"])
            check(rows["Quit"]["check"] == "check" and rows["Quit"]["checked"] is True, "dbusmenu: a check mark (toggle-type checkmark, state 1)", rows["Quit"])
            check(qget(c, "@contextmenu", "item:1", "enabled") is False, "a grey entry is disabled")
            invoke(c, "@contextmenu", "item:0")
            check(wait(lambda: a.called("Event")), "choosing sends an Event to the program")
            ev = a.called("Event")[-1][1]
            check(ev[0] == 1 and ev[1] == "clicked", "Event: the entry's number and clicked", ev)
            # submenu
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)   # the previous menu is completely gone
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            wait(lambda: len(a.called("GetLayout")) == 2)
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            invoke(c, "@contextmenu", "sub:/3")   # Open, separator, Quit, More
            wait(lambda: qget(c, "@contextmenu", "item:2", "enabled") is True)
            invoke(c, "@contextmenu", "item:2")
            check(wait(lambda: len(a.called("Event")) == 2 and a.called("Event")[-1][1][0] == 5), "a submenu entry goes to the program", a.called("Event"))

            # dbusmenu: LayoutUpdated updates an open menu, but not a closed one
            invoke(c, "@taskbar", f"tray:{tid}", "rightClick")
            wait(lambda: len(a.called("GetLayout")) == 3)
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            n = len(a.called("GetLayout"))
            a.layout_updated()
            check(wait(lambda: len(a.called("GetLayout")) == n + 1), "LayoutUpdated fetches the open menu again")
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            time.sleep(0.3)
            n = len(a.called("GetLayout"))
            a.layout_updated()
            time.sleep(0.6)
            check(len(a.called("GetLayout")) == n, "updating a closed menu does not open it again")

            # the overlay icon
            ov = FakeApp(bus.address, "org.test.Overlay", "Overlay", menu=False, overlay=True)
            apps.append(ov)
            ov.register()
            check(wait(lambda: any(i["title"] == "Overlay" for i in items(c))), "a program with an overlay icon registers")
            oicon = next(i for i in items(c) if i["title"] == "Overlay")["icon"]
            from base64 import b64decode
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(b64decode(oicon.split(",", 1)[1]))).convert("RGBA")
            check(im.getpixel((28, 28))[:3] == (0, 0, 255) or im.getpixel((28, 28))[0] == 255, "the overlay icon is in the bottom-right corner", im.getpixel((28, 28)))
            check(im.getpixel((4, 4))[:3] == (255, 0, 0), "the main icon stays elsewhere", im.getpixel((4, 4)))
            ov.close(); apps.remove(ov)
            wait(lambda: not any(i["title"] == "Overlay" for i in items(c)))

            # order by category, hiding and order with the module's data, keyboard
            lap = FakeApp(bus.address, "org.test.Device", "Device", menu=False, category="Hardware")
            sov = FakeApp(bus.address, "org.test.Application", "Application", menu=True, category="ApplicationStatus")
            apps += [lap, sov]
            lap.register()
            sov.register()
            check(wait(lambda: len(items(c)) == 3), "programs with a category register")
            check([i["title"] for i in items(c)] == ["Application", "Device", "Alpha"], "order by category (ApplicationStatus, Hardware, others)", [i["title"] for i in items(c)])
            check(items(c)[0]["appId"] == "org.test.Application" and items(c)[1]["category"] == "Hardware", "appId and category in the model")
            sid = items(c)[0]["id"]
            def shown():   # the visible icons from left to right (from the QML items' x position)
                found = []
                for it2 in items(c):
                    x = qget(c, "@taskbar", f"tray:{it2['id']}", "x")
                    if x is not None:
                        found.append((x, it2["appId"]))
                return [a for _, a in sorted(found)]
            check(wait(lambda: shown() == ["org.test.Application", "org.test.Device", "org.test.Alpha"]), "the QML shows the icons in order", shown())
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayHidden": ["org.test.Device"]}})
            check(wait(lambda: shown() == ["org.test.Application", "org.test.Alpha"]), "trayHidden hides the icon")
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayHidden": [], "trayOrder": ["org.test.Alpha", "org.test.Device"]}})
            check(wait(lambda: shown() == ["org.test.Alpha", "org.test.Device", "org.test.Application"]), "trayOrder sets the order (the rest after)", shown())
            c.send({"action": "set_shell_qml", "target": "taskbar", "data": {"trayOrder": []}})
            wait(lambda: (shown() or [None])[0] == "org.test.Application")
            # keyboard
            for k in ("return", "space"):
                c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": k})
            check(wait(lambda: len(sov.called("Activate")) == 2), "Enter and Space activate the icon")
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "menu"})
            check(wait(lambda: sov.called("GetLayout")), "the Menu key opens the menu")
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            n = len(sov.called("GetLayout"))
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "shift+f10"})
            check(wait(lambda: len(sov.called("GetLayout")) == n + 1), "Shift+F10 opens the menu")
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is True)
            c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
            wait(lambda: qget(c, "@contextmenu", "item:0", "enabled") is None)
            c.send({"action": "debug_qml_key", "window_id": "@taskbar", "object": f"tray:{sid}", "key": "right"})
            time.sleep(0.2)
            c.send({"action": "debug_qml", "window_id": "@taskbar", "object": f"tray:{sid}", "property": "activeFocus"})
            check(c.expect("debug_qml", 2)["value"] is False, "the right arrow moves the focus to the next icon")
            lap.close(); sov.close(); apps.remove(lap); apps.remove(sov)
            check(wait(lambda: len(items(c)) == 1), "the programs with a category go away")

            # a program without dbusmenu: ContextMenu
            b = FakeApp(bus.address, "org.test.Beta", "Beta", menu=False)
            apps.append(b)
            b.register()
            check(wait(lambda: len(items(c)) == 2), "program B registers")
            bid = next(i["id"] for i in items(c) if i["title"] == "Beta")
            invoke(c, "@taskbar", f"tray:{bid}", "rightClick")
            check(wait(lambda: b.called("ContextMenu")), "without dbusmenu the program's ContextMenu is called")

            # state and title
            b.status = "Passive"
            b.emit("NewStatus", "Passive", sig="s")
            check(wait(lambda: len(items(c)) == 1), "Passive hides the icon")
            b.status = "NeedsAttention"
            b.title = "Beta!"
            b.emit("NewStatus", "NeedsAttention", sig="s")
            b.emit("NewTitle")
            check(wait(lambda: any(i["title"] == "Beta!" and i["status"] == "NeedsAttention" for i in items(c))), "NeedsAttention and the new title are updated")

            # a second host on the same bus: client mode, sees the existing icons
            with running_host(bus=bus.address) as (sock2, cache2, run2):
                d = Client(sock2)
                d.hello("tray2")
                t2 = tray(d)
                check(t2 and t2["running"] and t2["mode"] == "client", "the second host acts as a client", t2)
                check(wait(lambda: len(items(d)) == 2), "the client sees icons already registered", items(d))
                a.close(); apps.remove(a)
                check(wait(lambda: len(items(d)) == 1) and wait(lambda: len(items(c)) == 1), "the icon goes away from both hosts")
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
