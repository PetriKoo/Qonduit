"""Stage 6: character - a theme that follows the activity, Studio's own window frames, and its own words."""
import sys
import time
from harness import Desktop, Results, wait_for, xterm

R = Results()
check = R.check


def run(work):
    with Desktop(work) as d:
        d.start_module()
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 20), "the desktop starts")

        def theme():
            d.c.send({"action": "debug_theme"})
            return d.c.expect("debug_theme", 2)

        t0 = wait_for(lambda: theme(), 5)
        check(t0 is not None, "the host reports its theme")
        acc0 = str(t0)
        d.invoke("@taskbar", "act:1")
        check(wait_for(lambda: str(theme()) != acc0, 6), "switching activity changes the theme: the whole desktop follows the activity's color")
        check(d.qget("@taskbar", "act:1", "current") is True, "and the bar shows the new activity")
        d.invoke("@taskbar", "act:0")
        check(wait_for(lambda: str(theme()) == acc0, 6), "going back restores the first colors")

        check(d.ui()["taskbar"]["start"] == "Studio", "the host's own words come from Java")

        # frames
        xterm(d.s, "framed")
        check(wait_for(lambda: d.wm_win("framed")), "a program window opens")
        check(wait_for(lambda: d.qget("@frame:framed", "title", "text") == "framed", 8), "its title bar is Studio's own QML (it shows the title)")
        d.c.send({"action": "debug_qml_invoke", "window_id": "@frame:framed", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (d.wm_win("framed") or {}).get("state") == "maximized", 5), "its maximize button works")
        d.c.send({"action": "debug_qml_invoke", "window_id": "@frame:framed", "object": "btn:maximize", "method": "click"})
        check(wait_for(lambda: (d.wm_win("framed") or {}).get("state") == "normal", 5), "and restores")
        d.c.send({"action": "debug_qml_invoke", "window_id": "@frame:framed", "object": "btn:close", "method": "click"})
        check(wait_for(lambda: d.wm_win("framed") is None, 6), "its close button closes the program")
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-500:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
