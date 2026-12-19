#!/usr/bin/env python3
"""Checks the stages of the 'make a desktop' guide (docs/src/making).

Every stage is a complete, running desktop: docs/src/making/code/stageN/src/... holds the new and changed files of stage N on top of stage N-1
(files of earlier stages are copied forward), docs/src/making/code/patches.py the edits of existing project files.

  python3 docs/check_making.py              apply and compile every stage (needs only a JDK 21+)
  python3 docs/check_making.py --test       also run each stage's test_stage.py against the real host in Xephyr :77
  python3 docs/check_making.py --stage 3    only up to / only stage 3 (with --test: only its test)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CODE = os.path.join(HERE, "src", "making", "code")
SOURCE_TREES = ("src", os.path.join("..", "..", "java", "src"))   # PKDesktop and the Qonduit Java client, relative to examples/pkdesktop


def at(*parts):
    return os.path.normpath(os.path.join(*parts))
sys.path.insert(0, CODE)
import patches  # noqa: E402


def stages():
    return sorted(int(d[5:]) for d in os.listdir(CODE) if d.startswith("stage") and d[5:].isdigit())


def build(stage, tmp):
    """Project copy + patches of stages <= stage + files of stages <= stage (later files win); returns the folder."""
    work = os.path.join(tmp, "work%d" % stage, "examples", "pkdesktop")   # same layout as the repository; patch paths are relative to examples/pkdesktop
    for tree in SOURCE_TREES:
        shutil.copytree(at(ROOT, tree), at(work, tree))
    for n in range(1, stage + 1):
        for p in patches.STAGE_PATCHES.get(n, []):
            path = at(work, p["file"])
            text = open(path, encoding="utf-8").read()
            if text.count(p["old"]) != 1:
                sys.exit(f"stage {n}, patch {p['name']}: the text to replace occurs {text.count(p['old'])} times in {p['file']} (must be exactly 1)")
            open(path, "w", encoding="utf-8").write(text.replace(p["old"], p["new"]))
        src = os.path.join(CODE, "stage%d" % n, "src")
        if os.path.isdir(src):
            for d, _, files in os.walk(src):
                for f in files:
                    dest = os.path.join(work, os.path.relpath(os.path.join(d, f), os.path.join(CODE, "stage%d" % n)))
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy(os.path.join(d, f), dest)
    out = os.path.join(work, "out")
    os.makedirs(out)
    java = []
    for tree in SOURCE_TREES:
        for d, _, files in os.walk(at(work, tree)):
            for f in files:
                full = os.path.join(d, f)
                if f.endswith(".java"):
                    java.append(full)
                else:   # resources (QML...) go next to the classes, like the Ant build does
                    dest = os.path.join(out, os.path.relpath(full, at(work, tree)))
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy(full, dest)
    r = subprocess.run(["javac", "--release", "21", "-d", out] + java, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"stage {stage}: compile error:\n" + r.stderr)
    return work


def main():
    args = sys.argv[1:]
    only = int(args[args.index("--stage") + 1]) if "--stage" in args else None
    tmp = tempfile.mkdtemp(prefix="pkmaking")
    failed = 0
    try:
        for n in stages():
            if only is not None and n != only and "--test" in args:
                continue
            if only is not None and n > only:
                continue
            work = build(n, tmp)
            print(f"stage {n}: applies and compiles")
            test = os.path.join(CODE, "stage%d" % n, "test_stage.py")
            if "--test" in args and os.path.exists(test):
                env = dict(os.environ, QONDUIT_BIN=os.path.join(ROOT, "..", "..", "host", "build", "qonduit-host"), PYTHONPATH=CODE)
                code = subprocess.run([sys.executable, test, work], env=env).returncode
                failed += code != 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
