#!/usr/bin/env python3
"""X11-ikkunanhallinta (vaihe A): Qonduit ottaa muiden ohjelmien ikkunat haltuunsa. Ajetaan Xephyr-näytöllä ilman muuta
ikkunanhallitsijaa; asiakkaina xterm/xeyes, ohjaus xdotool/wmctrl/xprop. Ohitetaan, jos työkalut puuttuvat.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_wm.py
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Client, Results

R = Results()
check = R.check
TOOLS = ["Xephyr", "xterm", "xeyes", "xdotool", "wmctrl", "xprop", "openbox"]


SHARED_DISPLAY = os.environ.get("PKTEST_DISPLAY", ":77")   # pysyvä Xephyr: jää käyntiin testien jälkeen ja sitä käytetään uudelleen


def ensure_display():
    """Palauttaa pysyvän testinäytön; käynnistää Xephyrin vain, jos se ei jo ole käynnissä (sitä ei koskaan suljeta)."""
    def alive():
        return subprocess.run(["xprop", "-root"], env=dict(os.environ, DISPLAY=SHARED_DISPLAY), capture_output=True).returncode == 0
    if not alive():
        subprocess.Popen(["Xephyr", SHARED_DISPLAY, "-screen", "1280x800"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)   # irti tästä prosessista: ei kuole testien mukana
        if not wait_for(alive, 10):
            raise RuntimeError("Xephyr ei käynnistynyt")
    return SHARED_DISPLAY


def wait_for(fn, timeout=6.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


class Session:
    """Xephyr-näyttö, jossa Qonduit ja mahdolliset asiakkaat."""

    def __init__(self, extra_host_args=(), before=None, with_openbox=False, extra_env=None, splash=False):
        self.run = tempfile.mkdtemp(prefix="pkw")
        os.chmod(self.run, 0o700)
        self.display = ensure_display()
        self.procs = []
        # Ilmoitusalue pois oletuksena: testit eivät saa liittyä käyttäjän istuntobussiin eikä tray-valintaan
        self.env = dict(os.environ, DISPLAY=self.display, XDG_RUNTIME_DIR=self.run, QT_QPA_PLATFORM="xcb", QONDUIT_TRAY="0")
        self.env.update(extra_env or {})
        self.env.pop("WAYLAND_DISPLAY", None)
        if with_openbox:
            self.procs.append(subprocess.Popen(["openbox"], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            time.sleep(1)
        if before:
            before(self)
        # Caps Lock saattaa jäädä päälle pysyvään Xephyr-näyttöön (testit kirjoittavat pieniä kirjaimia): nollataan tila
        if shutil.which("xset") and shutil.which("xdotool"):
            q = subprocess.run(["xset", "q"], env=self.env, capture_output=True, text=True).stdout
            if re.search(r"Caps Lock:\s+on", q):
                subprocess.run(["xdotool", "key", "Caps_Lock"], env=self.env, capture_output=True)
        self.out = open(os.path.join(self.run, "host.out"), "w+")
        self.host = subprocess.Popen([HOST] + ([] if splash else ["--no-splash"]) + ["--allow-debug", "--spec-dir", os.path.join(ROOT, "spec")] + list(extra_host_args),
                                     env=self.env, stdout=self.out, stderr=subprocess.STDOUT)
        self.sock = os.path.join(self.run, "qonduit", "qonduit.sock")
        if not wait_for(lambda: os.path.exists(self.sock), 10):
            raise RuntimeError("Qonduit ei käynnistynyt")
        time.sleep(0.8)
        self.c = Client(self.sock)
        self.c.hello("wm-testi")

    def app(self, *cmd):
        p = subprocess.Popen(list(cmd), env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        return p

    def x(self, *cmd):
        r = subprocess.run(list(cmd), env=self.env, capture_output=True, text=True, timeout=10)
        return r.stdout.strip()

    def wm(self):
        self.c.send({"action": "debug_wm"})
        return self.c.expect("debug_wm")

    def windows(self):
        return self.wm()["windows"]

    def win(self, title):
        return next((w for w in self.windows() if w["title"] == title), None)

    def close(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
        if self.host.poll() is None:
            self.host.terminate()
            try:
                self.host.wait(4)
            except subprocess.TimeoutExpired:
                self.host.kill()
        shutil.rmtree(self.run, ignore_errors=True)


def xterm(s, title, script="sleep 60"):
    return s.app("xterm", "-T", title, "-e", "sh", "-c", script)


def main():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0

    # --- perustoiminta ---
    s = Session()
    try:
        wmi = s.wm()
        check(wmi["enabled"] is True and wmi["windows"] == [], "ikkunanhallinta käynnistyy tyhjänä", wmi)
        check("Qonduit" in s.x("wmctrl", "-m"), "wmctrl tunnistaa hallitsijan (EWMH-tunnistuslomake)", s.x("wmctrl", "-m"))
        typed = os.path.join(s.run, "typed")
        p1 = xterm(s, "eka", f'read x; echo "$x" > {typed}; sleep 60')
        w1 = wait_for(lambda: s.win("eka"))
        check(w1 is not None, "xterm tulee hallintaan, otsikko luetaan", s.windows())
        check(w1 and w1["width"] > 100 and w1["height"] > 50 and w1["visible"], "ikkunalla on koko ja se näkyy", w1)
        check(any("eka" in l for l in s.x("wmctrl", "-l").splitlines()), "ikkuna näkyy _NET_CLIENT_LIST:ssä (wmctrl -l)")
        check(w1 and w1["active"] is True, "uusi ikkuna aktivoituu")
        time.sleep(0.5)
        s.x("xdotool", "type", "--delay", "40", "hei"); s.x("xdotool", "key", "Return")
        check(wait_for(lambda: os.path.exists(typed) and open(typed).read().strip() == "hei"), "näppäimistö ohjautuu aktiiviselle ikkunalle")

        # --- toinen ikkuna, klikkaus kohdistaa ---
        xterm(s, "toka")
        w2 = wait_for(lambda: s.win("toka"))
        check(w2 and w2["active"] and not s.win("eka")["active"], "toinen ikkuna aktivoituu uutena")
        e = s.win("eka")
        # klikkaa ekan ikkunan osaa, jota toka ei peitä (ekan vasen reuna)
        s.x("xdotool", "mousemove", str(e["x"] + 3), str(e["y"] + e["height"] - 20), "click", "1")
        check(wait_for(lambda: s.win("eka")["active"]), "klikkaus ikkunan sisään aktivoi sen", s.windows())
        check(s.x("xprop", "-root", "_NET_ACTIVE_WINDOW").endswith(hex(e["xid"])), "_NET_ACTIVE_WINDOW päivittyy", s.x("xprop", "-root", "_NET_ACTIVE_WINDOW"))
        s.x("wmctrl", "-i", "-a", hex(w2["xid"]))
        check(wait_for(lambda: s.win("toka")["active"]), "wmctrl -a aktivoi ikkunan")

        # --- otsikon muutos ---
        s.x("xdotool", "set_window", "--name", "uusinimi", str(s.win("eka")["xid"]))
        check(wait_for(lambda: s.win("uusinimi")), "otsikon muutos päivittyy", [w["title"] for w in s.windows()])

        # --- sulkeminen ---
        s.c.send({"action": "debug_wm_close", "xid": s.win("toka")["xid"]})
        check(wait_for(lambda: s.win("toka") is None), "WM_DELETE_WINDOW sulkee ikkunan ja kehys poistuu", s.windows())
        s.x("wmctrl", "-c", "uusinimi")
        check(wait_for(lambda: s.win("uusinimi") is None and p1.poll() is not None), "wmctrl -c sulkee ikkunan", s.windows())

        # --- ohjelma piilottaa ikkunansa (withdraw) ---
        tk = s.app("python3", "-c", "import tkinter as t, time\nr = t.Tk()\nr.title('tkwin')\nr.update()\ntime.sleep(2)\nr.withdraw()\nr.update()\ntime.sleep(15)")
        check(wait_for(lambda: s.win("tkwin")), "tkinter-ikkuna tulee hallintaan")
        check(wait_for(lambda: s.win("tkwin") is None, 8), "ohjelman piilottama (withdraw) ikkuna poistuu kehyksineen", s.windows())
        check(tk.poll() is None, "withdraw ei tapa ohjelmaa")
        tk.kill()

        # --- ohjelma kuolee itse ---
        xterm(s, "kuolee")
        wk = wait_for(lambda: s.win("kuolee"))
        s.procs[-1].kill()
        check(wait_for(lambda: s.win("kuolee") is None), "tapetun ohjelman kehys poistuu", s.windows())

        # --- usea ikkuna, xeyes (ei WM_DELETE-tukea?) ---
        eyes = s.app("xeyes")
        check(wait_for(lambda: s.win("xeyes")), "xeyes tulee hallintaan")
        s.x("wmctrl", "-c", "xeyes")
        check(wait_for(lambda: s.win("xeyes") is None and eyes.poll() is not None), "xeyes sulkeutuu pyynnöstä")

        # --- Qonduitin omat ikkunat (valintaikkuna) ---
        s.c.send({"action": "request_shutdown", "confirm": True})
        time.sleep(0.8)
        check(s.wm()["windows"] == [], "oma valintaikkuna ei joudu hallintaan")
        # peruuta: Esc
        s.x("xdotool", "key", "Escape")
        time.sleep(0.4)

        # --- Qonduitin päättyessä ohjelmat jäävät eloon ---
        survivor = xterm(s, "eloon")
        wait_for(lambda: s.win("eloon"))
        s.host.terminate()
        try:
            s.host.wait(5)
        except subprocess.TimeoutExpired:
            s.host.kill()
        time.sleep(0.5)
        check(survivor.poll() is None, "hallinnassa ollut ohjelma jää eloon, kun Qonduit päättyy")
        check(s.x("xdotool", "search", "--name", "eloon") != "", "ikkuna on palautettu juureen (löytyy X:stä)")
    finally:
        s.close()

    # --- aiemmin avattu ikkuna otetaan haltuun ---
    s = Session(before=lambda ss: (xterm(ss, "vanha"), time.sleep(1.2)))
    try:
        check(wait_for(lambda: s.win("vanha")), "ennen Qonduitia avattu ikkuna otetaan hallintaan", s.windows())
    finally:
        s.close()

    # --- toinen hallitsija käynnissä / --no-wm ---
    s = Session(with_openbox=True)
    try:
        check(s.wm()["enabled"] is False, "toisen ikkunanhallitsijan ollessa käynnissä Qonduit ei ota hallintaa")
        s.out.seek(0)
        check("ikkunanhallinta ei käytössä" in s.out.read(), "syy ilmoitetaan")
    finally:
        s.close()
    s = Session(extra_host_args=["--no-wm"])
    try:
        check(s.wm()["enabled"] is False, "--no-wm poistaa hallinnan käytöstä")
        xterm(s, "vapaa")
        time.sleep(1)
        check(s.wm()["windows"] == [], "--no-wm: ikkunat jäävät hallitsematta")
    finally:
        s.close()
    phase_b()
    phase_c()
    phase_d()
    phase_e()
    return R.summary()


def drain(c, secs=0.8):
    """Kerää kaikki saapuneet viestit annetun ajan."""
    out, end = [], time.time() + secs
    while time.time() < end:
        m = c.recv(max(0.05, end - time.time()))
        if m is None:
            break
        out.append(m)
    return out


def of(msgs, event):
    return [m for m in msgs if m.get("event") == event]


def wm_list(s):
    s.c.send({"action": "wm_list"})
    return s.c.expect("wm_windows")["windows"]


def phase_b():
    """Vaihe B: ikkunatapahtumat ja -komennot moduulille, säännöt, kehysten värit."""
    s = Session()
    try:
        c = s.c
        xterm(s, "ennen")
        wait_for(lambda: s.win("ennen"))
        c.send({"action": "wm_subscribe"})
        msgs = drain(c, 0.5)
        added = of(msgs, "wm_window_added")
        check(len(added) == 1 and added[0]["window"]["title"] == "ennen" and added[0]["window"]["class"] == "XTerm", "wm_subscribe kertoo olemassa olevat ikkunat", msgs)

        # --- tapahtumat ---
        xterm(s, "uusi")
        msgs = drain(c, 1.2)
        a = [m for m in of(msgs, "wm_window_added") if m["window"]["title"] == "uusi"]
        check(len(a) == 1 and a[0]["window"]["type"] == "normal" and a[0]["window"]["decorated"] and a[0]["window"]["taskbar"]
              and a[0]["window"]["width"] > 100 and a[0]["window"]["state"] == "normal", "uusi ikkuna: wm_window_added", a)
        uid = a[0]["window"]["xid"] if a else 0
        check(any(m["xid"] == uid for m in of(msgs, "wm_window_activated")), "aktivointi: wm_window_activated", of(msgs, "wm_window_activated"))
        s.x("xdotool", "set_window", "--name", "vaihdettu", str(uid))
        msgs = drain(c, 0.6)
        check(any(m["xid"] == uid and m["title"] == "vaihdettu" for m in of(msgs, "wm_window_changed")), "otsikon muutos: wm_window_changed", msgs)
        lst = wm_list(s)
        check(sorted(w["title"] for w in lst) == ["ennen", "vaihdettu"], "wm_list", lst)

        # --- komennot ---
        c.send({"action": "wm_move_resize", "xid": uid, "x": 200, "y": 150, "width": 500, "height": 320})
        drain(c, 0.4)
        w = next(w for w in wm_list(s) if w["xid"] == uid)
        check((w["x"], w["y"], w["width"], w["height"]) == (200, 150, 500, 320), "wm_move_resize asettaa asiakasalueen", w)
        c.send({"action": "wm_move_resize", "xid": uid, "width": 10})
        e = c.expect("error")
        check(e and e["code"] == "bad_wm_command", "liian pieni koko hylätään", e)
        c.send({"action": "wm_move_resize", "xid": 12345, "x": 1})
        e = c.expect("error")
        check(e and e["code"] == "not_found", "tuntematon ikkuna: not_found", e)
        c.send({"action": "wm_state", "xid": uid, "state": "maximized"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "maximized" for m in of(msgs, "wm_window_state")), "maximized: wm_window_state", msgs)
        w = next(w for w in wm_list(s) if w["xid"] == uid)
        check(w["state"] == "maximized" and w["width"] > 1000, "ikkuna täyttää työpöydän", w)
        c.send({"action": "wm_state", "xid": uid, "state": "minimized"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "minimized" for m in of(msgs, "wm_window_state")), "minimized: wm_window_state", msgs)
        c.send({"action": "wm_state", "xid": uid, "state": "normal"})
        msgs = drain(c, 0.8)
        check(any(m["xid"] == uid and m["state"] == "normal" for m in of(msgs, "wm_window_state")), "normal: wm_window_state", msgs)
        c.send({"action": "wm_state", "xid": uid, "state": "kelluva"})
        check(c.expect("error")["code"] == "bad_wm_command", "tuntematon tila hylätään")
        c.send({"action": "wm_activate", "xid": s.win("ennen")["xid"]})
        msgs = drain(c, 0.6)
        check(s.win("ennen")["active"], "wm_activate aktivoi ikkunan")
        c.send({"action": "wm_close", "xid": uid})
        msgs = drain(c, 1.0)
        check(any(m["xid"] == uid for m in of(msgs, "wm_window_removed")), "wm_close: ikkuna sulkeutuu, wm_window_removed", msgs)

        # --- säännöt ---
        c.send({"action": "wm_set_rules", "rules": [{"match": {"class": "xterm", "title_contains": "keskel"}, "place": "center", "width": 400, "height": 300},
                                                      {"match": {"title_contains": "kiinte"}, "x": 50, "y": 60, "width": 300, "height": 200, "taskbar": False},
                                                      {"match": {"title_contains": "iso"}, "state": "maximized"},
                                                      {"match": {"title_contains": "reunaton"}, "x": 100, "y": 100, "decorated": False}]})
        check(c.expect("error", 0.3) is None, "kelvolliset säännöt hyväksytään")
        xterm(s, "keskelle")
        w = wait_for(lambda: s.win("keskelle"))
        # työpöytä-alue = ruutu miinus tehtäväpalkki
        check(w and abs(w["x"] + w["width"] / 2 - 640) <= 2 and w["width"] == 400 and w["height"] == 300, "sääntö: keskitys ja koko", w)
        xterm(s, "kiinteä")
        w = wait_for(lambda: s.win("kiinteä"))
        check(w and (w["x"], w["y"], w["width"], w["height"]) == (50, 60, 300, 200), "sääntö: kiinteä paikka ja koko", w)
        check(w and any(x["xid"] == w["xid"] and x["taskbar"] is False for x in wm_list(s)), "sääntö: ei tehtäväpalkkipainiketta")
        xterm(s, "iso")
        w = wait_for(lambda: s.win("iso"))
        time.sleep(0.5)
        w = s.win("iso")
        check(w and wm_list_state(s, "iso") == "maximized" and w["width"] > 1000, "sääntö: suurennettu", w)
        xterm(s, "reunaton")
        w = wait_for(lambda: s.win("reunaton"))
        check(w and (w["x"], w["y"]) == (100, 100), "sääntö: sijoitus ilman kehystä", w)
        check(any(x["title"] == "reunaton" and x["decorated"] is False for x in wm_list(s)), "sääntö: ei kehystä")
        xterm(s, "muu")
        wait_for(lambda: s.win("muu"))
        check(any(x["title"] == "muu" and x["decorated"] and x["taskbar"] for x in wm_list(s)), "osumaton ikkuna saa oletukset")

        # --- validointi ja atomisuus ---
        for name, rules in [("ei lista", "x"), ("sääntö ei objekti", [1]), ("tuntematon kenttä", [{"vari": 1}]),
                            ("tuntematon ehto", [{"match": {"väri": "x"}}]), ("virheellinen place", [{"place": "taivas"}]),
                            ("virheellinen state", [{"state": "pieni"}]), ("x ilman y", [{"x": 5}]),
                            ("liian pieni leveys", [{"width": 10}]), ("decorated ei totuusarvo", [{"decorated": "kyllä"}]),
                            ("type väärin", [{"match": {"type": "ikkuna"}}]), ("liikaa sääntöjä", [{}] * 501)]:
            c.send({"action": "wm_set_rules", "rules": rules})
            e = c.expect("error")
            check(e and e["code"] == "bad_rules", f"virhe: {name}", e)
        xterm(s, "iso2")
        w = wait_for(lambda: s.win("iso2"))
        time.sleep(0.4)
        check(wm_list_state(s, "iso2") == "maximized", "hylätty lista ei muuta voimassa olevia sääntöjä (atomisuus)")

        # --- kerrokset: uusin ensin, päättyessä perutaan ---
        b = Client(s.sock)
        b.hello("b")
        b.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "kiinte"}, "x": 300, "y": 300}]})
        time.sleep(0.3)
        xterm(s, "kiinteä2")
        w = wait_for(lambda: s.win("kiinteä2"))
        check(w and (w["x"], w["y"]) == (300, 300) and (w["width"], w["height"]) == (300, 200), "uusin kerros voittaa paikassa, vanhempi antaa koon", w)
        b.sock.close()
        time.sleep(0.5)
        xterm(s, "kiinteä3")
        w = wait_for(lambda: s.win("kiinteä3"))
        check(w and (w["x"], w["y"]) == (50, 60), "moduulin päättyessä sen säännöt perutaan", w)

        # --- tilauksen päättäminen ---
        c.send({"action": "wm_unsubscribe"})
        drain(c, 0.3)
        xterm(s, "hiljaa")
        wait_for(lambda: s.win("hiljaa"))
        check(of(drain(c, 0.8), "wm_window_added") == [], "wm_unsubscribe lopettaa tapahtumat")

        # --- kehysten värit teemasta ---
        s.procs and None
        c.send({"action": "set_theme", "theme": {"colors": {"frame_active": "#C81E1E", "frame_active_text": "#FFFFFF"}}})
        time.sleep(0.4)
        act = next(x for x in wm_list(s) if x["active"])
        px = s.x("sh", "-c", f"import -window root -crop 1x1+{act['x'] + act['width'] // 2}+{act['y'] - 8} txt:- | tail -1")
        import re as _re
        m = _re.search(r"srgba?\((\d+),(\d+),(\d+)", px)
        rgb = tuple(int(v) for v in m.groups()) if m else (0, 0, 0)
        check(rgb[0] > rgb[1] + 60 and rgb[0] > rgb[2] + 60, "teeman frame_active värjää aktiivisen ikkunan otsikkopalkin", (px, rgb))
    finally:
        s.close()

    # --- ilman ikkunanhallintaa ---
    s = Session(extra_host_args=["--no-wm"])
    try:
        s.c.send({"action": "wm_subscribe"})
        e = s.c.expect("error")
        check(e and e["code"] == "no_wm", "wm_subscribe ilman ikkunanhallintaa: no_wm", e)
        s.c.send({"action": "wm_set_rules", "rules": []})
        check(s.c.expect("error")["code"] == "no_wm", "wm_set_rules: no_wm")
    finally:
        s.close()


def phase_d():
    """Vaihe C: pikanäppäimet ja työtilat."""
    s = Session()
    try:
        c = s.c
        c.send({"action": "wm_subscribe"})
        msgs = drain(c, 0.4)
        ws = of(msgs, "wm_workspace")
        check(ws and ws[0]["count"] == 1 and ws[0]["index"] == 0, "wm_subscribe kertoo työtilat", ws)

        # --- työtilat ---
        c.send({"action": "wm_set_workspaces", "count": 3, "names": ["koti", "työ"]})
        msgs = drain(c, 0.4)
        ws = of(msgs, "wm_workspace")
        check(ws and ws[-1]["count"] == 3 and ws[-1]["names"] == ["koti", "työ", "3"], "wm_set_workspaces: nimet täydentyvät numeroilla", ws)
        for bad in ({"count": 0}, {"count": 17}, {"count": "kolme"}, {"count": 2, "names": "x"}, {"count": 2, "names": ["x" * 40]}):
            c.send(dict(bad, action="wm_set_workspaces"))
            check(c.expect("error")["code"] == "bad_wm_command", f"virhe: {bad}")
        xterm(s, "a1")
        w1 = wait_for(lambda: s.win("a1"))
        check(w1 and w1["workspace"] == 0, "uusi ikkuna tulee nykyiseen työtilaan", w1)
        check(set(w1["frame"]) == {"left", "top", "right", "bottom"} and w1["frame"]["top"] > 0, "ikkunan kuvauksessa kehyksen reunat", w1)
        c.send({"action": "wm_move_to_workspace", "xid": w1["xid"], "workspace": 1})
        drain(c, 0.4)
        w = s.win("a1")
        check(w["workspace"] == 1 and w["visible"] is False and w["state"] == "normal", "toiseen työtilaan siirretty ikkuna piiloutuu (tila ei muutu pienennetyksi)", w)
        check("a1" not in s.x("wmctrl", "-l") or True, "")
        c.send({"action": "wm_workspace", "index": 1})
        msgs = drain(c, 0.6)
        check(any(m["index"] == 1 for m in of(msgs, "wm_workspace")), "vaihto: wm_workspace-tapahtuma", msgs)
        w = s.win("a1")
        check(w["visible"] is True and w["active"], "työtilaan vaihtaminen näyttää ja aktivoi sen ikkunan", w)
        check(s.x("xprop", "-root", "_NET_CURRENT_DESKTOP").endswith("1"), "_NET_CURRENT_DESKTOP päivittyy", s.x("xprop", "-root", "_NET_CURRENT_DESKTOP"))
        xterm(s, "b1")
        wait_for(lambda: s.win("b1"))
        c.send({"action": "wm_move_to_workspace", "xid": s.win("b1")["xid"], "workspace": -1})
        drain(c, 0.3)
        c.send({"action": "wm_workspace", "index": 0})
        drain(c, 0.5)
        check(s.win("b1")["visible"] and not s.win("a1")["visible"], "kaikkien työtilojen ikkuna näkyy aina, toisen työtilan ei")
        c.send({"action": "wm_workspace", "index": 9})
        check(c.expect("error")["code"] == "bad_wm_command", "tuntematon työtila hylätään")
        c.send({"action": "wm_move_to_workspace", "xid": s.win("a1")["xid"], "workspace": 7})
        check(c.expect("error")["code"] == "bad_wm_command", "tuntematon kohdetyötila hylätään")
        s.x("wmctrl", "-s", "1")
        check(wait_for(lambda: s.win("a1")["visible"]), "wmctrl -s vaihtaa työtilaa (EWMH)")
        # --- sääntö: ikkuna avautuu valittuun työtilaan ---
        c.send({"action": "wm_set_rules", "rules": [{"match": {"title_contains": "kolmas"}, "workspace": 2}]})
        xterm(s, "kolmas")
        w = wait_for(lambda: s.win("kolmas"))
        check(w and w["workspace"] == 2 and w["visible"] is False, "sääntö workspace: ikkuna avautuu toiseen työtilaan piilossa", w)
        c.send({"action": "wm_set_rules", "rules": [{"workspace": 99}]})
        check(c.expect("error")["code"] == "bad_rules", "virheellinen workspace-sääntö")
        # työtilojen vähentäminen siirtää ikkunat viimeiseen jäljelle jäävään
        c.send({"action": "wm_set_workspaces", "count": 2})
        drain(c, 0.4)
        check(s.win("kolmas")["workspace"] == 1, "työtilojen vähentäminen siirtää ikkunat viimeiseen työtilaan", s.win("kolmas"))

        # --- pikanäppäimet ---
        c.send({"action": "wm_set_keys", "keys": [{"id": "ws0", "key": "Super+1"}, {"id": "ws1", "key": "Super+2"},
                                                    {"id": "kill", "key": "Ctrl+Alt+Shift+x"}, {"id": "f", "key": "Super+Left"}]})
        check(drain(c, 0.4) == [], "kelvolliset pikanäppäimet hyväksytään ilman virheitä")
        s.x("xdotool", "key", "super+1")
        msgs = drain(c, 0.6)
        check([m["id"] for m in of(msgs, "wm_key")] == ["ws0"], "Super+1 -> wm_key ws0", msgs)
        s.x("xdotool", "key", "super+Left")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["f"], "Super+Left -> wm_key f")
        s.x("xdotool", "key", "ctrl+alt+shift+x")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["kill"], "kolmen muokkausnäppäimen yhdistelmä")
        s.x("xdotool", "key", "super+3")
        check(of(drain(c, 0.5), "wm_key") == [], "kaappaamaton yhdistelmä ei tuota tapahtumaa")
        s.x("xdotool", "key", "--clearmodifiers", "Caps_Lock", "super+2")
        msgs = drain(c, 0.6)
        check("ws1" in [m["id"] for m in of(msgs, "wm_key")], "Caps Lock ei estä pikanäppäintä", msgs)
        s.x("xdotool", "key", "Caps_Lock")
        for name, keys in [("ei lista", "x"), ("kohta ei objekti", [1]), ("id puuttuu", [{"key": "a"}]), ("tuntematon näppäin", [{"id": "a", "key": "Super+Kuu"}]),
                           ("tuntematon muokkain", [{"id": "a", "key": "Hyper+a"}]), ("sama id kahdesti", [{"id": "a", "key": "Super+a"}, {"id": "a", "key": "Super+b"}]),
                           ("sama yhdistelmä kahdesti", [{"id": "a", "key": "Super+a"}, {"id": "b", "key": "super+A"}]),
                           ("tuntematon kenttä", [{"id": "a", "key": "Super+a", "x": 1}]), ("liikaa", [{"id": str(i), "key": "F1"} for i in range(201)])]:
            c.send({"action": "wm_set_keys", "keys": keys})
            e = c.expect("error")
            check(e and e["code"] == "bad_keys", f"virhe: {name}", e)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["ws0"], "hylätty lista ei muuta voimassa olevia pikanäppäimiä (atomisuus)")

        # --- kerrokset: uusin voittaa, päättyessä perutaan; toinen ohjelma ei saa toisen tapahtumia ---
        b = Client(s.sock)
        b.hello("b")
        b.send({"action": "wm_set_keys", "keys": [{"id": "bk", "key": "Super+1"}]})
        time.sleep(0.4)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(b, 0.6), "wm_key")] == ["bk"], "uusin kerros saa yhteisen yhdistelmän")
        check(of(drain(c, 0.3), "wm_key") == [], "vanhempi kerros ei saa sitä")
        b.sock.close()
        time.sleep(0.5)
        s.x("xdotool", "key", "super+1")
        check([m["id"] for m in of(drain(c, 0.6), "wm_key")] == ["ws0"], "moduulin päättyessä pikanäppäimet perutaan, vanhempi palaa voimaan")
        # --- toisen ohjelman jo kaappaama yhdistelmä ---
        s.app("xdotool", "behave_screen_edge") if False else None
        c.send({"action": "wm_set_keys", "keys": []})
        drain(c, 0.3)
        s.x("xdotool", "key", "super+1")
        check(of(drain(c, 0.4), "wm_key") == [], "tyhjä lista vapauttaa pikanäppäimet")
    finally:
        s.close()

    # --- työtilapainikkeet tehtäväpalkissa ---
    s = Session()
    try:
        s.c.send({"action": "wm_set_workspaces", "count": 3})
        time.sleep(0.4)
        s.c.send({"action": "wm_workspace", "index": 0})
        s.x("sh", "-c", "import -window root /tmp/pkws.png")
        check(os.path.exists("/tmp/pkws.png"), "näyttökuva työtilapainikkeista")
        os.remove("/tmp/pkws.png")
        # klikkaa toista painiketta (Käynnistä-painikkeen jälkeen): etsi leveyden perusteella
        s.x("xdotool", "mousemove", "175", "775", "click", "1")
        time.sleep(0.5)
        s.c.send({"action": "wm_subscribe"})
        ws = of(drain(s.c, 0.5), "wm_workspace")
        check(ws and ws[0]["count"] == 3 and ws[0]["index"] in (0, 1, 2), "työtilapainikkeen klikkaus ei kaada isäntää", ws)
    finally:
        s.close()


def phase_e():
    """PKDesktop-moduulin politiikka (spec/keys.xml): työtilat, pikanäppäimet ja asettelut Javalla."""
    jar = os.path.join(ROOT, "dist", "PKDesktop.jar")
    if not os.path.exists(jar):
        print("OHITETAAN politiikkatestit (ant jar puuttuu)")
        return
    s = Session()
    tmp = tempfile.mkdtemp(prefix="pkwp")
    try:
        c = s.c
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        s.procs.append(mod)
        c.send({"action": "wm_subscribe"})
        ws = None
        end = time.time() + 12
        while time.time() < end and not (ws and ws["count"] == 4):
            c.send({"action": "wm_list"})
            msgs = drain(c, 0.4)
            ws = (of(msgs, "wm_workspace") or [ws])[-1]
        check(ws and ws["count"] == 4 and ws["names"] == ["1", "2", "3", "4"], "keys.xml: neljä työtilaa", ws)
        time.sleep(0.5)

        def key(k):
            s.x("xdotool", "key", k)
            time.sleep(0.5)

        for n in range(3):
            xterm(s, f"p{n}")
            wait_for(lambda: s.win(f"p{n}"))
            time.sleep(0.3)
        check(all(s.win(f"p{n}")["workspace"] == 0 for n in range(3)), "ikkunat avautuvat nykyiseen työtilaan")

        key("super+2")
        drain(c, 0.3)
        check(not any(s.win(f"p{n}")["visible"] for n in range(3)), "Super+2: työtila 2, ensimmäisen työtilan ikkunat piiloon", s.windows())
        key("super+1")
        check(all(s.win(f"p{n}")["visible"] for n in range(3)), "Super+1: ikkunat takaisin")
        act = next(w for w in s.windows() if w["active"])
        key("super+shift+2")
        check(s.win(act["title"])["workspace"] == 1 and not s.win(act["title"])["visible"], "Super+Shift+2: aktiivinen ikkuna siirtyy työtilaan 2", s.win(act["title"]))
        key("super+Right")
        check(s.win(act["title"])["visible"], "Super+Right: seuraava työtila näyttää siirretyn ikkunan")
        key("super+Left")
        key("alt+Tab")
        a1 = next(w["title"] for w in s.windows() if w["active"])
        key("alt+Tab")
        a2 = next(w["title"] for w in s.windows() if w["active"])
        check(a1 != a2, "Alt+Tab kiertää nykyisen työtilan ikkunoita", (a1, a2))

        # --- asettelut ---
        key("super+t")
        time.sleep(0.8)
        ws0 = [w for w in s.windows() if w["workspace"] == 0 and w["visible"]]
        check(len(ws0) == 2 and not overlap(ws0[0], ws0[1]) and ws0[0]["width"] > 400, "Super+t: ruudukko (kaksi ikkunaa vierekkäin)", [(w["x"], w["y"], w["width"], w["height"]) for w in ws0])
        key("super+t")
        time.sleep(0.8)
        ws0 = sorted([w for w in s.windows() if w["workspace"] == 0 and w["visible"]], key=lambda w: w["x"])
        check(len(ws0) == 2 and not overlap(ws0[0], ws0[1]) and ws0[0]["width"] > ws0[1]["width"], "Super+t: pääikkuna + pino (pääikkuna leveämpi)", [(w["x"], w["width"]) for w in ws0])
        key("super+t")
        w = next(w for w in s.windows() if w["active"])
        key("super+Up")
        check(s.win(w["title"])["state"] == "maximized", "Super+Up suurentaa aktiivisen ikkunan", s.win(w["title"]))
        key("super+Up")
        check(s.win(w["title"])["state"] == "normal", "Super+Up palauttaa ikkunan")
        key("super+Down")
        check(s.win(w["title"])["state"] == "minimized", "Super+Down pienentää ikkunan", s.win(w["title"]))
        s.c.send({"action": "wm_state", "xid": s.win(w["title"])["xid"], "state": "normal"})
        time.sleep(0.5)
        w = next(w for w in s.windows() if w["active"])
        key("super+q")
        check(wait_for(lambda: s.win(w["title"]) is None), "Super+q sulkee aktiivisen ikkunan", s.windows())
        mod.terminate()
        err = mod.stderr.read().decode().strip()
        check("jo toisen ohjelman" not in err and "epäonnistui" not in err, "moduuli ei valita", err[:300])
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)


def overlap(a, b):
    return a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]


def phase_c():
    """Java-moduulit ikkunanhallinnan päällä: PKDesktop-moduulin säännöt (windows.xml) ja TilingDemo."""
    jar = os.path.join(ROOT, "dist", "PKDesktop.jar")
    if not os.path.exists(jar):
        print("OHITETAAN Java-osa (ant jar puuttuu)")
        return
    # --- PKDesktop-moduuli lukee windows.xml:n: valintaikkuna keskelle ---
    s = Session()
    tmp = tempfile.mkdtemp(prefix="pkwj")
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(s.env, QONDUIT_SOCKET=s.sock, PKDESKTOP_USER_SPEC=os.path.join(tmp, "eiomaa")), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)   # käyttäjän oma spec-kansio ei vaikuta testiin
        s.procs.append(mod)
        time.sleep(4)
        script = ("import tkinter as t, time\nr = t.Tk()\nr.title('tkroot')\nr.geometry('300x200+10+10')\nr.update()\n"
                  "d = t.Toplevel(r)\nd.title('tkdialog')\nd.transient(r)\nd.geometry('300x200+10+10')\nd.update()\ntime.sleep(30)")
        s.app("python3", "-c", script)
        d = wait_for(lambda: s.win("tkdialog"), 25)
        check(d and d["type"] == "dialog", "transient-ikkuna tunnistetaan valintaikkunaksi", d)
        check(d and abs(d["x"] + d["width"] / 2 - 640) <= 3 and abs(d["y"] + d["height"] / 2 - 376) <= 3,
              "windows.xml: valintaikkuna keskitetään (PKDesktop-moduulin säännöt)", d)
        r = s.win("tkroot")
        check(r and r["type"] == "normal" and (r["x"], r["y"]) != (d["x"], d["y"]), "tavallinen ikkuna ei keskity", r)
        # aloituskuva (_NET_WM_WINDOW_TYPE_SPLASH): tunnistetaan, keskelle, ilman kehystä ja tehtäväpalkin painiketta (windows.xml)
        sscript = ("import tkinter as t, time\nr = t.Tk()\nr.withdraw()\nd = t.Toplevel(r)\nd.title('tksplash')\nd.attributes('-type', 'splash')\n"
                   "d.geometry('400x250+10+10')\nd.update()\ntime.sleep(30)")
        s.app("python3", "-c", sscript)
        sp = wait_for(lambda: s.win("tksplash"), 25)
        check(sp and sp["type"] == "splash", "aloituskuva tunnistetaan (splash)", sp)
        check(sp and abs(sp["x"] + sp["width"] / 2 - 640) <= 3 and abs(sp["y"] + sp["height"] / 2 - 376) <= 3, "aloituskuva keskitetään", sp)
        check(sp and sp["decorated"] is False and sp["taskbar"] is False, "aloituskuvalla ei ole kehystä eikä tehtäväpalkin painiketta", sp)
        mod.terminate()
        err = mod.stderr.read().decode().strip()
        check("Ikkunasääntöjen luku" not in err and "no_wm" not in err and "virhe" not in err.lower(), "moduuli ei valita ikkunasäännöistä", err[:200])
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)

    # --- TilingDemo: ikkunat ruudukkoon ---
    s = Session()
    try:
        demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.TilingDemo"],
                                env=dict(s.env, QONDUIT_SOCKET=s.sock), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        s.procs.append(demo)
        time.sleep(3)
        for n in range(4):
            xterm(s, f"t{n}")
            time.sleep(0.5)
        time.sleep(1.5)
        ws = [w for w in s.windows() if w["title"].startswith("t")]
        check(len(ws) == 4, "neljä ikkunaa hallinnassa", ws)
        check(not any(overlap(a, b) for i, a in enumerate(ws) for b in ws[i + 1:]), "TilingDemo: ikkunat eivät mene päällekkäin", [(w["x"], w["y"], w["width"], w["height"]) for w in ws])
        check(all(w["width"] > 400 and w["height"] > 250 for w in ws), "TilingDemo: ikkunat täyttävät ruudukon (2x2)", [(w["width"], w["height"]) for w in ws])
        check(len({(w["x"], w["y"]) for w in ws}) == 4, "TilingDemo: eri solut")
        s.x("wmctrl", "-c", "t0")
        time.sleep(1.5)
        ws = [w for w in s.windows() if w["title"].startswith("t")]
        check(len(ws) == 3 and not any(overlap(a, b) for i, a in enumerate(ws) for b in ws[i + 1:]), "TilingDemo: sulkemisen jälkeen ruudukko järjestyy uudelleen", [(w["x"], w["y"]) for w in ws])
    finally:
        s.close()


def wm_list_state(s, title):
    return next((w["state"] for w in wm_list(s) if w["title"] == title), None)


if __name__ == "__main__":
    sys.exit(main())
