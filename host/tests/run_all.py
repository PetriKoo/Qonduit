#!/usr/bin/env python3
"""Runs Qonduit's host tests (host/tests/test_*.py) and prints a summary.

Usage (from the project's root):
  python3 host/tests/run_all.py                 all of Qonduit's tests
  python3 host/tests/run_all.py selection wm    only names that contain one of the given parts (e.g. test_selection, test_wm)
  python3 host/tests/run_all.py --skip tray     leave out tests whose name contains the part
  python3 host/tests/run_all.py --build         build first (ant: qonduit.jar and the host)
  python3 host/tests/run_all.py -j 4            non-X tests in parallel (the X11 tests share the persistent Xephyr and always run one after another)
  python3 host/tests/run_all.py --retries 1     a failed test is run again (reveals tests that fail at random)
  python3 host/tests/run_all.py --list          list the tests and stop

An application can use this runner for its own tests: main(dirs=[...], java=[...], build=[...], required=[...])
(PKDesktop: examples/pkdesktop/tests/run_all.py).

A test counts as passed when its last line is "N passed, 0 failed" (or "All … passed"; SKIPPED when tools are missing) and the exit code is 0.
The exit code is 1 if even one test fails. The X11 tests use the persistent Xephyr (PKTEST_DISPLAY, default :77), which is not closed.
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
QONDUIT = os.path.abspath(os.path.join(HERE, "..", ".."))   # Qonduit's root
ROOT = QONDUIT   # the tests' default working directory
RESULT = re.compile(r"(\d+) passed, (\d+) failed")


def needs_x(path):
    """X11 tests: they use Xephyr (Session) or X tools; they are run one after another."""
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
        out = ((ex.stdout or b"").decode(errors="replace") if isinstance(ex.stdout, bytes) else (ex.stdout or "")) + "\n[timeout %d s]" % timeout
        code = -9
    secs = time.time() - start
    lines = [l for l in out.splitlines() if l.strip() and "DeprecationWarning" not in l and "register_object" not in l]
    last = lines[-1] if lines else ""
    m = RESULT.search(out.splitlines()[-1] if out.splitlines() else "") or RESULT.search(last)
    skipped = last.startswith("SKIPPED")
    if skipped:
        status, detail = "SKIPPED", last
    elif code == 0 and re.match(r"^All .* passed", last):   # Java tests without a count
        status, detail = "OK", last
    elif m and code == 0 and int(m.group(2)) == 0:
        status, detail = "OK", f"{m.group(1)} passed"
    elif m:
        status, detail = "FAIL", f"{m.group(1)} passed, {m.group(2)} failed"
    else:
        status, detail = "FAIL", last[:100] or f"exit code {code}"
    return {"name": name, "status": status, "detail": detail, "secs": secs, "out": out}


def main(dirs=(HERE,), java=(), build=(["ant"],), required=None, cwd=ROOT):
    """dirs: folders whose test_*.py are run; java: (name, main class, class path) triples; build: --build commands;
    required: (path, hint) pairs that must exist without --build; cwd: the working directory of the tests and commands."""
    if required is None:
        required = [(os.path.join(QONDUIT, "host", "build", "qonduit-host"), "ant host"),
                    (os.path.join(QONDUIT, "java", "dist", "qonduit.jar"), "ant jar")]
    ap = argparse.ArgumentParser(description="Runs the tests", add_help=True)
    ap.add_argument("only", nargs="*", help="only tests whose name contains one of these")
    ap.add_argument("--skip", action="append", default=[], help="leave out tests whose name contains this (repeatable)")
    ap.add_argument("--build", action="store_true", help="build first: " + "; ".join(" ".join(c) for c in build))
    ap.add_argument("-j", type=int, default=1, help="parallelism of the non-X tests")
    ap.add_argument("--retries", type=int, default=0, help="reruns of a failed test")
    ap.add_argument("--timeout", type=int, default=900, help="the time limit of one test in seconds")
    if java:
        ap.add_argument("--no-java", action="store_true", help="no Java tests")
    ap.add_argument("--list", action="store_true", help="list the tests and stop")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the whole output of passed tests too")
    args = ap.parse_args()

    no_java = getattr(args, "no_java", True)
    tests = sorted(t for d in dirs for t in glob.glob(os.path.join(d, "test_*.py")))
    items = []   # (name, command, cwd, x11)
    for t in tests:
        name = os.path.basename(t)[5:-3]
        items.append((name, [sys.executable, t], cwd, needs_x(t)))
    if not no_java:
        for name, cls, cp in java:
            items.append(("java:" + name, ["java", "-cp", cp, cls], cwd, False))
    if args.only:
        items = [i for i in items if any(o in i[0] for o in args.only)]
    items = [i for i in items if not any(s in i[0] for s in args.skip)]
    if args.list:
        for name, _, _, x in items:
            print(f"{name}{'  (X11)' if x else ''}")
        return 0
    if not items:
        print("No tests to run.")
        return 1

    if args.build:
        for cmd in build:
            print("$", " ".join(cmd), flush=True)
            r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
            if r.returncode != 0:
                print(r.stdout[-2000:] + r.stderr[-2000:])
                print("Building failed.")
                return 1
    else:
        missing = [f"{os.path.relpath(path, cwd)} (run: {hint} or --build)" for path, hint in required if not os.path.exists(path)]
        if missing:
            print("Missing built part: " + "; ".join(missing))
            return 1

    def run_with_retries(item):
        name, cmd, cwd, _ = item
        res = run_one(name, cmd, cwd, args.timeout)
        tries = 0
        while res["status"] == "FAIL" and tries < args.retries:
            tries += 1
            again = run_one(name, cmd, cwd, args.timeout)
            again["retried"] = tries
            again["first_failure"] = res.get("first_failure") or res["out"]
            res = again
        return res

    results = []
    started = time.time()

    def report(res):
        mark = {"OK": "✓", "FAIL": "✗", "SKIPPED": "–"}[res["status"]]
        extra = "  (passed on rerun %d – a random failure!)" % res["retried"] if res.get("retried") and res["status"] == "OK" else ""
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

    bad = [r for r in results if r["status"] == "FAIL"]
    for r in bad:
        print("\n==== " + r["name"] + " ====")
        print("\n".join(r["out"].splitlines()[-25:]))
    ok = sum(1 for r in results if r["status"] == "OK")
    skipped = sum(1 for r in results if r["status"] == "SKIPPED")
    flaky = [r["name"] for r in results if r.get("retried") and r["status"] == "OK"]
    print(f"\n{ok} passed, {len(bad)} failed, {skipped} skipped ({len(results)} tests, {time.time() - started:.0f} s)")
    if flaky:
        print("Failing at random: " + ", ".join(flaky))
    if args.verbose:
        for r in results:
            if r["status"] == "OK":
                print("\n==== " + r["name"] + " ====\n" + r["out"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
