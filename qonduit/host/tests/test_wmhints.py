#!/usr/bin/env python3
"""Ikkunan koko- ja tilavihjeet: WM_NORMAL_HINTS (pienin ja suurin koko) rajaavat ikkunan alku- ja myöhemmän koon sekä päivittyvät ominaisuuden muuttuessa;
_NET_WM_STATE_FULLSCREEN (ohjelman oma ennen kartoitusta tai viestinä) täyttää koko ruudun: QML-kehys ja tehtäväpalkki piiloon, palautuu poistettaessa,
aktivoitaessa toista ikkunaa ja ikkunan suljettaessa. Xephyr-näytöllä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_wmhints.py
"""
import os
import re
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for, xterm

R = Results()
check = R.check


def main():
    missing = [t for t in ["Xephyr", "xterm", "xdotool", "wmctrl"] if not shutil.which(t)]
    try:
        import xcffib
        import xcffib.xproto as xp
    except ImportError:
        missing.append("python3-xcffib")
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    s = Session()
    try:
        def qml(target, name, data=None):
            with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
                m = {"action": "set_shell_qml", "target": target, "source": f.read()}
            if data:
                m["data"] = data
            s.c.send(m)
        qml("windowframe", "windowframe.qml")
        qml("taskbar", "taskbar.qml", {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M."})
        time.sleep(0.4)

        conn = xcffib.connect(s.display)
        setup = conn.get_setup()
        root = setup.roots[0].root

        def atom(name):
            return conn.core.InternAtom(False, len(name), name).reply().atom

        def window(title, w, h, hints=None, state=None):
            win = conn.generate_id()
            conn.core.CreateWindow(setup.roots[0].root_depth, win, root, 0, 0, w, h, 0, xp.WindowClass.InputOutput, setup.roots[0].root_visual,
                                   xp.CW.BackPixel, [0x4466AA])
            conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, len(title.encode()), title.encode())
            if hints:
                set_hints(win, *hints)
            if state:
                conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("_NET_WM_STATE"), 4, 32, 1, struct.pack("I", atom(state)))
            conn.core.MapWindow(win)
            conn.flush()
            return win

        def set_hints(win, minw, minh, maxw, maxh, extra=None):
            flags = (16 if minw else 0) | (32 if maxw else 0)
            vals = [flags, 0, 0, 0, 0, minw, minh, maxw, maxh] + [0] * 9
            if extra:   # (liput, indeksi -> arvo)
                vals[0] |= extra[0]
                for i, v in extra[1].items():
                    vals[i] = v
            conn.core.ChangeProperty(xp.PropMode.Replace, win, atom("WM_NORMAL_HINTS"), atom("WM_SIZE_HINTS"), 32, 18, struct.pack("18I", *vals))
            conn.flush()

        # --- WM_NORMAL_HINTS ---
        w1 = window("rajattu", 100, 100, hints=(300, 200, 500, 400))
        w = wait_for(lambda: s.win("rajattu"))
        check(w and w["min_size"] == [300, 200] and w["max_size"] == [500, 400], "vihjeet luetaan (min_size, max_size)", w and (w["min_size"], w["max_size"]))
        check(w and w["width"] >= 300 and w["height"] >= 200, "alkukoko nostetaan vähintään pienimpään kokoon", w and (w["width"], w["height"]))

        def resize(xid, wd, ht):
            s.c.send({"action": "wm_move_resize", "xid": xid, "width": wd, "height": ht})
            time.sleep(0.4)
            x = s.win("rajattu")
            return (x["width"], x["height"])
        check(wait_for(lambda: resize(w["xid"], 50, 50) == (300, 200)), "pienemmäksi vedetty ikkuna pysähtyy pienimpään kokoon", resize(w["xid"], 50, 50))
        check(wait_for(lambda: resize(w["xid"], 2000, 2000) == (500, 400)), "suuremmaksi vedetty ikkuna pysähtyy suurimpaan kokoon", resize(w["xid"], 2000, 2000))
        set_hints(w1, 350, 250, 0, 0)
        check(wait_for(lambda: (s.win("rajattu") or {}).get("min_size") == [350, 250] and (s.win("rajattu") or {}).get("max_size") == []), "vihjeiden muutos päivittyy")
        check(wait_for(lambda: resize(w["xid"], 100, 100) == (350, 250)), "uusi pienin koko voimassa", resize(w["xid"], 100, 100))
        # kehyksen reunasta vetäminen noudattaa rajoja
        xid_hex = str(w["xid"])
        s.x("xdotool", "windowclose", xid_hex) if False else None
        conn.core.DestroyWindow(w1)
        conn.flush()
        check(wait_for(lambda: s.win("rajattu") is None), "ikkuna poistuu")

        # --- kasvatusaskeleet ja kuvasuhde ---
        w2 = window("askel", 100, 100, hints=(0, 0, 0, 0, (64 | 256, {9: 10, 10: 20, 15: 100, 16: 50})))
        a = wait_for(lambda: s.win("askel"))
        check(a and a["resize_inc"] == [10, 20], "kasvatusaskeleet luetaan (resize_inc)", a and a.get("resize_inc"))
        # säännöt ja moduulin komennot ovat ratkaisevia: askeleet eivät pyöristä wm_move_resize'n kokoa
        s.c.send({"action": "wm_move_resize", "xid": a["xid"], "width": 237, "height": 333})
        time.sleep(0.4)
        check((s.win("askel")["width"], s.win("askel")["height"]) == (237, 333), "wm_move_resize antaa tarkan koon (askeleita ei sovelleta komentoihin)", s.win("askel"))
        s.c.send({"action": "wm_move_resize", "xid": a["xid"], "width": 100, "height": 60})
        time.sleep(0.4)
        # kehyksen kulmasta vetäminen noudattaa askelia (oikea hiiri Xephyrissä)
        a = s.win("askel")
        cx, cy = a["x"], a["y"]   # asiakasalueen paikka ruudulla (xdotool arvaa paikan kehyksen reunoista väärin)
        fr = a["frame"]
        sx, sy = cx + a["width"] + fr["right"] - 3, cy + a["height"] + fr["bottom"] - 3
        s.x("xdotool", "mousemove", str(sx), str(sy))
        time.sleep(0.2)
        s.x("sh", "-c", f"xdotool mousedown 1 mousemove {sx + 37} {sy + 33} mouseup 1")
        time.sleep(0.5)
        a2 = s.win("askel")
        check((a2["width"] - 100) % 10 == 0 and (a2["height"] - 50) % 20 == 0 and a2["width"] > 120 and a2["height"] > 60,
              "kehyksen kulmasta vedetty koko noudattaa askelia (base 100×50, askel 10×20)", (a2["width"], a2["height"]))
        conn.core.DestroyWindow(w2)
        w3 = window("suhde", 400, 300, hints=(0, 0, 0, 0, (128, {11: 2, 12: 1, 13: 2, 14: 1})))
        r = wait_for(lambda: s.win("suhde"))
        check(r and (r["width"], r["height"]) == (400, 300), "kuvasuhde ei muuta komennettua tai pyydettyä kokoa", r and (r["width"], r["height"]))
        # kehyksen kulmasta vedettäessä kuvasuhde 2:1 pakotetaan
        cx, cy = r["x"], r["y"]
        sx, sy = cx + r["width"] + r["frame"]["right"] - 3, cy + r["height"] + r["frame"]["bottom"] - 3
        s.x("xdotool", "mousemove", str(sx), str(sy))
        time.sleep(0.2)
        s.x("sh", "-c", f"xdotool mousedown 1 mousemove {sx + 60} {sy + 10} mouseup 1")
        time.sleep(0.5)
        r2 = s.win("suhde")
        check(abs(r2["width"] - 2 * r2["height"]) <= 2 and r2["width"] > 400, "kehyksen kulmasta vedetty koko noudattaa kuvasuhdetta 2:1", (r2["width"], r2["height"]))
        conn.core.DestroyWindow(w3)
        conn.flush()

        # --- koko ruutu ---
        xterm(s, "iso")
        wait_for(lambda: s.win("iso"))
        xid = hex(s.win("iso")["xid"])

        def taskbar_visible():
            s.c.send({"action": "debug_ui"})
            return s.c.expect("debug_ui", 2)["taskbar"]["visible"]

        def client_geo(title):
            g = s.x("xdotool", "getwindowgeometry", str(s.win(title)["xid"]))
            m = re.search(r"Geometry: (\d+)x(\d+)", g)
            return (int(m.group(1)), int(m.group(2))) if m else None
        check(taskbar_visible() is True, "tehtäväpalkki näkyy aluksi")
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        check(wait_for(lambda: (s.win("iso") or {}).get("fullscreen") is True), "fullscreen-viesti merkitsee ikkunan koko ruutuun")
        check(wait_for(lambda: taskbar_visible() is False), "tehtäväpalkki piiloutuu")
        check(wait_for(lambda: client_geo("iso") == (1280, 800)), "ikkuna täyttää koko ruudun", client_geo("iso"))
        check("fullscreen" in s.x("xprop", "-id", xid, "_NET_WM_STATE").lower(), "_NET_WM_STATE-ominaisuus kertoo tilan ohjelmalle", s.x("xprop", "-id", xid, "_NET_WM_STATE"))
        s.c.send({"action": "debug_qml_invoke", "window_id": "@frame:iso", "object": "title", "method": "toString"})   # kehys on olemassa mutta piilossa
        xterm(s, "toinen")
        wait_for(lambda: s.win("toinen"))
        check(wait_for(lambda: taskbar_visible() is True), "toisen ikkunan aktivoituessa tehtäväpalkki palaa")
        s.c.send({"action": "debug_wm_activate", "xid": s.win("iso")["xid"]})
        check(wait_for(lambda: taskbar_visible() is False), "koko ruudun ikkunan aktivoituessa se piiloutuu taas")
        s.x("wmctrl", "-i", "-r", xid, "-b", "remove,fullscreen")
        check(wait_for(lambda: (s.win("iso") or {}).get("fullscreen") is False and taskbar_visible() is True), "fullscreenin poisto palauttaa tehtäväpalkin ja ikkunan")
        check(wait_for(lambda: (client_geo("iso") or (0, 0))[0] < 1280), "ikkuna ei enää täytä koko ruutua", client_geo("iso"))
        s.x("wmctrl", "-i", "-r", xid, "-b", "add,fullscreen")
        wait_for(lambda: taskbar_visible() is False)
        s.c.send({"action": "wm_close", "xid": s.win("iso")["xid"]})
        check(wait_for(lambda: s.win("iso") is None and taskbar_visible() is True), "koko ruudun ikkunan sulkeutuessa tehtäväpalkki palaa")

        # ohjelman oma _NET_WM_STATE ennen kartoitusta
        window("peli", 400, 300, state="_NET_WM_STATE_FULLSCREEN")
        check(wait_for(lambda: (s.win("peli") or {}).get("fullscreen") is True and taskbar_visible() is False), "ohjelman oma fullscreen-tila ennen kartoitusta huomioidaan")
        check(wait_for(lambda: client_geo("peli") == (1280, 800)), "ja ikkuna täyttää ruudun", client_geo("peli"))
    finally:
        s.close()
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
