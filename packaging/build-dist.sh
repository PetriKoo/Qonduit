#!/usr/bin/env bash
# Rakentaa PKDesktop-paketit samasta asennuspuusta:
#   dist/pkdesktop-<versio>-linux-<arkkitehtuuri>.tar.gz   siirrettävä paketti (purku minne tahansa, bin/pkdesktop)
#   dist/pkdesktop_<versio>_<arkkitehtuuri>.deb            Debian/Ubuntu-paketti (riippuvuudet lasketaan automaattisesti)
# Käyttö:  packaging/build-dist.sh [tar|deb|all]     (oletus: all; vaatii valmiiksi:  ant jar)
set -euo pipefail
cd "$(dirname "$0")/.."

WHAT="${1:-all}"
case "$WHAT" in tar|deb|all) ;; *) echo "Käyttö: $0 [tar|deb|all]" >&2; exit 2 ;; esac

VERSION="$(tr -d '[:space:]' < VERSION)"
ARCH="$(dpkg --print-architecture 2>/dev/null || uname -m)"
JAR="dist/PKDesktop.jar"
HOST="qonduit/host/build/qonduit-host"
OUT="dist"

[ -f "$JAR" ]  || { echo "build-dist: $JAR puuttuu. Aja ensin: ant jar" >&2; exit 1; }
[ -x "$HOST" ] || { echo "build-dist: $HOST puuttuu. Aja ensin: ant build-host (vaatii Qt 6:n ja CMaken)" >&2; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/stage"

# --- asennuspuu (sama rakenne tar.gz:ssä ja .deb:ssä: bin/, lib/pkdesktop/, share/...) ---
install -d "$STAGE/bin" "$STAGE/lib/pkdesktop" "$STAGE/share/pkdesktop" "$STAGE/share/applications" \
           "$STAGE/share/doc/pkdesktop" "$STAGE/share/icons/hicolor/256x256/apps"
install -m 755 packaging/pkdesktop         "$STAGE/bin/pkdesktop"
install -m 755 packaging/pkdesktop-session "$STAGE/bin/pkdesktop-session"
install -m 755 packaging/pkdesktop-probe       "$STAGE/bin/pkdesktop-probe"
install -m 755 packaging/pkdesktop-trace-merge "$STAGE/bin/pkdesktop-trace-merge"
install -d "$STAGE/share/pkdesktop/tools"
install -m 644 qonduit/host/tools/trace-merge.py       "$STAGE/share/pkdesktop/tools/trace-merge.py"
install -m 644 "$JAR"                      "$STAGE/share/pkdesktop/PKDesktop.jar"
install -m 755 "$HOST"                     "$STAGE/lib/pkdesktop/qonduit-host"
strip --strip-unneeded "$STAGE/lib/pkdesktop/qonduit-host" 2>/dev/null || true
install -m 755 qonduit/host/build/pkprobe          "$STAGE/lib/pkdesktop/pkprobe"
strip --strip-unneeded "$STAGE/lib/pkdesktop/pkprobe" 2>/dev/null || true
cp -r spec "$STAGE/share/pkdesktop/spec"
install -m 644 packaging/picom.conf "$STAGE/share/pkdesktop/picom.conf"
install -d "$STAGE/share/man/man1"
for page in pkdesktop pkdesktop-session pkdesktop-probe pkdesktop-trace-merge; do gzip -9n -c "packaging/man/$page.1" > "$STAGE/share/man/man1/$page.1.gz"; done
gzip -9n -c packaging/changelog > "$STAGE/share/doc/pkdesktop/changelog.gz"
find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE/share" -type f -exec chmod 644 {} +
install -m 644 packaging/pkdesktop.desktop "$STAGE/share/applications/pkdesktop.desktop"
install -m 644 packaging/README-package.md "$STAGE/share/doc/pkdesktop/README.md"
install -m 644 packaging/copyright         "$STAGE/share/doc/pkdesktop/copyright"
if command -v convert >/dev/null 2>&1; then
    convert spec/logo-mark.png -resize 256x256 "PNG32:$STAGE/share/icons/hicolor/256x256/apps/pkdesktop.png"
else
    install -m 644 spec/logo-mark.png "$STAGE/share/icons/hicolor/256x256/apps/pkdesktop.png"
fi
chmod 644 "$STAGE/share/icons/hicolor/256x256/apps/pkdesktop.png"

mkdir -p "$OUT"

# --- siirrettävä tar.gz ---
if [ "$WHAT" = tar ] || [ "$WHAT" = all ]; then
    TAR="$OUT/pkdesktop-$VERSION-linux-$ARCH.tar.gz"
    tar --sort=name --owner=0 --group=0 --numeric-owner --mtime='2026-01-01 00:00:00' \
        --transform "s,^stage,pkdesktop-$VERSION," -czf "$TAR" -C "$WORK" stage
    echo "Valmis: $TAR ($(du -h "$TAR" | cut -f1))"
fi

# --- Debian-paketti ---
if [ "$WHAT" = deb ] || [ "$WHAT" = all ]; then
    command -v dpkg-deb >/dev/null 2>&1 || { echo "build-dist: dpkg-deb puuttuu (Debian/Ubuntu)" >&2; exit 1; }
    DEB_DIR="$WORK/deb"
    install -d "$DEB_DIR/DEBIAN" "$DEB_DIR/usr" "$DEB_DIR/usr/share/xsessions"
    cp -a "$STAGE/." "$DEB_DIR/usr/"
    install -m 644 packaging/pkdesktop-xsession.desktop "$DEB_DIR/usr/share/xsessions/pkdesktop.desktop"
    find "$DEB_DIR" -type d -exec chmod 755 {} +   # Debianin käytäntö: kansiot 755 (umask ei saa vuotaa pakettiin)

    # Qt- ja C-kirjastojen riippuvuudet isäntäohjelmasta (dpkg-shlibdeps tarvitsee debian/control-tiedoston)
    mkdir -p "$WORK/shl/debian"
    printf 'Source: pkdesktop\n\nPackage: pkdesktop\nArchitecture: any\n' > "$WORK/shl/debian/control"
    SHLIBS="$(cd "$WORK/shl" && dpkg-shlibdeps -O "$DEB_DIR/usr/lib/pkdesktop/qonduit-host" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')"
    [ -n "$SHLIBS" ] || { echo "build-dist: riippuvuuksia ei saatu selville (dpkg-shlibdeps)" >&2; exit 1; }
    # Ajonaikaisesti ladattavat osat eivät näy kirjastoriippuvuuksissa: Qt:n SQLite-ajuri, QML-moduulit (QML-komponentti) ja Java
    DEPENDS="$SHLIBS, libqt6sql6-sqlite, qml6-module-qtquick, qml6-module-qtquick-controls, qml6-module-qtquick-layouts, qml6-module-qtquick-shapes, qml6-module-qtquick-templates, qml6-module-qtquick-window, qml6-module-qtqml, qml6-module-qtqml-models, qml6-module-qtqml-workerscript, default-jre-headless (>= 2:1.21) | java-runtime-headless (>= 21)"

    SIZE="$(du -sk "$DEB_DIR/usr" | cut -f1)"
    sed -e "s/@VERSION@/$VERSION/" -e "s/@ARCH@/$ARCH/" -e "s/@SIZE@/$SIZE/" \
        -e "s#@DEPENDS@#$DEPENDS#" packaging/control.in > "$DEB_DIR/DEBIAN/control"
    (cd "$DEB_DIR/usr" && find . -type f -print0 | sort -z | xargs -0 md5sum | sed 's# \./# usr/#') > "$DEB_DIR/DEBIAN/md5sums"
    chmod 755 "$DEB_DIR/DEBIAN"
    chmod 644 "$DEB_DIR/DEBIAN/control" "$DEB_DIR/DEBIAN/md5sums"

    DEB="$OUT/pkdesktop_${VERSION}_${ARCH}.deb"
    dpkg-deb --root-owner-group -Zxz --build "$DEB_DIR" "$DEB" >/dev/null
    echo "Valmis: $DEB ($(du -h "$DEB" | cut -f1))"
fi
