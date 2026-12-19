#!/usr/bin/env python3
"""Varasto Pythonilla: tuotehaku suureen taulukkoon. Hakutulos kirjoitetaan SQLite-tiedostoon isännän välimuistikansioon,
ja isäntä lukee rivit suoraan tiedostosta (protocol.md luku 5), joten rivit eivät kulje socketin kautta. Rivin
kaksoisklikkaus avaa tuotteen tiedot; Poista kysyy varmistuksen viestiruudulla.

Suorita isännän ollessa käynnissä:  python3 python/examples/inventory.py [tuotteiden määrä]
"""
import itertools
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # qonduit-paketti ilman asennusta
import qonduit  # noqa: E402
from qonduit import ui  # noqa: E402

NAMES = ["Ruuvimeisseli", "Vasara", "Pihdit", "Saha", "Ruuvi 4x40", "Naula 75mm", "Porakone", "Mittanauha", "Vesivaaka",
         "Hiomapaperi"]


def products(count):
    """Esimerkkidataa; oikeassa moduulissa tämä tulisi tietokannasta."""
    for i in range(count):
        yield ("1%05d" % i, "%s %d" % (NAMES[i % len(NAMES)], 1 + i // len(NAMES)), (i * 7) % 60, round(1.5 + (i % 40) * 2.35, 2))


class Inventory:
    def __init__(self, host, count):
        self.host = host
        self.items = list(products(count))
        self.files = itertools.count(1)
        self.current = None
        self.win = host.window("main", "Varasto (Python)").size(760, 500)
        self.win.add(
            ui.label("Syötä tuotekoodi tai nimi:"),
            ui.hbox(ui.text_input("query", placeholder="Esim. ruuvi tai 100234", stretch=1),
                    ui.button("search", "Hae", default=True)),
            ui.checkbox("instock", "Vain varastossa olevat"),
            ui.sqlite_table("results", self.write_results(self.items), "SELECT * FROM tuotteet", stretch=1),
            ui.hbox(ui.label("", id="status", stretch=1), ui.button("delete", "Poista valittu", enabled=False)))
        self.selected = None
        self.details_open = {}   # koodi -> ikkuna: sama tuote avataan vain kerran
        self.win.on_click("search", self.search)
        self.win.on_submit("query", self.search)
        self.win.on_toggle("instock", self.search)
        self.win.on_row_activated("results", self.details)
        self.win.on_row_selected("results", self.select)
        self.win.on_click("delete", self.confirm_delete)
        self.win.on_close(host.stop)

    def write_results(self, rows):
        """Kirjoittaa rivit uuteen SQLite-tiedostoon (uusi nimi joka kerta: isäntä pitää edellisen auki, luku 5)."""
        name = "varasto-%d-%d.sqlite" % (os.getpid(), next(self.files))
        path = os.path.join(self.host.cache_dir, name)
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE tuotteet ("Koodi" TEXT, "Nimi" TEXT, "Varasto" INTEGER, "Hinta" REAL)')
            db.executemany("INSERT INTO tuotteet VALUES (?, ?, ?, ?)", rows)
        db.close()
        old, self.current = self.current, path
        if old:
            os.remove(old)   # isäntä on jo vaihtanut uuteen tai vaihtaa heti; Linuxissa avoimen tiedoston poisto on turvallista
        self.count = len(rows)
        return name

    def search(self, event):
        q = event.text("query").strip().lower()
        rows = [p for p in self.items if (not q or q in p[0] or q in p[1].lower()) and (not event.bool("instock") or p[2] > 0)]
        self.win.set_sqlite_table("results", self.write_results(rows), "SELECT * FROM tuotteet")
        self.select(None)
        self.show_status()

    def show_status(self):
        self.win.set_text("status", "%d tuotetta" % self.count)

    def select(self, event):
        self.selected = event.row if event else None
        self.win.set_enabled("delete", self.selected is not None)

    def details(self, event):
        r = event.row
        if r["Koodi"] in self.details_open:
            return
        d = self.host.window("tuote-" + r["Koodi"], r["Nimi"]).size(360, 220).center()
        d.add(ui.group("Tuote " + r["Koodi"],
                       ui.label("Nimi: " + r["Nimi"]),
                       ui.label("Varastosaldo: %s kpl" % r["Varasto"]),
                       ui.label("Hinta: %s €" % r["Hinta"])),
              ui.spacer(),
              ui.button("close", "Sulje"))
        def closed():
            self.details_open.pop(r["Koodi"], None)
        d.on_click("close", lambda e: (d.close(), closed()))
        d.on_close(closed)
        self.details_open[r["Koodi"]] = d
        d.show()

    def confirm_delete(self, event):
        r = self.selected
        if not r:
            return

        def answered(button):
            if button == "yes":
                self.items = [p for p in self.items if p[0] != r["Koodi"]]
                self.search(event)
        self.host.message_box("Poista", "Poistetaanko %s (%s)?" % (r["Nimi"], r["Koodi"]), "question", ("yes", "no"), answered)

    def close(self):
        if self.current and os.path.exists(self.current):
            os.remove(self.current)


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    with qonduit.connect("VarastoPython", "Varasto (Python)") as host:
        app = Inventory(host, count)
        app.win.show()
        app.show_status()
        try:
            host.run()
        finally:
            app.close()


if __name__ == "__main__":
    main()
