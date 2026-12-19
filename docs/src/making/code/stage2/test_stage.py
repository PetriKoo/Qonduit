"""Stage 2: the bar is Studio's own QML: it lists the windows, shows a clock, and its launcher button reaches Java."""
import re
import sys
from harness import Desktop, Results, wait_for

R = Results()
check = R.check


def run(work):
    with Desktop(work) as d:
        d.start_module()
        check(wait_for(lambda: d.window("Hello, Studio"), 20) is not None, "the stage 1 window still appears")
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 10), "the bar is our QML (it has the launcher button)")
        check(wait_for(lambda: re.fullmatch(r"\d\d:\d\d +\w{3} \d+ \w{3}", d.qget("@taskbar", "clock", "text") or ""), 5), "the clock is written with the formats Java sent", d.qget("@taskbar", "clock", "text"))
        check(wait_for(lambda: d.qget("@taskbar", "task:0", "text") == "Hello, Studio", 5), "every window has a button (the list comes from the host)")
        d.invoke("@taskbar", "brand")
        d.c.send({"action": "create_window", "window_id": "extra", "title": "Second", "width": 200, "height": 100, "layout": "vbox", "components": []})
        check(wait_for(lambda: d.qget("@taskbar", "task:1", "text") == "Second", 5), "a new window gets a button")
    check("palette requested" in d.errors, "clicking the launcher button reached Java as a shell_qml_event", d.errors[-300:])
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-400:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
