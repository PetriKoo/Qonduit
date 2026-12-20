# Qonduit – project instructions

The user speaks Finnish and writes only Java (does not want to maintain C++). **Answer in Finnish.** The repository's
documentation, comments, messages and user interfaces (PKDesktop's too) are in English (Finnish copies: `*.fi.md`).

## Architecture

**Qonduit is the main project (the repository root). PKDesktop (`examples/pkdesktop/`) is an example of what can be
done with Qonduit, and Java is an example language: a module can be written in any language.** Qonduit must not depend
on PKDesktop.

Qonduit (root):
- `host/` – the C++/Qt 6 host `qonduit-host` (Unix socket + NDJSON, its own X11 window management, QML user interface,
  tray, monitors); tests `host/tests/` (Python, `testlib.py`, `run_all.py`).
- `protocol.md` – *Qonduit protocol* (`protocol.fi.md` is a Finnish copy that may lag behind).
  `java/src/qonduit/client/` – the Java client; `java/src/qonduit/demo/` – small examples.
- `python/qonduit/` – the Python client (standard library only), `python/examples/` – examples; test
  `host/tests/test_python_client.py`.
- `build.xml` (`ant` = qonduit.jar + host, `ant examples` = also PKDesktop and Studio), `VERSION`, [README](README.md).

PKDesktop (`examples/pkdesktop/`, a NetBeans project; commands are run in that folder):
- `spec/` – the language-independent idea: SPEC.md, types.xml, demo.xml, conformance.xml,
  theme/strings/menus/screens/windows/keys*.xml, `qml/`, icons. **Changes to PKDesktop start here.** Qonduit's tests use
  this as the host's resource folder (`testlib.SPEC`, `QONDUIT_TEST_SPEC`).
- `src/pkdesktop/` – the UI-free Java engine (types, data model, storage, users) + the launcher `PKDesktop` (finds the
  host `../../host/build/qonduit-host` and gives it `--spec-dir spec`).
- `src/pkdesktop/app/` – modules: `PKDesktopModule` (object desktop, login) and `SessionModule` (`--session`, an
  ordinary desktop session: .desktop menu, ~/Työpöytä, trash, drives, clipboard, monitors). `src/pkdesktop/demo/` –
  `ObjectDesktopDemo`.
- `tests/` – PKDesktop's Python tests on top of Qonduit and `tests/run_all.py` (also Qonduit's tests and the Java tests).
- `docs/` – guides (see below). `packaging/` – packaging (do not touch unless asked).

Studio (`examples/studio/`, an Ant project; commands are run in that folder): the finished desktop of the guide *Make
your own desktop* as an example of its own. `src/qonduit/studio/` (module + `Launcher`, which starts the host), `spec/`
(the host's resources: logo and default frame; the questions are in `dialog.qml`), `session/` (session script and
.desktop), `tests/test_studio.py` (Xephyr :77). `ant` = Qonduit + `dist/Studio.jar`. The guide's stage code
(`examples/pkdesktop/docs/src/making/code/`) is separate: a change to one does not carry over to the other by itself.

## Principles

- **The host is dumb**: C++ only shows what comes from the socket. Logic, texts, menus, QML sources and decisions
  belong to Java. Do not add content or decision-making to the host; native code only as a necessary fallback.
- Protocol changes first to `protocol.md` (the version rises on breaking changes), PKDesktop's spec changes to the
  `examples/pkdesktop/spec/` folder.
- The Java target is 21 (`javac.source/target=21`, no preview features).
- XML comments must not contain the string `--`.
- Read `$HOME` from the environment (`user.home` does not follow it).

## Do not do unasked

- Do not build packages (`ant package`, .deb/tar.gz), do not bump the VERSION file or the changelog, do not bring up
  the license.
- Do not mention these in task lists or summaries (as gaps or "not done" items).

## Building and tests

```bash
ant                                       # at the root: qonduit.jar + host
ant examples                              # at the root: also PKDesktop (jar and test classes) and Studio
python3 host/tests/run_all.py [-j N] [--retries 1] [testname ...]   # Qonduit's tests (must not depend on PKDesktop's Java code)
python3 host/tests/test_xxx.py            # a single Qonduit test

cd examples/pkdesktop
ant jar compile-test                      # Qonduit + PKDesktop + Java test classes; module/launcher tests need this
python3 tests/run_all.py [-j N] [--retries 1] [--build] [--no-java] [testname ...]   # all: Qonduit + PKDesktop + Java
python3 tests/test_xxx.py                 # a single PKDesktop test (uses ../../host/tests/testlib.py)
```

If ant complains about the property `platforms.JDK_23.home`:
`ant -Dplatforms.JDK_23.home=/usr/lib/jvm/java-25-openjdk-amd64 jar`.

Build requirements: JDK 21+, Ant, CMake, g++, Qt 6 (Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus,
qt6-declarative-dev), xcb. Tests run without a display (`debug_*` hooks, `--allow-debug`) or in Xephyr.

## Testing safely (important)

- The user's real session **is** PKDesktop (:0), and Claude's shell runs inside it.
- **Never kill processes by name** (`pkill -x qonduit-host`, `pkill -x pkhost`, `pkill -f ...`) – it has once killed
  the user's real session. Kill only PIDs you started yourself (`$!`), and first check in `ps` the difference between
  `host/build/qonduit-host` and the installed `/usr/lib/pkdesktop/pkhost` (old name) or
  `/usr/lib/pkdesktop/qonduit-host`. Start test hosts with `timeout -s KILL ...`. If you kill the PKDesktop launcher
  (Java) with SIGKILL, the host it started stays alive: kill that too by its PID.
- X11/window management tests use the persistent Xephyr **:77** instance (`PKTEST_DISPLAY`); do not close it between
  tests. If the user's session ends, Xephyr dies with it – start it again.
- Never test on the real display or in the real `~/.pkdesktop`: use temporary XDG/HOME folders and `--users-dir` /
  `--file`. The `pkdesktop-session` tests write `~/.cache/pkdesktop/session.log` unless `XDG_CACHE_HOME`/`HOME` is
  overridden.
- Unix socket path < 108 characters → the tests' run folders are `/tmp/pk*`; clean them up.
- After a crashed host the socket file may remain: wait for the connection to succeed, not for the file to exist.
- In the shell's environment `QONDUIT_BIN` may point to the installed host, and then the tests run the old binary and
  not the new changes. Run the tests at the root with `QONDUIT_BIN=$PWD/host/build/qonduit-host python3
  host/tests/…`. (The old `PKHOST_BIN` variable is no longer read.)
- Post-mortem of crashes: `~/.cache/pkdesktop/session.log` and `~/.xsession-errors.old`.

## C++ pitfalls

- Shared mutable state (e.g. `g_ext`) goes into a named namespace + an `inline` variable in a *Internal.h header, not
  into an anonymous namespace (every translation unit would get its own copy).
- `Qt::Popup` QML views do not get key focus when the host is the WM → `PopupGuard` closes them on an outside click and
  feeds the keys (`host.keyPressed`); popup QMLs use `handleKey`.
- A QML load error silently falls back to the fallback – check stderr.
- `objectName`s in Repeater delegates of a QML view must be unique (`findObject`).
- ASAN run: `cmake -DCMAKE_CXX_FLAGS=-fsanitize=address` in a /tmp folder of its own.

## Guides

The guides are in the PKDesktop example's folder; the paths below are relative to `examples/pkdesktop/`. `docs/opas/`
(fi), `docs/guide/` (en), `docs/step-by-step/` (en) and `docs/make-a-desktop/` (en) are generated: edit the sources
`docs/src/<guide>/<language>/<page>.html` (+ `<guide>/site.json`, `src/style.css`) and run `python3 docs/build.py`; do
not edit the output folders by hand. In the `extending` guide always change the page in both languages
(`docs/src/extending/fi/` and `en/`). `python3 docs/build.py --check` checks that the outputs are up to date and the
links work. The step-by-step guide's pages use light markup (`markup: fences`: code fences, `{{include}}`,
`{{patch name}}`); its Java/QML changes are files in `docs/src/step-by-step/code/` (patches.py, java/,
e2e_window_menu.py) and `python3 docs/check_guide_code.py [--e2e]` checks them – run it when you change code the guide
modifies (HostUi, WmPolicy, SessionModule, Menu, SessionTools). The make-a-desktop guide's (`docs/src/making/`) code is
in stages `code/stage1…7/` (complete files, `{{stage N file}}` and `{{diff N file}}`), the host changes in
`code/patches.py` and the tests in `stageN/test_stage.py`; the screenshots (`docs/src/making/img/`) are taken by
`QONDUIT_BIN=$PWD/../../host/build/qonduit-host python3 docs/src/making/code/screenshots.py [stage…]` from the
persistent Xephyr :77 display (no new Xephyr instances), and `docs/build.py` copies them to the outputs;
`python3 docs/check_making.py [--test]` checks the stages (changes to HostUi, PKDesktop.java and the Qonduit protocol
can break them).

More: [README.md](README.md), [host/README.md](host/README.md) (source layout, tests),
[examples/pkdesktop/README.md](examples/pkdesktop/README.md),
[examples/pkdesktop/spec/SPEC.md](examples/pkdesktop/spec/SPEC.md).
