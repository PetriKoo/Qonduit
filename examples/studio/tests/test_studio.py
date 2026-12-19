#!/usr/bin/env python3
"""Studio as a whole, the way a session starts it: `java -jar dist/Studio.jar` starts the host AND the module in the persistent Xephyr
display (:77) with temporary folders. Checks the bar, the palette (an event from the bar's QML reaches Java), activities and the theme
that follows them, questions and message boxes in Studio's own dialog.qml, Studio's own window frames and a clean shutdown (stopping the launcher stops the host).

Needs `ant` in examples/studio (dist/Studio.jar) and the host (Qonduit root: ant host).
Usage (from examples/studio):  python3 tests/test_studio.py
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
QROOT = os.path.abspath(os.path.join(ROOT, "..", ".."))
sys.path.insert(0, os.path.join(QROOT, "host", "tests"))
from testlib import Client, Results  # noqa: E402
from test_wm import ensure_display, wait_for  # noqa: E402

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "Studio.jar")
HOST = os.environ.get("QONDUIT_BIN", os.path.join(QROOT, "host", "build", "qonduit-host"))


class Debug:
    """The test's own connection: looks at the host with debug commands."""

    def __init__(self, sock):
        self.c = Client(sock)
        self.c.hello("studio-test")

    def send(self, **m):
        self.c.send(m)

    def qget(self, win, obj, prop, **kw):
        self.c.send(dict({"action": "debug_qml", "window_id": win, "object": obj, "property": prop}, **kw))
        m = self.c.expect("debug_qml", 1.5)
        return m.get("value") if m else None

    def invoke(self, win, obj, method="click", **kw):
        self.c.send(dict({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method}, **kw))

    def by_id(self, window_id):
        self.c.send({"action": "debug_state"})
        m = self.c.expect("debug_state")
        return next((w for w in (m or {}).get("windows", []) if w["window_id"] == window_id), None)

    def theme(self):
        self.c.send({"action": "debug_theme"})
        return self.c.expect("debug_theme", 2)

    def wm_win(self, title):
        self.c.send({"action": "debug_wm"})
        m = self.c.expect("debug_wm")
        return next((w for w in (m or {}).get("windows", []) if w["title"] == title), None)


def main():
    for need, what in ((JAR, "ant (in examples/studio)"), (HOST, "ant host (in the Qonduit root)")):
        if not os.path.exists(need):
            print("Missing %s - build it: %s" % (need, what))
            return 1
    tmp = tempfile.mkdtemp(prefix="pks")
    os.makedirs(tmp + "/run", mode=0o700)
    os.makedirs(tmp + "/home/.config", exist_ok=True)
    env = dict(os.environ, DISPLAY=ensure_display(), HOME=tmp + "/home", XDG_RUNTIME_DIR=tmp + "/run", XDG_CONFIG_HOME=tmp + "/home/.config",
               XDG_DATA_HOME=tmp + "/data", XDG_DATA_DIRS=tmp + "/share", XDG_CONFIG_DIRS=tmp + "/etc", XDG_CACHE_HOME=tmp + "/cache",
               QT_QPA_PLATFORM="xcb", QONDUIT_TRAY="0", DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent/none", LANG="en_US.UTF-8",
               QONDUIT_BIN=HOST)
    for k in ("WAYLAND_DISPLAY", "QONDUIT_SOCKET", "QONDUIT_SPEC"):
        env.pop(k, None)
    proc = subprocess.Popen(["java", "-Djava.awt.headless=true", "-jar", JAR, "--no-splash", "--allow-debug", "--no-autostart"],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    xterm = None
    try:
        sock = tmp + "/run/qonduit/qonduit.sock"
        d = None
        end = time.time() + 20
        while time.time() < end and d is None:       # a socket file can be left over: wait until a connection succeeds
            try:
                d = Debug(sock)
            except OSError:
                time.sleep(0.2)
        check(d is not None, "java -jar Studio.jar starts the host")
        if d is None:
            return R.summary()
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 20), "the module starts: Studio's bar replaces the host's taskbar")

        d.send(action="debug_ui")
        ui = d.c.expect("debug_ui")
        check(ui and ui["taskbar"]["start"] == "Studio", "the host's own words come from Studio", ui and ui.get("taskbar"))

        # the palette: the bar's QML sends host.send("palette"), the host forwards it, Java (HostClient.on) opens the palette
        d.invoke("@taskbar", "brand")
        pal = wait_for(lambda: d.by_id("palette"), 6)
        check(pal is not None, "the Studio button opens the palette (an event from the bar's QML reaches Java)")
        if pal:
            d.send(action="debug_qml_key", client_id=pal["client_id"], window_id="palette", target_id="ui", object="query", key="escape")
            check(wait_for(lambda: d.by_id("palette") is None, 5), "Escape closes the palette")

        # activities and the theme that follows them
        t0 = wait_for(d.theme, 5)
        d.invoke("@taskbar", "act:1")
        check(wait_for(lambda: str(d.theme()) != str(t0), 6), "switching activity changes the colors of the whole desktop")
        check(d.qget("@taskbar", "act:1", "current") is True, "the bar shows the new activity")
        d.invoke("@taskbar", "act:0")
        check(wait_for(lambda: str(d.theme()) == str(t0), 6), "going back restores the first colors")

        # questions in Studio's own dialog.qml, not in the host's plain Qt dialogs
        def native_dialogs():
            d.send(action="debug_state")
            m = d.c.expect("debug_state") or {}
            return (m.get("prompts") or []) + (m.get("boxes") or [])

        d.invoke("@taskbar", "addact")
        check(wait_for(lambda: d.qget("@dialog", "title", "text") == "New activity", 6), "+ asks the name in Studio's own question (dialog.qml)")
        check(not native_dialogs(), "no plain Qt dialog appears", native_dialogs())
        check(d.qget("@dialog", "input", "visible") is True, "the question has a text field")
        d.send(action="debug_qml_type", window_id="@dialog", object="input", text="Focus", replace=True)
        d.invoke("@dialog", "btn:ok")
        check(wait_for(lambda: d.qget("@taskbar", "act:3", "text") == "Focus", 6), "OK adds the activity with the typed name")
        check(wait_for(lambda: d.qget("@dialog", "title", "text") is None, 4), "the question closes")

        d.invoke("@taskbar", "act:1", method="rightClick")
        check(wait_for(lambda: d.qget("@dialog", "input", "text") == "Home", 6), "right click on an activity asks a new name, the old one filled in")
        d.send(action="debug_qml_key", window_id="@dialog", object="input", key="escape")
        check(wait_for(lambda: d.qget("@dialog", "title", "text") is None, 4), "Escape cancels the question")
        check(d.qget("@taskbar", "act:1", "text") == "Home", "a cancelled rename changes nothing")

        # Log out asks in a Studio message box too
        d.invoke("@taskbar", "brand")
        pal = wait_for(lambda: d.by_id("palette"), 6)
        if pal:
            d.send(action="debug_qml_type", client_id=pal["client_id"], window_id="palette", target_id="ui", object="query", text="log out", replace=True)
            time.sleep(0.4)
            d.send(action="debug_qml_key", client_id=pal["client_id"], window_id="palette", target_id="ui", object="query", key="return")
        check(wait_for(lambda: d.qget("@dialog", "title", "text") == "Log out", 6), "Log out asks for confirmation in Studio's message box")
        check(d.qget("@dialog", "input", "visible") is False and d.qget("@dialog", "btn:yes", "objectName") == "btn:yes",
              "the message box has Yes and No and no text field")
        d.invoke("@dialog", "btn:no")
        check(wait_for(lambda: d.qget("@dialog", "title", "text") is None, 4), "No closes the message box")
        time.sleep(1)
        check(d.qget("@taskbar", "brand", "visible") is True and proc.poll() is None, "and Studio keeps running")

        # Studio's own window frames
        if shutil.which("xterm"):
            xterm = subprocess.Popen(["xterm", "-T", "framed", "-e", "sh", "-c", "sleep 60"], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            check(wait_for(lambda: d.wm_win("framed"), 8), "a program window opens")
            check(wait_for(lambda: d.qget("@frame:framed", "title", "text") == "framed", 8), "its title bar is Studio's own QML")
            d.invoke("@frame:framed", "btn:close")
            check(wait_for(lambda: d.wm_win("framed") is None, 6), "its close button closes the program")
        else:
            print("(xterm missing: window frames not tested)")
    finally:
        if xterm and xterm.poll() is None:
            xterm.kill()
        try:
            os.killpg(proc.pid, signal.SIGTERM)   # our own process group only: the launcher and the host it started
        except ProcessLookupError:
            pass
        try:
            code = proc.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            code = None
        err = proc.stderr.read().decode()
        check(code is not None, "stopping the launcher ends it (and the host with it)", code)
        bad = [l for l in err.splitlines() if "Exception" in l or "host:" in l or "QML error" in l]
        check(not bad, "no exceptions, host errors or QML errors", "\n".join(bad[-8:]))
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
