"""Stage 1: the loop works - the module connects, the theme is applied, the window described in Java is on the screen."""
import sys
from harness import Desktop, Results, wait_for

R = Results()
check = R.check


def run(work):
    with Desktop(work) as d:
        d.start_module()
        check(wait_for(lambda: d.window("Hello, Studio"), 20) is not None, "the window described in Java appears")
        check(wait_for(lambda: d.ui()["taskbar"]["start"] == "Studio", 10), "the host's Start button carries the text Java sent", d.ui()["taskbar"]["start"])
        check(d.ui()["wallpaper"] == "gradient", "the wallpaper is the gradient from the theme")
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l], "no exceptions and no host errors", d.errors[-400:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
