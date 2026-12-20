# Studio – a desktop built around activities, on Qonduit

*Suomeksi: [README.fi.md](README.fi.md)*

Studio is the second example of what Qonduit can do: a sleek desktop, completely different from PKDesktop, written in
Java, with a look that is entirely the module's QML. It is the finished result of PKDesktop's *Make your own desktop*
guide ([`examples/pkdesktop/docs/make-a-desktop/`](../pkdesktop/docs/make-a-desktop/index.html)) as a project of its own.

![Studio](../pkdesktop/docs/src/making/img/stage6-home.png)

- **Activities** (*Work*, *Home*, *Play*…): each has its own color that tints the whole desktop; add, rename and remove them from the bar.
- **The bar** (`bar.qml`): the Studio button, the activities with their window counts, window buttons, a clock.
- **Search** (`palette.qml`, Super+Space or the Studio button): windows, installed programs and commands from one field.
- **Cards**: notes and programs pinned to the desktop of each activity.
- **Window frames** (`frame.qml`) and a theme that follows the activity.
- **Dialogs** (`dialog.qml`): questions and message boxes in Studio's style.
- **Session**: the environment, helpers (notifications, polkit, clipboard) and autostart programs.

## Building and running

```bash
cd examples/studio
ant                                   # Qonduit (qonduit.jar + host) and dist/Studio.jar
python3 tests/test_studio.py          # test in the Xephyr display :77
```

Try it in a nested display of its own (Studio is a window manager, so do not run it on a desktop that already has one):

```bash
Xephyr :78 -screen 1280x800 &
DISPLAY=:78 java -jar dist/Studio.jar --no-autostart
```

`java -jar dist/Studio.jar` starts the host (`qonduit-host`: `QONDUIT_BIN`, `../../host/build/qonduit-host` or `PATH`)
with the resource folder `spec/`, then the module. Host options: `--windowed`, `--no-splash`, `--no-wm`, `--allow-debug`,
`--spec-dir`; module options: `--no-autostart` (or `STUDIO_AUTOSTART=0`). The module alone, against a host that is
already running: `java -cp dist/Studio.jar qonduit.studio.Studio`.

As a login session: copy `session/studio-session` to `/usr/local/bin/` (set `STUDIO_DIR` in it) and
`session/studio.desktop` to `/usr/share/xsessions/`.

## Structure

| File | Role |
|---|---|
| `Launcher.java` | starts the host and the module, and shuts the host down at the end |
| `Studio.java` | connects the parts of the module |
| `Activities.java`, `Settings.java` | activities (X11 workspaces) and the settings folder (`$XDG_CONFIG_HOME/studio`) |
| `Bar.java`, `bar.qml` | the bar: data from Java, events from QML (`HostClient.on("shell_qml_event", …)`) |
| `Palette.java`, `palette.qml`, `Apps.java` | search and the installed programs (.desktop files) |
| `Cards.java` | the cards on the desktop |
| `Look.java`, `Skin.java`, `frame.qml` | colors, theme, texts and window frames |
| `dialog.qml` | questions and message boxes (Skin sends it; without it the host shows Qt's own plain dialogs) |
| `Shortcuts.java` | keyboard shortcuts |
| `Session.java` | the session's environment, helpers and autostart |
| `spec/` | the host's resources: logo and default frame (`qml/windowframe.qml`, until Studio has sent its own) |

The guide's stage code (`examples/pkdesktop/docs/src/making/code/stage1…7/`) is a separate copy that explains the
building step by step; this project is the one that is run and developed further.
