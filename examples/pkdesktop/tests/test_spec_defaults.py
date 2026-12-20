#!/usr/bin/env python3
"""PKDesktop's spec/theme.xml matches Qonduit's built-in theme, and spec/strings.xml is a full string pack with
the same keys as the host's built-in (English) texts; PKDesktop gives the host its own name. Requires ant jar.

Usage (from the examples/pkdesktop folder):  python3 tests/test_spec_defaults.py
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


class Probe:
    def __init__(self, client):
        self.c = client

    def theme(self):
        self.c.send({"action": "debug_theme"})
        return self.c.expect("debug_theme")

    def ui(self):
        self.c.send({"action": "debug_ui"})
        return self.c.expect("debug_ui")

    def send_and_error(self, msg):
        """Sends a command and returns a possible error event (or None)."""
        self.c.send(msg)
        self.c.send({"action": "debug_ui"})
        while True:
            m = self.c.recv()
            if m is None:
                return None
            if m.get("event") == "debug_ui":
                return None
            if m.get("event") == "error":
                self.c.expect("debug_ui")
                return m


def main():
    if not os.path.exists(JAR):
        print("SKIPPED (ant jar missing)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkx")
    with running_host() as (sock, cache, run):
        probe = Client(sock)
        probe.hello("comparison")
        pp = Probe(probe)
        builtin = pp.theme()
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, XDG_CONFIG_HOME=os.path.join(tmp, "cfg")),   # no user's own spec files
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            end = time.time() + 20
            while time.time() < end:
                probe.send({"action": "debug_scene"})
                if probe.expect("debug_scene")["items"]:
                    break
                time.sleep(0.2)
            after = pp.theme()
            check(after["theme"] == builtin["theme"], "spec/theme.xml matches the built-in theme",
                  [k for k in builtin["theme"] if builtin["theme"][k] != after["theme"][k]])
            named = {"menu.host_name", "shutdown.question"}
            check({k: v for k, v in after["strings"].items() if k not in named} == {k: v for k, v in builtin["strings"].items() if k not in named},
                  "spec/strings.xml matches the built-in texts (except the host's name)",
                  sorted(k for k in set(builtin["strings"]) | set(after["strings"]) if k not in named and builtin["strings"].get(k) != after["strings"].get(k)))
            check(after["strings"]["menu.host_name"] == "PKDesktop" and after["strings"]["shutdown.question"] == "Shut down PKDesktop?",
                  "PKDesktop gives the host its own name", [after["strings"].get(k) for k in sorted(named)])
            err = mod.poll()
            check(err is None, "the module is running without errors")
        finally:
            mod.terminate()
            mod.wait(5)
            msg = mod.stderr.read().decode().strip()
            if msg:
                print("The module's stderr:\n  " + "\n  ".join(msg.splitlines()[:8]))
    return R.summary()


sys.exit(main())
