# Qonduit host – a C++/Qt desktop host for modules

*Suomeksi: [README.fi.md](README.fi.md)*

Qonduit is a "dumb" desktop: it draws the full screen, the wallpaper, the taskbar and the windows with Qt, but contains
no business logic. **Programs (modules) can be written in any language**; the examples are Java and Python, and they
talk to the host over a Unix socket. Protocol: [`protocol.md`](../protocol.md).

```
 Java module   ──┐                     ┌── windows, taskbar, clock
 Python module ──┼── Unix socket ──────┤   (C++ / Qt 6, qonduit-host)
 (any language)──┘   JSON lines        └── large tables straight from SQLite
```

A crash of one module closes only its windows; the desktop and the other modules carry on.

## Quick start: the PKDesktop example on top of the host

```bash
cd examples/pkdesktop
ant jar                        # once (builds Qonduit first: the host and qonduit.jar)
java -jar dist/PKDesktop.jar   # host (full screen) + PKDesktop module with one command
java -jar dist/PKDesktop.jar --windowed        # in an ordinary window
./start.sh --windowed          # same as above, shorter
```

The launcher ([`PKDesktop`](../examples/pkdesktop/src/pkdesktop/PKDesktop.java)) starts the host and runs the module in
the same Java process; when one ends, it shuts the other down cleanly. Host options (`--windowed`, `--no-splash`,
`--spec-dir`, `--allow-debug`) go to the host, the rest to the module (`--users-dir`, `--file`, `--session`).

At startup the host shows a logo on a black background. **The login screen and the welcome screen are not the host's
code**: the PKDesktop module shows them as the host's full-screen views
([`LoginUi`](../examples/pkdesktop/src/pkdesktop/app/LoginUi.java), protocol chapter 8): **the look is QML**
([`spec/qml/login.qml`](../examples/pkdesktop/spec/qml/login.qml) and `welcome.qml`, chapter 13), the logic Java. The
texts and timings are in [`spec/screens.xml`](../examples/pkdesktop/spec/screens.xml), colors and sizes in the theme
(`spec/theme.xml`), the start menu in `spec/menus.xml`. **The module checks the credentials**
([`UserStore`](../examples/pkdesktop/src/pkdesktop/UserStore.java): PBKDF2 hashes, case-insensitive user names) and
loads the user's own desktop `~/.pkdesktop/users/<user>/desktop.xml`.

The PKDesktop module ([`PKDesktopModule`](../examples/pkdesktop/src/pkdesktop/app/PKDesktopModule.java)) is **the spec
engine as a Java module** (no user interface of its own): `spec/types.xml` (types, fields, acceptance), summaries,
drop questions (`<on-drop>`), actions and storage (`spec/demo.xml` the first time). The host draws the icons and
windows; the module decides about drops and saves every change. For development and tests: `--file path.xml` skips
the login and uses one file, `--users-dir dir` moves the user data elsewhere. A previously saved
`~/.pkdesktop/host/desktop.xml` moves to the only user at the first login. A new type is still added only to
`types.xml`. The field form opens with a double click on a non-container (changes are saved at once).

## Building and running

Requires: Qt 6 (Widgets, Network, Sql + the SQLite driver, Qml/Quick/QuickWidgets: `qt6-declarative-dev`, DBus),
libxcb (`libxcb1-dev`), CMake, Ninja and g++.

```bash
cmake -S host -B host/build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build host/build
host/build/qonduit-host                # full screen; quit: Start → Shut down (or Alt+F4, or SIGTERM/Ctrl-C)
host/build/qonduit-host --windowed     # in an ordinary window (development)
```

Options: `--windowed`, `--no-splash` (skip the logo screen), `--no-wm` (no window management), `--spec-dir <dir>`,
`--monitors`, `--no-tray`, `--allow-debug` (tests only).

## Window management (X11)

Qonduit also works as an **X11 window manager** ([`WindowManager`](src/WindowManager.cpp)): when no other manager is
running (its own X session, `pkdesktop-session`), other programs' windows (xterm, Firefox...) become desktop windows:
frame and title, dragging, resizing, minimizing, a taskbar button, click to focus and closing (`WM_DELETE_WINDOW`,
`kill` if needed). When another manager is running (e.g. development inside another desktop) Qonduit works as before
and does not manage other windows. Wayland sessions are not supported. The host handles the fast things (frames,
dragging, focus); **the rules are up to Java**: the module gets events about other programs' windows
(`host.wm().onWindowAdded(...)`), can move, maximize and close them (`moveResize`, `setState`, `close`) and decide with
rules how new windows are placed (`setRules`, `WmRule`: centering, size, maximizing, no frame, no taskbar button). The
PKDesktop module reads its rules from [`spec/windows.xml`](../examples/pkdesktop/spec/windows.xml);
[`TilingDemo`](../java/src/qonduit/demo/TilingDemo.java) is a 60-line example of a window manager that tiles windows in
a grid. The frame colors come from the theme (`frame_*`). **Shortcuts, workspaces and layouts** are also up to Java: the
PKDesktop module reads them from [`spec/keys.xml`](../examples/pkdesktop/spec/keys.xml)
([`WmPolicy`](../examples/pkdesktop/src/pkdesktop/app/WmPolicy.java)): Super+1–4 switches workspace, Super+Shift+1–4
moves a window, Alt+Tab cycles windows, Super+t switches layout (free → grid → master + stack), Super+q closes,
Super+Up maximizes. Edit the file or write a policy of your own (`host.wm().setKeys(...)`, `onKey`, `WmLayouts`).
Protocol: chapter 12.

## Hello World

The smallest module: a window with a text and a button
([`HelloWorld.java`](../java/src/qonduit/demo/HelloWorld.java)):

```java
try (HostClient host = HostClient.connect( "HelloWorld" )) {          // 1. connect to the host
    AtomicInteger clicks = new AtomicInteger();
    HostWindow window = host.window( "main", "Hello world" ).size( 320, 160 )   // 2. describe the window
            .add( Ui.label( "greeting", "Hello world!" ) )
            .add( Ui.button( "hello", "Press me" ) );
    window.onClick( "hello", e ->                                      // 3. react to the user
            window.setText( "greeting", "Pressed " + clicks.incrementAndGet() + " times" ) );
    window.onClose( host::stop );                                      // closing the window ends the module
    window.show();                                                     // 4. show the window
    host.run();                                                        // 5. handle the events
}
```

To run: start the host (`host/build/qonduit-host --windowed`) and then
`java -cp java/dist/qonduit.jar qonduit.demo.HelloWorld`. The module draws nothing itself: it tells the host the
window's contents and gets the user's actions back. One line of JSON per message travels on the wire (protocol:
`protocol.md`).

## Writing a Java module

The Java library is the package `qonduit.client` (`java/src/qonduit/client/`, `java/dist/qonduit.jar`; also included
in PKDesktop's jar):

```java
try (HostClient host = HostClient.connect("Inventory")) {
    HostWindow w = host.window("main", "Inventory").size(600, 400)
        .add(Ui.textInput("query").placeholder("Search..."))
        .add(Ui.button("search", "Search"))
        .add(Ui.table("results").stretch(1).inline(List.of("Code", "Name"), rows));

    w.onClick("search", e -> {                       // e.text("query") = the field's value
        w.setTable("results", columns, findRows(e.text("query")));
    });
    w.onRowActivated("results", e -> System.out.println(e.row()));
    w.onClose(() -> { try { host.close(); } catch (IOException ignored) {} });
    w.show();
    host.run();                                      // handles events until the connection ends
}
```

A working example: [`java/src/qonduit/demo/InventoryDemo.java`](../java/src/qonduit/demo/InventoryDemo.java).
Run it against a running host: `java -cp java/dist/qonduit.jar qonduit.demo.InventoryDemo`.

The same in Python: [`python/README.md`](../python/README.md) and
[`python/examples/inventory.py`](../python/examples/inventory.py).

Handlers run in the `host.run()` thread; commands (`w.setText(...)` etc.) can be sent from any thread. For large
tables (hundreds of thousands of rows) write an SQLite file into the `host.cacheDir()` directory and use
`Ui.table(...).sqlite("file.sqlite", "SELECT ...")` – the data does not go through the socket. Instructions and safety
limits: protocol chapter 5. (The JDK has no SQLite driver; add e.g. sqlite-jdbc to the module's own project.)

## Object desktop (icons, containers, dragging)

The host has PKDesktop's object desktop built in: icons on the desktop, **containers open as windows**, icons are
dragged from one container to another (**moving is the default, Ctrl copies**), and the target is highlighted green or
red depending on whether it accepts the type. The host draws and moves; **the Java module owns the data and the
rules**:

```java
DesktopApi desk = host.desktop();
desk.type("person").icon("user.png").creatable().define();
desk.type("group").icon("group.png").container().accepts("person").creatable().define();
desk.add("g1", "group", "users");                       // an object on the desktop
desk.add("p1", "g1", "person", "Matti", null, null);    // an object in a container

desk.onDrop(drop -> {                                   // the user dropped an icon
    desk.move(drop.itemId(), drop.targetId(), drop.x(), drop.y());
    drop.accept();                                      // or drop.reject()
});
desk.onOpen(id -> ...);                                 // double click on a non-container
desk.onDeleteRequest(id -> ...);                        // menu "Delete…" or Delete
desk.onCreateRequest(req -> ...);                       // menu "New …"
host.prompt("Quantity", "How many?", "1", answer -> ...);   // a question during a drop
```

A complete example (group + person asks for a role, order + product asks for a quantity and computes the total):
[`src/pkdesktop/demo/ObjectDesktopDemo.java`](../examples/pkdesktop/src/pkdesktop/demo/ObjectDesktopDemo.java).
Protocol: chapter 7. The host checks the basic drop rules itself (type, cycle, same module), so the module only gets
possible drops – but it still checks its own rules.

## QML look

The contents of a window or a full-screen view can be written **in QML**:
`Ui.qml("ui", qmlText).data(Map.of("count", 0))`. The look and animations are QML, the logic Java: the QML only sees
`host.data` (values set by the module, bindable) and `host.send(name, value)` (an event for Java, `onQmlEvent`). The
host runs the QML in a restricted engine (allowed imports, no network and no files). Example:
[`QmlDemo`](../java/src/qonduit/demo/QmlDemo.java); protocol: chapter 13. PKDesktop's login, welcome screen and **the
object's field form** are QML ([`spec/qml/form.qml`](../examples/pkdesktop/spec/qml/form.qml), logic
[`FormUi`](../examples/pkdesktop/src/pkdesktop/app/FormUi.java)): a scrolling list, Tab/Enter navigation, undo/redo, a
copy/paste menu, editors and validation by field kind (number, multi-line, image preview), renaming a field in place,
and deleting with undo. **Report, confirmation and question windows** are QML too
([`spec/qml/dialog.qml`](../examples/pkdesktop/spec/qml/dialog.qml),
[`Dialogs`](../examples/pkdesktop/src/pkdesktop/app/Dialogs.java)): a look that matches the theme, Enter = the default
button, Esc = cancel, the border's close button = cancel, long text scrolls and the question window has a text field;
the windows open in the middle (`create_window`'s `center`). The host's own `message_box` and `prompt` commands remain
available to other modules. **The shutdown confirmation** (Start → Shut down, Alt+F4, `request_shutdown`) is a QML
window that the module sends (`set_shell_qml`, [`spec/qml/shutdown.qml`](../examples/pkdesktop/spec/qml/shutdown.qml),
`ShutdownDialog` in Shell.cpp): colors from the theme, texts from the language pack, the focus initially on the safe
choice (No), Esc and Enter do not shut down; without a module QML Qt's ordinary dialog is used. In tests the form is
driven with the commands `debug_qml_type`, `debug_qml_key` and `debug_qml_invoke`.

**The taskbar, the start menu, the shutdown confirmation, the object name editor, the new object name question,
context menus, window frames, the icon pane, the status line, the drag ghost, tooltips, the wallpaper and the host's
message and question windows** are QML that the module sends over the socket (`set_shell_qml`, protocol 13.6;
[`spec/qml/taskbar.qml`](../examples/pkdesktop/spec/qml/taskbar.qml),
[`spec/qml/startmenu.qml`](../examples/pkdesktop/spec/qml/startmenu.qml),
[`spec/qml/rename.qml`](../examples/pkdesktop/spec/qml/rename.qml),
[`spec/qml/newname.qml`](../examples/pkdesktop/spec/qml/newname.qml),
[`spec/qml/contextmenu.qml`](../examples/pkdesktop/spec/qml/contextmenu.qml),
[`spec/qml/windowframe.qml`](../examples/pkdesktop/spec/qml/windowframe.qml),
[`spec/qml/iconpane.qml`](../examples/pkdesktop/spec/qml/iconpane.qml), Java
[`ShellUi`](../examples/pkdesktop/src/pkdesktop/app/ShellUi.java)): the host does not read them itself (except the
default `qml/windowframe.qml` in the spec directory), but gives them the state (windows, workspaces, colors) and carries
out the events. Without a module (or after it ends) the host uses its own fallbacks. The splash screen (`Splash`) is
the host's own, because it shows before any module has connected; `create_window` components are the protocol's native
widgets (QML alternative: the `qml` component). With several monitors the shell covers all monitors (`--monitors` gives
the monitors by hand), see protocol 12.3b.

**Notification area (system tray)**: StatusNotifierItem (D-Bus; icons, tooltips, `dbusmenu` menus, clicks and the
wheel) and XEmbed (old programs) show in the taskbar QML, see protocol chapter 13.7. The host is the
StatusNotifierWatcher if there is no other; with a desktop environment's watcher it works as a client. `--no-tray` /
`QONDUIT_TRAY=0` turns it off. Dependency: `libqt6dbus6`.

## Source layout (`host/src`)

| Files | Contents |
|---|---|
| `main.cpp`, `Server.cpp`, `ServerWindows.cpp` | startup and options; server, connection and message dispatch; windows, views, window management commands, message and question windows, object commands (`ServerInternal.h`: the test command context `DebugCtx`) |
| `ServerDebug.cpp`, `ServerDebugQml.cpp`, `ServerDebugPane.cpp` | test commands (only with `--allow-debug`): dispatch and general state and menu commands, driving QML views, driving the icon pane and input |
| `Shell.cpp`, `Desktop.cpp`, `Splash.cpp` | the shell (windows, shutdown, buses), the desktop area and wallpaper, the splash screen (`ShellInternal.h` shared include lines); the taskbar is a top-level window of its own above the frames |
| `FrameWindow.cpp/.h` | the window frame: every window (programs' and modules') has its own top-level X window (`FrameWindow`) that the compositor sees separately; `FrameRegistry` keeps the list and the active window. Positions are in the desktop viewport's coordinates |
| `TaskBar.cpp`, `TaskBarTray.cpp`, `TaskBarStartMenu.cpp` | the taskbar (QML sync, clock, tasks), the notification area's buttons and embedding slots, the start menu |
| `WindowManager.cpp` + `WindowManager{Api,Hints,Workspaces,Keys,Tray}.cpp` | X11 window management: the core (events), commands and rules, size hints, full screen and docks, workspaces, shortcuts, XEmbed and ARGB icons (`WindowManagerInternal.h` shared definitions) |
| `WindowFrame.cpp` | the window's QML frame, resizing from the edges, multi-monitor maximizing |
| `ItemPane.cpp`, `ItemPaneRename.cpp`, `ItemPaneQml.cpp`, `ContainerView.cpp` | the icon pane: layout, selection and input; name editing; QML painting; the container window (`ItemPaneInternal.h`: icon, ghost, scroll bar) |
| `ObjectDesktop.cpp`, `Scene.cpp`, `ObjectDesktopMenus.cpp`, `ObjectDesktopOverlays.cpp`, `ObjectDesktopIcons.cpp` | the object desktop: types, objects, dropping and deleting; the object model (`Scene`); menus and the context menu; ghost, tooltip, status line and name question; icons (`ObjectDesktopInternal.h`) |
| `UiBuilder.cpp`, `Screens.cpp` | the components of module windows, full-screen views |
| `QmlView.cpp`, `QmlDialog.cpp`, `ShellQml.cpp` | the QML view and sandbox, the QML dialog, the modules' QML layers (`set_shell_qml`) |
| `TrayHost.cpp`, `Theme.cpp`, `Menus.cpp` | the StatusNotifierItem bus, theme and language pack, menu models |

## Desktop settings (PKDesktop)

The PKDesktop module reads its settings from the file `settings.properties` (in the user data's `host` folder; when
started with `--file`, next to the file): `zoom` (icon size level 0–4 = 75–200 %, default 1; saved when the icon size
is changed from the menu or with Ctrl+wheel), `tray.hidden` (programs to hide from the notification area,
StatusNotifierItem `Id`s separated by commas) and `tray.order` (the icons' order by `Id`). A missing file = defaults.

## Modules in the start menu

Add a file `~/.config/qonduit/modules/inventory.json`:

```json
{"name": "Inventory", "command": ["java", "-jar", "/path/inventory.jar"], "cwd": "/path"}
```

The host sets the environment variable `QONDUIT_SOCKET` for the modules it starts.

## An ordinary desktop environment (`--session`)

`java -jar examples/pkdesktop/dist/PKDesktop.jar --session` (in an X session `pkdesktop-session`) starts PKDesktop as
an ordinary desktop environment without login and the object model:

- **The start menu** is made of the installed programs found in the same `.desktop` files as in other desktop
  environments (`$XDG_DATA_HOME/applications`, `$XDG_DATA_DIRS/*/applications`, Flatpak and Snap): by category
  (Office, Internet, Games…), with names and icons in the user's language. `NoDisplay`, `Hidden`,
  `OnlyShowIn`/`NotShowIn` (the environment's name is `PKDesktop`) and `TryExec` are respected, and the `Exec` field
  codes (`%f %F %u %U %i %c %k`) and `Terminal=true` work. The menu updates when programs are installed or removed. At
  the end are *Home folder* and *End session*.
- **The desktop** shows the files, folders and `.desktop` programs of the desktop folder (`XDG_DESKTOP_DIR` from
  `~/.config/user-dirs.dirs`, e.g. `~/Työpöytä`; otherwise `~/Desktop`). A double click opens a file with its default
  program (`xdg-open`), a folder as a window (its contents are read on opening) and starts a program. F2 renames,
  Delete moves to the trash (`$XDG_DATA_HOME/Trash`, the freedesktop.org specification), dragging into a folder moves
  (Ctrl copies), files dropped from a file manager are copied (a file dropped on a program's icon opens in the
  program), and the empty spot menu's *New…* creates a file or a folder. Changes on disk (inotify) show at once, and the
  icons' positions are remembered (`~/.config/pkdesktop/positions.properties`).
- **Everyday functions:** a trash can on the desktop (empty/full icon, restore, delete permanently, empty; drag into
  the trash), mounted drives on the desktop (unmount from the menu), Ctrl+C/X/V for files (the clipboard works with
  other programs too), copying in the background (a big copy does not freeze the desktop), right-click menus (Open
  with…, Properties, Open terminal here, Set as wallpaper, Show hidden), changing the wallpaper, start menu search
  (type), Run command (Alt+F2), Lock, Suspend, Restart, Shut down, the shortcuts in `spec/keys-session.xml` (Super+L
  lock, Ctrl+Alt+T terminal, Super+E file manager, Print screenshot, volume, brightness and media keys), starting a
  notification daemon, a polkit agent and a clipboard manager when needed (`xfce4-clipman`, `copyq`, `parcellite`…;
  text survives when the program that copied it closes), and exporting the display and environment to programs
  activated by D-Bus.
- **Several monitors:** every monitor has a desktop of its own (its own wallpaper and icons; files in the folder
  `<desktop folder>/.PKDesktop/monitor-<monitor>`), the taskbar is on the primary monitor, and the primary monitor can
  be chosen from the empty spot's menu ("Set as primary monitor: …"; the choice is remembered).
- **Log:** the session's errors, traces of host crashes (signal and stack traces) and the exit code are written to the
  file `~/.cache/pkdesktop/session.log` (the previous session: `session.log.1`).
- **Temporary debug log:** `pkdesktop-session` sets `QONDUIT_WM_TRACE=1`, and then the host logs the conversation
  between window management and the programs to the file `~/.cache/pkdesktop/wm-trace.log` (X11 events, ICCCM/EWMH
  messages, sizes and positions, `_NET_FRAME_EXTENTS`, synthetic ConfigureNotify and Expose messages, and the state of
  every window after 0.1, 0.4, 1.5 and 4 seconds: the sizes of the X window and the Qt container, the mapping state and
  the color of three points, i.e. whether the content has been painted). To turn it off: remove the line from the
  script or set `QONDUIT_WM_TRACE=0`; elsewhere the file's path can be changed with the variable
  `QONDUIT_WM_TRACE_FILE`.
- **Autostart:** `~/.config/autostart/*.desktop` and `$XDG_CONFIG_DIRS/autostart` are started at the beginning of the
  session (`--no-autostart` skips them).
- Programs get the environment variables `XDG_CURRENT_DESKTOP=PKDesktop` and `XDG_SESSION_DESKTOP=PKDesktop`.

Code: `examples/pkdesktop/src/pkdesktop/app/SessionModule.java` (menu, launching), `FolderDesktop.java` (desktop
folder), `AppEntries.java` (.desktop files), `FileOps.java` (file operations, trash), `DirWatcher.java` (inotify).

## Customizing the look and settings (the user's own spec folder)

Window frames, the taskbar, menus and colors are QML and XML settings sent by the module (`spec/`), not a Qt style.
The installed package's defaults can be overridden per user in the folder `~/.config/pkdesktop/spec/` (or
`$XDG_CONFIG_HOME/pkdesktop/spec/`): a file in that folder wins over the package's own file of the same name, and the
rest come as before.

```bash
pkdesktop --init-user-spec      # copies the editable default files into the folder (existing ones are not overwritten)
```

Then edit the files and log in again; deleting a file restores the default. The most common ones:

- `theme.xml`: colors (`frame_active`, `frame_active_text`, `frame_inactive`, `frame_inactive_text`, `taskbar_*`,
  `accent`…), sizes (`taskbar_height`, `icon_size`…), font and wallpaper
- `qml/windowframe.qml`: the look of the window frame (title bar height `titleHeight`, border `border`, buttons)
- `qml/taskbar.qml`, `qml/startmenu.qml`, `qml/contextmenu.qml`, `qml/iconpane.qml`, `qml/wallpaper.qml`: the taskbar,
  menus, icon pane and background
- `strings.xml` and `screens.xml`: texts; `keys.xml` and `keys-session.xml`: shortcuts; `menus.xml`: menus;
  `windows.xml`: rules for other programs' windows

The module writes a line to the log (`~/.cache/pkdesktop/session.log`) for every overridden file. Invalid QML shows in
the same log, and the default stays in use. Other programs' own Qt settings (their internal styles) are decided
separately (`QT_QPA_PLATFORMTHEME`, `qt6ct`).

## Tests

**All at once:** `python3 host/tests/run_all.py` runs Qonduit's tests (`host/tests/test_*.py`) and prints a summary;
the exit code is 1 if any fails. Options: name parts limit the tests (`run_all.py selection wm`), `--skip part`,
`--build` (builds first with `ant -f build.xml`), `-j 4` (non-X tests in parallel; X11 tests share the persistent
Xephyr and always run one after another), `--retries 1` (a failed test is run again, and one that then passes is marked
flaky), `--list`, `-v`. An application can use the same runner for its own tests: `run_all.main(dirs=…, java=…,
build=…, required=…)`. Individual tests:

```bash
python3 host/tests/test_protocol.py          # windows, components, tables, safety limits, isolation
python3 host/tests/test_objects.py           # object desktop: objects, drops, rules, copy, delete
python3 host/tests/test_screens.py           # full-screen views: creation, errors, closing, cleanup
python3 host/tests/test_qml.py               # QML component: binding, events, sandbox, QmlDemo
python3 host/tests/test_virtual.py           # virtualized icons: adding 50 000 objects, scrolling, selection, deleting
python3 host/tests/test_filedrop.py          # dropping files from a file manager onto an icon
python3 host/tests/test_refs.py              # icon references, tooltip, container_open, background drop, menu icons
python3 host/tests/test_desktops.py          # multi-monitor desktops: monitors event, primary monitor, a monitor's own desktop container (Xephyr)
python3 host/tests/test_popupkeys.py         # the start menu with real X11 input: closing, arrows, search (Xephyr)
python3 host/tests/test_icons.py             # the modules' own icons: define_icon, limits, isolation, IconDemo
python3 host/tests/test_rename.py            # renaming an object: menu, F2, edit field
python3 host/tests/test_selection.py         # selecting several icons, selection rectangle, group drop and delete
python3 host/tests/test_shutdown_dialog.py   # shutdown confirmation (QML): opening, texts, default No, Esc, Enter, Yes
python3 host/tests/test_shutdown.py          # shutdown by signals, socket cleanup, stale socket
python3 host/tests/test_hello.py             # the HelloWorld example: window, button, clean exit
python3 host/tests/test_python_client.py     # the Python client and its examples against the real host
python3 host/tests/test_wm.py                # X11 window management in Xephyr: focus, closing, events, rules, TilingDemo (needs Xephyr, xdotool, wmctrl, openbox; uses the persistent Xephyr :77, which is not closed – `PKTEST_DISPLAY` changes the display)
```

**The PKDesktop example's tests** are in `examples/pkdesktop/tests/` (run in the `examples/pkdesktop` folder).
`python3 tests/run_all.py` runs Qonduit's tests, PKDesktop's own tests and the Java tests (`ConformanceTest`,
`UserStoreTest`, `SessionTest`; `--no-java` leaves them out, `--build` runs `ant jar compile-test`):

```bash
python3 tests/test_module.py                         # the PKDesktop module against the real host (needs `ant jar`)
python3 tests/test_module_login.py                   # login as a Java view, users and per-user desktops
python3 tests/test_session.py                        # ordinary desktop environment: .desktop programs, desktop folder, trash, clipboard, drives, actions (needs `ant jar`)
python3 tests/test_session_monitors.py               # the PKDesktop session with several monitors: per-monitor folders and choosing the primary (Xephyr)
python3 tests/test_userspec.py                       # the user's own spec folder: --init-user-spec and overriding (needs `ant jar`)
python3 tests/test_launcher.py                       # the `java -jar` launcher: finding the host, clean shutdown, errors
python3 tests/test_menus_module.py                   # the PKDesktop module's menus: login, starting from the menu, types.xml
python3 tests/test_spec_defaults.py                  # spec/theme.xml and strings.xml match the host's defaults (except the name)
python3 tests/test_wm_policy.py                      # PKDesktop's window rules (windows.xml) and policy (keys.xml) in Xephyr
```

The tests run the host without a display (`QT_QPA_PLATFORM=offscreen`). They cover the handshake, components and
events, tables (also a 100 000-row SQLite table), safety limits, isolation of a crashing module and the object desktop
(also the local drop rules and a load of 5 000 objects).

## Security

- The socket and the cache directory are in `$XDG_RUNTIME_DIR/qonduit/` (permissions 0700, the owner is checked).
- SQLite is opened read-only, only from the cache directory, only as a single `SELECT` statement.
- Windows and components are limited (depth 16, 5 000 components, a line at most 16 MiB).
- The protocol has no authentication: any process of the same user can join as a module.

## Limitations

- Passwords travel between the host and the module in the same user's Unix socket; the files are not protected at the
  operating system level (the same limitation as `SPEC.md` chapter 5.1).
- Dropping an icon onto another icon is not supported (only onto panes).
- Components: label, text_input, text_area, button, checkbox, combo_box, table_view, vbox/hbox/group/spacer, clock,
  image, qml.
- A module cannot prevent a window from closing (it only gets the notice `window_closed`).
