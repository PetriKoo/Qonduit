#!/usr/bin/env python3
"""Ajaa Qonduitin isäntätestit (qonduit/host/tests/test_*.py) ja tulostaa yhteenvedon.

Käyttö (projektin juuresta):
  python3 qonduit/host/tests/run_all.py                 kaikki Qonduitin testit
  python3 qonduit/host/tests/run_all.py selection wm    vain nimet, joissa on jokin annetuista osista (esim. test_selection, test_wm)
  python3 qonduit/host/tests/run_all.py --skip tray     jätä pois testit, joiden nimessä on osa
  python3 qonduit/host/tests/run_all.py --build         rakenna ensin (ant -f qonduit/build.xml: qonduit.jar ja isäntä)
  python3 qonduit/host/tests/run_all.py -j 4            ei-X-testit rinnakkain (X11-testit jakavat pysyvän Xephyrin ja ajetaan aina peräkkäin)
  python3 qonduit/host/tests/run_all.py --retries 1     epäonnistunut testi ajetaan uudelleen (paljastaa satunnaisesti epäonnistuvat)
  python3 qonduit/host/tests/run_all.py --list          listaa testit ja lopeta

Sovellus voi käyttää tätä ajuria omille testeilleen: main(dirs=[...], java=[...], build=[...], required=[...])
(PKDesktop: tests/run_all.py).

Testi tulkitaan läpimenneeksi, kun sen viimeinen rivi on "N läpi, 0 epäonnistui" (tai "Kaikki … läpi"; OHITETAAN, kun työkalut puuttuvat) ja paluukoodi on 0.
Paluukoodi on 1, jos yksikin testi epäonnistuu. X11-testit käyttävät pysyvää Xephyriä (PKTEST_DISPLAY, oletus :77), jota ei suljeta.
"""
import argparse
import concurrent.futures
import glob
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QONDUIT = os.path.abspath(os.path.join(HERE, "..", ".."))
ROOT = os.path.dirname(QONDUIT)   # testien työhakemisto (qonduit/-kansion yläpuoli)
RESULT = re.compile(r"(\d+) läpi, (\d+) epäonnistui")


def needs_x(path):
    """X11-testit: käyttävät Xephyriä (Session) tai X-työkaluja; ne ajetaan peräkkäin."""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    return "from test_wm import" in src or "Xephyr" in src or "ensure_display" in src or "import xcffib" in src


def run_one(name, cmd, cwd, timeout):
    start = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, PYTHONUNBUFFERED="1"))
        out = (p.stdout or "") + (p.stderr or "")
        code = p.returncode
    except subprocess.TimeoutExpired as ex:
        out = ((ex.stdout or b"").decode(errors="replace") if isinstance(ex.stdout, bytes) else (ex.stdout or "")) + "\n[aikakatkaisu %d s]" % timeout
        code = -9
    secs = time.time() - start
    lines = [l for l in out.splitlines() if l.strip() and "DeprecationWarning" not in l and "register_object" not in l]
    last = lines[-1] if lines else ""
    m = RESULT.search(out.splitlines()[-1] if out.splitlines() else "") or RESULT.search(last)
    skipped = last.startswith("OHITETAAN")
    if skipped:
        status, detail = "OHITETTU", last
    elif code == 0 and re.match(r"^Kaikki .* läpi", last):   # Java-testit ilman lukumäärää
        status, detail = "OK", last
    elif m and code == 0 and int(m.group(2)) == 0:
        status, detail = "OK", f"{m.group(1)} läpi"
    elif m:
        status, detail = "VIRHE", f"{m.group(1)} läpi, {m.group(2)} epäonnistui"
    else:
        status, detail = "VIRHE", last[:100] or f"paluukoodi {code}"
    return {"name": name, "status": status, "detail": detail, "secs": secs, "out": out}


def main(dirs=(HERE,), java=(), build=(["ant", "-f", "qonduit/build.xml"],), required=None):
    """dirs: kansiot, joiden test_*.py ajetaan; java: (nimi, pääluokka, luokkapolku) -kolmikot; build: --build-komennot
    (työhakemisto ROOT); required: (polku, ohje) -parit, joiden on oltava olemassa ilman --buildia."""
    if required is None:
        required = [(os.path.join(QONDUIT, "host", "build", "qonduit-host"), "ant -f qonduit/build.xml host"),
                    (os.path.join(QONDUIT, "java", "dist", "qonduit.jar"), "ant -f qonduit/build.xml jar")]
    ap = argparse.ArgumentParser(description="Ajaa testit", add_help=True)
    ap.add_argument("only", nargs="*", help="vain testit, joiden nimessä on jokin näistä")
    ap.add_argument("--skip", action="append", default=[], help="jätä pois testit, joiden nimessä on tämä (toistettavissa)")
    ap.add_argument("--build", action="store_true", help="rakenna ensin: " + "; ".join(" ".join(c) for c in build))
    ap.add_argument("-j", type=int, default=1, help="ei-X-testien rinnakkaisuus")
    ap.add_argument("--retries", type=int, default=0, help="epäonnistuneen testin uudelleenajot")
    ap.add_argument("--timeout", type=int, default=900, help="yhden testin aikaraja sekunteina")
    if java:
        ap.add_argument("--no-java", action="store_true", help="ei Java-testejä")
    ap.add_argument("--list", action="store_true", help="listaa testit ja lopeta")
    ap.add_argument("-v", "--verbose", action="store_true", help="tulosta myös onnistuneiden testien koko tuloste")
    args = ap.parse_args()

    no_java = getattr(args, "no_java", True)
    tests = sorted(t for d in dirs for t in glob.glob(os.path.join(d, "test_*.py")))
    items = []   # (nimi, komento, cwd, x11)
    for t in tests:
        name = os.path.basename(t)[5:-3]
        items.append((name, [sys.executable, t], ROOT, needs_x(t)))
    if not no_java:
        for name, cls, cp in java:
            items.append(("java:" + name, ["java", "-cp", cp, cls], ROOT, False))
    if args.only:
        items = [i for i in items if any(o in i[0] for o in args.only)]
    items = [i for i in items if not any(s in i[0] for s in args.skip)]
    if args.list:
        for name, _, _, x in items:
            print(f"{name}{'  (X11)' if x else ''}")
        return 0
    if not items:
        print("Ei ajettavia testejä.")
        return 1

    if args.build:
        for cmd in build:
            print("$", " ".join(cmd), flush=True)
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            if r.returncode != 0:
                print(r.stdout[-2000:] + r.stderr[-2000:])
                print("Rakennus epäonnistui.")
                return 1
    else:
        missing = [f"{os.path.relpath(path, ROOT)} (aja: {hint} tai --build)" for path, hint in required if not os.path.exists(path)]
        if missing:
            print("Puuttuu rakennettu osa: " + "; ".join(missing))
            return 1

    def run_with_retries(item):
        name, cmd, cwd, _ = item
        res = run_one(name, cmd, cwd, args.timeout)
        tries = 0
        while res["status"] == "VIRHE" and tries < args.retries:
            tries += 1
            again = run_one(name, cmd, cwd, args.timeout)
            again["retried"] = tries
            again["first_failure"] = res.get("first_failure") or res["out"]
            res = again
        return res

    results = []
    started = time.time()

    def report(res):
        mark = {"OK": "✓", "VIRHE": "✗", "OHITETTU": "–"}[res["status"]]
        extra = "  (läpi uudelleenajolla %d – satunnainen virhe!)" % res["retried"] if res.get("retried") and res["status"] == "OK" else ""
        print(f"{mark} {res['name']:<26} {res['detail']:<32} {res['secs']:6.1f} s{extra}", flush=True)
        results.append(res)

    parallel = [i for i in items if not i[3]] if args.j > 1 else []
    serial = [i for i in items if i not in parallel]
    if parallel:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.j) as ex:
            for res in ex.map(run_with_retries, parallel):
                report(res)
    for item in serial:
        report(run_with_retries(item))

    bad = [r for r in results if r["status"] == "VIRHE"]
    for r in bad:
        print("\n==== " + r["name"] + " ====")
        print("\n".join(r["out"].splitlines()[-25:]))
    ok = sum(1 for r in results if r["status"] == "OK")
    skipped = sum(1 for r in results if r["status"] == "OHITETTU")
    flaky = [r["name"] for r in results if r.get("retried") and r["status"] == "OK"]
    print(f"\n{ok} läpi, {len(bad)} epäonnistui, {skipped} ohitettu ({len(results)} testiä, {time.time() - started:.0f} s)")
    if flaky:
        print("Satunnaisesti epäonnistuvat: " + ", ".join(flaky))
    if args.verbose:
        for r in results:
            if r["status"] == "OK":
                print("\n==== " + r["name"] + " ====\n" + r["out"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
