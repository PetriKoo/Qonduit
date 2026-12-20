#!/usr/bin/env python3
"""An ordinary desktop environment (SessionModule): installed programs (.desktop) in the Start menu, the desktop folder's (XDG_DESKTOP_DIR) contents
as desktop icons and their behaviour (opening, renaming, trash, dragging, dropping, creation, disk watching, position memory, autostart).
Uses a temporary home folder; the user's real folders are not touched. Needs ant jar.

Usage (from the examples/pkdesktop folder):  python3 tests/test_session.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduit's test library (the root)
from testlib import Client, Results, dialog_answer, dialog_press, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)


def desktop_entry(name, exec_, extra=""):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_}\n{extra}"


def wait_for(fn, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return fn()


def daily(c, M, dbg, scene, find, iid, tmp, home, desk, data_home, launch_out, lines, cache, media, mountinfo, png, run, fm_out):
    trash_files = os.path.join(data_home, "Trash", "files")

    def icon_of(name):
        i = find(name)
        return i["icon"] if i else None

    # trash: full/empty, contents, restore, permanent deletion, emptying, dropping into the trash
    check(icon_of("Trash") in ("theme:user-trash", "theme:user-trash-full"), "the trash has the theme's icon", icon_of("Trash"))
    write(os.path.join(desk, "to-trash.txt"), "r")
    wait_for(lambda: find("to-trash.txt"))
    dbg("debug_drop", item_id=iid("to-trash.txt"), target_id=iid("Trash"), x=5, y=5)
    check(wait_for(lambda: os.path.exists(os.path.join(trash_files, "to-trash.txt"))), "a drop on the trash icon moves the file to the trash")
    check(wait_for(lambda: icon_of("Trash") == "theme:user-trash-full"), "a full trash changes the icon", icon_of("Trash"))
    dbg("debug_open", item_id=iid("Trash"))
    it = wait_for(lambda: find("to-trash.txt") if find("to-trash.txt") and find("to-trash.txt")["type"] == "trashed" else None)
    check(it is not None, "opening the trash shows the contents (type trashed)")
    dbg("debug_item_menu_click", item_id=iid("to-trash.txt"), id="restore")
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "to-trash.txt")) and not os.path.exists(os.path.join(trash_files, "to-trash.txt"))), "Restore takes the file back to its original place")
    check(wait_for(lambda: not os.path.exists(os.path.join(data_home, "Trash", "info", "to-trash.txt.trashinfo"))), "the trashinfo goes away on restore")
    dbg("debug_request_delete", item_id=iid("to-trash.txt"))
    wait_for(lambda: os.path.exists(os.path.join(trash_files, "to-trash.txt")))
    it = wait_for(lambda: find("to-trash.txt") if find("to-trash.txt") and find("to-trash.txt")["type"] == "trashed" else None)
    dbg("debug_item_menu_click", item_id=iid("to-trash.txt"), id="purge")
    check(dialog_press(c, M, "no"), "permanent deletion asks for confirmation")
    time.sleep(0.4)
    check(os.path.exists(os.path.join(trash_files, "to-trash.txt")), "No leaves the item in place")
    dbg("debug_item_menu_click", item_id=iid("to-trash.txt"), id="purge")
    check(dialog_press(c, M, "yes"), "the confirmation shows again")
    check(wait_for(lambda: not os.path.exists(os.path.join(trash_files, "to-trash.txt"))), "Yes deletes permanently")
    write(os.path.join(desk, "emptying.txt"), "t")
    wait_for(lambda: find("emptying.txt"))
    dbg("debug_request_delete", item_id=iid("emptying.txt"))
    wait_for(lambda: os.path.exists(os.path.join(trash_files, "emptying.txt")))
    dbg("debug_item_menu_click", item_id=iid("Trash"), id="emptytrash")
    check(dialog_press(c, M, "yes"), "emptying the trash asks for confirmation")
    check(wait_for(lambda: os.listdir(trash_files) == []), "Empty trash removes everything")
    check(wait_for(lambda: icon_of("Trash") == "theme:user-trash"), "an empty trash restores the icon", icon_of("Trash"))

    # clipboard: copy and paste, cut and paste into a folder
    write(os.path.join(desk, "copyme.txt"), "k")
    write(os.path.join(desk, "Created2", "x"), "")
    wait_for(lambda: find("copyme.txt") and find("Created2"))
    dbg("debug_select", item_ids=[iid("copyme.txt")])
    c.expect("debug_selection", 1)
    dbg("debug_pane_key", key="ctrl+c")
    c.expect("debug_selection", 1)
    time.sleep(0.3)
    dbg("debug_pane_key", key="ctrl+v")
    c.expect("debug_selection", 1)
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "copyme (2).txt")) and os.path.exists(os.path.join(desk, "copyme.txt"))), "Ctrl+C and Ctrl+V copy the file")
    dbg("debug_select", item_ids=[iid("copyme (2).txt")] if wait_for(lambda: find("copyme (2).txt")) else [])
    c.expect("debug_selection", 1)
    dbg("debug_pane_key", key="ctrl+x")
    c.expect("debug_selection", 1)
    time.sleep(0.3)
    dbg("debug_open", item_id=iid("Created2"))
    time.sleep(0.5)
    dbg("debug_pane_key", key="ctrl+v", container_id=iid("Created2"))
    c.expect("debug_selection", 1)
    check(wait_for(lambda: os.path.exists(os.path.join(desk, "Created2", "copyme (2).txt")) and not os.path.exists(os.path.join(desk, "copyme (2).txt"))), "Ctrl+X and Ctrl+V move the file into the folder")

    # properties and Open with
    dbg("debug_item_menu_click", item_id=iid("copyme.txt"), id="props")
    d = wait_for(lambda: dialog_text(c, M))
    check(d is not None and "Name:" in d and "copyme.txt" in d and "Size:" in d and "Permissions:" in d, "the Properties window shows the details", d)
    dialog_press(c, M, "ok")
    before = len(lines(launch_out))
    dbg("debug_item_menu_click", item_id=iid("copyme.txt"), id="openwith")
    check(dialog_answer(c, M, "office auf deutsch"), "Open with asks for the program")
    check(wait_for(lambda: len(lines(launch_out)) > before and "copyme.txt" in lines(launch_out)[-1] and "office" in lines(launch_out)[-1]), "the file opens in the chosen program", lines(launch_out)[-2:])

    # hidden files
    write(os.path.join(desk, ".secret"), "s")
    time.sleep(0.6)
    check(find(".secret") is None, "a hidden file does not show")
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "hidden"})
    check(wait_for(lambda: find(".secret")), "Show hidden brings them out")
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "hidden"})
    check(wait_for(lambda: find(".secret") is None), "a second choice hides them again")

    # mounted drives
    os.makedirs(os.path.join(media, "DISK"))
    write(os.path.join(media, "DISK", "ondrive.txt"), "l")
    with open(mountinfo, "w") as f:
        f.write("36 35 8:17 / %s/DISK rw,nosuid - vfat /dev/sdb1 rw\n25 1 8:1 / /boot rw - ext4 /dev/sda1 rw\n" % media)
    v = wait_for(lambda: find("DISK"), 8)
    check(v is not None and v["type"] == "volume" and v["icon"] == "theme:drive-removable-media", "a mounted drive appears on the desktop", v)
    check(find("boot") is None, "other mounts do not show")
    dbg("debug_open", item_id=iid("DISK"))
    check(wait_for(lambda: find("ondrive.txt")), "opening the drive shows the contents")
    with open(mountinfo, "w") as f:
        f.write("")
    check(wait_for(lambda: find("DISK") is None and find("ondrive.txt") is None, 8), "an unmounted drive disappears with its contents")

    # wallpaper
    dbg("debug_item_menu_click", item_id=iid("imagetest.png"), id="wallpaper")
    wp = os.path.join(cache, "wallpapers")
    check(wait_for(lambda: os.path.isdir(wp) and any(n.startswith("wallpaper-") for n in os.listdir(wp))), "Set as wallpaper copies the image to the host's cache")
    c.send({"action": "debug_theme"})
    th = c.expect("debug_theme", 2)
    check(th and th["theme"]["wallpaper"]["type"] == "image" and th["theme"]["wallpaper"]["file"].startswith("wallpaper-"), "the theme's wallpaper is an image", th and th["theme"].get("wallpaper"))
    c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "wallpaper:reset"})
    time.sleep(0.5)
    c.send({"action": "debug_theme"})
    th = c.expect("debug_theme", 2)
    check(th and th["theme"]["wallpaper"]["type"] == "gradient", "Default wallpaper restores the gradient")

    # The home folder and "Open in file manager" use the file manager (not the default application, which may be e.g. a disk usage analyzer)
    c.send({"action": "debug_start_click", "id": "home"})
    check(wait_for(lambda: lines(fm_out) == [home]), "the home folder opens in the file manager", lines(fm_out))
    dbg("debug_item_menu_click", item_id=iid("Created2"), id="inmanager")
    check(wait_for(lambda: lines(fm_out) == [home, os.path.join(desk, "Created2")]), "Open in file manager opens the folder in the file manager", lines(fm_out))

    # Run command and power
    marker = os.path.join(tmp, "run.out")
    c.send({"action": "debug_start_click", "id": "power:run"})
    check(dialog_answer(c, M, "touch " + marker), "Run command asks for the command")
    check(wait_for(lambda: os.path.exists(marker)), "the command is run in the home folder")
    c.send({"action": "debug_start_click", "id": "power:poweroff"})
    check(dialog_press(c, M, "no"), "shutdown asks for confirmation")


def dialog_text(c, cid):
    from testlib import dialogs
    for d in dialogs(c, cid):
        if not d["input"]:
            return d["text"]
    return None


def main():
    if not os.path.exists(JAR):
        print("The jar is missing (run: ant jar):", JAR)
        return 1
    tmp = tempfile.mkdtemp(prefix="pks")
    home = os.path.join(tmp, "home")
    desk = os.path.join(home, "Desk")
    share = os.path.join(tmp, "share")
    apps = os.path.join(share, "applications")
    data_home = os.path.join(home, ".local", "share")
    outside = os.path.join(tmp, "outside.txt")
    write(os.path.join(home, ".config", "user-dirs.dirs"), 'XDG_DESKTOP_DIR="$HOME/Desk"\nXDG_DOCUMENTS_DIR="$HOME/Documents"\n')
    write(os.path.join(desk, "notes.txt"), "hello\n")
    write(os.path.join(desk, ".hidden"), "x")
    write(os.path.join(desk, "Folder", "inside.txt"), "inside\n")
    write(outside, "from outside\n")
    launch_out = os.path.join(tmp, "launch.out")
    script = os.path.join(tmp, "program.sh")
    write(script, f'#!/bin/sh\necho "$@" >> "{launch_out}"\n', 0o755)
    opener = os.path.join(tmp, "opener.sh")
    opener_out = os.path.join(tmp, "opener.out")
    write(opener, f'#!/bin/sh\necho "$1" >> "{opener_out}"\n', 0o755)
    write(os.path.join(desk, "own.desktop"), desktop_entry("Desktop program", f"{script} desk %F", "Comment=Description\nIcon=text-editor\n"))
    write(os.path.join(apps, "office.desktop"), desktop_entry("Office program", f"{script} office %U", "Categories=Office;Utility;\nName[de]=Office auf Deutsch\nIcon=accessories-text-editor\n"))
    write(os.path.join(apps, "hidden.desktop"), desktop_entry("Hidden", script, "NoDisplay=true\n"))
    write(os.path.join(apps, "gnome.desktop"), desktop_entry("OnlyGnome", script, "OnlyShowIn=GNOME;\n"))
    write(os.path.join(apps, "missing.desktop"), desktop_entry("TryExecMissing", script, "TryExec=/does/not/exist\n"))
    write(os.path.join(apps, "other.desktop"), desktop_entry("Aaa other program", script, "Categories=Foo;\n"))
    autostart_marker = os.path.join(tmp, "autostart.out")
    write(os.path.join(home, ".config", "autostart", "auto.desktop"), desktop_entry("Auto", f"{script} autostart"))
    write(os.path.join(home, ".config", "autostart", "ei.desktop"), desktop_entry("Ei", f"{script} ei", "Hidden=true\n"))

    media = os.path.join(tmp, "media", "user")
    mountinfo = os.path.join(tmp, "mountinfo")
    write(mountinfo, "")
    png = os.path.join(ROOT, "spec", "icons", "user.png")
    shutil.copy(png, os.path.join(desk, "imagetest.png"))
    fm = os.path.join(tmp, "filemanager.sh")
    fm_out = os.path.join(tmp, "fm.out")
    write(fm, f'#!/bin/sh\necho "$1" >> "{fm_out}"\n', 0o755)
    env = dict(os.environ, HOME=home, PKSESSION_FILEMANAGER=fm, PKSESSION_MOUNTINFO=mountinfo, PKSESSION_MEDIA_PREFIXES=media + "/", XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=data_home, XDG_DATA_DIRS=share,
               XDG_CONFIG_DIRS=os.path.join(tmp, "etc"), LANG="de_DE.UTF-8", PKSESSION_OPENER=opener)
    for k in ("LC_ALL", "LC_MESSAGES"):
        env.pop(k, None)

    def start_module(sock):
        return subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"],
                                env=dict(env, QONDUIT_SOCKET=sock), stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def lines(path):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().split("\n")[:-1]
        except OSError:
            return []

    with running_host() as (sock, cache, run):
        mod = start_module(sock)
        try:
            c = Client(sock)
            c.hello("tester")

            def scene():
                c.send({"action": "debug_scene"})
                return c.expect("debug_scene", 2)

            def find(name, sc=None):
                return next((i for i in (sc or scene())["items"] if i["name"] == name and i["client_id"] != 1), None)

            sc = wait_for(lambda: (lambda s: s if s and find("notes.txt", s) else None)(scene()), 15)
            check(sc is not None, "the desktop folder's files appear on the desktop")
            if sc is None:
                print(mod.stderr.read(2000).decode() if mod.poll() is not None else "")
                return R.summary()
            M = find("notes.txt", sc)["client_id"]
            names = sorted(i["name"] for i in sc["items"] if i["client_id"] == M)
            check(names == ["Desktop program", "Folder", "Trash", "imagetest.png", "notes.txt"], "the desktop has a file, a folder, a program and the trash (not the hidden file)", names)
            check(find("notes.txt", sc)["type"] == "file" and find("Folder", sc)["type"] == "folder" and find("Desktop program", sc)["type"] == "app", "the types")
            check(find("inside.txt", sc) is None, "a folder's contents are not read before opening")

            def dbg(action, **kw):
                c.send(dict(action=action, client_id=M, **kw))

            def iid(name):
                return find(name)["item_id"]

            # --- opening a folder reads the contents ---
            dbg("debug_open", item_id=iid("Folder"))
            sc = wait_for(lambda: (lambda s: s if find("inside.txt", s) else None)(scene()))
            check(sc is not None and find("inside.txt", sc)["parent_id"] == iid("Folder"), "opening the folder fills the contents")

            # --- opening a file and a program ---
            dbg("debug_open", item_id=iid("notes.txt"))
            check(wait_for(lambda: lines(opener_out)) == [os.path.join(desk, "notes.txt")], "a file opens with the default program", lines(opener_out))
            dbg("debug_open", item_id=iid("Desktop program"))
            check(wait_for(lambda: lines(launch_out) and "desk" in lines(launch_out)[-1]), "the desktop's .desktop program starts", lines(launch_out))

            # --- autostart ---
            check(wait_for(lambda: any(l.strip() == "autostart" for l in lines(launch_out))), "the autostart program started", lines(launch_out))
            check(not any("ei" == l.strip() for l in lines(launch_out)), "a Hidden=true autostart is skipped")

            # --- the Start menu ---
            def start_menu():
                c.send({"action": "debug_start_menu"})
                m = c.expect("debug_menu", 2)
                return m["items"] if m else []

            def menu_has_apps():
                return [i for i in start_menu() if i.get("type") == "submenu"]

            subs = wait_for(menu_has_apps)
            labels = {s["label"]: s for s in subs}
            check("Office" in labels and "Other" in labels, "programs by category (Office, Other)", list(labels))
            office = [i["label"] for i in labels.get("Office", {}).get("items", [])]
            check("Office auf Deutsch" in office, "the name by the language", office)
            alln = [i["label"] for s in subs for i in s["items"]]
            check("Hidden" not in alln and "OnlyGnome" not in alln and "TryExecMissing" not in alln, "NoDisplay, OnlyShowIn and TryExec filter", alln)
            top = start_menu()
            ids = [i.get("id") or i.get("action") for i in top]
            check(ids[-6:] == ["power:run", "power:lock", "shutdown", "power:suspend", "power:reboot", "power:poweroff"], "run, lock, end session and power at the end of the menu", ids)
            app_item = labels["Office"]["items"][0]
            check(str(app_item.get("icon", "")).startswith("theme:") or app_item.get("icon") is None, "the program's icon from the theme", app_item)
            before = len(lines(launch_out))
            c.send({"action": "debug_start_click", "id": app_item["id"]})
            check(wait_for(lambda: len(lines(launch_out)) > before and "office" in lines(launch_out)[-1]), "starting from the menu", lines(launch_out))
            write(os.path.join(apps, "new.desktop"), desktop_entry("New installation", script, "Categories=Game;\n"))
            check(wait_for(lambda: any(s["label"] == "Games" for s in menu_has_apps()), 6), "a new installation appears in the menu without a restart")

            # --- renaming ---
            dbg("debug_rename", item_id=iid("notes.txt"), name="notes2.txt")
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "notes2.txt")) and not os.path.exists(os.path.join(desk, "notes.txt"))), "renaming renames the file")
            check(wait_for(lambda: find("notes2.txt")), "the icon's name is updated")
            write(os.path.join(desk, "second.txt"), "x")
            wait_for(lambda: find("second.txt"))
            dbg("debug_rename", item_id=iid("notes2.txt"), name="second.txt")
            check(dialog_press(c, M, "ok"), "choosing an existing name shows an error")
            check(os.path.exists(os.path.join(desk, "notes2.txt")), "the file was not overwritten")
            dbg("debug_rename", item_id=iid("Folder"), name="Folder2")
            check(wait_for(lambda: os.path.isdir(os.path.join(desk, "Folder2", ))), "the folder was renamed")
            wait_for(lambda: find("Folder2"))
            sc = scene()
            check(find("inside.txt", sc) is not None and find("inside.txt", sc)["parent_id"] == iid("Folder2"), "the renamed folder's contents are kept")
            write(os.path.join(desk, "Folder2", "new_on_drive.txt"), "y")
            check(wait_for(lambda: find("new_on_drive.txt")), "watching the renamed folder continues")

            # --- trash ---
            dbg("debug_request_delete", item_id=iid("second.txt"))
            trash_files = os.path.join(data_home, "Trash", "files")
            check(wait_for(lambda: os.path.exists(os.path.join(trash_files, "second.txt"))), "deletion moves to the trash")
            check(os.path.exists(os.path.join(data_home, "Trash", "info", "second.txt.trashinfo")), "the trash's trashinfo")
            check(wait_for(lambda: find("second.txt") is None), "the deleted icon disappears")
            check(not os.path.exists(os.path.join(desk, "second.txt")), "the file left the desktop")

            # --- creation ---
            dbg("debug_request_create", parent_id="desktop", type="folder", name="Created", x=300, y=200)
            check(wait_for(lambda: os.path.isdir(os.path.join(desk, "Created"))), "New folder creates a folder")
            ic = wait_for(lambda: find("Created"))
            check(ic and ic.get("x") == 300 and ic.get("y") == 200, "a new icon at the chosen position", ic)
            dbg("debug_request_create", parent_id="desktop", type="file", name="empty.txt", x=10, y=300)
            check(wait_for(lambda: os.path.isfile(os.path.join(desk, "empty.txt"))), "New file creates a file")
            dbg("debug_request_create", parent_id="desktop", type="file", name="empty.txt", x=10, y=300)
            check(dialog_press(c, M, "ok"), "creating an existing one shows an error")
            dbg("debug_request_create", parent_id="desktop", type="file", name="a/b", x=10, y=300)
            check(dialog_press(c, M, "ok"), "an invalid name shows an error")
            check(not os.path.exists(os.path.join(desk, "a")), "the path was not created")

            # --- dragging ---
            wait_for(lambda: find("notes2.txt"))
            dbg("debug_drop", item_id=iid("notes2.txt"), target_id=iid("Created"), x=20, y=20)
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Created", "notes2.txt")) and not os.path.exists(os.path.join(desk, "notes2.txt"))), "dragging into a folder moves the file")
            check(wait_for(lambda: find("notes2.txt") is None or find("notes2.txt")["parent_id"] == iid("Created")), "the icon moves")
            dbg("debug_drop", item_id=iid("empty.txt"), target_id=iid("Created"), x=20, y=20, copy=True)
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Created", "empty.txt")) and os.path.exists(os.path.join(desk, "empty.txt"))), "Ctrl drag copies")
            dbg("debug_drop", item_id=iid("Created"), target_id=iid("Created"), x=20, y=20)
            time.sleep(0.4)
            check(os.path.isdir(os.path.join(desk, "Created")) and not os.path.exists(os.path.join(desk, "Created", "Created")), "a folder onto itself does nothing")
            dbg("debug_drop", item_id=iid("empty.txt"), target_id="desktop", x=444, y=111)
            ic = wait_for(lambda: (lambda i: i if i and i.get("x") == 444 else None)(find("empty.txt")))
            check(ic and ic["y"] == 111, "dragging within the same container only changes the position", ic)
            pos_file = os.path.join(home, ".config", "pkdesktop", "positions.properties")
            check(wait_for(lambda: os.path.exists(pos_file) and "444,111" in open(pos_file, encoding="utf-8").read()), "the position is saved")

            # --- dropping files from outside ---
            dbg("debug_drop_files", item_id=iid("Created"), files=[outside])
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "Created", "outside.txt"))), "a file dropped on a folder icon is copied")
            dbg("debug_drop_files", item_id=iid("Created"), files=[outside], background=True, container_id="desktop")
            check(wait_for(lambda: os.path.exists(os.path.join(desk, "outside.txt"))), "a file dropped on the desktop background is copied")
            check(wait_for(lambda: find("outside.txt")), "the copy shows on the desktop")
            before = len(lines(launch_out))
            dbg("debug_drop_files", item_id=iid("Desktop program"), files=[outside])
            check(wait_for(lambda: len(lines(launch_out)) > before and outside in lines(launch_out)[-1]), "a file dropped on a program icon opens in the program", lines(launch_out))

            # --- disk changes ---
            write(os.path.join(desk, "from_drive.txt"), "z")
            check(wait_for(lambda: find("from_drive.txt")), "a file appearing on the disk appears on the desktop")
            os.remove(os.path.join(desk, "from_drive.txt"))
            check(wait_for(lambda: find("from_drive.txt") is None), "a file removed from the disk disappears")
            shutil.rmtree(os.path.join(desk, "Folder2"))
            check(wait_for(lambda: find("Folder2") is None and find("inside.txt") is None), "a folder removed from the disk and its contents disappear")


            # --- everyday features ---
            daily(c, M, dbg, scene, find, iid, tmp, home, desk, data_home, launch_out, lines, cache, media, mountinfo, png, run, fm_out)

            # --- position memory in a new session ---
            mod.terminate()
            mod.wait(5)
            time.sleep(0.5)
            mod = start_module(sock)
            sc = wait_for(lambda: (lambda s: s if find("empty.txt", s) else None)(scene()), 15)
            ic = find("empty.txt", sc) if sc else None
            check(ic and ic.get("x") == 444 and ic.get("y") == 111, "the icon's position is kept from one session to another", ic)
        finally:
            if mod.poll() is None:
                mod.terminate()
                try:
                    mod.wait(5)
                except subprocess.TimeoutExpired:
                    mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("The module's error output:\n" + err[:1500])
    shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
