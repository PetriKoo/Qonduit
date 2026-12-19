#!/usr/bin/env python3
"""Qonduitin sammutus: signaalit (SIGTERM, SIGINT, SIGHUP) sulkevat siististi, socket siivotaan, moduulit saavat
shutdown-tapahtuman ja vanhentunut socket-tiedosto ei estä uutta käynnistystä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_shutdown.py
"""
import os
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


def start(run):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run)
    p = subprocess.Popen([HOST, "--windowed", "--no-splash", "--spec-dir", os.path.join(ROOT, "spec")], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sock = os.path.join(run, "qonduit", "qonduit.sock")
    for _ in range(80):
        try:
            Client(sock).sock.close()
            return p, sock
        except OSError:
            time.sleep(0.1)
    p.kill()
    raise RuntimeError("isäntä ei käynnistynyt")


def main():
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        run = tempfile.mkdtemp(prefix="pkt")
        os.chmod(run, 0o700)
        p, sock = start(run)
        c = Client(sock)
        c.hello("x")
        t0 = time.time()
        p.send_signal(sig)
        e = c.expect("shutdown", 2)
        try:
            p.wait(5)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(e is not None, f"{sig.name}: moduuli saa shutdown-tapahtuman")
        check(exited and p.returncode == 0, f"{sig.name}: isäntä sulkeutuu siististi", p.returncode)
        check(time.time() - t0 < 3, f"{sig.name}: sulkeutuminen on nopeaa")
        check(not os.path.exists(sock), f"{sig.name}: socket-tiedosto siivotaan")
        shutil.rmtree(run, ignore_errors=True)

    # Vanhentunut socket (isäntä tapettu SIGKILLillä) ei estä uutta käynnistystä
    run = tempfile.mkdtemp(prefix="pkt")
    os.chmod(run, 0o700)
    p, sock = start(run)
    p.kill()
    p.wait()
    check(os.path.exists(sock), "SIGKILL jättää socket-tiedoston (testin esiehto)")
    p2, sock2 = start(run)
    c = Client(sock2)
    check(c.hello("x") is not None, "uusi isäntä käynnistyy vanhentuneen socketin päälle")
    p2.terminate()
    p2.wait(5)
    shutil.rmtree(run, ignore_errors=True)
    return R.summary()


sys.exit(main())
