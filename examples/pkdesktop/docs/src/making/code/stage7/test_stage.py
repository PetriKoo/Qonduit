"""Stage 7: a session - the launcher starts everything, programs learn they run in Studio, helpers and autostart programs start."""
import os
import sys
import time
from harness import Desktop, Results, launcher_check, wait_for, write

R = Results()
check = R.check


def run(work):
    fake = {
        "pgrep": "exit 1",                                                    # "no such process is running": the helpers should be started
        "dunst": 'echo started >> "$0.ran"',
        "lxpolkit": 'echo started >> "$0.ran"',
        "xfce4-clipman": 'echo started >> "$0.ran"',
        "dbus-update-activation-environment": 'echo "$@" >> "$0.log"',
    }
    with Desktop(work, fake_bin=fake) as d:
        out = d.tmp + "/out"
        os.makedirs(out)
        script = d.tmp + "/auto.sh"
        write(script, f'#!/bin/sh\necho "$1 $XDG_CURRENT_DESKTOP" >> {out}/started.txt\n', 0o755)
        auto = d.home + "/.config/autostart/"
        write(auto + "plain.desktop", f"[Desktop Entry]\nType=Application\nName=Plain\nExec={script} plain\n")
        write(auto + "here.desktop", f"[Desktop Entry]\nType=Application\nName=Here\nExec={script} here\nOnlyShowIn=GNOME;Studio;\n")
        write(auto + "elsewhere.desktop", f"[Desktop Entry]\nType=Application\nName=Elsewhere\nExec={script} elsewhere\nOnlyShowIn=GNOME;\n")
        write(auto + "disabled.desktop", f"[Desktop Entry]\nType=Application\nName=Off\nExec={script} disabled\nHidden=true\n")
        write(auto + "missing.desktop", f"[Desktop Entry]\nType=Application\nName=Missing\nExec={script} missing\nTryExec=/nonexistent/program\n")
        d.start_module()
        started = out + "/started.txt"
        check(wait_for(lambda: os.path.exists(started) and len(open(started).read().split("\n")) >= 3, 20), "autostart programs start")
        lines = sorted(open(started).read().split("\n")[:-1])
        check(lines == ["here Studio", "plain Studio"], "only the entries meant for Studio start (OnlyShowIn, Hidden and TryExec are honoured)", lines)
        check("Studio" in " ".join(lines), "programs are started with XDG_CURRENT_DESKTOP=Studio")
        for name in ("dunst", "lxpolkit", "xfce4-clipman"):
            check(wait_for(lambda: os.path.exists(d.tmp + "/bin/" + name + ".ran"), 10), "the helper %s is started when no such process runs" % name)
        log = d.tmp + "/bin/dbus-update-activation-environment.log"
        check(wait_for(lambda: os.path.exists(log) and "XDG_CURRENT_DESKTOP" in open(log).read(), 10), "the environment is copied to D-Bus and systemd")
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 10), "the desktop itself is running as before")

        # the switch that turns autostart off
        os.remove(started)
        d.stop_module()
        d.env["STUDIO_AUTOSTART"] = "0"
        d.start_module()
        wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 20)
        time.sleep(3)
        check(not os.path.exists(started), "STUDIO_AUTOSTART=0 turns the autostart programs off")
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-500:])

    # the launcher: one command starts host and module
    visible, err = launcher_check(work)
    check(visible, "java ... pkdesktop.PKDesktop --studio starts the host and the module: the bar appears", err[-400:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
