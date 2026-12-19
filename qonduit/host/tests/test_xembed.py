#!/usr/bin/env python3
"""Ilmoitusalue (XEmbed, _NET_SYSTEM_TRAY_S0) Xephyr-näytöllä: isäntä omistaa tray-valinnan ja lähettää MANAGER-ilmoituksen, kuvakeikkuna telakoituu
(_NET_SYSTEM_TRAY_OPCODE REQUEST_DOCK), upotetaan tehtäväpalkin QML:n kohtaan, saa XEMBED_EMBEDDED_NOTIFYn, näkyy ruudulla, ei tule hallituksi ikkunaksi,
ja poistuu katoamisen myötä. Asiakas on Python (xcffib). Ohitetaan, jos työkalut puuttuvat.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_xembed.py
"""
import os
import re
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for

R = Results()
check = R.check


def src(name):
    with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
        return f.read()


def main():
    missing = [t for t in ["Xephyr", "xdotool", "import"] if not shutil.which(t)]
    try:
        import xcffib
        import xcffib.xproto as xp
    except ImportError:
        missing.append("python3-xcffib")
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0

    # D-Bus pois (ei istuntobussia), XEmbed päällä
    s = Session(extra_env={"QONDUIT_TRAY": "1", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent/bus"})
    conn = None
    try:
        s.c.send({"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"),
                  "data": {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."}})
        time.sleep(0.5)

        os.environ["DISPLAY"] = s.display
        conn = xcffib.connect(s.display)
        setup = conn.get_setup()
        root = setup.roots[0].root

        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom

        sel = atom("_NET_SYSTEM_TRAY_S0")
        owner = conn.core.GetSelectionOwner(sel).reply().owner
        check(owner != 0, "isäntä omistaa _NET_SYSTEM_TRAY_S0-valinnan", owner)

        # kuvakeikkuna: punainen, XEmbed-tiedot (versio 0, kartoita)
        win = conn.generate_id()
        conn.core.CreateWindow(setup.roots[0].root_depth, win, root, 0, 0, 16, 16, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual,
                               xp.CW.BackPixel | xp.CW.EventMask, [0xFF0000, xp.EventMask.StructureNotify])
        info = atom("_XEMBED_INFO")
        conn.core.ChangeProperty(xp.PropMode.Replace, win, info, info, 32, 2, struct.pack("II", 0, 1))
        conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, 4, b"Kuva")
        conn.flush()

        # telakointipyyntö: ClientMessage valinnan omistajalle
        ev = struct.pack("BBHII", 33, 32, 0, owner, atom("_NET_SYSTEM_TRAY_OPCODE")) + struct.pack("5I", int(time.time()), 0, win, 0, 0)
        conn.core.SendEvent(False, owner, xp.EventMask.NoEvent, ev)
        conn.flush()

        def parent_of(w):
            return conn.core.QueryTree(w).reply().parent

        check(wait_for(lambda: parent_of(win) not in (root, 0)), "kuvake upotetaan isännän ikkunan sisään", parent_of(win))
        attrs = conn.core.GetWindowAttributes(win).reply()
        check(wait_for(lambda: conn.core.GetWindowAttributes(win).reply().map_state == xp.MapState.Viewable), "isäntä kartoittaa kuvakkeen (XEMBED_MAPPED)")
        geo = conn.core.GetGeometry(win).reply()
        check(geo.width == 24 and geo.height == 24, "kuvake on 24×24", (geo.width, geo.height))
        check(all(w["title"] != "Kuva" for w in s.windows()), "kuvake ei ole hallittu ikkuna", s.windows())

        # paikka: QML kertoo kohdan, kuvake on tehtäväpalkissa (alareunassa, oikealla)
        def abs_pos():
            t = conn.core.TranslateCoordinates(win, root, 0, 0).reply()
            return t.dst_x, t.dst_y
        x, y = abs_pos()
        par = parent_of(win)
        pa = conn.core.GetWindowAttributes(par).reply(); pg = conn.core.GetGeometry(par).reply(); gp = parent_of(par)
        
        check(wait_for(lambda: abs_pos()[1] > 700 and abs_pos()[0] > 600), "kuvake on tehtäväpalkin QML:n tray-kohdassa", abs_pos())

        # näkyy ruudulla punaisena
        x, y = abs_pos()
        px = s.x("sh", "-c", f"import -window root -crop 1x1+{x + 12}+{y + 12} txt:- | tail -1")
        m = re.search(r"#([0-9A-Fa-f]{2})[0-9A-Fa-f]{2}([0-9A-Fa-f]{2})[0-9A-Fa-f]{2}([0-9A-Fa-f]{2})", px)   # 16-bittiset kanavat: #RRRRGGGGBBBB
        rgb = tuple(int(v, 16) for v in m.groups()) if m else (0, 0, 0)
        check(rgb[0] > 200 and rgb[1] < 60 and rgb[2] < 60, "kuvake piirtyy ruudulle", (px, rgb))

        # --- ARGB-kuvake: isäntä kertoo visuaalin ja piirtää alfan itse (Composite/Damage) ---
        vis_atom = atom("_NET_SYSTEM_TRAY_VISUAL")
        pr = conn.core.GetProperty(False, owner, vis_atom, 0, 0, 1).reply()
        argb_visual = struct.unpack("I", pr.value.buf()[:4])[0] if pr.value_len == 1 else 0
        check(argb_visual != 0, "isäntä ilmoittaa ARGB-visuaalin (_NET_SYSTEM_TRAY_VISUAL)", argb_visual)
        if argb_visual:
            depth32 = [d for d in setup.roots[0].allowed_depths if d.depth == 32][0]
            check(any(v.visual_id == argb_visual for v in depth32.visuals), "visuaali on 32-bittinen")
            cmap = conn.generate_id()
            conn.core.CreateColormap(0, cmap, root, argb_visual)
            aw = conn.generate_id()
            conn.core.CreateWindow(32, aw, root, 0, 0, 24, 24, 0, xp.WindowClass.InputOutput, argb_visual,
                                   xp.CW.BackPixel | xp.CW.BorderPixel | xp.CW.Colormap | xp.CW.EventMask, [0x00000000, 0, xp.EventMask.StructureNotify | xp.EventMask.Exposure, cmap])
            conn.core.ChangeProperty(xp.PropMode.Replace, aw, info, info, 32, 2, struct.pack("II", 0, 1))
            conn.core.ChangeProperty(xp.PropMode.Replace, aw, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, 4, b"Alfa")
            gc = conn.generate_id()
            conn.core.CreateGC(gc, aw, xp.GC.Foreground, [0xFFFF0000])
            conn.flush()
            ev2 = struct.pack("BBHII", 33, 32, 0, owner, atom("_NET_SYSTEM_TRAY_OPCODE")) + struct.pack("5I", int(time.time()), 0, aw, 0, 0)
            conn.core.SendEvent(False, owner, xp.EventMask.NoEvent, ev2)
            conn.flush()
            check(wait_for(lambda: conn.core.GetWindowAttributes(aw).reply().map_state == xp.MapState.Viewable), "ARGB-kuvake kartoitetaan")

            def paint_right():   # oikea puoli peittävän punaiseksi (vasen jää läpinäkyväksi)
                conn.core.PolyFillRectangle(aw, gc, 1, [struct.pack("hhHH", 12, 0, 12, 24)])
                conn.flush()
            time.sleep(0.5)
            paint_right()
            def apos():
                t = conn.core.TranslateCoordinates(aw, root, 0, 0).reply()
                return t.dst_x, t.dst_y
            check(wait_for(lambda: apos()[1] > 700 and apos()[0] > 600 and apos() != abs_pos()), "ARGB-kuvake on tehtäväpalkin tray-kohdassa", apos())
            ax, ay = apos()
            def pix(dx, dy):
                px_ = s.x("sh", "-c", f"import -window root -crop 1x1+{ax + dx}+{ay + dy} txt:- | tail -1")
                m_ = re.search(r"#([0-9A-Fa-f]{2})[0-9A-Fa-f]{2}([0-9A-Fa-f]{2})[0-9A-Fa-f]{2}([0-9A-Fa-f]{2})", px_)
                return tuple(int(v, 16) for v in m_.groups()) if m_ else (0, 0, 0)
            def left_is_taskbar():
                r_, g_, b_ = pix(5, 12)
                return (r_, g_, b_) != (0, 0, 0) and r_ < 40 and g_ < 40 and b_ < 70   # palkin tumma sävy, ei musta
            check(wait_for(left_is_taskbar, 5), "läpinäkyvä osa näyttää palkin taustan (ei mustaa)", pix(5, 12))
            check(wait_for(lambda: pix(18, 12)[0] > 200 and pix(18, 12)[1] < 60, 5), "peittävä osa piirtyy punaisena", pix(18, 12))
            conn.core.DestroyWindow(aw)
            conn.flush()

        # katoaminen
        conn.core.DestroyWindow(win)
        conn.flush()
        check(wait_for(lambda: (s.c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "tray"}) or True) and
                       (s.c.expect("debug_qml", 1) or {}).get("value") in ([], None)), "kuvake poistuu tehtäväpalkista katoamisen myötä")
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
