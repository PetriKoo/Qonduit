#!/usr/bin/env python3
"""Java/Swing-ohjelmat (esim. NetBeans) PKDesktopin ikkunanhallinnassa: sisältö piirtyy (_JAVA_AWT_WM_NONREPARENTING), raskaat valikkoikkunat aukeavat oikeaan paikkaan
(ohjelma saa syntetisoidun ConfigureNotifyn juuren koordinaateilla) ja valikon kohdan napsautus toimii. Xephyr-näytöllä; vaatii javac:n.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_javaapp.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import HOST, ROOT, Results
from test_wm import Session, wait_for

R = Results()
check = R.check

SOURCE = """
import javax.swing.*;
public class Valikko {
    public static void main(String[] a) {
        SwingUtilities.invokeLater(() -> {
            JFrame f = new JFrame("SwingValikko");
            JMenuBar bar = new JMenuBar();
            JMenu m = new JMenu("Tiedosto");
            JMenuItem open = new JMenuItem("Avaa");
            open.addActionListener(e -> { System.out.println("AVAA"); System.out.flush(); });
            m.add(open);
            for (int i = 0; i < 8; i++) m.add(new JMenuItem("Valinta " + i));
            bar.add(m);
            f.setJMenuBar(bar);
            JPanel p = new JPanel();
            p.add(new JLabel("Sisalto"));
            f.setContentPane(p);
            f.setSize(200, 90);   // pieni ikkuna: valikko ei mahdu sen sisään, joten Java avaa sen omana (raskaana) ikkunana
            f.setLocation(100, 100);
            f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            f.setVisible(true);
        });
    }
}
"""


DIALOG = """
import javax.swing.*;
public class Dialogi {
    public static void main(String[] a) {
        SwingUtilities.invokeLater(() -> {
            JFrame f = new JFrame("Paaikkuna");
            f.setContentPane(new JLabel("Paasisalto"));
            f.setSize(500, 300);
            f.setLocation(100, 100);
            f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
            f.setVisible(true);
            new Timer(1200, e -> {
                ((Timer) e.getSource()).stop();
                JDialog d = new JDialog(f, "Options", false);
                JTabbedPane t = new JTabbedPane();
                t.addTab("Yleista", new JLabel("Dialogin sisalto"));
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
    """Java-valintaikkuna: ohjelma tietää kokonsa, kehyksen reunansa (_NET_FRAME_EXTENTS) ja paikkansa, joten sisältö piirtyy koko ikkunaan (aiemmin vain pieneen osaan)."""
    with open(os.path.join(tmp, "Dialogi.java"), "w") as f:
        f.write(DIALOG)
    if subprocess.run(["javac", "-d", tmp, os.path.join(tmp, "Dialogi.java")], capture_output=True).returncode != 0:
        return
    out = os.path.join(tmp, "dialog.txt")
    s.procs.append(subprocess.Popen(["java", "-cp", tmp, "Dialogi"], env=s.env, stdout=open(out, "w"), stderr=subprocess.STDOUT))
    w = wait_for(lambda: s.win("Options"), 20)
    check(w is not None, "Java-valintaikkuna tulee hallintaan")
    line = wait_for(lambda: next((l for l in open(out).read().splitlines() if l.startswith("DLG ")), None), 10)
    if not line or not w:
        check(False, "Java ilmoitti valintaikkunan tiedot", line)
        return
    dw, dh, top, left, right, bottom, x, y = [int(v) for v in line.split()[1:]]
    fr = w["frame"]
    check((top, left, right, bottom) == (fr["top"], fr["left"], fr["right"], fr["bottom"]), "Java tuntee kehyksen reunat (_NET_FRAME_EXTENTS)", ((top, left, right, bottom), fr))
    check((dw, dh) == (w["width"] + fr["left"] + fr["right"], w["height"] + fr["top"] + fr["bottom"]), "Java tietää ikkunan koon (asiakasalue + kehys)", ((dw, dh), (w["width"], w["height"])))
    check((x, y) == (w["x"] - fr["left"], w["y"] - fr["top"]), "Java tietää ikkunan paikan", ((x, y), (w["x"], w["y"])))


def main():
    missing = [t for t in ["Xephyr", "xdotool", "javac", "java"] if not shutil.which(t)]
    if missing or not os.path.exists(HOST):
        print("OHITETAAN (puuttuu: " + ", ".join(missing or [HOST]) + ")")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkj")
    with open(os.path.join(tmp, "Valikko.java"), "w") as f:
        f.write(SOURCE)
    if subprocess.run(["javac", "-d", tmp, os.path.join(tmp, "Valikko.java")], capture_output=True).returncode != 0:
        print("OHITETAAN (javac ei käänny)")
        return 0
    s = Session(extra_env={"_JAVA_AWT_WM_NONREPARENTING": "1"})
    out = os.path.join(tmp, "out.txt")
    try:
        with open(os.path.join(ROOT, "spec", "qml", "windowframe.qml"), encoding="utf-8") as f:
            s.c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        time.sleep(0.4)
        s.procs.append(subprocess.Popen(["java", "-cp", tmp, "Valikko"], env=s.env, stdout=open(out, "w"), stderr=subprocess.STDOUT))
        w = wait_for(lambda: s.win("SwingValikko"), 20)
        check(w is not None, "Swing-ikkuna tulee hallintaan")
        time.sleep(1.5)
        s.x("import", "-window", "root", os.path.join(tmp, "sisalto.png"))
        try:
            from PIL import Image
            im = Image.open(os.path.join(tmp, "sisalto.png")).convert("RGB")
            check(im.getpixel((120, 140)) == (238, 238, 238) or im.getpixel((120, 140))[0] > 225, "Swing-ikkunan sisältö on piirtynyt (ei tyhjä)", im.getpixel((120, 140)))
        except ImportError:
            pass
        # valikko: Java pyytää paikkaa (100, 100), joka kunnioitetaan; valikkopalkin ensimmäinen kohta on heti sisällön yläkulmassa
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
        check(g is not None, "raskas valikkoikkuna aukeaa")
        check(g is not None and abs(g[2] - wx) <= 6 and abs(g[3] - (wy + 21)) <= 8, "valikko avautuu valikkopalkin kohdalle (ei ruudun kulmaan)", g)
        s.x("xdotool", "mousemove", "115", "130")
        time.sleep(0.3)
        s.x("xdotool", "click", "1")
        check(wait_for(lambda: "AVAA" in open(out).read(), 5), "valikon kohdan napsautus toimii", open(out).read())
        dialog_test(s, tmp)
    finally:
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
