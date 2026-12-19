#!/usr/bin/env python3
"""End-to-end check of the Java code of the step-by-step guide: the window menu (taskbar button and title bar), keyboard move and resize mode,
always on top, all workspaces, force close, quick launchers and the battery and volume widgets.

It runs the real host in the persistent Xephyr display (:77, like qonduit/host/tests/test_wm.py) and the guide's Java module (compiled classes in WORK/out)
against it, with a temporary HOME and a fake D-Bus address, so nothing of the real session is touched.

Usage (from the project root, after `ant jar`):
    QONDUIT_BIN=$PWD/qonduit/host/build/qonduit-host python3 docs/src/step-by-step/code/e2e_window_menu.py WORK
where WORK is a project copy whose Java sources have the guide's edits and whose classes are compiled into WORK/out
(docs/check_guide_code.py --e2e does all of that).
"""
import os, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT + "/qonduit/host/tests"); sys.path.insert(0, HERE)
from testlib import Results
from test_wm import Session, wait_for, xterm
import patches

R = Results(); check = R.check
if len(sys.argv) != 2:
    sys.exit(__doc__)
WORK = sys.argv[1]            # patched project copy with compiled classes in WORK/out
JAR = ROOT + "/dist/PKDesktop.jar"


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
    if mode: os.chmod(path, mode)


def main():
    tmp = tempfile.mkdtemp(prefix="pkg")
    home = tmp + "/home"
    for d in ("Desktop", ".config/pkdesktop/spec/qml", "share/applications", "bin", "etc"):
        os.makedirs(os.path.join(home if d != "share/applications" and d != "bin" and d != "etc" else tmp, d), exist_ok=True)
    spec = home + "/.config/pkdesktop/spec"
    # user spec: screens.xml with the task.* texts, taskbar.qml with the panel widgets
    screens = open(HERE + "/spec/screens.en.xml", encoding="utf-8").read()       # the guide's English texts + the window menu texts of chapter 7
    write(spec + "/screens.xml", screens.replace("</pkdesktop-screens>", patches.SCREENS_ADD + "</pkdesktop-screens>"))
    shutil.copy(HERE + "/spec/strings.en.xml", spec + "/strings.xml")
    qml = open(ROOT + "/spec/qml/taskbar.qml", encoding="utf-8").read()
    for p in patches.QML_PATCHES:
        assert qml.count(p["old"]) == 1, p["name"]
        qml = qml.replace(p["old"], p["new"])
    write(spec + "/qml/taskbar.qml", qml)
    launched = tmp + "/launched.txt"
    write(tmp + "/share/applications/fakeapp.desktop", f"[Desktop Entry]\nType=Application\nName=Fake App\nExec={tmp}/launch.sh\n")
    write(tmp + "/launch.sh", f"#!/bin/sh\necho started >> {launched}\n", 0o755)
    write(tmp + "/bin/wpctl", '#!/bin/sh\nif [ "$1" = get-volume ]; then echo "Volume: 0.45"; else echo "$@" >> ' + tmp + '/wpctl.log; fi\n', 0o755)
    write(home + "/.config/pkdesktop/settings.properties", "panel.launchers=fakeapp\n")
    s = Session()
    mod = None
    try:
        c = s.c
        menv = dict(s.env, HOME=home, XDG_CONFIG_HOME=home + "/.config", XDG_DATA_HOME=tmp + "/data", XDG_DATA_DIRS=tmp + "/share", XDG_CONFIG_DIRS=tmp + "/etc",
                    PKDESKTOP_USER_SPEC=spec, DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent/none", PKSESSION_AUTOSTART="0", LANG="en_US.UTF-8",
                    PATH=tmp + "/bin:" + os.environ["PATH"], QONDUIT_SOCKET=s.sock)
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", WORK + "/out:" + JAR, "pkdesktop.app.SessionModule", "--no-autostart"], env=menv,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def qget(win, obj, prop):
            c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
            m = c.expect("debug_qml", 1.5)
            return m["value"] if m else None

        def invoke(win, obj, method="click"):
            c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})

        def popup():
            c.send({"action": "debug_popup"})
            return c.expect("debug_popup")

        def rows():
            return [r for r in popup()["rows"] if r["kind"] != "separator"]

        def pick(label):
            """Chooses a menu item by its label. Items inside a closed submenu are reached by opening the submenus first.
            debug_popup rows carry `ref` (the host's item number, object name item:<ref>) and `key` (submenu object name sub:<key>)."""
            rs = rows()
            if not any(r["label"] == label for r in rs):
                for r in rs:
                    if r["kind"] == "submenu" and not r["open"]:
                        invoke("@contextmenu", "sub:" + r["key"])
                time.sleep(0.2)
                rs = rows()
            r = next((r for r in rs if r["label"] == label and r["kind"] == "item"), None)
            if r is None:
                return False
            invoke("@contextmenu", "item:%d" % r["ref"])
            return True

        check(wait_for(lambda: qget("@taskbar", "start", "visible") is True, 20), "the taskbar QML (with the guide's patch) loaded")
        check(wait_for(lambda: qget("@taskbar", "launcher:fakeapp", "tip") == "Fake App" or qget("@taskbar", "launcher:fakeapp.desktop", "tip") == "Fake App", 10),
              "quick launcher button shows the program from settings (data from Java -> QML)")
        lname = "launcher:fakeapp" if qget("@taskbar", "launcher:fakeapp", "tip") == "Fake App" else "launcher:fakeapp.desktop"
        invoke("@taskbar", lname)
        check(wait_for(lambda: os.path.exists(launched), 5), "clicking the launcher starts the program (QML -> host -> shell_qml_event -> Java)")
        check(wait_for(lambda: qget("@taskbar", "volume", "text") == "Vol 45%", 8), "volume widget shows the wpctl value", qget("@taskbar", "volume", "text"))
        invoke("@taskbar", "volume", "mute")
        check(wait_for(lambda: os.path.exists(tmp + "/wpctl.log") and "set-mute" in open(tmp + "/wpctl.log").read(), 5), "volume click runs the mute command")
        bat = qget("@taskbar", "battery", "visible")
        check(bat in (True, False), "battery widget exists (visible only when a battery is present: %s)" % bat)

        t = xterm(s, "menu-test")
        w = wait_for(lambda: s.win("menu-test"))
        check(w is not None, "a program window appears")
        c.send({"action": "wm_set_workspaces", "count": 3, "names": ["1", "2", "3"]})
        time.sleep(0.5)

        def row_of(title):
            for n in range(8):
                if qget("@taskbar", "task:%d" % n, "text") == title:
                    return n
            return None

        def open_menu():
            c.send({"action": "debug_task_menu", "row": row_of("menu-test")})
            return wait_for(lambda: popup()["open"], 4)

        check(open_menu(), "right click on the taskbar button opens the Java-built menu")
        labels = [r["label"] for r in rows()]
        check(labels == ["Minimize", "Maximize", "Move", "Resize", "Snap to side", "Always on top", "On all workspaces", "Move to workspace", "Close", "Force close"],
              "menu items for a normal program window", labels)
        popup_close = lambda: c.send({"action": "debug_popup", "close": True}) or c.expect("debug_popup")
        popup_close()

        # always on top (check mark)
        open_menu()
        check(pick("Always on top"), "choose Always on top")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("above") is True), "the window is now always on top (host state)")
        open_menu()
        above = next(r for r in rows() if r["label"] == "Always on top")
        check(above["check"] == "check" and above["checked"] is True, "the menu shows a check mark for it", above)
        pick("Always on top")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("above") is False), "choosing it again turns it off")

        # all workspaces
        open_menu(); pick("On all workspaces")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("workspace") == -1), "On all workspaces puts the window on every workspace")
        open_menu(); pick("On all workspaces")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("workspace") == 0), "and back to the current one")

        # keyboard move mode
        def geom():
            x = s.win("menu-test"); return (x["x"], x["y"], x["width"], x["height"])
        def key(k):
            s.x("xdotool", "key", k); time.sleep(0.35)
        x0, y0, w0, h0 = geom()
        open_menu(); pick("Move"); time.sleep(0.6)
        key("Right"); key("Right"); key("Right")
        check(wait_for(lambda: geom()[0] == x0 + 30), "Move mode: three Right presses move the window 30 px", (geom(), x0))
        key("shift+Down")
        check(wait_for(lambda: geom()[1] == y0 + 50), "Shift+arrow moves 50 px")
        key("Return"); time.sleep(0.3)
        xb = geom()
        key("Right")
        check(geom() == xb, "Return ended the mode: the arrow key no longer moves the window")
        open_menu(); pick("Move"); time.sleep(0.6)
        key("Left"); key("Up")
        key("Escape"); time.sleep(0.4)
        check(wait_for(lambda: geom() == xb), "Escape undoes the moves of the mode", (geom(), xb))

        # keyboard resize mode
        open_menu(); pick("Resize"); time.sleep(0.6)
        key("Right"); key("Right"); key("shift+Down")
        check(wait_for(lambda: geom()[2] > w0 and geom()[3] > h0), "Resize mode: arrows change the size (a terminal grows in whole character cells)", (geom(), w0, h0))
        key("Return")

        # snap and maximize and restore
        open_menu(); pick("Maximize")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("state") == "maximized"), "Maximize")
        open_menu()
        labels = [r["label"] for r in rows()]
        check(labels[0] == "Restore" and "Maximize" not in labels and next(r for r in rows() if r["label"] == "Move")["enabled"] is False,
              "a maximized window offers Restore; Move and Resize are greyed out", labels)
        pick("Restore")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("state") == "normal"), "Restore")
        open_menu(); pick("Minimize")
        check(wait_for(lambda: (s.win("menu-test") or {}).get("state") == "minimized"), "Minimize")
        c.send({"action": "wm_state", "xid": w["xid"], "state": "normal"})
        time.sleep(0.4)

        # title bar menu
        c.send({"action": "wm_activate", "xid": w["xid"]})
        time.sleep(0.3)
        invoke("@frame:menu-test", "titlebar-menu", "rightClick")
        check(wait_for(lambda: popup()["open"], 4) and "Force close" in [r["label"] for r in rows()], "right click on the title bar opens the same menu")
        popup_close()

        # force close with confirmation
        open_menu(); pick("Force close")
        dlg = wait_for(lambda: next((x for x in (lambda: (c.send({"action": "debug_state"}), c.expect("debug_state"))[1]["windows"])() if x["window_id"].startswith("dialog-")), None), 6)
        check(dlg is not None, "Force close asks for confirmation first")
        if dlg:
            cid, wid = dlg["client_id"], dlg["window_id"]
            c.send({"action": "debug_qml_invoke", "client_id": cid, "window_id": wid, "target_id": "ui", "object": "btn:no", "method": "click"})
            time.sleep(0.6)
            check(s.win("menu-test") is not None and t.poll() is None, "answering No leaves the program alone")
            open_menu(); pick("Force close")
            dlg = wait_for(lambda: next((x for x in (lambda: (c.send({"action": "debug_state"}), c.expect("debug_state"))[1]["windows"])() if x["window_id"].startswith("dialog-") and x["window_id"] != wid), None), 6)
            c.send({"action": "debug_qml_invoke", "client_id": dlg["client_id"], "window_id": dlg["window_id"], "target_id": "ui", "object": "btn:yes", "method": "click"})
            check(wait_for(lambda: s.win("menu-test") is None), "answering Yes removes the window")
            check(wait_for(lambda: t.poll() is not None, 5), "and ends the program")
    finally:
        if mod:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if os.environ.get("E2E_VERBOSE"): print("--- module stderr ---\n" + err[-3000:])
            bad = [l for l in err.splitlines() if "QML" in l or "Exception" in l]
            check(not bad, "the Java module printed no QML errors or exceptions", bad[:3])
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
