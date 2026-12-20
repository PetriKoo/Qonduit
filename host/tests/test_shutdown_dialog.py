#!/usr/bin/env python3
"""The shutdown confirmation (QML, spec/qml/shutdown.qml): opening on request and from the Start menu, texts from the language pack, default No, Esc, Enter,
Yes shuts down (the shutdown event), No keeps running, a change of the theme and texts shows. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_shutdown_dialog.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def dialog(c, answer=""):
    c.send({"action": "debug_shutdown_dialog", "answer": answer})
    return c.expect("debug_shutdown_dialog", 3)


def wait_open(c, want=True, timeout=5):
    end = time.time() + timeout
    st = None
    while time.time() < end:
        st = dialog(c)
        if st and st["open"] == want:
            return st
        time.sleep(0.1)
    return st


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("sammutus")
        with open(os.path.join(SPEC, "qml", "shutdown.qml"), encoding="utf-8") as f:
            qml = f.read()
        c.send({"action": "set_shell_qml", "target": "shutdown", "data": {"x": 1}})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "data without QML is rejected")
        c.send({"action": "set_shell_qml", "target": "shutdown", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "a forbidden import is rejected")
        c.send({"action": "set_shell_qml", "target": "shutdown", "source": qml})
        check(c.expect("error", 0.5) is None, "shutdown.qml sent by the module is accepted")
        check(dialog(c)["open"] is False, "no confirmation at first")

        # --- opening on the module's request ---
        c.send({"action": "request_shutdown", "confirm": True})
        st = wait_open(c)
        check(st["open"] and st["title"] == "Shut down" and st["question"] == "Shut down Qonduit?" and st["buttons"] == ["Yes", "No"],
              "the confirmation shows the language pack's texts", st)
        check(st["default_focus"] is True, "the focus starts at the safe choice (No)", st)
        c.send({"action": "request_shutdown", "confirm": True})   # a second request does not open a second one
        time.sleep(0.3)

        # --- No, Esc and Enter keep running ---
        dialog(c, "no")
        check(wait_open(c, False)["open"] is False, "No closes the confirmation")
        check(c.expect("shutdown", 0.5) is None, "No does not shut down")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "escape")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "Esc cancels (No)")
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "enter")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "Enter confirms the default, i.e. No, does not shut down")

        # --- the Start menu's Shut down action (action: shutdown) opens the same confirmation ---
        c.send({"action": "set_start_menu", "items": [{"type": "item", "id": "off", "label": "Shut down", "action": "shutdown"}]})
        c.send({"action": "debug_start_click", "id": "off"})
        st = wait_open(c)
        check(st["open"] and st["title"] == "Shut down", "the Start menu's Shut down opens the confirmation", st)
        dialog(c, "no")
        check(wait_open(c, False)["open"] is False and c.expect("shutdown", 0.5) is None, "a confirmation opened from the menu: No keeps running")
        c.send({"action": "set_start_menu", "items": []})

        # --- the texts and the theme change ---
        c.send({"action": "set_strings", "strings": {"shutdown.title": "Power off", "shutdown.question": "Turn Qonduit off now?", "button.yes": "Do it", "button.no": "Keep"}})
        c.send({"action": "request_shutdown", "confirm": True})
        st = wait_open(c)
        check(st["title"] == "Power off" and st["question"] == "Turn Qonduit off now?" and st["buttons"] == ["Do it", "Keep"], "the module's language pack shows in the confirmation", st)
        dialog(c, "no")
        wait_open(c, False)

        # --- Yes shuts down: the module gets the shutdown event ---
        c.send({"action": "request_shutdown", "confirm": True})
        wait_open(c)
        dialog(c, "yes")
        e = c.expect("shutdown", 5)
        check(e is not None, "Yes: the module gets the shutdown event")
    return R.summary()


sys.exit(main())
