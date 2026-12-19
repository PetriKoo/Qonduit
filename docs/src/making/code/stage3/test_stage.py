"""Stage 3: activities (named workspaces), the bar shows them, the keyboard drives them, and they are remembered."""
import os
import sys
from harness import Desktop, Results, wait_for, xterm

R = Results()
check = R.check


def run(work):
    with Desktop(work) as d:
        d.start_module()
        txt = lambda obj: d.qget("@taskbar", obj, "text")
        check(wait_for(lambda: txt("act:0") == "Work" and txt("act:1") == "Home" and txt("act:2") == "Play", 20), "the bar shows the three default activities", [txt("act:0"), txt("act:1"), txt("act:2")])
        check("= 3" in d.xprop_root("_NET_NUMBER_OF_DESKTOPS"), "the window manager has three workspaces: Java told it so")
        xterm(d.s, "t1")
        check(wait_for(lambda: d.wm_win("t1")), "a program window opens")
        check(wait_for(lambda: d.qget("@taskbar", "act:0", "count") == 1, 5), "the pill counts the windows of the activity", d.qget("@taskbar", "act:0", "count"))

        d.invoke("@taskbar", "act:1")
        check(wait_for(lambda: "= 1" in d.xprop_root("_NET_CURRENT_DESKTOP"), 5), "clicking a pill switches the workspace")
        check(wait_for(lambda: d.wm_win("t1") and d.wm_win("t1")["visible"] is False, 5), "the windows of the other activity are hidden")
        check(wait_for(lambda: d.qget("@taskbar", "act:1", "current") is True, 5), "the pill of the current activity is highlighted")
        check(wait_for(lambda: d.qget("@taskbar", "task:0", "text") is None, 5), "the bar lists no window buttons for an empty activity")

        xterm(d.s, "t2")
        check(wait_for(lambda: (d.wm_win("t2") or {}).get("workspace") == 1), "a new window joins the current activity")
        d.key("super+shift+1")
        check(wait_for(lambda: (d.wm_win("t2") or {}).get("workspace") == 0, 5), "Super+Shift+1 sends the active window to the first activity")
        d.key("super+3")
        check(wait_for(lambda: "= 2" in d.xprop_root("_NET_CURRENT_DESKTOP"), 5), "Super+3 switches to the third activity")
        d.key("super+Left")
        check(wait_for(lambda: "= 1" in d.xprop_root("_NET_CURRENT_DESKTOP"), 5), "Super+Left goes to the previous one")
        d.key("super+1")
        check(wait_for(lambda: "= 0" in d.xprop_root("_NET_CURRENT_DESKTOP"), 5), "Super+1 goes back to the first")
        d.s.c.send({"action": "wm_activate", "xid": d.wm_win("t1")["xid"]})
        d.key("super+f")
        check(wait_for(lambda: (d.wm_win("t1") or {}).get("state") == "maximized", 5), "Super+f maximizes the active window")
        d.key("super+f")
        check(wait_for(lambda: (d.wm_win("t1") or {}).get("state") == "normal", 5), "and restores it")

        # changing the set of activities
        d.invoke("@taskbar", "addact")
        check(d.answer_prompt("Music"), "the + button asks for a name (a question drawn by the host)")
        check(wait_for(lambda: txt("act:3") == "Music", 5), "the new activity appears in the bar")
        check("= 4" in d.xprop_root("_NET_NUMBER_OF_DESKTOPS"), "and in the window manager")
        d.invoke("@taskbar", "act:2", "rightClick")
        check(d.answer_prompt("Games"), "a right click on a pill asks for a new name")
        check(wait_for(lambda: txt("act:2") == "Games", 5), "the rename shows")
        d.invoke("@taskbar", "addact", "rightClick")
        check(wait_for(lambda: txt("act:3") is None, 5), "a right click on + removes the last activity when it is empty")

        # memory
        cfg = os.path.join(d.home, ".config", "studio", "activities.properties")
        check(wait_for(lambda: os.path.exists(cfg) and "names=Work;Home;Games" in open(cfg).read(), 5), "the activities are saved in a file")
        d.stop_module()
        d.start_module()
        check(wait_for(lambda: txt("act:2") == "Games", 20), "after a restart the renamed activity is still there")
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-500:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
