#!/usr/bin/env python3
"""Tests of the PKDesktop launcher: `java -jar dist/PKDesktop.jar` starts the host and the module, finds the host by the jar's
location, shuts both down cleanly and reports a missing host. Needs `ant jar`.

Usage (from the examples/pkdesktop folder):  python3 tests/test_launcher.py
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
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
        c.hello("tester")
        c.send({"action": "debug_state"})
        st = c.expect("debug_state")
        c.sock.close()
        return bool(st and any(w["window_id"] == "login" and w.get("screen") for w in st["windows"]))
    except OSError:
        return False


def main():
    if not os.path.exists(JAR) or not os.path.exists(HOST):
        print("Build first: ant jar (builds the host too)")
        return 1
    work = tempfile.mkdtemp(prefix="pkl")            # a working directory without a host/ folder
    run = tempfile.mkdtemp(prefix="pkt")
    os.chmod(run, 0o700)
    base = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run, PKDESKTOP_USER_SPEC=os.path.join(run, "no-own"))   # not the user's own spec files
    base.pop("QONDUIT_BIN", None)
    sock = os.path.join(run, "qonduit", "qonduit.sock")
    try:
        # --- starting from the jar in another directory: the host is found by the jar's location ---
        p = subprocess.Popen(["java", "-Djava.awt.headless=true", "-jar", JAR, "--windowed", "--no-splash", "--allow-debug",
                              "--users-dir", os.path.join(work, "users")],
                             cwd=work, env=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ok = wait_until(lambda: os.path.exists(sock) and login_visible(sock))
        check(ok, "the host and the module start: the login screen shows")
        kids = children(p.pid)
        check(len(kids) == 1, "the launcher has started one host process", kids)
        host_pid = kids[0] if kids else 0

        # --- SIGTERM to the launcher shuts the host down ---
        t0 = time.time()
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(8)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(exited, "the launcher closes on SIGTERM")
        check(host_pid and wait_until(lambda: not alive(host_pid), 4) is not None, "the host closes with the launcher")
        check(not os.path.exists(sock), "the socket is cleaned up")
        check(time.time() - t0 < 8, "the shutdown is fast")

        # --- when the host ends the launcher ends ---
        p = subprocess.Popen(["java", "-Djava.awt.headless=true", "-jar", JAR, "--windowed", "--no-splash", "--allow-debug",
                              "--users-dir", os.path.join(work, "users")],
                             cwd=work, env=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        check(wait_until(lambda: os.path.exists(sock) and login_visible(sock)), "the second start")
        kids = children(p.pid)
        if kids:
            os.kill(kids[0], signal.SIGKILL)
        try:
            p.wait(8)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(exited, "the host crashing ends the launcher")
        shutil.rmtree(os.path.join(run, "qonduit"), ignore_errors=True)

        # --- a missing host: a clear error message ---
        lonely = os.path.join(work, "dist")
        os.makedirs(lonely)
        shutil.copy(JAR, lonely)
        env = dict(base, PATH="/usr/bin:/bin")
        r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", os.path.join(lonely, "PKDesktop.jar"), "--windowed"],
                           cwd=work, env=env, capture_output=True, text=True, timeout=30)
        check(r.returncode == 1 and "The Qonduit host (qonduit-host) was not found" in r.stderr and "ant build-host" in r.stderr,
              "a missing host: an error message and code 1", (r.returncode, r.stderr[:200]))

        # --- QONDUIT_BIN overrides the search ---
        env = dict(base, QONDUIT_BIN=os.path.join(work, "missing"))
        r = subprocess.run(["java", "-Djava.awt.headless=true", "-jar", os.path.join(lonely, "PKDesktop.jar")],
                           cwd=work, env=env, capture_output=True, text=True, timeout=30)
        check(r.returncode == 1, "an invalid QONDUIT_BIN does not crash, but gives an error", r.returncode)

        r = subprocess.run(["java", "-jar", JAR, "--help"], capture_output=True, text=True, timeout=30)
        check(r.returncode == 0 and "--windowed" in r.stdout, "--help")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(run, ignore_errors=True)
    return R.summary()


sys.exit(main())
