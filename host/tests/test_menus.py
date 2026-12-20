#!/usr/bin/env python3
"""Qonduit's menus (protocol.md chapter 10): the start menu, the icons' menus, the empty-spot menus and
the taskbar's flags. The PKDesktop module's menus: tests/test_menus_module.py.

Usage (from the project's root):  python3 host/tests/test_menus.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def dbg_menu(c, action, **kw):
    c.send({"action": action, **kw})
    m = c.expect("debug_menu")
    return m["items"] if m else None


def sub(items):
    """The entries in short form: (type, id/label)."""
    return [(i["type"], i.get("id") or i.get("label", "")) for i in items]


def send_err(c, msg):
    """Sends a command and returns a possible error event (synchronizes with a debug_ui call)."""
    c.send(msg)
    c.send({"action": "debug_ui"})
    while True:
        m = c.recv()
        if m is None:
            return None
        if m.get("event") == "debug_ui":
            return None
        if m.get("event") == "error":
            c.expect("debug_ui")
            return m


def quiet(c, t=0.4):
    """Makes sure the client gets no events."""
    return c.recv(t) is None


def protocol_tests(sock):
    a = Client(sock)
    a.hello("a")

    # --- the start menu ---
    check(dbg_menu(a, "debug_start_menu") == [], "no module menu at first")
    entries = [{"type": "header", "label": "Hello"}, {"type": "separator"}, {"type": "item", "id": "a1", "label": "One"},
               {"type": "submenu", "label": "Below", "items": [{"type": "item", "id": "a2", "label": "Two"},
                                                              {"type": "item", "id": "a3", "label": "Grey", "enabled": False}]},
               {"type": "item", "action": "shutdown", "label": "Shut down"}]
    check(send_err(a, {"action": "set_start_menu", "items": entries}) is None, "a valid menu")
    got = dbg_menu(a, "debug_start_menu")
    check(sub(got) == [("header", "Hello"), ("separator", ""), ("item", "a1"), ("submenu", "Below"), ("item", "Shut down")], "the menu's structure", sub(got))
    check(got[3]["items"][1]["enabled"] is False and got[4]["action"] == "shutdown", "a submenu, a grey entry and a built-in action")
    a.send({"action": "debug_start_click", "id": "a2"})
    e = a.expect("menu_action")
    check(e and e["menu"] == "start" and e["id"] == "a2", "choosing a submenu entry comes to the owner", e)

    b = Client(sock)
    b.hello("b")
    send_err(b, {"action": "set_start_menu", "items": [{"type": "item", "id": "b1", "label": "B entry"}]})
    got = dbg_menu(a, "debug_start_menu")
    check(sub(got)[-2:] == [("separator", ""), ("item", "b1")] and len(got) == 7, "two modules' parts one after another with a separator", sub(got))
    b.send({"action": "debug_start_click", "id": "b1"})
    check(b.expect("menu_action")["id"] == "b1" and quiet(a), "the entry goes only to its own module")
    send_err(a, {"action": "set_start_menu", "items": []})
    check(sub(dbg_menu(a, "debug_start_menu")) == [("item", "b1")], "an empty list removes the module's own part")
    b.sock.close()
    time.sleep(0.4)
    check(dbg_menu(a, "debug_start_menu") == [], "when the module ends its part goes away")
    a.send({"action": "debug_start_click", "id": "missing"})
    check(a.expect("error")["code"] == "not_found", "unknown entry")

    # --- menu validation ---
    base = dbg_menu(a, "debug_start_menu")
    send_err(a, {"action": "set_start_menu", "items": [{"type": "item", "id": "x", "label": "X"}]})
    deep = {"type": "item", "id": "d", "label": "D"}
    for _ in range(5):
        deep = {"type": "submenu", "label": "S", "items": [deep]}
    before = dbg_menu(a, "debug_start_menu")
    for name, items in [
        ("not a list", "menu"), ("entry not an object", ["x"]), ("unknown type", [{"type": "button", "label": "x"}]),
        ("label missing", [{"type": "item", "id": "x"}]), ("too long label", [{"type": "item", "id": "x", "label": "x" * 201}]),
        ("id and action missing", [{"type": "item", "label": "X"}]), ("unknown action", [{"type": "item", "action": "remove", "label": "X"}]),
        ("too long id", [{"type": "item", "id": "i" * 129, "label": "X"}]), ("too deep", [deep]),
        ("too many entries", [{"type": "item", "id": f"i{n}", "label": "x"} for n in range(301)]),
        ("submenu without items", [{"type": "submenu", "label": "S"}]),
    ]:
        e = send_err(a, {"action": "set_start_menu", "items": items})
        check(e is not None and e["code"] == "bad_menu", f"invalid menu: {name}", e)
    check(dbg_menu(a, "debug_start_menu") == before, "a rejected menu changes nothing")
    send_err(a, {"action": "set_start_menu", "items": []})

    # --- the icons' menus ---
    a.send({"action": "define_type", "type": "basic"})
    a.send({"action": "define_type", "type": "own", "creatable": True, "menu": [
        {"type": "item", "id": "copy", "label": "Copy…"}, {"type": "separator"}, {"type": "item", "id": "open", "label": "Run"},
        {"type": "item", "id": "delete", "label": "Destroy"}, {"type": "item", "id": "grey", "label": "Not now", "enabled": False}]})
    a.send({"action": "define_type", "type": "folder", "container": True, "creatable": True, "menu": [{"type": "item", "id": "open", "label": "Open"}],
            "background_menu": [{"type": "item", "id": "arrange", "label": "Arrange"}, {"type": "separator"}, {"type": "item", "id": "empty", "label": "Empty"}]})
    for iid, typ in (("p", "basic"), ("o", "own"), ("k", "folder")):
        a.send({"action": "item_add", "item_id": iid, "type": typ, "name": iid})
    default = dbg_menu(a, "debug_item_menu", item_id="p")
    check(sub(default) == [("item", "open"), ("item", "rename"), ("item", "delete")] and default[0]["label"] == "Open"
          and default[1]["label"] == "Rename…" and default[2]["label"] == "Delete…",
          "the default menu: Open, Rename and Delete", sub(default))
    custom = dbg_menu(a, "debug_item_menu", item_id="o")
    check(sub(custom) == [("item", "copy"), ("separator", ""), ("item", "open"), ("item", "delete"), ("item", "grey")]
          and custom[2]["label"] == "Run" and custom[4]["enabled"] is False, "the type's own menu", sub(custom))
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "copy"})
    e = a.expect("item_menu")
    check(e and e["item_id"] == "o" and e["id"] == "copy", "an own entry sends an item_menu event", e)
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "open"})
    check(a.expect("item_open")["item_id"] == "o", "open calls opening (a non-container: item_open)")
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "delete"})
    check(a.expect("item_delete_request")["item_id"] == "o", "delete sends a delete request")
    a.send({"action": "debug_item_menu_click", "item_id": "k", "id": "open"})
    a.send({"action": "debug_scene"})
    check(a.expect("debug_scene")["open_containers"] == ["k"], "open opens a container as a host window")
    a.send({"action": "debug_item_menu_click", "item_id": "o", "id": "missing"})
    check(a.expect("error")["code"] == "not_found", "an unknown entry in the icon's menu")
    a.send({"action": "define_type", "type": "own", "creatable": True, "menu": [{"type": "item", "id": "new", "label": "New entry"}]})
    check(sub(dbg_menu(a, "debug_item_menu", item_id="o")) == [("item", "new")], "redefining the type updates the menu")
    e = send_err(a, {"action": "define_type", "type": "broken", "menu": [{"type": "item", "label": "without an id"}]})
    check(e and e["code"] == "bad_menu", "an invalid type menu", e)
    a.send({"action": "item_add", "item_id": "r", "type": "broken", "name": "r"})
    check(a.expect("error")["code"] == "bad_type", "a rejected type does not get defined")
    e = send_err(a, {"action": "define_type", "type": "rikki2", "container": True,
                     "background_menu": [{"type": "submenu", "label": "S", "items": []}]})
    check(e and e["code"] == "bad_menu", "the empty-spot menu does not support submenus", e)

    # --- the empty-spot menus ---
    bg = dbg_menu(a, "debug_background_menu", container_id="k")
    news = {i["id"] for i in bg if i["type"] == "item" and i.get("create")}
    check(news == {"new:own", "new:folder"}, "the container's menu has creation entries for the creatable types", news)
    tail = [i for i in bg if not i.get("create")]
    check(sub(tail) == [("separator", ""), ("item", "arrange"), ("separator", ""), ("item", "empty")], "own entries after the creation entries", sub(tail))
    a.send({"action": "debug_background_menu_click", "container_id": "k", "id": "arrange", "x": 12, "y": 34})
    e = a.expect("background_menu")
    check(e and e["container_id"] == "k" and e["id"] == "arrange" and e["x"] == 12 and e["y"] == 34, "an own empty-spot entry", e)
    a.send({"action": "debug_background_menu_click", "container_id": "k", "id": "new:own", "x": 5, "y": 6})
    e = a.expect("item_create_request")
    check(e and e["parent_id"] == "k" and e["type"] == "own" and e["x"] == 5, "a creation entry sends a create request", e)

    send_err(a, {"action": "set_desktop_menu", "items": [{"type": "item", "id": "d1", "label": "Refresh"}]})
    b = Client(sock)
    b.hello("b2")
    b.send({"action": "set_desktop_menu", "items": [{"type": "item", "id": "d2", "label": "Other"}]})
    time.sleep(0.2)
    root = dbg_menu(a, "debug_background_menu", container_id="desktop")
    ids = [i.get("id") for i in root if i["type"] == "item" and not i.get("create")]
    check(ids == ["d1", "d2"], "the desktop menu collects the modules' entries", ids)
    b.send({"action": "debug_background_menu_click", "container_id": "desktop", "id": "d2", "x": 1, "y": 2})
    e = b.expect("background_menu")
    check(e and e["container_id"] == "desktop" and e["id"] == "d2" and quiet(a), "the desktop's entry goes to the owner")
    e = send_err(a, {"action": "set_desktop_menu", "items": [{"type": "submenu", "label": "S", "items": []}]})
    check(e and e["code"] == "bad_menu", "the desktop menu does not support submenus", e)
    b.sock.close()
    time.sleep(0.4)
    root = dbg_menu(a, "debug_background_menu", container_id="desktop")
    check([i.get("id") for i in root if not i.get("create") and i["type"] == "item"] == ["d1"], "the ended module's desktop entries go away")

    # --- the taskbar's flags ---
    a.send({"action": "debug_ui"})
    ui = a.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["start_visible"] and ui["windows_visible"] and ui["clock_visible"], "by default all parts of the taskbar are visible", ui)
    send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_clock": False, "taskbar_windows": False}}})
    a.send({"action": "debug_ui"})
    ui = a.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["start_visible"] and not ui["clock_visible"] and not ui["windows_visible"], "the flags hide parts at once", ui)
    send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_visible": False}}})
    a.send({"action": "debug_ui"})
    check(a.expect("debug_ui")["taskbar"]["visible"] is False, "the whole taskbar can be hidden")
    e = send_err(a, {"action": "set_theme", "theme": {"flags": {"taskbar_clock": "yes"}}})
    check(e and e["code"] == "bad_theme", "the flag is not a boolean", e)
    e = send_err(a, {"action": "set_theme", "theme": {"flags": {"missing": True}}})
    check(e and e["code"] == "unknown_theme_keys", "an unknown flag", e)
    a.send({"action": "debug_theme"})
    check(a.expect("debug_theme")["theme"]["flags"]["taskbar_visible"] is False, "the flags show in the theme dump")
    a.sock.close()
    time.sleep(0.4)
    c = Client(sock)
    c.hello("c")
    c.send({"action": "debug_ui"})
    ui = c.expect("debug_ui")["taskbar"]
    check(ui["visible"] and ui["clock_visible"] and ui["windows_visible"], "when the module ends the flags are restored")
    check(dbg_menu(c, "debug_start_menu") == [], "all menu parts are gone")


def main():
    with running_host() as (sock, cache, run):
        protocol_tests(sock)
    return R.summary()


sys.exit(main())
