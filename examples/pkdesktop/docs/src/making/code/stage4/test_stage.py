"""Stage 4: the palette finds windows, programs and commands, and does the selected one."""
import os
import sys
import time
from harness import Desktop, Results, wait_for, xterm

R = Results()
check = R.check


def run(work):
    with Desktop(work, fake_bin={"loginctl": 'echo "$@" >> "$0.log"', "systemctl": 'echo "$@" >> "$0.log"'}) as d:
        marker = d.tmp + "/launched.txt"
        d.app("fake.desktop", "Fake Terminal", d.tmp + "/launch.sh")
        d.app("other.desktop", "Other Tool", "/bin/true")
        d.app("hidden.desktop", "Hidden One", "/bin/true", "NoDisplay=true\n")
        with open(d.tmp + "/launch.sh", "w") as f:
            f.write(f"#!/bin/sh\necho started >> {marker}\n")
        os.chmod(d.tmp + "/launch.sh", 0o755)
        d.start_module()
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 20), "the stage 3 bar is there")

        def cid():
            w = d.by_id("palette")
            return w["client_id"] if w else None

        def res(i, prop="text"):
            d.c.send({"action": "debug_qml", "client_id": cid(), "window_id": "palette", "target_id": "ui", "object": "result:%d" % i, "property": prop})
            m = d.c.expect("debug_qml", 1.5)
            return m["value"] if m else None

        def typ(text):
            d.c.send({"action": "debug_qml_type", "client_id": cid(), "window_id": "palette", "target_id": "ui", "object": "query", "text": text, "replace": True})

        def key(k):
            d.c.send({"action": "debug_qml_key", "client_id": cid(), "window_id": "palette", "target_id": "ui", "object": "query", "key": k})

        def open_palette():
            wait_for(lambda: d.by_id("palette") is None, 5)           # the previous one must be gone (the id can only exist once)
            d.key("super+space")
            w = wait_for(lambda: d.by_id("palette"), 5)
            wait_for(lambda: res(0) is not None, 5)                   # the first list (windows and commands) has arrived: the box is ready for typing
            return w

        # open and close
        d.invoke("@taskbar", "brand")
        check(wait_for(lambda: d.by_id("palette"), 5) is not None, "the launcher button opens the palette (a full-screen view)")
        key("escape")
        check(wait_for(lambda: d.by_id("palette") is None, 5), "Escape closes it")
        check(open_palette() is not None, "Super+Space opens it too")

        # programs
        typ("fak")
        check(wait_for(lambda: res(0) == "Fake Terminal", 5), "typing finds a program by its name", res(0))
        check(res(0, "kind") == "app", "the result is marked as a program")
        typ("ot")
        check(wait_for(lambda: res(0) == "Other Tool", 5), "a word prefix matches too")
        typ("hid")
        time.sleep(0.5)
        check(res(0) is None or res(0) != "Hidden One", "programs with NoDisplay=true are not offered")
        typ("fkt")
        check(wait_for(lambda: res(0) == "Fake Terminal", 5), "letters in order match as a last resort (fkt -> Fake Terminal)")
        typ("fak")
        wait_for(lambda: res(0) == "Fake Terminal", 5)
        key("return")
        check(wait_for(lambda: os.path.exists(marker), 5), "Enter starts the program")
        check(wait_for(lambda: d.by_id("palette") is None, 5), "and closes the palette")

        # windows
        xterm(d.s, "alpha")
        check(wait_for(lambda: d.wm_win("alpha")), "a program window opens in the first activity")
        d.invoke("@taskbar", "act:1")
        check(wait_for(lambda: (d.wm_win("alpha") or {}).get("visible") is False, 5), "it is hidden after switching to another activity")
        open_palette()
        typ("alp")
        check(wait_for(lambda: res(0) == "alpha" and res(0, "kind") == "window", 5), "the palette lists the window, wherever it lives")
        key("return")
        check(wait_for(lambda: "= 0" in d.xprop_root("_NET_CURRENT_DESKTOP") and (d.wm_win("alpha") or {}).get("visible") is True, 6),
              "choosing it switches to its activity and shows it")

        # commands
        open_palette()
        typ("lock")
        check(wait_for(lambda: res(0) == "Lock screen" and res(0, "kind") == "command", 5), "commands are found by name", [res(i) for i in range(4)])
        key("return")
        log = d.tmp + "/bin/loginctl.log"
        check(wait_for(lambda: os.path.exists(log) and "lock-session" in open(log).read(), 5), "the command runs (loginctl lock-session)")

        # pin button -> stage 5
        open_palette()
        typ("fak")
        wait_for(lambda: res(0) == "Fake Terminal", 5)
        d.c.send({"action": "debug_qml_invoke", "client_id": cid(), "window_id": "palette", "target_id": "ui", "object": "pin:0", "method": "click"})
        key("escape")
    check("pin requested: Fake Terminal" in d.errors, "the pin button reaches Java", d.errors[-300:])
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-500:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
