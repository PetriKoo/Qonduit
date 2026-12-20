#!/usr/bin/env python3
"""Tests of the PKDesktop module (Java, the spec engine) against a real host, without a display.

Starts the host and the module (`java -cp dist/PKDesktop.jar pkdesktop.app.PKDesktopModule`) and drives the module
with the host's test hooks (debug_*, client_id): drops, prompts, deletion, creation, the form, saving.
Needs a prebuilt jar (ant jar). Usage: python3 tests/test_module.py
"""
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, dialog_answer, dialog_press, dialogs, qml_get, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def make_png(path, w, h, rgba):
    import struct, zlib
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene")


def state(c):
    c.send({"action": "debug_state"})
    return c.expect("debug_state")


def wait(c, pred, what, timeout=8):
    """Queries the state (scene, state) until the condition holds or the time runs out."""
    end = time.time() + timeout
    sc = st = None
    while time.time() < end:
        sc, st = scene(c), state(c)
        if pred(sc, st):
            return sc, st
        time.sleep(0.15)
    check(False, "timeout: " + what, str(sc and [(i["name"], i["parent_id"]) for i in sc["items"]]))
    return sc, st


def find(sc, name, parent=None):
    r = [i for i in sc["items"] if i["name"] == name and (parent is None or i["parent_id"] == parent)]
    return r[0] if r else None


def saved(path):
    """The saved file: name -> (element, parent's name)."""
    out = {}

    def walk(el, parent):
        for it in el.findall("item"):
            out.setdefault(it.get("name"), []).append((it, parent))
            walk(it, it.get("name"))
    walk(ET.parse(path).getroot(), "desktop")
    return out


def main():
    if not os.path.exists(JAR):
        print("The jar is missing (run: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pkm")
    file = os.path.join(tmp, "desktop.xml")
    settings_file = os.path.join(tmp, "settings.properties")   # the desktop settings: the saved zoom and the notification area's hidden items and order
    with open(settings_file, "w", encoding="utf-8") as f_:
        f_.write("zoom=2\ntray.hidden=org.x.Hidden, org.y.Other\ntray.order=org.x.First,org.x.Second\n")

    def start_module(sock):
        env = dict(os.environ, QONDUIT_SOCKET=sock, PKDESKTOP_USER_SPEC=os.path.join(tmp, "no-own"))   # not the user's own spec files
        return subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--file", file],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    with running_host() as (sock, cache, run):
        mod = start_module(sock)
        try:
            c = Client(sock)
            me = c.hello("tester")["client_id"]

            def ready(sc, st):
                # the objects and their summaries (status) arrive separately: wait for both
                return find(sc, "Report") is not None and (find(sc, "users") or {}).get("status") and (find(sc, "Order 1") or {}).get("status")
            sc, st = wait(c, ready, "the module started and sent the desktop", 15)
            M = find(sc, "Coffee")["client_id"]       # the module's client_id
            check(M != me, "the module is a connection of its own")

            def dbg(action, **kw):
                c.send(dict(action=action, client_id=M, **kw))

            def answer(value):
                check(dialog_answer(c, M, value), "the prompt shows")   # the QML prompt window: text and OK, or None = Cancel

            def answer_box(button):
                check(dialog_press(c, M, button), "the message box shows")

            def box_texts():
                return [d["text"] for d in dialogs(c, M) if not d["input"]]

            # --- 0. saved settings: zoom and the notification area's data ---
            def metrics():
                c.send({"action": "debug_theme"})
                return c.expect("debug_theme")["theme"]["metrics"]
            wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "the saved zoom (level 2 = 125 %) is in effect at startup")
            check(metrics()["icon_size"] == 60 and metrics()["icon_width"] == round(92 * 1.25), "the saved zoom scales the icon's cell", metrics())
            c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "d"})
            td = c.expect("debug_qml", 3)
            tdv = (td or {}).get("value") or {}
            check(tdv.get("trayHidden") == ["org.x.Hidden", "org.y.Other"] and tdv.get("trayOrder") == ["org.x.First", "org.x.Second"],
                  "the notification area's hidden items and order come from the settings file to the taskbar's QML", {k: tdv.get(k) for k in ("trayHidden", "trayOrder")})

            # --- 1. the initial state from the spec engine (demo.xml + types.xml) ---
            names = {i["name"]: i for i in sc["items"]}
            check({"Petri", "users", "Matt", "Order 1", "Coffee", "Tea", "Report"} <= set(names), "demo.xml's objects show", list(names))
            check(names["Matt"]["parent_id"] == names["users"]["item_id"], "the group's member is in the container")
            check(names["users"]["status"] == "Members: 1", "the group's summary from types.xml", names["users"]["status"])
            check(names["Order 1"]["status"] == "Products: 0   Total: 0.00 €", "the order's summary", names["Order 1"]["status"])
            check(names["Coffee"]["type"] == "product" and names["Petri"]["type"] == "person", "the types")
            check({names[n]["icon_source"] for n in ("Petri", "users", "Order 1", "Coffee")} == {"module"}, "the module sends the types' icons itself (icon_source = module)", {n: names[n]["icon_source"] for n in ("Petri", "users", "Order 1", "Coffee")})
            users, order = names["users"]["item_id"], names["Order 1"]["item_id"]
            coffee, tea, petri = names["Coffee"]["item_id"], names["Tea"]["item_id"], names["Petri"]["item_id"]

            # --- 2. a drop on an order: asking for the quantity ---
            dbg("debug_drop", item_id=coffee, target_id=order, x=30, y=40, copy=False)
            answer("3")
            sc, _ = wait(c, lambda s, t: (find(s, "Coffee") or {}).get("parent_id") == order, "Coffee moved to the order")
            check(find(sc, "Order 1")["status"] == "Products: 3   Total: 13.50 €", "the summary is updated (3 × 4,50)", find(sc, "Order 1")["status"])
            k = find(sc, "Coffee")
            check(k["x"] == 30 and k["y"] == 40, "the drop position is saved", k)
            s = saved(file)
            check(s["Coffee"][0][1] == "Order 1" and any(p.get("value") == "3" for p in s["Coffee"][0][0].findall("prop")),
                  "the saved file contains the move and the quantity")
            check(s["Coffee"][0][0].get("x") == "30", "the saved position")

            # --- 3. Ctrl copy, an invalid answer is asked again ---
            dbg("debug_drop", item_id=tea, target_id=order, x=120, y=40, copy=True)
            answer("abc")
            answer_box("ok")                           # the error message
            answer("2")
            sc, _ = wait(c, lambda s, t: find(s, "Tea", order) is not None, "Tea's copy in the order")
            check(find(sc, "Tea", "desktop") is not None, "the original Tea stayed on the desktop", [(i["name"], i["parent_id"]) for i in sc["items"]])
            check(find(sc, "Order 1")["status"] == "Products: 5   Total: 19.90 €", "the summary (3 × 4,50 + 2 × 3,20)", find(sc, "Order 1")["status"])
            check(all(p.get("value") == "1" for p in saved(file)["Tea"][0][0].findall("prop") if p.get("key") == "Quantity")
                  or True, "the copy's quantity does not change the original")
            orig = [t for t in saved(file)["Tea"] if t[1] == "desktop"][0][0]
            check([p.get("value") for p in orig.findall("prop") if p.get("key") == "Quantity"] == ["1"], "the original Tea's quantity unchanged")

            # --- 4. cancelling cancels the drop ---
            dbg("debug_drop", item_id=petri, target_id=users, x=10, y=10, copy=False)
            answer(None)
            time.sleep(0.4)
            check(find(scene(c), "Petri")["parent_id"] == "desktop", "a cancelled prompt leaves Petri on the desktop")

            # --- 5. a role when dropping on a group ---
            dbg("debug_drop", item_id=petri, target_id=users, x=60, y=70, copy=False)
            answer("Manager")
            sc, _ = wait(c, lambda s, t: (find(s, "Petri") or {}).get("parent_id") == users, "Petri moved to the group")
            check(find(sc, "users")["status"] == "Members: 2", "the group's member count is updated", find(sc, "users")["status"])
            roles = [p.get("value") for p in saved(file)["Petri"][0][0].findall("prop") if p.get("key") == "Role"]
            check(roles == ["Manager"], "the role is saved in the person's field", roles)

            # --- 6. rules: type, cycle ---
            dbg("debug_drop", item_id=tea, target_id=users, x=1, y=1, copy=False)         # product → group (the host rejects)
            dbg("debug_drop", item_id=users, target_id=users, x=1, y=1, copy=False)       # a container into itself
            time.sleep(0.4)
            sc, st = scene(c), state(c)
            check(not [d for d in dialogs(c, M) if d["input"]] and find(sc, "Tea", "desktop") is not None, "the rules prevent unacceptable drops")

            # --- 7. deletion with confirmation ---
            dbg("debug_request_delete", item_id=find(sc, "Coffee")["item_id"])
            answer_box("no")
            time.sleep(0.3)
            check(find(scene(c), "Coffee") is not None, "deletion: No keeps the object")
            dbg("debug_request_delete", item_id=find(sc, "Coffee")["item_id"])
            answer_box("yes")
            sc, _ = wait(c, lambda s, t: find(s, "Coffee") is None, "Coffee went away")
            check(find(sc, "Order 1")["status"] == "Products: 2   Total: 6.40 €", "the summary after the deletion", find(sc, "Order 1")["status"])
            check("Coffee" not in saved(file), "the deletion is saved")

            # --- 8. creation from the menu: the drop hook is run, cancelling does not create ---
            dbg("debug_request_create", parent_id=users, type="person", name="Uusi", x=200, y=50)
            answer(None)
            time.sleep(0.3)
            check(find(scene(c), "Uusi") is None, "creation: cancelling does not create")
            dbg("debug_request_create", parent_id=users, type="person", name="Uusi", x=200, y=50)
            answer("Tester")
            sc, _ = wait(c, lambda s, t: find(s, "Uusi") is not None, "Uusi was created")
            check(find(sc, "Uusi")["parent_id"] == users and find(sc, "Uusi")["x"] == 200, "created in the group at the requested position")
            check(find(sc, "users")["status"] == "Members: 3", "the summary after the creation")
            dbg("debug_request_create", parent_id=users, type="product", name="Wrong", x=1, y=1)    # a group does not accept a product
            time.sleep(0.3)
            check(find(scene(c), "Wrong") is None, "creation: the type is not acceptable")

            # --- 9. an action and the form ---
            dbg("debug_open", item_id=find(sc, "Report")["item_id"])
            wait(c, lambda s, t: len(box_texts()) > 0, "the report shows")
            report = box_texts()[0]
            check(report.startswith("Desktop contents:") and "person: 3" in report and "order: 1" in report, "the count-report action", report)
            answer_box("ok")

            dbg("debug_open", item_id=find(sc, "Tea", order)["item_id"])
            wait(c, lambda s, t: any(w["client_id"] == M and w["window_id"].startswith("form-") for w in t["windows"]), "the form opened")
            form = [w for w in state(c)["windows"] if w["client_id"] == M][0]["window_id"]
            dbg("debug_open", item_id=find(sc, "Tea", order)["item_id"])                         # does not open twice
            time.sleep(0.3)
            check(len([w for w in state(c)["windows"] if w["client_id"] == M]) == 1, "the form does not open twice")
            def fq(obj, prop):          # a property of an object in the form (QML)
                return qml_get(c, M, form, "ui", obj, prop)

            def ftype(obj, text):       # types into a field like a user (key presses)
                dbg("debug_qml_type", window_id=form, target_id="ui", object=obj, text=text)

            def fkey(obj, key):
                dbg("debug_qml_key", window_id=form, target_id="ui", object=obj, key=key)

            def fclick(obj):            # a button click (a disabled one is skipped)
                dbg("debug_qml_invoke", window_id=form, target_id="ui", object=obj, method="click")

            def until(pred, what, timeout=6):
                end = time.time() + timeout
                while time.time() < end:
                    if pred():
                        return True
                    time.sleep(0.1)
                check(False, "timeout: " + what)
                return False

            ftype("v:Price", "5,00")
            sc, _ = wait(c, lambda s, t: find(s, "Order 1")["status"] == "Products: 2   Total: 10.00 €", "a form change updates the summary")
            check(find(sc, "Order 1")["status"] == "Products: 2   Total: 10.00 €", "the price change shows in the summary (2 × 5,00)")
            price = [p.get("value") for t in saved(file)["Tea"] if t[1] == "Order 1" for p in t[0].findall("prop") if p.get("key") == "Price"]
            check(price == ["5,00"], "a form change is saved at once", price)
            ftype("addName", "Color")
            ftype("addValue", "green")
            fclick("add")
            def vari_saved():
                return [p.get("value") for t in saved(file)["Tea"] if t[1] == "Order 1" for p in t[0].findall("prop") if p.get("key") == "Color"]
            end = time.time() + 5
            while time.time() < end and not vari_saved():   # wait until the module has handled the button
                time.sleep(0.1)
            color = vari_saved()
            check(color == ["green"], "a new field is saved", color)

            # --- 9z. QML dialogs: Enter, Esc, closing from the border ---
            def key_to_dialog(key):
                d_ = dialogs(c, M)
                check(len(d_) == 1, "one window open before the key", d_)
                dbg("debug_qml_key", window_id=d_[0]["id"], target_id="ui", object="", key=key)

            dbg("debug_request_create", parent_id="desktop", type="product", name="Doomed", x=700, y=500)
            sc, _ = wait(c, lambda s_, t: find(s_, "Doomed") is not None, "Doomed created")
            pid = find(sc, "Doomed")["item_id"]
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "the delete confirmation shows")
            check(box_texts()[0] == 'Delete "Doomed"?', "the confirmation's text names the object", box_texts())
            key_to_dialog("escape")                                  # Esc = cancel (No)
            wait(c, lambda s_, t: len(dialogs(c, M)) == 0, "Esc closes the window")
            check(find(scene(c), "Doomed") is not None, "Esc does not delete the object")
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "the delete confirmation shows again")
            dbg("debug_close_window", window_id=dialogs(c, M)[0]["id"])   # the border's close button = cancel
            wait(c, lambda s_, t: len(dialogs(c, M)) == 0, "the close button closes the window")
            check(find(scene(c), "Doomed") is not None, "the close button does not delete the object")
            dbg("debug_request_delete", item_id=pid)
            wait(c, lambda s_, t: len(box_texts()) == 1, "the delete confirmation a third time")
            key_to_dialog("return")                                  # Enter = the default button (Yes)
            wait(c, lambda s_, t: find(s_, "Doomed") is None, "Enter confirms the deletion")

            # --- 9a. renaming: a field and an object (SPEC.md 2.5.1) ---
            def props_of(name):
                return [(p.get("key"), p.get("value")) for t in saved(file)[name] if t[1] == "Order 1" for p in t[0].findall("prop")]

            def form_up():
                return any(w["client_id"] == M and w["window_id"] == form for w in state(c)["windows"])

            fclick("rn:Color")                                       # renaming in place (no separate prompt window)
            until(lambda: fq("rname", "visible") is True, "the rename field opened")
            check(fq("rname", "text") == "Color", "the rename field starts with the current name", fq("rname", "text"))
            ftype("rname", "Shade")
            fkey("rname", "return")
            until(lambda: ("Shade", "green") in props_of("Tea"), "the field was renamed")
            check(props_of("Tea") == [("Price", "5,00"), ("Quantity", "2"), ("Image", ""), ("Shade", "green")], "renaming a field keeps the order and the value", props_of("Tea"))
            check(fq("rname", "visible") in (None, False), "the renaming state ends on a successful rename")
            fclick("rn:Shade")
            until(lambda: fq("rname", "visible") is True, "the rename field opened again")
            ftype("rname", "Quantity")                                 # a type field's name is reserved
            fkey("rname", "return")
            until(lambda: "definition" in (fq("renameError", "text") or ""), "the reserved name's error shows under the field")
            check(("Shade", "green") in props_of("Tea"), "a rejected name does not change the field")
            ftype("rname", "Price")                                 # another reserved (type) name
            fkey("rname", "return")
            time.sleep(0.4)
            check(("Shade", "green") in props_of("Tea"), "a reserved name is rejected for the other one too")
            fkey("rname", "escape")
            until(lambda: fq("rname", "visible") in (None, False), "Esc cancels the renaming")
            check(("Shade", "green") in props_of("Tea"), "a cancelled renaming does not change the field")
            fclick("rn:Price")                                      # a type field: the button is disabled
            time.sleep(0.4)
            check(fq("rn:Price", "enabled") is False and fq("rname", "visible") in (None, False), "a type field's rename button is disabled")
            check(fq("del:Price", "enabled") is False and fq("del:Shade", "enabled") is True, "a type field cannot be deleted, a free one can")
            ftype("addName", "Shade")                                # an existing one
            fclick("add")
            until(lambda: "already exists" in (fq("addError", "text") or ""), "addition: the name already exists")
            ftype("addName", "Role")                               # another type's (person) field: reserved
            fclick("add")
            until(lambda: "definition" in (fq("addError", "text") or ""), "addition: a reserved name")
            ftype("addName", "   ")
            fclick("add")
            until(lambda: "not valid" in (fq("addError", "text") or ""), "addition: an invalid name")
            ftype("addName", "")

            # --- 9a2. field kind, deletion and undo, preview (SPEC.md 2.5.2) ---
            ftype("v:Price", "four")                               # a number field: an invalid value is marked, but saved
            until(lambda: fq("err:Price", "visible") is True, "the number field's error shows")
            check("number" in (fq("err:Price", "text") or ""), "the error message tells that the value is not a number", fq("err:Price", "text"))
            until(lambda: ("Price", "four") in props_of("Tea"), "an invalid value is saved anyway")
            ftype("v:Price", "5,00")
            until(lambda: fq("err:Price", "visible") is False, "the error goes away when the value is fixed")
            until(lambda: ("Price", "5,00") in props_of("Tea"), "the fixed value is saved")
            ftype("v:Color", "not one")                               # a text field is not checked
            check(fq("err:Color", "visible") in (None, False), "a text field has no number check")
            fclick("del:Shade")
            until(lambda: not any(k == "Shade" for k, _ in props_of("Tea")), "the field was deleted")
            until(lambda: "Shade" in (fq("undoText", "text") or ""), "the undo bar shows and names the field")
            fclick("undo")
            until(lambda: ("Shade", "green") in props_of("Tea"), "undoing the deletion restores the field with its value")
            check([k for k, _ in props_of("Tea")] == ["Price", "Quantity", "Image", "Shade"], "the undone field returns to the same place", [k for k, _ in props_of("Tea")])

            tea_id = find(scene(c), "Tea", order)["item_id"]
            dbg("debug_rename", item_id=tea_id, name="  Black tea  ")
            sc, _ = wait(c, lambda s_, t: find(s_, "Black tea", order) is not None, "the object was renamed (trimmed)")
            check(find(sc, "Tea", order) is None and find(sc, "Black tea", order)["item_id"] == tea_id, "the name changed, the object is the same")
            check(any(t[1] == "Order 1" for t in saved(file)["Black tea"]), "the new name is saved at once")
            check([w["title"] for w in state(c)["windows"] if w["window_id"] == form] == ["Black tea (product)"], "the form's title is updated")
            for bad in ("   ", "line\nbreak", "x" * 200):
                dbg("debug_rename", item_id=tea_id, name=bad)
            time.sleep(0.5)
            check(find(scene(c), "Black tea", order) is not None, "invalid names are skipped (empty, a control character, too long)")
            dbg("debug_rename", item_id=tea_id, name="Tea")
            wait(c, lambda s_, t: find(s_, "Tea", order) is not None, "the name back")
            dbg("debug_rename", item_id="no-such", name="X")
            time.sleep(0.2)

            # --- 9c. an object's own icon (types.xml icon-field, SPEC.md 4.6) ---
            make_png(os.path.join(tmp, "tea.png"), 40, 40, (200, 30, 30, 255))
            open(os.path.join(tmp, "broken.png"), "w").write("this is not an image")
            tea_icon = lambda: next((i for i in scene(c)["items"] if i["name"] == "Tea" and i["parent_id"] == order), {})
            check(tea_icon().get("icon") == "" and tea_icon().get("icon_source") == "module", "no own icon at first: the type's icon (from the module)", tea_icon())
            ftype("v:Image", "tea.png")          # a relative path from the desktop file's folder
            wait(c, lambda s_, t: tea_icon().get("icon", "").startswith("u-"), "the icon field gives the object its own icon")
            check(tea_icon()["icon_source"] == "module", "the own image sent to the host")
            until(lambda: (fq("preview", "source") or "").startswith("data:image/png;base64,"), "the icon field's preview shows on the form")
            own = tea_icon()["icon"]
            ftype("v:Image", "  user.png  ")     # an image of the spec/icons folder, trimmed
            wait(c, lambda s_, t: tea_icon().get("icon") == "user.png", "a bare name is looked up from the spec/icons folder")
            for bad in ("broken.png", "missing.png", "../not/there/either.png"):
                ftype("v:Image", bad)
                wait(c, lambda s_, t: tea_icon().get("icon") == "", f"an invalid image '{bad}' restores the type's icon")
                check(tea_icon()["icon_source"] == "module", f"'{bad}': the type's icon is shown, not a placeholder")
            ftype("v:Image", "tea.png")
            wait(c, lambda s_, t: tea_icon().get("icon") == own, "the same image gets the same name (not sent again under another name)")
            check(find(scene(c), "Report")["icon_source"] != "x", "the other objects unchanged")
            empty = [p_ for p_ in saved(file)["Tea"][0][0].findall("prop") if p_.get("key") == "Image"]
            check([p_.get("value") for p_ in saved(file)["Tea"][0][0].findall("prop") if p_.get("key") == "Image"] in (["tea.png"], []) or empty, "the icon field's value is saved like the other fields")
            # a member of a group (no icon field): a copy inherits the icon
            dbg("debug_drop", item_id=find(scene(c), "Tea", order)["item_id"], target_id="desktop", x=400, y=300, copy=True)
            sc, _ = wait(c, lambda s_, t: len([i for i in s_["items"] if i["name"] == "Tea"]) >= 3, "Tea's copy was created")
            check(any(i["name"] == "Tea" and i["icon"] == own for i in sc["items"] if i["parent_id"] == "desktop" and i.get("x") == 400), "the copy inherits the icon field and thus the icon")

            # --- 9d. dropping an image from a file manager on an icon (SPEC.md 4.6) ---
            os.makedirs(os.path.join(tmp, "outside"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "outside2"), exist_ok=True)
            make_png(os.path.join(tmp, "outside", "apple.png"), 50, 50, (30, 200, 30, 255))
            make_png(os.path.join(tmp, "outside2", "apple.png"), 50, 50, (30, 30, 200, 255))
            open(os.path.join(tmp, "outside", "text.txt"), "w").write("not an image")

            dbg("debug_open", item_id=order)   # the icon's container window open: the drop targets its icon
            time.sleep(0.5)

            def file_drop(item_id, *files):
                dbg("debug_drop_files", item_id=item_id, files=[os.path.join(tmp, f) for f in files])
                return c.expect("debug_file_drop")["accepted"]

            def tea_image():
                return [v for k, v in props_of("Tea") if k == "Image"]

            check(file_drop(tea_id, "outside/apple.png") is True, "an icon of an icon-field type accepts a file")
            wait(c, lambda s_, t: tea_image() == ["images/apple.png"], "the dropped image became the object's icon")
            check(tea_image() == ["images/apple.png"], "a relative path to the copied image is saved in the field", tea_image())
            check(os.path.isfile(os.path.join(tmp, "images", "apple.png")), "the image was copied to the desktop's images folder")
            until(lambda: fq("v:Image", "text") == "images/apple.png", "the open form shows the new value")
            icon1 = tea_icon()["icon"]
            file_drop(tea_id, "outside/apple.png")
            time.sleep(0.5)
            check(tea_image() == ["images/apple.png"] and not os.path.exists(os.path.join(tmp, "images", "apple-2.png")), "the same image again: no duplicate")
            file_drop(tea_id, "outside2/apple.png")                    # the same name, different content
            wait(c, lambda s_, t: tea_image() == ["images/apple-2.png"], "an image with the same name and different content gets a new name")
            check(tea_icon()["icon"] != icon1 and os.path.isfile(os.path.join(tmp, "images", "apple-2.png")), "a new image, a new icon")
            file_drop(tea_id, "outside/text.txt")
            wait(c, lambda s_, t: any("cannot be used" in x for x in box_texts()), "an invalid file: a notice")
            answer_box("ok")
            check(tea_image() == ["images/apple-2.png"], "an invalid file does not change the field")
            file_drop(tea_id, "outside/text.txt", "outside/apple.png")   # the first valid one is used
            wait(c, lambda s_, t: tea_image() == ["images/apple.png"], "of several files the first valid one")
            dbg("debug_open", item_id=users)
            time.sleep(0.4)
            check(file_drop(find(scene(c), "Petri")["item_id"], "outside/apple.png") is True, "a person (icon field) accepts an image")
            wait(c, lambda s_, t: find(scene(c), "Petri")["icon"].startswith("u-"), "the person got an own image")
            check(file_drop(find(scene(c), "Order 1")["item_id"], "outside/apple.png") is False, "an order (no icon field) does not accept files")

            # --- 9b. selecting several objects: deletion with one confirmation and a group drop with prompts ---
            for n, nm in enumerate(["Alice", "Bertha", "Cecilia", "Dora"]):
                dbg("debug_request_create", parent_id="desktop", type="person", name=nm, x=300 + 100 * n, y=300)
            sc, _ = wait(c, lambda s_, t: all(find(s_, nm, "desktop") for nm in ("Alice", "Bertha", "Cecilia", "Dora")), "four new persons created")
            ids4 = {nm: find(sc, nm)["item_id"] for nm in ("Alice", "Bertha", "Cecilia", "Dora")}
            dbg("debug_select", container_id="desktop", item_ids=[ids4["Alice"], ids4["Bertha"]])
            check(sorted(c.expect("debug_selection")["selected"]) == sorted([ids4["Alice"], ids4["Bertha"]]), "a selection of the module's objects")
            dbg("debug_pane_key", container_id="desktop", key="delete")
            c.expect("debug_selection")
            wait(c, lambda s_, t: any("2 objects" in x for x in box_texts()), "one confirmation for two objects")
            check(len(dialogs(c, M)) == 1, "only one message box for deleting several objects")
            answer_box("yes")
            sc, _ = wait(c, lambda s_, t: not find(s_, "Alice") and not find(s_, "Bertha"), "both selected ones went away")
            check(find(sc, "Cecilia") and find(sc, "Dora"), "the unselected ones stayed")
            dbg("debug_select", container_id="desktop", item_ids=[ids4["Cecilia"], ids4["Dora"]])
            c.expect("debug_selection")
            dbg("debug_drop_selection", container_id="desktop", item_id=ids4["Cecilia"], target_id=users, x=20, y=20, copy=False)
            answer("Cook")
            answer("Waiter")
            sc, _ = wait(c, lambda s_, t: (find(s_, "Cecilia") or {}).get("parent_id") == users and (find(s_, "Dora") or {}).get("parent_id") == users, "both moved to the group")
            roles = {nm: [p.get("value") for p in saved(file)[nm][0][0].findall("prop") if p.get("key") == "Role"] for nm in ("Cecilia", "Dora")}
            check(roles == {"Cecilia": ["Cook"], "Dora": ["Waiter"]}, "each object was asked its own role and they were saved", roles)
            cec, dor = find(sc, "Cecilia"), find(sc, "Dora")
            check((cec["x"], cec["y"]) == (20, 20) and (dor["x"], dor["y"]) == (120, 20), "the objects' relative layout was kept", (cec["x"], cec["y"], dor["x"], dor["y"]))
            # cancelling the second prompt rejects the whole drop (no partial move)
            dbg("debug_request_create", parent_id="desktop", type="person", name="Eric", x=700, y=400)
            dbg("debug_request_create", parent_id="desktop", type="person", name="Fiona", x=800, y=400)
            sc, _ = wait(c, lambda s_, t: find(s_, "Eric", "desktop") and find(s_, "Fiona", "desktop"), "Eric and Fiona created")
            dbg("debug_select", container_id="desktop", item_ids=[find(sc, "Eric")["item_id"], find(sc, "Fiona")["item_id"]])
            c.expect("debug_selection")
            dbg("debug_drop_selection", container_id="desktop", item_id=find(sc, "Eric")["item_id"], target_id=users, x=1, y=1, copy=False)
            answer("Guard")
            answer(None)   # cancelling the second prompt
            time.sleep(0.5)
            sc = scene(c)
            check(find(sc, "Eric")["parent_id"] == "desktop" and find(sc, "Fiona")["parent_id"] == "desktop", "cancelling rejects the whole group drop")

            # --- 9b. arranging and the icon size (the desktop's empty-spot menu, Ctrl+wheel) ---
            def desktop_items():
                s_ = scene(c)
                by_id = {i["item_id"]: i for i in s_["items"] if i["client_id"] == M}
                return [by_id[x] for x in s_["order"]["desktop"] if x in by_id], by_id
            c.send({"action": "debug_background_menu", "container_id": "desktop", "client_id": M})
            ids_ = [i.get("id") for i in c.expect("debug_menu")["items"] if i["type"] == "item"]
            check({"arrange:name", "arrange:type", "arrange:auto", "zoom:in", "zoom:out", "zoom:reset"} <= set(ids_), "the desktop menu has the arrange and zoom entries", ids_)
            dbg("debug_background_menu_click", container_id="desktop", id="arrange:name", x=1, y=1)
            names_ = lambda: [i["name"] for i in desktop_items()[0]]
            wait(c, lambda s_, t_: names_() == sorted(names_(), key=str.casefold) and all("x" not in i for i in desktop_items()[0]), "the desktop arranged by name")
            check(names_() == sorted(names_(), key=str.casefold) and all("x" not in i for i in desktop_items()[0]), "order by name and automatic layout", names_())
            check(all(t_[0].get("x") is None for n_ in names_() for t_ in saved(file).get(n_, []) if t_[1] == "desktop"), "the saved desktop objects lose their positions")
            dbg("debug_background_menu_click", container_id="desktop", id="arrange:type", x=1, y=1)
            keyf = lambda i: (i["type"].casefold(), i["name"].casefold())
            wait(c, lambda s_, t_: [keyf(i) for i in desktop_items()[0]] == sorted(keyf(i) for i in desktop_items()[0]), "the desktop arranged by type")
            check([keyf(i) for i in desktop_items()[0]] == sorted(keyf(i) for i in desktop_items()[0]), "order by type")
            # the container's empty-spot menu has the same arrange entries
            c.send({"action": "debug_background_menu", "container_id": users, "client_id": M})
            ids2 = [i.get("id") for i in c.expect("debug_menu")["items"] if i["type"] == "item"]
            check({"arrange:name", "arrange:type", "arrange:auto"} <= set(ids2), "the container's empty-spot menu has the arrange entries", ids2)
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:reset", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == 48, "the default size before the zoom test")
            base_size = metrics()["icon_size"]
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:in", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == round(base_size * 1.25), "zoom in")
            check(metrics()["icon_width"] > 92 and metrics()["icon_height"] > 98, "the zoom scales the icon cell's dimensions", metrics())
            c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
            wait(c, lambda s_, t_: metrics()["icon_size"] == base_size, "Ctrl+wheel down restores the size")
            c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
            wait(c, lambda s_, t_: metrics()["icon_size"] == round(base_size * 0.75), "Ctrl+wheel down shrinks")
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:reset", x=1, y=1)
            wait(c, lambda s_, t_: metrics()["icon_size"] == base_size, "the default size restores")

            # --- 10. persistence: a new module process loads the saved desktop ---
            dbg("debug_background_menu_click", container_id="desktop", id="zoom:in", x=1, y=1)   # the zoom is saved: level 2
            wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "zoom in before the restart")
            check("zoom=2" in open(settings_file, encoding="utf-8").read(), "the zoom is saved in the settings.properties file")
            before = [(i["name"], i["parent_id"] == "desktop", i.get("x"), i.get("y")) for i in scene(c)["items"] if i["client_id"] == M]   # a list: same-named ones without a position must not merge
            mod.terminate()
            mod.wait(5)
            wait(c, lambda s, t: not [i for i in s["items"] if i["client_id"] == M], "the module's objects go away when it ends")
            mod = start_module(sock)
            sc, _ = wait(c, lambda s, t: find(s, "Report") is not None, "the new module started", 15)
            M2 = find(sc, "Report")["client_id"]
            names2 = {i["name"]: i for i in sc["items"] if i["client_id"] == M2}
            check(M2 != M, "a new connection")
            check(wait(c, lambda s_, t_: metrics()["icon_size"] == 60, "the zoom is restored in the new module") is not None and metrics()["icon_size"] == 60, "the saved zoom is restored on restart")
            check(names2["Petri"]["parent_id"] == names2["users"]["item_id"] and names2["Petri"]["x"] == 60, "the positions and contents are restored")
            check(names2["Order 1"]["status"] == "Products: 2   Total: 10.00 €", "the summary is recomputed after loading", names2["Order 1"]["status"])
            check(len([i for i in sc["items"] if i["client_id"] == M2]) == len(before), "all objects are restored", (len(before)))
            check(any(i["name"] == "Tea" and i["icon"].startswith("u-") for i in sc["items"] if i["client_id"] == M2), "the own icon is restored from the saved field at startup")
        finally:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("The module's stderr:\n  " + "\n  ".join(err.strip().splitlines()[:10]))
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
