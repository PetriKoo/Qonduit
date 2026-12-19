#!/usr/bin/env python3
"""PKDesktop-käynnistimen testit: `java -jar dist/PKDesktop.jar` käynnistää isännän ja moduulin, löytää isännän jarin
sijainnin perusteella, sammuttaa molemmat siististi ja ilmoittaa puuttuvasta isännästä. Vaatii `ant jar`.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_launcher.py
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import HOST, Client, Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def children(pid):
    out = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out]


def alive(pid):
    try:
        os.kill(pid, 0)
        return os.path.exists(f"/proc/{pid}") and open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return False


def wait_until(fn, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return None


def login_visible(sock):
    try:
        c = Client(sock)
        c.hello("testi")
        c.send({"action": "debug_state"})
        st = c.expect("debug_state")
        c.sock.close()
        return bool(st and any(w["window_id"] == "login" and w.get("screen") for w in st["windows"]))
    except OSError:
        return False


def main():
    if not os.path.exists(JAR) or not os.path.exists(HOST):
        print("Rakenna ensin: ant jar (rakentaa myös isännän)")
        return 1
    work = tempfile.mkdtemp(prefix="pkl")            # työhakemisto, jossa ei ole host/-kansiota
    run = tempfile.mkdtemp(prefix="pkt")
    os.chmod(run, 0o700)
    base = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run)
    base.pop("QONDUIT_BIN", None)
    sock = os.path.join(run, "qonduit", "qonduit.sock")
    try:
        # --- käynnistys jarista toisesta hakemistosta: isäntä löytyy jarin sijainnin perusteella ---
        p = subprocess.Popen(["java", "-Djava.awt.headless=true", "-jar", JAR, "--windowed", "--no-splash", "--allow-debug",
                              "--users-dir", os.path.join(work, "users")],
                             cwd=work, env=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ok = wait_until(lambda: os.path.exists(sock) and login_visible(sock))
        check(ok, "isäntä ja moduuli käynnistyvät: kirjautumisruutu näkyy")
        kids = children(p.pid)
        check(len(kids) == 1, "käynnistin on käynnistänyt yhden isäntäprosessin", kids)
        host_pid = kids[0] if kids else 0

        # --- SIGTERM käynnistimelle sammuttaa isännän ---
        t0 = time.time()
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(8)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(exited, "käynnistin sulkeutuu SIGTERMillä")
        check(host_pid and wait_until(lambda: not alive(host_pid), 4) is not None, "isäntä sulkeutuu käynnistimen mukana")
        check(not os.path.exists(sock), "socket siivotaan")
        check(time.time() - t0 < 8, "sammutus on nopeaa")

        # --- isännän päättyessä käynnistin päättyy ---
        p = subprocess.Popen(["java", "-Djava.awt.headless=true", "-jar", JAR, "--windowed", "--no-splash", "--allow-debug",
                              "--users-dir", os.path.join(work, "users")],
                             cwd=work, env=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        check(wait_until(lambda: os.path.exists(sock) and login_visible(sock)), "toinen käynnistys")
        kids = children(p.pid)
        if kids:
            os.kill(kids[0], signal.SIGKILL)
        try:
            p.wait(8)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(exited, "isännän kaatuminen päättää käynnistimen")
        shutil.rmtree(os.path.join(run, "qonduit"), ignore_errors=True)

        # --- puuttuva isäntä: selkeä virheilmoitus ---
        lonely = os.path.join(work, "dist")
        os.makedirs(lonely)
        shutil.copy(JAR, lonely)
        env = dict(base, PATH="/usr/bin:/bin")
        r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", os.path.join(lonely, "PKDesktop.jar"), "--windowed"],
                           cwd=work, env=env, capture_output=True, text=True, timeout=30)
        check(r.returncode == 1 and "Qonduit-isäntää (qonduit-host) ei löytynyt" in r.stderr and "ant build-host" in r.stderr,
              "puuttuva isäntä: virheilmoitus ja koodi 1", (r.returncode, r.stderr[:200]))

        # --- QONDUIT_BIN ohittaa haun ---
        env = dict(base, QONDUIT_BIN=os.path.join(work, "ei-ole"))
        r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", os.path.join(lonely, "PKDesktop.jar")],
                           cwd=work, env=env, capture_output=True, text=True, timeout=30)
        check(r.returncode == 1, "virheellinen QONDUIT_BIN ei kaada, vaan antaa virheen", r.returncode)

        r = subprocess.run(["java", "-jar", JAR, "--help"], capture_output=True, text=True, timeout=30)
        check(r.returncode == 0 and "--windowed" in r.stdout, "--help")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(run, ignore_errors=True)
    return R.summary()


sys.exit(main())
