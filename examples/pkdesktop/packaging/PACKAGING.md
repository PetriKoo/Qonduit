# Packaging – findings and decisions

*Suomeksi: [PAKETOINTI.md](PAKETOINTI.md)*

Goal: PKDesktop must be movable to another machine and start there without a build environment. Parts: the Java jar
(`PKDesktop.jar`), the C++/Qt host (`qonduit-host`) and the language-independent specification (`spec/`).

## What the host needs to run (measured)

`qonduit-host` is small (about 0.5 MB), but links dynamically to more than 80 libraries: Qt 6 (Core, Gui, Widgets,
Network, Sql), ICU, glib, freetype, harfbuzz, and curl, gnutls, krb5 and ldap pulled in by Qt6Network. Qt's SQLite
driver (`libqsqlite.so`) and the X11 plugin (`libqxcb.so`) are loaded at run time, so they do not show in the library
dependencies.

## Alternatives

| Alternative | Size | Solution | Decision |
|---|---|---|---|
| **`.deb`** (Debian, Ubuntu) | ~0.35 MB | Qt and Java come from the distribution's packages; `dpkg-shlibdeps` computes the dependencies from the host, the run-time ones are added by hand (`libqt6sql6-sqlite`, the QML modules `qml6-module-qtquick*`, a JRE) | **chosen** |
| **Portable `tar.gz`** | ~0.5 MB | the same installation tree without installing; needs Java 21 and the Qt 6 run-time libraries; the launcher checks them and gives advice | **chosen** (for other distributions) |
| Everything included (Qt + JRE) | ~150 MB | Qt libraries ~98 MB (the ICU data alone 32 MB) + a jlink run-time 46–57 MB; ties to a glibc version; `appimagetool` and `patchelf` are missing | **not now** |
| `jpackage` | ~60 MB+ | would package only the Java part; the Qt problem would remain | **no** |
| Static Qt | – | needs building Qt from source | **no** |

Maintenance is lightest when there is one and the same installation layout (`bin/`, `lib/pkdesktop/`,
`share/pkdesktop/`), and both the `tar.gz` and the `.deb` are made from the same tree (`build-dist.sh`).

## Java version

The code is compiled to **Java 21 bytecode** (`javac.source/target=21`), even though the development environment has
JDK 25. Reason: Java 21 is the default JRE of Ubuntu 24.04 and Debian 13, and Debian's lintian warns about newer
bytecode. Compiling with `--release 21` is part of the `test_package.py` test, because ant does not prevent using
classes of newer JDKs. The tests have been run with a real Java 21 run-time.

## Session (a desktop environment of its own)

`pkdesktop-session` and `/usr/share/xsessions/pkdesktop.desktop` make PKDesktop a selectable session in the login
screen (GDM, LightDM). The host works **without a window manager** (tried on a bare X server: login, desktop, menus,
question boxes and shutdown). That needed a fix: without a window manager `showFullScreen()` does not stretch the
window, so the host sets the geometry itself. There is no Wayland session; that would need a kiosk compositor (e.g.
`cage`).

## Usage

```bash
ant package                      # dist/pkdesktop-VERSION-linux-ARCH.tar.gz and dist/pkdesktop_VERSION_ARCH.deb
ant deb                          # only the .deb;  ant dist = only the tar.gz
sudo apt install ./dist/pkdesktop_VERSION_amd64.deb      # also installs Qt and Java
sudo apt remove pkdesktop                                # removal (users' data stays in ~/.pkdesktop)
python3 packaging/test_package.py                        # test of the packages (includes lintian)
```

The version is in the file `VERSION` (the host, the jar and the packages read it). The maintainer and the license are
in the files `packaging/control.in` and `packaging/copyright`; **the license is still to be decided** before
distribution.

## Limitations

- Linux only (amd64 tested). The Qt version requirement comes from the build machine's Qt
  (`libqt6core6t64 (>= 6.10.2)`), so the `.deb` suits the same or a newer distribution version; for an older
  distribution the package must be built there.
- The package has not been installed on this machine: the checks are unpacking and running from a temporary folder, an
  `apt-get -s` simulation and lintian.
- No signing and no package repository (`apt` repository).
