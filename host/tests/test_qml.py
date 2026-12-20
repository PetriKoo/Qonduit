#!/usr/bin/env python3
"""The QML component (protocol.md chapter 13): loading, host.data binding, host.send events, errors, the sandbox
(imports, forbidden identifiers, no network or files), reloading and limits. Runs the host without a display (software rendering).

Usage (from the project's root):  python3 host/tests/test_qml.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, QONDUIT_JAR, running_host, Client, Results

R = Results()
check = R.check

BASIC = """import QtQuick
Rectangle {
    id: root
    color: "#223344"
    property string shown: host.data.title ? host.data.title : "none"
    property int count: host.data.count !== undefined ? host.data.count : -1
    Text { anchors.centerIn: parent; text: root.shown; color: "white" }
    MouseArea { anchors.fill: parent; onClicked: host.send("click", {x: 5, list: [1, 2], text: "ä"}) }
}"""


def window(c, qml, wid="w", extra=None, **comp):
    comps = [dict({"type": "qml", "id": "q", "source": qml}, **comp)] + (extra or [])
    c.send({"action": "create_window", "window_id": wid, "title": "QML", "width": 320, "height": 240, "layout": "vbox", "components": comps})


def prop(c, name, wid="w", target="q"):
    c.send({"action": "debug_qml", "window_id": wid, "target_id": target, "property": name})
    m = c.expect("debug_qml")
    return m["value"] if m else None


def click(c, x=20, y=20, wid="w", target="q"):
    c.send({"action": "debug_qml_click", "window_id": wid, "target_id": target, "x": x, "y": y})


def windows(c):
    c.send({"action": "debug_state"})
    return [w["window_id"] for w in c.expect("debug_state")["windows"]]


def error_for(c, qml, **comp):
    window(c, qml, wid="e", **comp)
    e = c.expect("error")
    return e


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        c.hello("qml")

        # --- basic operation ---
        window(c, BASIC, data={"title": "Start"})
        time.sleep(0.8)
        check(c.recv(0.2) is None and "w" in windows(c), "a QML window is created without an error")
        check(prop(c, "shown") == "Start", "the host.data initial value shows in the QML", prop(c, "shown"))
        click(c)
        e = c.expect("user_action")
        check(e and e["action_type"] == "qml_event" and e["target_id"] == "q" and e["name"] == "click"
              and e["value"] == {"x": 5, "list": [1, 2], "text": "ä"} and e["window_id"] == "w", "host.send: an event and a JSON value for the module", e)

        # --- data: merging, a single key, removal ---
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data", "value": {"title": "New", "count": 3}})
        time.sleep(0.3)
        check(prop(c, "shown") == "New" and prop(c, "count") == 3, "set_property data updates the bindings", (prop(c, "shown"), prop(c, "count")))
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data.count", "value": 7})
        time.sleep(0.2)
        check(prop(c, "count") == 7 and prop(c, "shown") == "New", "data.<key> sets one value, the others stay")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data.title", "value": None})
        time.sleep(0.2)
        check(prop(c, "shown") == "none", "null removes a key")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "data", "value": "not an object"})
        check(c.expect("error")["code"] == "bad_qml", "data must be an object")
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "text", "value": "x"})
        check(c.expect("error")["code"] == "bad_property", "other properties cannot be set")

        # --- reloading ---
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "source",
                "value": "import QtQuick\nItem { property string shown: 'second' }"})
        time.sleep(0.5)
        check(c.recv(0.2) is None and prop(c, "shown") == "second", "source replaces the QML", prop(c, "shown"))
        c.send({"action": "set_property", "window_id": "w", "target_id": "q", "property": "source", "value": "import QtQuick\nItem { broken: }"})
        e = c.expect("error")
        check(e and e["code"] == "bad_qml" and prop(c, "shown") == "second", "an invalid source is rejected, the old one stays in effect", e)

        # --- QML errors at creation ---
        for name, qml, extra in [("syntaxerror", "import QtQuick\nRectangle { color: }", {}),
                                 ("unknown type", "import QtQuick\nNonExistentType { }", {}),
                                 ("the root is not an Item", "import QtQml\nQtObject { }", {}),
                                 ("no QtQuick import", "Rectangle { }", {}),
                                 ("an import not allowed", "import QtQuick\nimport QtWebEngine\nItem { }", {}),
                                 ("a file import", "import QtQuick\nimport \"path\"\nItem { }", {}),
                                 ("a tool module", "import QtQuick\nimport Qt.labs.platform\nItem { }", {}),
                                 ("the Dialogs module", "import QtQuick\nimport QtQuick.Dialogs\nItem { }", {}),
                                 ("pragma", "pragma Singleton\nimport QtQuick\nItem { }", {}),
                                 ("XMLHttpRequest", "import QtQuick\nItem { Component.onCompleted: { var r = new XMLHttpRequest() } }", {}),
                                 ("createQmlObject", "import QtQuick\nItem { Component.onCompleted: Qt.createQmlObject('import QtQuick; Item {}', this) }", {}),
                                 ("openUrlExternally", "import QtQuick\nItem { Component.onCompleted: Qt.openUrlExternally('http://x') }", {}),
                                 ("eval", "import QtQuick\nItem { Component.onCompleted: eval('1') }", {}),
                                 ("too long", "import QtQuick\nItem { property string s: '" + "x" * 300000 + "' }", {})]:
            e = error_for(c, qml)
            check(e and e["code"] == "bad_qml", f"error: {name}", e)
        check("e" not in windows(c), "an invalid window does not stay visible")
        window(c, "not QML", wid="e")
        e = c.expect("error")
        check(e["code"] in ("bad_qml", "bad_window"), "source is not QML text", e)
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "id": "q"}]})
        check(c.expect("error")["code"] == "bad_qml", "source missing")
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "source": BASIC}]})
        check(c.expect("error")["code"] == "bad_window", "id missing")
        c.send({"action": "create_window", "window_id": "e", "title": "x", "width": 100, "height": 100, "layout": "vbox",
                "components": [{"type": "qml", "id": "q", "source": BASIC, "data": "x"}]})
        check(c.expect("error")["code"] == "bad_qml", "data not an object at creation")

        # --- allowed imports and Controls ---
        ok = """import QtQuick 2.15
import QtQuick.Controls
import QtQuick.Layouts as L
import QtQml.Models
// a comment and an empty line before the code

/* a block */
Item {
    Button { id: b; text: "Press"; anchors.fill: parent; onClicked: host.send("button") }
}"""
        window(c, ok, wid="c")
        time.sleep(1.0)
        check(c.recv(0.2) is None and "c" in windows(c), "allowed imports (version, as, Controls, Layouts, Models) are accepted")
        click(c, 30, 20, wid="c")
        e = c.expect("user_action")
        check(e and e["name"] == "button", "a Controls button works", e)

        # --- sandbox: no network, no files ---
        sandbox = """import QtQuick
Item {
    Image { source: "http://127.0.0.1:9/x.png"; onStatusChanged: if (status === Image.Error) host.send("img", "network") }
    Image { source: "file:///etc/hostname"; onStatusChanged: if (status === Image.Error) host.send("img", "file") }
    Image { source: "file:///usr/share/pixmaps/missing.png"; onStatusChanged: if (status === Image.Error) host.send("img", "file2") }
}"""
        window(c, sandbox, wid="s")
        seen = set()
        end = time.time() + 5
        while time.time() < end and len(seen) < 3:
            m = c.recv(0.5)
            if m and m.get("event") == "user_action" and m.get("name") == "img":
                seen.add(m["value"])
        check(seen == {"network", "file", "file2"}, "network and file URLs blocked (Image.status = Error)", seen)

        # a data: URL (an embedded image) works despite the network block
        import base64
        png = base64.b64encode(open(os.path.join(SPEC, "logo-mark.png"), "rb").read()).decode()
        window(c, "import QtQuick\nItem { Image { source: 'data:image/png;base64," + png + "'; onStatusChanged: if (status === Image.Ready) host.send('data-image') } }", wid="d")
        seen = None
        end = time.time() + 4
        while time.time() < end and seen is None:
            m = c.recv(0.5)
            if m and m.get("name") == "data-image": seen = m
        check(seen is not None, "an image loaded from a data: URL works (Image.Ready)")

        # --- event limits and run-time errors ---
        limits = """import QtQuick
Item {
    MouseArea { anchors.fill: parent; onClicked: {
        host.send("too-big", "x".repeat(70000));
        host.send("", 1);
        host.send("a".repeat(65), 1);
        host.send("ok", {a: 1});
    } }
    Component.onCompleted: { host.send("ajo", 1); nonExistingFunction() }
}"""
        window(c, limits, wid="l")
        msgs = []
        end = time.time() + 2
        while time.time() < end:
            m = c.recv(0.3)
            if m: msgs.append(m)
        errs = [m for m in msgs if m.get("action_type") == "qml_error"]
        check(errs and "nonExistingFunction" in errs[0]["message"], "run-time error: qml_error to the module", errs)
        click(c, wid="l")
        names = []
        end = time.time() + 2
        while time.time() < end:
            m = c.recv(0.3)
            if m and m.get("action_type") == "qml_event": names.append(m["name"])
        check(names == ["ok"], "a too large value and invalid names are dropped, a valid one goes through", names)

        # --- several components in the same window, shared fields ---
        c.send({"action": "create_window", "window_id": "m", "title": "Multi", "width": 400, "height": 300, "layout": "vbox", "components": [
            {"type": "text_input", "id": "field", "text": "value"},
            {"type": "qml", "id": "a", "source": BASIC, "data": {"title": "A"}},
            {"type": "qml", "id": "b", "source": BASIC, "data": {"title": "B"}},
            {"type": "button", "id": "button", "text": "Press"}]})
        time.sleep(1.0)
        check(prop(c, "shown", "m", "a") == "A" and prop(c, "shown", "m", "b") == "B", "two QML components, each with its own data")
        c.send({"action": "set_property", "window_id": "m", "target_id": "b", "property": "data", "value": {"title": "B2"}})
        time.sleep(0.3)
        check(prop(c, "shown", "m", "a") == "A" and prop(c, "shown", "m", "b") == "B2", "a data update concerns only the target")
        c.send({"action": "debug_click", "window_id": "m", "target_id": "button"})
        e = c.expect("user_action")
        check(e and e["form_state"] == {"field": "value"}, "form_state contains only the input fields (not the QML)", e)

        # --- full-screen view ---
        c.send({"action": "create_screen", "screen_id": "scr", "layout": "vbox", "components": [{"type": "qml", "id": "q", "source": BASIC, "data": {"title": "Screen"}}]})
        time.sleep(1.0)
        check(c.recv(0.2) is None and prop(c, "shown", "scr") == "Screen", "QML works in a full-screen view too")
        c.send({"action": "close_window", "window_id": "scr"})

        # --- center: the window opens in the middle of the desktop area ---
        c.send({"action": "debug_pane_info", "container_id": "desktop"})
        area = c.expect("debug_pane_info")
        c.send({"action": "create_window", "window_id": "mid", "title": "Centered", "width": 300, "height": 200, "layout": "vbox", "center": True,
                "components": [{"type": "qml", "id": "q", "source": "import QtQuick\nItem { }"}]})
        time.sleep(0.5)
        c.send({"action": "debug_state"})
        mid = next(w for w in c.expect("debug_state")["windows"] if w["window_id"] == "mid")
        check(abs(mid["x"] + mid["width"] / 2 - area["view_width"] / 2) <= 2 and abs(mid["y"] + mid["height"] / 2 - area["view_height"] / 2) <= 2,
              "center: the window is centered on the desktop area", (mid, area["view_width"], area["view_height"]))
        c.send({"action": "create_window", "window_id": "nomid", "title": "Cascade", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "qml", "id": "q", "source": "import QtQuick\nItem { }"}]})
        time.sleep(0.4)
        c.send({"action": "debug_state"})
        nomid = next(w for w in c.expect("debug_state")["windows"] if w["window_id"] == "nomid")
        check(nomid["x"] % 10 == 0 and (abs(nomid["x"] + nomid["width"] / 2 - area["view_width"] / 2) > 2 or abs(nomid["y"] + nomid["height"] / 2 - area["view_height"] / 2) > 2),
              "without the center option the window is cascaded (not centered)", nomid)

        # --- closing and cleanup ---
        c.send({"action": "close_window", "window_id": "w"})
        time.sleep(0.3)
        check("w" not in windows(c), "closing a QML window works")
        b = Client(sock_path)
        b.hello("second")
        window(b, BASIC, wid="x", data={"title": "T"})
        time.sleep(0.8)
        b.sock.close()
        time.sleep(0.5)
        check("x" not in windows(c), "when the module ends its QML windows go away")
        c.send({"action": "debug_state"})
        check(c.expect("debug_state", 5) is not None, "the host still answers")

    # --- a Java module: QML look, Java logic (QmlDemo) ---
    jar = QONDUIT_JAR
    if os.path.exists(jar):
        with running_host() as (sock_path, cache, run):
            c = Client(sock_path)
            c.hello("observer")
            demo = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", jar, "qonduit.demo.QmlDemo"],
                                    env=dict(os.environ, QONDUIT_SOCKET=sock_path), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            try:
                end = time.time() + 15
                while time.time() < end and "main" not in windows(c):
                    time.sleep(0.3)
                time.sleep(1.0)
                cid = None
                c.send({"action": "debug_state"})
                for w in c.expect("debug_state")["windows"]:
                    if w["window_id"] == "main":
                        cid = w["client_id"]
                check(cid is not None, "QmlDemo opened a window")
                def dprop(name):
                    c.send({"action": "debug_qml", "client_id": cid, "window_id": "main", "target_id": "ui", "property": name})
                    return c.expect("debug_qml")["value"]
                check(dprop("count") == 0, "the initial value from Java (host.data.count)", dprop("count"))
                for i in range(3):
                    c.send({"action": "debug_qml_click", "client_id": cid, "window_id": "main", "target_id": "ui", "x": 5, "y": 5})
                    time.sleep(0.4)
                check(dprop("count") == 3, "QML clicks go to Java and back (3 clicks)", dprop("count"))
                check(demo.poll() is None, "QmlDemo keeps running")
            finally:
                demo.terminate()
                err = demo.stderr.read().decode().strip()
                check("error" not in err.lower(), "QmlDemo gets no errors", err[:300])
    return R.summary()


sys.exit(main())
