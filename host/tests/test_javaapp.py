#!/usr/bin/env python3
"""Java/Swing programs (e.g. NetBeans) under Qonduit's window management: the content is drawn (_JAVA_AWT_WM_NONREPARENTING), heavyweight menu windows open at the right spot
(the program gets a synthesized ConfigureNotify with root coordinates) and clicking a menu entry works. On a Xephyr display; needs javac.

Usage (from the project's root):  python3 host/tests/test_javaapp.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import SPEC, HOST, Results
from test_wm import Session, wait_for

R = Results()
check = R.check

SOURCE = """
import javax.swing.*;
public class MenuApp {
    public static void main(String[] a) {
        SwingUtilities.invokeLater(() -> {
            JFrame f = new JFrame("SwingMenu");
            JMenuBar bar = new JMenuBar();
            JMenu m = new JMenu("File");
            JMenuItem open = new JMenuItem("Open");
            open.addActionListener(e -> { System.out.println("OPEN"); System.out.flush(); });
            m.add(open);
            for (int i = 0; i < 8; i++) m.add(new JMenuItem("Choice " + i));
            bar.add(m);
            f.setJMenuBar(bar);
            JPanel p = new JPanel();
            p.add(new JLabel("Content"));
            f.setContentPane(p);
            f.setSize(200, 90);   // a small window: the menu does not fit inside it, so Java opens it as its own (heavyweight) window
            f.setLocation(100, 100);
            f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            f.setVisible(true);
        });
    }
}
"""


DIALOG = """
import javax.swing.*;
public class DialogApp {
    public static void main(String[] a) {
        SwingUtilities.invokeLater(() -> {
            JFrame f = new JFrame("MainWindow");
            f.setContentPane(new JLabel("Main content"));
            f.setSize(500, 300);
            f.setLocation(100, 100);
            f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            f.setVisible(true);
            new Timer(1200, e -> {
                ((Timer) e.getSource()).stop();
                JDialog d = new JDialog(f, "Options", false);
                JTabbedPane t = new JTabbedPane();
                t.addTab("General", new JLabel("Dialog content"));
                d.setContentPane(t);
                d.setSize(450, 300);
                d.setLocationRelativeTo(f);
                d.setVisible(true);
                new Timer(1200, e2 -> {
                    ((Timer) e2.getSource()).stop();
                    System.out.println("DLG " + d.getWidth() + " " + d.getHeight() + " " + d.getInsets().top + " " + d.getInsets().left + " " + d.getInsets().right + " " + d.getInsets().bottom
                        + " " + d.getLocationOnScreen().x + " " + d.getLocationOnScreen().y);
                    System.out.flush();
                }).start();
            }).start();
        });
    }
}
"""


def dialog_test(s, tmp):
    """A Java dialog: the program knows its size, its frame's edges (_NET_FRAME_EXTENTS) and its position, so the content is drawn in the whole window (earlier only in a small part)."""
    with open(os.path.join(tmp, "DialogApp.java"), "w") as f:
        f.write(DIALOG)
    if subprocess.run(["javac", "-d", tmp, os.path.join(tmp, "DialogApp.java")], capture_output=True).returncode != 0:
        return
    out = os.path.join(tmp, "dialog.txt")
    s.procs.append(subprocess.Popen(["java", "-cp", tmp, "DialogApp"], env=s.env, stdout=open(out, "w"), stderr=subprocess.STDOUT))
    w = wait_for(lambda: s.win("Options"), 20)
    check(w is not None, "the Java dialog comes under management")
    line = wait_for(lambda: next((l for l in open(out).read().splitlines() if l.startswith("DLG ")), None), 10)
    if not line or not w:
        check(False, "Java reported the dialog's data", line)
        return
    dw, dh, top, left, right, bottom, x, y = [int(v) for v in line.split()[1:]]
    fr = w["frame"]
    check((top, left, right, bottom) == (fr["top"], fr["left"], fr["right"], fr["bottom"]), "Java knows the frame's edges (_NET_FRAME_EXTENTS)", ((top, left, right, bottom), fr))
    check((dw, dh) == (w["width"] + fr["left"] + fr["right"], w["height"] + fr["top"] + fr["bottom"]), "Java knows the window's size (client area + frame)", ((dw, dh), (w["width"], w["height"])))
    check((x, y) == (w["x"] - fr["left"], w["y"] - fr["top"]), "Java knows the window's position", ((x, y), (w["x"], w["y"])))


def main():
    missing = [t for t in ["Xephyr", "xdotool", "javac", "java"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("SKIPPED (missing: " + ", ".join(missing or [HOST]) + ")")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkj")
    with open(os.path.join(tmp, "MenuApp.java"), "w") as f:
        f.write(SOURCE)
    if subprocess.run(["javac", "-d", tmp, os.path.join(tmp, "MenuApp.java")], capture_output=True).returncode != 0:
        print("SKIPPED (javac does not compile)")
        return 0
    s = Session(extra_env={"_JAVA_AWT_WM_NONREPARENTING": "1"})
    out = os.path.join(tmp, "out.txt")
    try:
        with open(os.path.join(SPEC, "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        s.procs.append(subprocess.Popen(["java", "-cp", tmp, "MenuApp"], env=s.env, stdout=open(out, "w"), stderr=subprocess.STDOUT))
        w = wait_for(lambda: s.win("SwingMenu"), 20)
        check(w is not None, "the Swing window comes under management")
        time.sleep(1.5)
        s.x("import", "-window", "root", os.path.join(tmp, "content.png"))
        try:
            from PIL import Image
            im = Image.open(os.path.join(tmp, "content.png")).convert("RGB")
            check(im.getpixel((120, 140)) == (238, 238, 238) or im.getpixel((120, 140))[0] > 225, "the Swing window's content has been drawn (not empty)", im.getpixel((120, 140)))
        except ImportError:
            pass
        # the menu: Java asks for the position (100, 100), which is respected; the menu bar's first entry is right at the content's top corner
        wx, wy = w["x"], w["y"]
        s.x("xdotool", "mousemove", str(wx + 26), str(wy + 11))
        time.sleep(0.3)
        s.x("xdotool", "click", "1")

        def popup():
            for line in s.x("xwininfo", "-root", "-tree").splitlines():
                m = re.search(r'"win\d+".*?\s(\d+)x(\d+)\+(-?\d+)\+(-?\d+)\s+\+', line)
                if m:
                    return tuple(int(g) for g in m.groups())
            return None
        g = wait_for(popup, 5)
        check(g is not None, "the heavyweight menu window opens")
        check(g is not None and abs(g[2] - wx) <= 6 and abs(g[3] - (wy + 21)) <= 8, "the menu opens at the menu bar (not in the screen's corner)", g)
        s.x("xdotool", "mousemove", "115", "130")
        time.sleep(0.3)
        s.x("xdotool", "click", "1")
        check(wait_for(lambda: "OPEN" in open(out).read(), 5), "clicking a menu entry works", open(out).read())
        dialog_test(s, tmp)
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
