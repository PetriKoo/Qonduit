# PKDesktop – an example of using Qonduit

*Suomeksi: [README.fi.md](README.fi.md)*

PKDesktop is a complete desktop written in Java on top of [Qonduit](../../README.md): an example of what Qonduit can
do. Run the commands in this folder (`examples/pkdesktop`); Qonduit is two levels up (`../..`).

A fast **object desktop** that looks like an operating system's desktop: objects (person, product, order…) are icons,
containers (group, order…) open like folders into windows, and icons are dragged from one container to another –
**moving is the default, Ctrl copies**. Types, fields, rules, summaries and drop questions are defined in
[`spec/types.xml`](spec/types.xml), not in code. The user interface texts are in the same folder (`strings.xml`, `screens.xml`, `menus.xml`).

## Running

```bash
ant jar                         # builds Qonduit first (../../host/build/qonduit-host, qonduit.jar), then PKDesktop
java -jar dist/PKDesktop.jar    # opens full screen: logo → login → desktop
java -jar dist/PKDesktop.jar --windowed      # in an ordinary window
```

In NetBeans, **Run** opens the desktop in a window (`application.args=--windowed`), and **Build** builds the host too.
Leave full screen with *Sammuta* (shut down) in the start menu or with Alt+F4. The first start creates the first user;
every user has a desktop of their own (`~/.pkdesktop/users/<id>/`).

An ordinary desktop session (no login and no object model: a start menu from `.desktop` files, `~/Työpöytä`,
trash, disks, multiple monitors): `java -jar dist/PKDesktop.jar --session`.

Requirements: JDK 21+, Ant, CMake, g++ (Ninja recommended), xcb and Qt 6 (Widgets, Network, Sql + the SQLite driver,
Qml/Quick/QuickWidgets i.e. `qt6-declarative-dev`, DBus). The host is looked for in the Qonduit folder
(`../../host/build/qonduit-host`); another location: the environment variable `QONDUIT_BIN`. The launcher gives the host
this folder's `spec/` folder as its resource folder (`--spec-dir`).

## Packages

```bash
ant package                                          # dist/pkdesktop-VERSION-linux-amd64.tar.gz + dist/pkdesktop_VERSION_amd64.deb
sudo apt install ./dist/pkdesktop_VERSION_amd64.deb   # installs Qt and Java too; command: pkdesktop
```

The `.deb` also installs the X session **PKDesktop**, which can be chosen on the login screen (a desktop environment
of its own, with no other window manager). The portable `tar.gz` is unpacked anywhere and started with `bin/pkdesktop`.
Details, alternatives and limits: [`packaging/PACKAGING.md`](packaging/PACKAGING.md). The version is in `VERSION`.

## Structure

| Part | What it is |
|---|---|
| [`spec/`](spec/SPEC.md) | **The idea of the program**, independent of language: behaviour, `types.xml`, the example desktop, icons, logo, conformance tests; the protocol is Qonduit's [`protocol.md`](../../protocol.md) |
| [`../../`](../../README.md) | **Qonduit**, which PKDesktop runs on: a "dumb" C++/Qt desktop host – full screen, icons, windows, dragging, taskbar, X11 window manager, system tray; the look is QML sent by Java |
| `src/pkdesktop/` | The Java **engine**: types, data model, summaries, storage, users; the launcher `PKDesktop` |
| `src/pkdesktop/app/` | The PKDesktop module: the engine on top of the host (drops, questions, login) |
| `src/pkdesktop/demo/` | An example that uses PKDesktop's engine (`ObjectDesktopDemo`) |
| `tests/` | PKDesktop's tests on top of Qonduit and `tests/run_all.py` (Qonduit's tests too) |
| [`packaging/`](packaging/PACKAGING.md) | `.deb` and `tar.gz` packaging, launcher, X session, man pages, package test |

The host draws and moves things; **the Java module owns the data and the rules**. Adding a new type takes one line in
`spec/types.xml`. The same idea can be repeated in any language: the definition and `spec/conformance.xml` are
language-independent.

## Guides

- **Make your own desktop** (English): designing and coding your own desktop from scratch in seven runnable stages (the example desktop *Studio*): [`docs/make-a-desktop/`](docs/make-a-desktop/index.html).
- **Build your own Linux desktop environment** (English): installing PKDesktop as a login session, and features on the level of LXDE: [`docs/step-by-step/`](docs/step-by-step/index.html).
- **Extending guide** (how to add features to the desktop): [`docs/guide/`](docs/guide/index.html) (English) and [`docs/opas/`](docs/opas/index.html) (Finnish).

The sites are built from sources in `docs/src/` (pages per language; order and file names in `site.json`; a shared `style.css`):

```bash
python3 docs/build.py           # builds the sites
python3 docs/build.py --check   # checks that the output matches the sources, the languages' pages match and links work
python3 docs/check_guide_code.py [--e2e]   # Step by step guide's Java changes: do they apply and compile; --e2e runs them against the real host (Xephyr :77)
python3 docs/check_making.py [--test]      # Make your own desktop guide's stages 1–7: do they compile; --test runs each stage's test against the real host
```

Edit only the files in `docs/src/` – the output folders are overwritten.

## Tests

```bash
ant jar                                     # module, launcher and package tests need the jar
python3 tests/run_all.py -j 4 --retries 1   # all tests (Qonduit, PKDesktop, Java) with a summary (X11 tests run serially)
python3 ../../host/tests/test_menus.py      # a single Qonduit test
python3 tests/test_module.py                # a single PKDesktop test
```

The X11 and window manager tests need Xephyr (a persistent instance on :77), xdotool and wmctrl; the rest run without a
display. The Java engine's tests (`test/pkdesktop`: ConformanceTest, UserStoreTest, SessionTest) are part of the same run.
Working notes and the rules for testing safely: [`CLAUDE.md`](../../CLAUDE.md). Details: [`../../host/README.md`](../../host/README.md).
