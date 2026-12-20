#!/usr/bin/env python3
"""The HelloWorld example (java/src/qonduit/demo/HelloWorld.java) against a real host: the window appears, the button updates the text,
closing the window ends the module. Needs a prebuilt jar (ant -f build.xml jar).

Usage (from the project's root):  python3 host/tests/test_hello.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import QONDUIT_JAR, running_host, Client, Results

R = Results()
check = R.check
JAR = QONDUIT_JAR


def main():
    if not os.path.exists(JAR):
        print("The jar is missing (run: ant -f build.xml jar):", JAR)
        return 1
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "qonduit.demo.HelloWorld"],
                               env=dict(os.environ, QONDUIT_SOCKET=sock), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            me = c.hello("test")["client_id"]

            def windows():
                c.send({"action": "debug_state"})
                return [w for w in c.expect("debug_state")["windows"] if w["client_id"] != me]

            end = time.time() + 15
            w = []
            while time.time() < end and not w:
                w = windows()
                time.sleep(0.1)
            check(len(w) == 1 and w[0]["window_id"] == "main" and w[0]["title"] == "Hello world", "the window appears with its title", w)
            M = w[0]["client_id"]

            def texts():
                c.send({"action": "debug_widgets", "client_id": M, "window_id": "main"})
                return c.expect("debug_widgets")["widgets"]

            check(texts() == {"greeting": "Hello world!", "hello": "Press me"}, "the initial text and the button", texts())
            for n in (1, 2, 3):
                c.send({"action": "debug_click", "client_id": M, "window_id": "main", "target_id": "hello"})
                end = time.time() + 5
                while time.time() < end and texts()["greeting"] != f"Pressed {n} times":
                    time.sleep(0.05)
                check(texts()["greeting"] == f"Pressed {n} times", f"press {n} updates the text", texts())

            c.send({"action": "debug_close_window", "client_id": M, "window_id": "main"})
            try:
                code = mod.wait(8)
            except subprocess.TimeoutExpired:
                code = None
            check(code == 0, "closing the window ends the module cleanly", code)
            check(not windows(), "the window is gone")
        finally:
            if mod.poll() is None:
                mod.kill()
            err = mod.stderr.read().decode().strip()
            if err:
                print("The module's stderr:\n  " + "\n  ".join(err.splitlines()[:8]))
    return R.summary()


sys.exit(main())
