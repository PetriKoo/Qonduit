"""Stage 5: cards on the desktop - pinned programs and notes, one set per activity, remembered, movable, deletable."""
import os
import sys
import time
from harness import Desktop, Results, wait_for

R = Results()
check = R.check


def run(work):
    with Desktop(work) as d:
        marker = d.tmp + "/launched.txt"
        d.app("fake.desktop", "Fake Terminal", d.tmp + "/launch.sh")
        with open(d.tmp + "/launch.sh", "w") as f:
            f.write(f"#!/bin/sh\necho started >> {marker}\n")
        os.chmod(d.tmp + "/launch.sh", 0o755)
        d.start_module()
        check(wait_for(lambda: d.qget("@taskbar", "brand", "visible") is True, 20), "the bar from stage 3 is there")

        def scene():
            d.c.send({"action": "debug_scene"})
            return d.c.expect("debug_scene", 2)["items"]

        def card(name):
            return next((i for i in scene() if i["name"] == name and i["client_id"] != 1), None)

        def module_id():
            it = next((i for i in scene() if i["client_id"] != 1), None)
            return it["client_id"] if it else None

        def pal(obj, method="click"):
            w = d.by_id("palette")
            d.c.send({"action": "debug_qml_invoke", "client_id": w["client_id"], "window_id": "palette", "target_id": "ui", "object": obj, "method": method})

        def typ(text):
            w = d.by_id("palette")
            d.c.send({"action": "debug_qml_type", "client_id": w["client_id"], "window_id": "palette", "target_id": "ui", "object": "query", "text": text, "replace": True})

        # pin a program from the palette
        d.invoke("@taskbar", "brand")
        check(wait_for(lambda: d.by_id("palette"), 5) is not None, "the palette opens")
        time.sleep(0.8)
        typ("fak")
        time.sleep(1)
        pal("pin:0")
        check(wait_for(lambda: card("Fake Terminal"), 5) is not None, "the pin button puts a card on the desktop")
        d.c.send({"action": "debug_qml_key", "client_id": d.by_id("palette")["client_id"], "window_id": "palette", "target_id": "ui", "object": "query", "key": "escape"})
        cid = module_id()
        check(card("Fake Terminal")["type"] == "pin", "it is a card of the type pin")
        d.c.send({"action": "debug_open", "client_id": cid, "item_id": card("Fake Terminal")["item_id"]})
        check(wait_for(lambda: os.path.exists(marker), 5), "opening a pin starts the program")

        # notes belong to an activity
        d.c.send({"action": "debug_request_create", "client_id": cid, "parent_id": "desktop", "type": "note", "name": "Buy milk", "x": 40, "y": 60})
        check(wait_for(lambda: card("Buy milk"), 5) is not None, "creating a note puts it on the desktop")
        d.invoke("@taskbar", "act:1")
        check(wait_for(lambda: card("Buy milk") is None and card("Fake Terminal") is None, 6), "another activity has an empty desktop")
        d.c.send({"action": "debug_request_create", "client_id": cid, "parent_id": "desktop", "type": "note", "name": "Play chess", "x": 100, "y": 100})
        check(wait_for(lambda: card("Play chess"), 5) is not None, "a note made there belongs there")
        d.invoke("@taskbar", "act:0")
        check(wait_for(lambda: card("Buy milk") and card("Fake Terminal") and card("Play chess") is None, 6), "going back shows the first activity's cards again")

        # rename, move, delete
        c1 = card("Buy milk")
        d.c.send({"action": "debug_rename", "client_id": cid, "item_id": c1["item_id"], "name": "Buy oat milk"})
        check(wait_for(lambda: card("Buy oat milk"), 5) is not None, "renaming a card works (Java accepted the request)")
        d.c.send({"action": "debug_drop", "client_id": cid, "item_id": card("Buy oat milk")["item_id"], "target_id": "desktop", "x": 300, "y": 200})
        check(wait_for(lambda: (card("Buy oat milk") or {}).get("x") == 300, 5), "dropping a card on the desktop moves it", card("Buy oat milk"))
        d.c.send({"action": "debug_request_delete", "client_id": cid, "item_id": card("Buy oat milk")["item_id"]})
        check(d.answer_box("no"), "deleting asks first")
        time.sleep(0.5)
        check(card("Buy oat milk") is not None, "No keeps the card")
        d.c.send({"action": "debug_request_delete", "client_id": cid, "item_id": card("Buy oat milk")["item_id"]})
        check(d.answer_box("yes"), "asked again")
        check(wait_for(lambda: card("Buy oat milk") is None, 5), "Yes deletes it")

        # memory
        cfg = os.path.join(d.home, ".config", "studio", "cards.properties")
        check(os.path.exists(cfg) and "Play chess" in open(cfg).read() and "Fake Terminal" in open(cfg).read(), "cards are saved in a file")
        d.stop_module()
        d.start_module()
        check(wait_for(lambda: card("Fake Terminal"), 20) is not None, "after a restart the pinned program is back")
    check(not [l for l in d.errors.splitlines() if "Exception" in l or "host:" in l or "QML error" in l], "no exceptions, host errors or QML errors", d.errors[-500:])
    return R.summary()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
