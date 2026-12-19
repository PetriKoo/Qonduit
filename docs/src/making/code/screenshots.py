#!/usr/bin/env python3
"""Takes the screenshots of the 'make a desktop' guide (docs/src/making/img/*.png) from the real stages.

It uses the persistent Xephyr display :77 that the test suites share (it is started when missing and never closed), builds each stage,
runs it with a temporary home like the stage tests do, drives it into the situation the chapter describes and captures the display.

Usage (from the project root, after `ant jar` and `ant build-host`):
    QONDUIT_BIN=$PWD/qonduit/host/build/qonduit-host python3 docs/src/making/code/screenshots.py [stage ...]
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
import check_making  # noqa: E402
from harness import Desktop, wait_for, xterm  # noqa: E402
from PIL import Image  # noqa: E402

OUT = os.path.abspath(os.path.join(HERE, "..", "img"))
FAKE = {"firefox": "Firefox", "files": "Files", "terminal": "Terminal", "calendar": "Calendar", "music": "Music Player"}


def shot(d, name, width=1000):
    """Captures the whole Xephyr display (the host and every program in it), scaled to `width` pixels."""
    time.sleep(1.2)
    os.makedirs(OUT, exist_ok=True)
    raw = os.path.join(d.tmp, name + ".png")
    subprocess.run(["import", "-display", d.s.display, "-window", "root", raw], check=True)
    im = Image.open(raw).convert("RGB")
    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(os.path.join(OUT, name + ".png"), optimize=True)
    print("saved", name)


def apps(d):
    for f, n in FAKE.items():
        d.app(f + ".desktop", n, "/bin/true")


def ready(d):
    return wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 25)


def module_id(d):
    d.c.send({"action": "debug_scene"})
    items = [i for i in d.c.expect("debug_scene", 2)["items"] if i["client_id"] != 1]
    return items[0]["client_id"] if items else None


def pal(d, obj, method="click"):
    w = d.by_id("palette")
    d.c.send({"action": "debug_qml_invoke", "client_id": w["client_id"], "window_id": "palette", "target_id": "ui", "object": obj, "method": method})


def typ(d, text):
    w = d.by_id("palette")
    d.c.send({"action": "debug_qml_type", "client_id": w["client_id"], "window_id": "palette", "target_id": "ui", "object": "query", "text": text, "replace": True})


def open_palette(d):
    wait_for(lambda: d.by_id("palette") is None, 5)
    d.key("super+space")
    wait_for(lambda: d.by_id("palette"), 5)
    time.sleep(1.2)


def stage1(work):
    with Desktop(work) as d:
        d.start_module()
        wait_for(lambda: d.window("Hello, Studio"), 25)
        shot(d, "stage1-hello")


def stage2(work):
    with Desktop(work) as d:
        d.start_module()
        ready(d)
        xterm(d.s, "notes.txt")
        xterm(d.s, "build log")
        wait_for(lambda: d.wm_win("build log"), 8)
        shot(d, "stage2-bar")


def stage3(work):
    with Desktop(work) as d:
        d.start_module()
        ready(d)
        xterm(d.s, "report.md")
        xterm(d.s, "spreadsheet")
        wait_for(lambda: d.wm_win("spreadsheet"), 8)
        shot(d, "stage3-work")
        d.invoke("@taskbar", "act:1")
        time.sleep(1)
        xterm(d.s, "photos")
        wait_for(lambda: d.wm_win("photos"), 8)
        shot(d, "stage3-home")


def stage4(work):
    with Desktop(work) as d:
        apps(d)
        d.start_module()
        ready(d)
        xterm(d.s, "report.md")
        wait_for(lambda: d.wm_win("report.md"), 8)
        d.invoke("@taskbar", "act:1")
        time.sleep(1)
        open_palette(d)
        shot(d, "stage4-palette-empty")
        typ(d, "f")
        time.sleep(1.2)
        shot(d, "stage4-palette-search")
        typ(d, "rep")
        time.sleep(1.2)
        shot(d, "stage4-palette-window")


def stage5(work):
    with Desktop(work) as d:
        apps(d)
        d.start_module()
        ready(d)
        open_palette(d)
        typ(d, "fire")
        time.sleep(1.2)
        pal(d, "pin:0")
        typ(d, "music")
        time.sleep(1.2)
        pal(d, "pin:0")
        d.c.send({"action": "debug_qml_key", "client_id": d.by_id("palette")["client_id"], "window_id": "palette", "target_id": "ui", "object": "query", "key": "escape"})
        time.sleep(1)
        cid = module_id(d)
        for i, (text, x, y) in enumerate((("Call Anna", 60, 400), ("Send the invoice", 200, 400), ("Buy oat milk", 340, 400))):
            d.c.send({"action": "debug_request_create", "client_id": cid, "parent_id": "desktop", "type": "note", "name": text, "x": x, "y": y})
        time.sleep(1)
        shot(d, "stage5-cards-work")
        d.invoke("@taskbar", "act:1")
        time.sleep(1)
        d.c.send({"action": "debug_request_create", "client_id": cid, "parent_id": "desktop", "type": "note", "name": "Game night: Friday", "x": 60, "y": 400})
        shot(d, "stage5-cards-home")


def stage6(work):
    with Desktop(work) as d:
        apps(d)
        d.start_module()
        ready(d)
        xterm(d.s, "report.md")
        xterm(d.s, "spreadsheet")
        wait_for(lambda: d.wm_win("spreadsheet"), 8)
        open_palette(d)
        d.c.send({"action": "debug_qml_key", "client_id": d.by_id("palette")["client_id"], "window_id": "palette", "target_id": "ui", "object": "query", "key": "escape"})
        time.sleep(1)
        cid = module_id(d)
        d.c.send({"action": "debug_request_create", "client_id": cid, "parent_id": "desktop", "type": "note", "name": "Call Anna", "x": 60, "y": 520})
        shot(d, "stage6-work")
        d.invoke("@taskbar", "act:1")
        time.sleep(1)
        xterm(d.s, "photos")
        wait_for(lambda: d.wm_win("photos"), 8)
        shot(d, "stage6-home")
        d.invoke("@taskbar", "act:2")
        time.sleep(1)
        xterm(d.s, "chess")
        wait_for(lambda: d.wm_win("chess"), 8)
        shot(d, "stage6-play")


STAGES = {1: stage1, 2: stage2, 3: stage3, 4: stage4, 5: stage5, 6: stage6}


def main():
    wanted = [int(a) for a in sys.argv[1:]] or sorted(STAGES)
    tmp = tempfile.mkdtemp(prefix="pkshots")
    try:
        for n in wanted:
            print("stage", n)
            STAGES[n](check_making.build(n, tmp))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
