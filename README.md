# Qonduit

*Suomeksi: [README.fi.md](README.fi.md)*

Qonduit is a "dumb" Qt host and a bus for driving it. The C++/Qt 6 program `qonduit-host` draws the full-screen
desktop, windows, the taskbar, menus and QML views, and acts as an X11 window manager. All logic, texts and decisions
come from **modules**, separate programs that talk to the host over a Unix socket: one line of JSON per message
([`protocol.md`](protocol.md)).

**A module can be written in any language** that can use a Unix socket and JSON. Client libraries are ready for
Java (`qonduit.client`) and [Python](python/README.md) (`python/qonduit`, standard library only).
The host's own tests drive it directly from Python ([`host/tests/testlib.py`](host/tests/testlib.py)).

```python
import qonduit
from qonduit import ui

with qonduit.connect("Hello") as host:
    win = host.window("main", "Hello world").size(320, 160)
    win.add(ui.label("Hello world!", id="greeting"), ui.button("hello", "Press me"))
    win.on_click("hello", lambda e: win.set_text("greeting", "Pressed!"))
    win.on_close(host.stop)
    win.show()
    host.run()
```

```
 module (Java)    ──┐                     ┌── full screen, windows, taskbar, menus
 module (Python)  ──┼── Unix socket ──────┤   (qonduit-host, C++ / Qt 6)
 module (other)   ──┘   JSON lines        └── X11 window manager, QML views, system tray
```

## What can you build with it

Two complete desktops in this repository are written in Java on top of Qonduit, and they look nothing alike: the host
has no opinion about the look, everything comes from the module.

| | |
|---|---|
| [**Studio**](examples/studio/README.md) | A sleek desktop built around activities: its own bar, search palette, cards, window frames and dialogs, all QML sent by Java |
| [**PKDesktop**](examples/pkdesktop/README.md) | An object desktop (people, products, orders as icons you drag between containers) and an ordinary desktop session with a start menu, trash, disks and multiple monitors |

![Studio](examples/pkdesktop/docs/src/making/img/stage6-home.png)

## Contents

| Path | Contents |
|---|---|
| [`protocol.md`](protocol.md) | *Qonduit protocol*: messages, components, object desktop, theme, menus, window management, QML |
| [`host/`](host/README.md) | The C++/Qt host `qonduit-host` and its tests (`host/tests/`) |
| `java/src/qonduit/client/` | Java client (`HostClient`, `HostWindow`, `Ui`, `Menu`, `DesktopApi`, `HostWm`, …) |
| `java/src/qonduit/demo/` | Small Java examples (`HelloWorld`, `InventoryDemo`, `QmlDemo`, `TilingDemo`, `IconDemo`) |
| [`python/`](python/README.md) | Python client (`qonduit`, `qonduit.ui`) and examples (`hello.py`, `inventory.py`) |
| [`examples/studio/`](examples/studio/README.md) | **Studio**, example desktop (Java) |
| [`examples/pkdesktop/`](examples/pkdesktop/README.md) | **PKDesktop**, example desktop (Java), with guides on extending it and on making your own desktop |
| `VERSION` | Qonduit's version |

## Building

```bash
ant              # Java client (java/dist/qonduit.jar) and the host (host/build/qonduit-host)
ant jar          # Java client only
ant host         # host only
ant examples     # also the examples PKDesktop (examples/pkdesktop/dist/PKDesktop.jar) and Studio (examples/studio/dist/Studio.jar)
```

Requirements: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus,
`qt6-declarative-dev`), xcb.

Try Studio in a nested display (it is a window manager, so do not start it on a desktop that already has one):

```bash
ant examples
Xephyr :78 -screen 1280x800 &
DISPLAY=:78 java -jar examples/studio/dist/Studio.jar --no-autostart
```

## Tests

```bash
python3 host/tests/run_all.py -j 4 --retries 1   # Qonduit's tests with a summary (X11 tests run serially in Xephyr :77)
python3 host/tests/test_protocol.py              # a single test
```

The tests use the PKDesktop example's `spec/` folder as the host's resource folder (`QONDUIT_TEST_SPEC` changes it).
PKDesktop's own tests: [`examples/pkdesktop/README.md`](examples/pkdesktop/README.md). Working notes and the rules
for testing safely: [`CLAUDE.md`](CLAUDE.md).

## Runtime names

| What | Value |
|---|---|
| Program | `qonduit-host` |
| Socket | `$XDG_RUNTIME_DIR/qonduit/qonduit.sock`, environment variable `QONDUIT_SOCKET` |
| Cache | `$XDG_RUNTIME_DIR/qonduit/cache` |
| Start menu modules | `~/.config/qonduit/modules/*.json` |
| Environment variables | `QONDUIT_BIN` (host path for launchers and tests), `QONDUIT_SPEC` (resource folder), `QONDUIT_TRAY`, `QONDUIT_QML_GL`, `QONDUIT_ICON_THEME`, `QONDUIT_WM_TRACE`, `QONDUIT_WM_TRACE_FILE` |

The host reads its logo, the default window frame and icons from a resource folder (`--spec-dir`, `QONDUIT_SPEC` or the
nearest `spec/` folder above the program). Everything else, from the taskbar to the dialogs, is sent by the module.
The launchers of PKDesktop and Studio pass their own `spec/` folder.

## Language

Everything is in English: the APIs, the protocol specification, the code and its comments, the host's default texts,
the tests, Studio and the guides (listed in [`examples/pkdesktop/README.md`](examples/pkdesktop/README.md)). Finnish copies
of some documents are kept as `*.fi.md`, and the extending guide also exists in Finnish. PKDesktop's user-visible texts
live in the example's `spec/` folder (`strings.xml`, `screens.xml`, `menus.xml`, `types.xml`), so translating its user
interface is a matter of editing those files.
