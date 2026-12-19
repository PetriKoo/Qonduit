#!/usr/bin/env python3
"""Checks the Java code of the step-by-step guide (docs/src/step-by-step).

The guide's Java edits are data: docs/src/step-by-step/code/patches.py (patches to existing files) and docs/src/step-by-step/code/java/ (new files).
This script applies them to a temporary copy of src/ and compiles the result, so the guide cannot drift away from code that works.

  python3 docs/check_guide_code.py          apply the patches and compile (needs only a JDK 21+)
  python3 docs/check_guide_code.py --e2e    also run code/e2e_window_menu.py against the real host in Xephyr :77
                                            (needs `ant jar`, the Xephyr display and the tools of ../../host/tests/test_wm.py)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CODE = os.path.join(HERE, "src", "step-by-step", "code")
SOURCE_TREES = ("src", os.path.join("..", "..", "java", "src"))   # PKDesktop and the Qonduit Java client, relative to examples/pkdesktop


def at(*parts):
    return os.path.normpath(os.path.join(*parts))
sys.path.insert(0, CODE)
import patches  # noqa: E402


def main():
    tmp = tempfile.mkdtemp(prefix="pkguide")
    try:
        work = os.path.join(tmp, "examples", "pkdesktop")   # paths in patches.py are relative to examples/pkdesktop
        for tree in SOURCE_TREES:   # same layout as the repository: WORK = <tmp>/examples/pkdesktop, Qonduit at <tmp>
            shutil.copytree(at(ROOT, tree), at(work, tree))
        for p in patches.PATCHES:
            path = at(work, p["file"])
            text = open(path, encoding="utf-8").read()
            if text.count(p["old"]) != 1:
                sys.exit(f"patch {p['name']}: the text to replace occurs {text.count(p['old'])} times in {p['file']} (must be exactly 1) - the project changed; update patches.py")
            open(path, "w", encoding="utf-8").write(text.replace(p["old"], p["new"]))
        for src, dest in patches.NEW_FILES:
            shutil.copy(os.path.join(CODE, src), at(work, dest))
        out = os.path.join(work, "out")
        os.makedirs(out, exist_ok=True)
        sources = [os.path.join(d, f) for tree in SOURCE_TREES for d, _, fs in os.walk(at(work, tree)) for f in fs if f.endswith(".java")]
        r = subprocess.run(["javac", "--release", "21", "-d", out] + sources, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("compile error:\n" + r.stderr)
        print(f"OK: {len(patches.PATCHES)} patches and {len(patches.NEW_FILES)} new files apply and compile")
        if "--e2e" in sys.argv[1:]:
            env = dict(os.environ)
            env["QONDUIT_BIN"] = os.path.join(ROOT, "..", "..", "host", "build", "qonduit-host")
            code = subprocess.run([sys.executable, os.path.join(CODE, "e2e_window_menu.py"), work], env=env).returncode
            return code
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
