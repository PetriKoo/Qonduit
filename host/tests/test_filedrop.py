#!/usr/bin/env python3
"""Dropping files from a file manager on an icon (protocol.md chapter 7.11): accepts_files, local files,
item_files_dropped. The drop is simulated with Qt's drop events (debug_drop_files). Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_filedrop.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


LAST = []   # item_files_dropped events that arrived during the drop (they come before the debug_file_drop answer)


def drop(c, item, files, **kw):
    LAST.clear()
    c.send(dict({"action": "debug_drop_files", "item_id": item, "files": files}, **kw))
    while True:
        m = c.recv()
        if m is None:
            return None
        if m["event"] == "item_files_dropped":
            LAST.append(m)
        elif m["event"] == "debug_file_drop":
            return m["accepted"]


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("files")
        c.send({"action": "define_type", "type": "pictured", "accepts_files": True})
        c.send({"action": "define_type", "type": "plain"})
        c.send({"action": "item_add", "item_id": "k", "type": "pictured", "name": "Pictured", "x": 20, "y": 20})
        c.send({"action": "item_add", "item_id": "t", "type": "plain", "name": "Plain", "x": 140, "y": 20})
        time.sleep(0.3)

        # --- an accepting type ---
        check(drop(c, "k", ["/tmp/picture.png", "/home/x/another picture.jpg"]) is True, "an accepts_files type's icon accepts the files")
        e = LAST[0] if LAST else None
        check(e and e["item_id"] == "k" and e["files"] == ["/tmp/picture.png", "/home/x/another picture.jpg"], "item_files_dropped: the object and the file paths in order", e)

        # --- others ---
        check(drop(c, "t", ["/tmp/picture.png"]) is False, "a type without accepts_files does not accept")
        check(LAST == [], "and sends no event")
        check(drop(c, "k", [], remote=True) is False and LAST == [], "a non-local address is rejected")
        check(drop(c, "k", ["/tmp/a.png"], remote=True) is True, "local + non-local: accepted")
        e = LAST[0] if LAST else None
        check(e and e["files"] == ["/tmp/a.png"], "only the local files are passed on", e)
        check(drop(c, "k", ["/tmp/f%d.png" % i for i in range(150)]) is True, "many files")
        e = LAST[0] if LAST else None
        check(e and len(e["files"]) == 100, "at most 100 files at a time", len(e["files"]) if e else None)
        c.send({"action": "debug_drop_files", "item_id": "missing", "files": ["/tmp/a.png"]})
        check(c.expect("error")["code"] == "not_found", "unknown object: not_found")
        c.send({"action": "debug_selection", "container_id": "desktop"})
        check(c.expect("debug_selection")["selected"] == ["k"], "the drop target becomes selected")

        # --- when the module ends no events go to others ---
        b = Client(sock_path)
        b.hello("second")
        drop(c, "k", ["/tmp/z.png"])
        check(b.expect("item_files_dropped", 0.4) is None, "the event goes only to the object's owner")
    return R.summary()


sys.exit(main())
