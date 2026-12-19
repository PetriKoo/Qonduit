#!/usr/bin/env python3
"""Checks the Java code of the step-by-step guide (docs/src/step-by-step).

The guide's Java edits are data: docs/src/step-by-step/code/patches.py (patches to existing files) and docs/src/step-by-step/code/java/ (new files).
This script applies them to a temporary copy of src/ and compiles the result, so the guide cannot drift away from code that works.

  python3 docs/check_guide_code.py          apply the patches and compile (needs only a JDK 21+)
  python3 docs/check_guide_code.py --e2e    also run code/e2e_window_menu.py against the real host in Xephyr :77
                                            (needs `ant jar`, the Xephyr display and the tools of qonduit/host/tests/test_wm.py)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CODE = os.path.join(HERE, "src", "step-by-step", "code")
SOURCE_TREES = ("src", os.path.join("qonduit", "java", "src"))
sys.path.insert(0, CODE)
import patches  # noqa: E402


def main():
    tmp = tempfile.mkdtemp(prefix="pkguide")
    try:
        work = os.path.join(tmp, "work")
        for tree in SOURCE_TREES:   # PKDesktop (src/) and the Qonduit Java client (qonduit/java/src/), same layout as the project
            shutil.copytree(os.path.join(ROOT, tree), os.path.join(work, tree))
        for p in patches.PATCHES:
            path = os.path.join(work, p["file"])
            text = open(path, encoding="utf-8").read()
            if text.count(p["old"]) != 1:
                sys.exit(f"patch {p['name']}: the text to replace occurs {text.count(p['old'])} times in {p['file']} (must be exactly 1) - the project changed; update patches.py")
            open(path, "w", encoding="utf-8").write(text.replace(p["old"], p["new"]))
        for src, dest in patches.NEW_FILES:
            shutil.copy(os.path.join(CODE, src), os.path.join(work, dest))
        out = os.path.join(work, "out")
        os.makedirs(out)
        sources = [os.path.join(d, f) for tree in SOURCE_TREES for d, _, fs in os.walk(os.path.join(work, tree)) for f in fs if f.endswith(".java")]
        r = subprocess.run(["javac", "--release", "21", "-d", out] + sources, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("compile error:\n" + r.stderr)
        print(f"OK: {len(patches.PATCHES)} patches and {len(patches.NEW_FILES)} new files apply and compile")
        if "--e2e" in sys.argv[1:]:
            env = dict(os.environ)
            env["QONDUIT_BIN"] = os.path.join(ROOT, "qonduit", "host", "build", "qonduit-host")
            code = subprocess.run([sys.executable, os.path.join(CODE, "e2e_window_menu.py"), work], env=env).returncode
            return code
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
