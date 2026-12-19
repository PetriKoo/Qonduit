#!/usr/bin/env python3
"""Ajaa PKDesktop-esimerkin kaikki testit: Qonduitin isäntätestit (../../host/tests), PKDesktopin omat testit
(tests/test_*.py: PKDesktop-moduuli, istunto, käynnistin) ja Java-testit (ConformanceTest, UserStoreTest, SessionTest).

Käyttö (examples/pkdesktop-kansiosta):
  python3 tests/run_all.py [-j N] [--retries 1] [--build] [--no-java] [--skip osa] [--list] [testinimi ...]
Valinnat ovat samat kuin Qonduitin ajurissa (../../host/tests/run_all.py); --build ajaa ant jar compile-test
(rakentaa myös Qonduitin).
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QROOT = os.path.dirname(os.path.dirname(ROOT))   # Qonduitin juuri (examples/pkdesktop -> ../..)
QONDUIT_TESTS = os.path.join(QROOT, "host", "tests")

spec = importlib.util.spec_from_file_location("qonduit_run_all", os.path.join(QONDUIT_TESTS, "run_all.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

CP = "build/classes:build/test/classes:."
JAVA = [("ConformanceTest", "pkdesktop.ConformanceTest", CP),
        ("UserStoreTest", "pkdesktop.UserStoreTest", CP),
        ("SessionTest", "pkdesktop.app.SessionTest", CP)]

if __name__ == "__main__":
    sys.exit(runner.main(dirs=[QONDUIT_TESTS, HERE], java=JAVA, build=[["ant", "jar", "compile-test"]],
                         required=[(os.path.join(QROOT, "host", "build", "qonduit-host"), "ant jar"),
                                   (os.path.join(ROOT, "dist", "PKDesktop.jar"), "ant jar"),
                                   (os.path.join(ROOT, "build", "test", "classes"), "ant compile-test")],
                         cwd=ROOT))
