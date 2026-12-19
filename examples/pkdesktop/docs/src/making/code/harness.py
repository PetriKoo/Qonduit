"""Test harness for the stages of the 'make a desktop' guide: the real host in the persistent Xephyr display (:77) and the stage's Java module
against it, with a temporary HOME, no access to your D-Bus and fake helper programs. Used by docs/check_making.py; the stage tests import it."""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "..", "..", "host", "tests"))
from testlib import Results   # noqa: E402
from test_wm import Session, wait_for, xterm, ensure_display   # noqa: E402
from testlib import Client   # noqa: E402

JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")
__all__ = ["Desktop", "Results", "wait_for", "xterm"]


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)


class Desktop:
    """Starts host + module; `with Desktop(work) as d:` ... Helper methods wrap the debug commands of the host."""

    def __init__(self, work, fake_bin=None):
        self.work = work
        self.tmp = tempfile.mkdtemp(prefix="pkm")
        self.home = self.tmp + "/home"
        os.makedirs(self.home + "/.config", exist_ok=True)
        os.makedirs(self.tmp + "/bin", exist_ok=True)
        os.makedirs(self.tmp + "/share/applications", exist_ok=True)
        for name, body in (fake_bin or {}).items():
            write(self.tmp + "/bin/" + name, "#!/bin/sh\n" + body + "\n", 0o755)
        self.s = Session()
        self.c = self.s.c
        self.mod = None
        self.env = dict(self.s.env, HOME=self.home, XDG_CONFIG_HOME=self.home + "/.config", XDG_DATA_HOME=self.tmp + "/data",
                        XDG_DATA_DIRS=self.tmp + "/share", XDG_CONFIG_DIRS=self.tmp + "/etc", DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent/none",
                        LANG="en_US.UTF-8", PATH=self.tmp + "/bin:" + os.environ["PATH"], QONDUIT_SOCKET=self.s.sock)

    def app(self, filename, name, exec_, extra=""):
        write(self.tmp + "/share/applications/" + filename, f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_}\n{extra}")

    def start_module(self):
        self.mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", self.work + "/out:" + JAR, "qonduit.studio.Studio"], env=self.env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return self.mod

    def stop_module(self):
        if self.mod and self.mod.poll() is None:
            self.mod.terminate()
            try:
                self.mod.wait(5)
            except subprocess.TimeoutExpired:
                self.mod.kill()
        err = self.mod.stderr.read().decode() if self.mod else ""
        self.mod = None
        return err

    def close(self):
        err = self.stop_module()
        self.s.close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        return err

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.errors = self.close()

    # --- looking and acting ---
    def state(self):
        self.c.send({"action": "debug_state"})
        return self.c.expect("debug_state")

    def windows(self):
        return self.state()["windows"]

    def window(self, title):
        return next((w for w in self.windows() if w["title"] == title), None)

    def by_id(self, window_id):
        """A window or full-screen view of the module by the id it was created with (screens have no title)."""
        return next((w for w in self.windows() if w["window_id"] == window_id), None)

    def ui(self):
        self.c.send({"action": "debug_ui"})
        return self.c.expect("debug_ui")

    def qget(self, win, obj, prop):
        self.c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
        m = self.c.expect("debug_qml", 1.5)
        return m["value"] if m else None

    def invoke(self, win, obj, method="click", **kw):
        self.c.send(dict({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method}, **kw))

    def type_text(self, win, obj, text, replace=True, **kw):
        self.c.send(dict({"action": "debug_qml_type", "window_id": win, "object": obj, "text": text, "replace": replace}, **kw))

    def key_qml(self, win, key, obj="", **kw):
        self.c.send(dict({"action": "debug_qml_key", "window_id": win, "object": obj, "key": key}, **kw))

    def key(self, k):
        self.s.x("xdotool", "key", k)
        time.sleep(0.35)

    def wm_windows(self):
        return self.s.windows()

    def wm_win(self, title):
        return self.s.win(title)

    # --- questions and message boxes that the host draws for the module (host.prompt / host.messageBox) ---
    def _pending(self, key, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            items = self.state().get(key) or []
            if items:
                return items[-1]
            time.sleep(0.1)
        return None

    def answer_prompt(self, value):
        """Answers the open text question (value), or cancels it (None). False when no question appeared."""
        p = self._pending("prompts")
        if p is None:
            return False
        self.c.send({"action": "debug_answer_prompt", "client_id": p["client_id"], "value": value})
        return True

    def answer_box(self, button):
        """Presses a button of the open message box (ok, yes, no, cancel); False when none appeared."""
        b = self._pending("boxes")
        if b is None:
            return False
        self.c.send({"action": "debug_answer_box", "client_id": b["client_id"], "button": button})
        return True

    def xprop_root(self, prop):
        return self.s.x("xprop", "-root", prop)


def launcher_check(work, extra_args=("--studio",)):
    """Starts the desktop the way a session does - `java ... pkdesktop.PKDesktop --studio` starts the host AND the module - in the Xephyr display,
    with temporary folders. Returns (bar_visible, stderr_text)."""
    import signal
    tmp = tempfile.mkdtemp(prefix="pkl")
    os.makedirs(tmp + "/run", mode=0o700)
    os.makedirs(tmp + "/home/.config", exist_ok=True)
    env = dict(os.environ, DISPLAY=ensure_display(), HOME=tmp + "/home", XDG_RUNTIME_DIR=tmp + "/run", XDG_CONFIG_HOME=tmp + "/home/.config",
               XDG_DATA_HOME=tmp + "/data", XDG_DATA_DIRS=tmp + "/share", XDG_CONFIG_DIRS=tmp + "/etc", QT_QPA_PLATFORM="xcb", QONDUIT_TRAY="0",
               DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent/none", STUDIO_AUTOSTART="0", QONDUIT_BIN=os.path.join(ROOT, "..", "..", "host", "build", "qonduit-host"))
    env.pop("WAYLAND_DISPLAY", None)
    proc = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", work + "/out:" + JAR, "pkdesktop.PKDesktop", "--no-splash", "--allow-debug"] + list(extra_args),
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    visible = False
    try:
        sock = tmp + "/run/qonduit/qonduit.sock"
        if wait_for(lambda: os.path.exists(sock), 20):
            time.sleep(1.5)
            c = Client(sock)
            c.hello("check")
            end = time.time() + 20
            while time.time() < end and not visible:
                c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "brand", "property": "visible"})
                m = c.expect("debug_qml", 1.5)
                visible = bool(m and m.get("value") is True)
                if not visible:
                    time.sleep(0.5)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)     # our own process group only: the launcher, the host and the module
        except ProcessLookupError:
            pass
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
        err = proc.stderr.read().decode()
        shutil.rmtree(tmp, ignore_errors=True)
    return visible, err
