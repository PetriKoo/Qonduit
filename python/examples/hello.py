#!/usr/bin/env python3
"""Pienin mahdollinen Qonduit-moduuli Pythonilla: ikkuna, jossa on teksti ja painike. Painallus päivittää tekstin.

Suorita isännän ollessa käynnissä:  python3 python/examples/hello.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # qonduit-paketti ilman asennusta
import qonduit  # noqa: E402
from qonduit import ui  # noqa: E402


def main():
    with qonduit.connect("HelloPython") as host:                     # 1. yhdistä isäntään
        clicks = 0

        win = host.window("main", "Hei Python").size(320, 160)       # 2. kuvaa ikkuna: otsikko, koko, sisältö
        win.add(ui.label("Hei maailma!", id="greeting"),
                ui.button("hello", "Paina minua"))

        @win.on_click("hello")                                       # 3. reagoi käyttäjään
        def clicked(event):
            nonlocal clicks
            clicks += 1
            win.set_text("greeting", "Painettu %d kertaa" % clicks)

        win.on_close(host.stop)                                      # ikkunan sulkeminen päättää moduulin

        win.show()                                                   # 4. näytä ikkuna
        host.run()                                                   # 5. käsittele tapahtumat, kunnes yhteys päättyy


if __name__ == "__main__":
    main()
