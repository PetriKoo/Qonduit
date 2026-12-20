#!/usr/bin/env python3
"""Qonduit's shutdown: the signals (SIGTERM, SIGINT, SIGHUP) close cleanly, the socket is cleaned up, the modules get
the shutdown event and a stale socket file does not prevent a new start.

Usage (from the project's root):  python3 host/tests/test_shutdown.py
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Client, Results

R = Results()
check = R.check


def start(run):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run)
    p = subprocess.Popen([HOST, "--windowed", "--no-splash", "--spec-dir", os.path.join(SPEC)], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sock = os.path.join(run, "qonduit", "qonduit.sock")
    for _ in range(80):
        try:
            Client(sock).sock.close()
            return p, sock
        except OSError:
            time.sleep(0.1)
    p.kill()
    raise RuntimeError("the host did not start")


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
        check(e is not None, f"{sig.name}: the module gets the shutdown event")
        check(exited and p.returncode == 0, f"{sig.name}: the host closes cleanly", p.returncode)
        check(time.time() - t0 < 3, f"{sig.name}: closing is fast")
        check(not os.path.exists(sock), f"{sig.name}: the socket file is cleaned up")
        shutil.rmtree(run, ignore_errors=True)

    # A stale socket (the host killed with SIGKILL) does not prevent a new start
    run = tempfile.mkdtemp(prefix="pkt")
    os.chmod(run, 0o700)
    p, sock = start(run)
    p.kill()
    p.wait()
    check(os.path.exists(sock), "SIGKILL leaves the socket file (the test's precondition)")
    p2, sock2 = start(run)
    c = Client(sock2)
    check(c.hello("x") is not None, "a new host starts on top of the stale socket")
    p2.terminate()
    p2.wait(5)
    shutil.rmtree(run, ignore_errors=True)
    return R.summary()


sys.exit(main())
