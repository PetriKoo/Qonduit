#!/usr/bin/env python3
"""The host's message_box and prompt commands as the module's QML (target dialog; spec/qml/dialog.qml): the title, the text, the buttons from the language pack, the answer comes
as a message_box_result / prompt_result event, Esc and Enter, the text prompt, the test commands and when the connection is lost the windows close. Runs the host without a display.

Usage (from the project's root):  python3 host/tests/test_hostdialog.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@dialog", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m and "value" in m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def invoke(c, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": "@dialog", "object": obj, "method": method})


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.iconpane = False
        c.hello("hostdialogs")
        with open(os.path.join(SPEC, "qml", "dialog.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "dialog", "source": f.read()})
        check(c.expect("error", 0.5) is None, "dialog.qml is accepted")

        # --- the message box ---
        c.send({"action": "message_box", "message_id": "m1", "title": "Confirm", "text": "Delete the file?\nThis cannot be undone.", "kind": "question", "buttons": ["yes", "no"]})
        check(wait(lambda: qget(c, "title", "text") == "Confirm"), "the message box is QML and shows the title")
        check(qget(c, "message", "text") == "Delete the file?\nThis cannot be undone.", "the text")
        check(qget(c, "btn:yes", "text") == "Yes" and qget(c, "btn:no", "text") == "No", "the buttons' texts from the language pack")
        check(qget(c, "btn:cancel", "text") is None, "only the requested buttons")
        invoke(c, "btn:no")
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m1" and e["button"] == "no", "a button sends message_box_result", e)

        c.send({"action": "message_box", "message_id": "m2", "title": "Info", "text": "Done.", "kind": "info"})
        wait(lambda: qget(c, "btn:ok", "text") == "OK")
        c.send({"action": "debug_qml_key", "window_id": "@dialog", "object": "", "key": "return"})
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m2" and e["button"] == "ok", "Enter chooses the default button (ok)", e)

        c.send({"action": "message_box", "message_id": "m3", "title": "K", "text": "Question", "kind": "question", "buttons": ["yes", "no", "cancel"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Yes")
        c.send({"action": "debug_qml_key", "window_id": "@dialog", "object": "", "key": "escape"})
        e = c.expect("message_box_result", 2)
        check(e and e["message_id"] == "m3" and e["button"] == "cancel", "Esc = cancel", e)

        # the test command answers to the QML window
        c.send({"action": "message_box", "message_id": "m4", "title": "K", "text": "Question", "buttons": ["yes", "no"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Yes")
        c.send({"action": "debug_answer_box", "button": "yes"})
        e = c.expect("message_box_result", 2)
        check(e and e["button"] == "yes", "debug_answer_box answers to the QML window", e)

        # --- the text prompt ---
        c.send({"action": "prompt", "prompt_id": "p1", "title": "Name", "text": "Enter a name:", "default": "default"})
        check(wait(lambda: qget(c, "input", "text") == "default"), "the prompt shows the default value")
        c.send({"action": "debug_qml_type", "window_id": "@dialog", "object": "input", "text": "new name"})
        wait(lambda: qget(c, "input", "text") == "new name")
        invoke(c, "btn:ok")
        e = c.expect("prompt_result", 2)
        check(e and e["prompt_id"] == "p1" and e["value"] == "new name", "OK sends the typed text", e)
        c.send({"action": "prompt", "prompt_id": "p2", "title": "Name", "text": "Enter a name:", "default": ""})
        wait(lambda: qget(c, "input", "text") == "")
        invoke(c, "btn:cancel")
        e = c.expect("prompt_result", 2)
        check(e and e["prompt_id"] == "p2" and e["value"] is None, "Cancel sends null", e)
        c.send({"action": "prompt", "prompt_id": "p3", "title": "Name", "text": "Enter a name:", "default": "x"})
        wait(lambda: qget(c, "input", "text") == "x")
        c.send({"action": "debug_answer_prompt", "value": "from the test"})
        e = c.expect("prompt_result", 2)
        check(e and e["value"] == "from the test", "debug_answer_prompt answers to the QML prompt", e)

        # --- when the connection is lost an open window closes ---
        c.send({"action": "message_box", "message_id": "m5", "title": "K", "text": "Waiting", "buttons": ["yes", "no"]})
        wait(lambda: qget(c, "btn:yes", "text") == "Yes")
        c.sock.close()
        time.sleep(0.6)
        d = Client(sock)
        d.iconpane = False
        d.hello("second")
        d.send({"action": "debug_qml", "window_id": "@dialog", "object": "", "property": "width"})
        e = d.expect("error", 1)
        check(e and e["code"] == "not_found", "when the module ends its windows close")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
