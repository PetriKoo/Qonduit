#!/usr/bin/env python3
"""Pakettien testit: rakentaa tar.gz- ja .deb-paketin, purkaa ne ja ajaa niistä oikean käynnistyksen (ilman näyttöä).

Tarkistaa paketin sisällön, oikeudet, riippuvuudet ja asennetun rakenteen toimivuuden (isäntä ja määrittelyt löytyvät
paketin sisältä) sekä käynnistimen virheilmoitukset (Java puuttuu / liian vanha / kirjastoja puuttuu).
Vaatii valmiiksi: ant jar. Käyttö (projektin juuresta):  python3 packaging/test_package.py
"""
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "..", "..", "host", "tests"))
from testlib import Client, Results  # noqa: E402

R = Results()
check = R.check
VERSION = open(os.path.join(ROOT, "VERSION")).read().strip()
ARCH = subprocess.run(["dpkg", "--print-architecture"], capture_output=True, text=True).stdout.strip()
TAR = os.path.join(ROOT, "dist", f"pkdesktop-{VERSION}-linux-{ARCH}.tar.gz")
DEB = os.path.join(ROOT, "dist", f"pkdesktop_{VERSION}_{ARCH}.deb")


def sh(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def children(pid):
    return [int(p) for p in sh("pgrep", "-P", str(pid)).stdout.split()]


def wait_until(fn, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return None


def login_visible(sock):
    try:
        c = Client(sock)
        c.hello("pakettitesti")
        c.send({"action": "debug_state"})
        st = c.expect("debug_state")
        c.sock.close()
        return bool(st and any(w["window_id"] == "login" and w.get("screen") for w in st["windows"]))
    except OSError:
        return False


def run_installed(label, prefix):
    """Käynnistää asennetun rakenteen (prefix/bin/pkdesktop) ja varmistaa, että se toimii paketin omilla tiedostoilla."""
    work = tempfile.mkdtemp(prefix="pkw")
    run = tempfile.mkdtemp(prefix="pkt")
    os.chmod(run, 0o700)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run)
    for var in ("QONDUIT_BIN", "QONDUIT_SPEC"):
        env.pop(var, None)
    sock = os.path.join(run, "qonduit", "qonduit.sock")
    try:
        r = sh(os.path.join(prefix, "bin", "pkdesktop"), "--version", env=env, cwd=work)
        check(r.returncode == 0 and r.stdout.strip() == f"PKDesktop {VERSION}" and not r.stderr.strip(),
              f"{label}: --version ({VERSION}) ilman varoituksia", (r.stdout, r.stderr))
        p = subprocess.Popen([os.path.join(prefix, "bin", "pkdesktop"), "--windowed", "--no-splash", "--allow-debug",
                              "--users-dir", os.path.join(work, "users")],
                             cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ok = wait_until(lambda: os.path.exists(sock) and login_visible(sock))
        check(ok, f"{label}: käynnistyy ja kirjautumisruutu näkyy (cwd ilman projektia)")
        kids = children(p.pid)
        host_exe = os.path.realpath(f"/proc/{kids[0]}/exe") if kids else ""
        check(host_exe == os.path.realpath(os.path.join(prefix, "lib", "pkdesktop", "qonduit-host")),
              f"{label}: käytössä on paketin oma isäntä", host_exe)
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(8)
            exited = True
        except subprocess.TimeoutExpired:
            p.kill()
            exited = False
        check(exited and (not kids or wait_until(lambda: not os.path.exists(f"/proc/{kids[0]}"), 4)),
              f"{label}: SIGTERM sammuttaa käynnistimen ja isännän")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(run, ignore_errors=True)


def wrapper_errors(prefix):
    """Käynnistimen virheilmoitukset, kun riippuvuudet puuttuvat (valekomennoilla)."""
    stubs = tempfile.mkdtemp(prefix="pks")
    try:
        wrapper = os.path.join(prefix, "bin", "pkdesktop")
        base = {"HOME": stubs, "PATH": stubs + ":/usr/bin:/bin"}
        # Java puuttuu: PATH, jossa on vain tarvittavat perustyökalut
        tools = os.path.join(stubs, "tools")
        os.makedirs(tools)
        for t in ("bash", "readlink", "dirname", "sed", "grep", "ldd", "cat"):
            os.symlink(shutil.which(t), os.path.join(tools, t))
        r = sh("/bin/bash", wrapper, env={"HOME": stubs, "PATH": tools})
        check(r.returncode == 1 and "Java" in r.stderr and "puuttuu" in r.stderr, "Java puuttuu: selkeä virhe", r.stderr)
        # liian vanha Java
        old = os.path.join(stubs, "java")
        open(old, "w").write('#!/bin/sh\necho \'openjdk version "17.0.1" 2021-10-19\' >&2\n')
        os.chmod(old, 0o755)
        r = sh(wrapper, env=base)
        check(r.returncode == 1 and "liian vanha" in r.stderr, "liian vanha Java: selkeä virhe", r.stderr)
        # kirjastoja puuttuu
        os.remove(old)
        for name, body in (("java", '#!/bin/sh\necho \'openjdk version "25.0.1" 2026-01-01\' >&2\n'),
                           ("ldd", "#!/bin/sh\necho '\\tlibqt6fake.so.6 => not found'\n")):
            open(os.path.join(stubs, name), "w").write(body)
            os.chmod(os.path.join(stubs, name), 0o755)
        r = sh(wrapper, env=base)
        check(r.returncode == 1 and "libqt6fake" in r.stderr and "apt install" in r.stderr,
              "kirjastoja puuttuu: virhe luettelee ne ja neuvoo asennuksen", r.stderr)
        r = sh(wrapper, env=dict(base, QONDUIT_BIN=os.path.join(stubs, "ei-ole")))
        check(r.returncode == 1 and "Isäntäohjelmaa ei löydy" in r.stderr, "isäntä puuttuu: virhe", r.stderr)
    finally:
        shutil.rmtree(stubs, ignore_errors=True)


def main():
    r = sh("bash", os.path.join(ROOT, "packaging", "build-dist.sh"), "all", cwd=ROOT)
    check(r.returncode == 0, "paketit rakentuvat", r.stderr[-300:])
    if r.returncode != 0:
        return R.summary()
    # Java 21 -rajapinta: ant kääntää -source/-target-valinnoilla, jotka eivät estä uudempien JDK-luokkien käyttöä
    rel = tempfile.mkdtemp(prefix="pkr")
    srcs = [os.path.join(d, f) for top in ("src", "test") for d, _, fs in os.walk(os.path.join(ROOT, top)) for f in fs if f.endswith(".java")]
    r21 = sh("javac", "--release", "21", "-d", rel, *srcs)
    shutil.rmtree(rel, ignore_errors=True)
    check(r21.returncode == 0, "koodi kääntyy Java 21 -rajapintaa vasten (javac --release 21)", r21.stderr[-300:])
    for script in ("pkdesktop", "pkdesktop-session", "build-dist.sh"):
        check(sh("bash", "-n", os.path.join(ROOT, "packaging", script)).returncode == 0, f"{script}: shell-syntaksi kunnossa")

    tmp = tempfile.mkdtemp(prefix="pkp")
    try:
        # ---------- tar.gz ----------
        tdir = os.path.join(tmp, "tar with space")          # polussa välilyönti
        os.makedirs(tdir)
        check(sh("tar", "-xzf", TAR, "-C", tdir).returncode == 0, "tar.gz purkautuu")
        top = os.path.join(tdir, f"pkdesktop-{VERSION}")
        check(os.path.isdir(top), "tar.gz: juurikansio pkdesktop-<versio>", os.listdir(tdir))
        for rel in ("bin/pkdesktop", "bin/pkdesktop-session", "lib/pkdesktop/qonduit-host", "share/pkdesktop/PKDesktop.jar",
                    "share/pkdesktop/spec/types.xml", "share/pkdesktop/spec/logo.png", "share/pkdesktop/spec/icons/user.png",
                    "share/applications/pkdesktop.desktop", "share/doc/pkdesktop/README.md", "share/doc/pkdesktop/changelog.gz",
                    "share/man/man1/pkdesktop.1.gz", "share/man/man1/pkdesktop-session.1.gz",
                    "share/icons/hicolor/256x256/apps/pkdesktop.png"):
            check(os.path.isfile(os.path.join(top, rel)), f"tar.gz: {rel}")
        check(os.access(os.path.join(top, "bin", "pkdesktop"), os.X_OK) and os.access(os.path.join(top, "lib/pkdesktop/qonduit-host"), os.X_OK),
              "tar.gz: ohjelmat ovat suoritettavia")
        run_installed("tar.gz", top)
        wrapper_errors(top)

        # ---------- .deb ----------
        fields = {k: sh("dpkg-deb", "-f", DEB, k).stdout.strip() for k in ("Package", "Version", "Architecture", "Depends", "Installed-Size")}
        check(fields["Package"] == "pkdesktop" and fields["Version"] == VERSION and fields["Architecture"] == ARCH,
              "deb: paketin nimi, versio ja arkkitehtuuri", fields)
        for dep in ("libqt6widgets6", "libqt6network6", "libqt6sql6 ", "libqt6gui6", "libqt6core6t64", "libqt6sql6-sqlite", "libqt6quickwidgets6", "qml6-module-qtquick-controls",
                    "java-runtime-headless (>= 21)", "libc6"):
            check(dep in fields["Depends"] + " ", f"deb: riippuvuus {dep.strip()}", fields["Depends"])
        check(fields["Installed-Size"].isdigit() and int(fields["Installed-Size"]) > 100, "deb: Installed-Size", fields["Installed-Size"])

        root = os.path.join(tmp, "deb-root")
        os.makedirs(root)
        check(sh("dpkg-deb", "-x", DEB, root).returncode == 0, "deb purkautuu")
        usr = os.path.join(root, "usr")
        for rel in ("bin/pkdesktop", "bin/pkdesktop-session", "lib/pkdesktop/qonduit-host", "share/pkdesktop/PKDesktop.jar",
                    "share/pkdesktop/spec/types.xml", "share/xsessions/pkdesktop.desktop", "share/applications/pkdesktop.desktop",
                    "share/doc/pkdesktop/copyright", "share/icons/hicolor/256x256/apps/pkdesktop.png"):
            check(os.path.isfile(os.path.join(usr, rel)), f"deb: usr/{rel}")
        session = open(os.path.join(usr, "share/xsessions/pkdesktop.desktop"), encoding="utf-8").read()
        check("Exec=pkdesktop-session" in session and "[Desktop Entry]" in session and "Name=PKDesktop" in session,
              "deb: X-istuntomerkintä", session)
        launcher = open(os.path.join(usr, "share/applications/pkdesktop.desktop"), encoding="utf-8").read()
        check("Exec=pkdesktop --windowed" in launcher and "Icon=pkdesktop" in launcher, "deb: sovelluskuvake ja käynnistin")

        bad = []
        for dirpath, dirs, files in os.walk(root):
            for name in dirs + files:
                p = os.path.join(dirpath, name)
                mode = os.lstat(p).st_mode
                if mode & (stat.S_IWGRP | stat.S_IWOTH):
                    bad.append((os.path.relpath(p, root), oct(mode & 0o777)))
        check(not bad, "deb: ei ryhmälle tai muille kirjoitettavia tiedostoja", bad[:3])
        owners = sh("dpkg-deb", "-c", DEB).stdout
        check(all(" root/root " in line for line in owners.splitlines() if line.strip()), "deb: kaikki tiedostot root/root-omistuksessa")
        md5 = subprocess.run(["bash", "-c", "mkdir -p c && cd c && dpkg-deb -e %s . && cd .. && md5sum -c c/md5sums" % DEB],
                             capture_output=True, text=True, cwd=root)
        check(md5.returncode == 0 and "FAILED" not in md5.stdout, "deb: md5sums täsmäävät", md5.stdout[-200:] + md5.stderr[-200:])
        check(not re.search(r"\.\./|^/", "\n".join(l.split()[-1] for l in owners.splitlines() if l.strip())), "deb: ei vaarallisia polkuja")

        if shutil.which("lintian"):
            lint = sh("lintian", "--tag-display-limit", "0", DEB)
            check(lint.returncode == 0 and not lint.stdout.strip(), "deb: lintian ilman huomautuksia", lint.stdout[:400])

        run_installed("deb", usr)
        wrapper_errors(usr)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
