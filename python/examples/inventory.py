#!/usr/bin/env python3
"""Inventory in Python: a product search into a large table. The search result is written to an SQLite file in the host's
cache directory, and the host reads the rows straight from the file (protocol.md chapter 5), so the rows do not go through
the socket. A double click on a row opens the product's details; Delete asks for confirmation in a message box.

Run while the host is running:  python3 python/examples/inventory.py [number of products]
"""
import itertools
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # the qonduit package without installing
import qonduit  # noqa: E402
from qonduit import ui  # noqa: E402

NAMES = ["Screwdriver", "Hammer", "Pliers", "Saw", "Screw 4x40", "Nail 75mm", "Drill", "Tape measure", "Spirit level",
         "Sandpaper"]


def products(count):
    """Example data; in a real module this would come from a database."""
    for i in range(count):
        yield ("1%05d" % i, "%s %d" % (NAMES[i % len(NAMES)], 1 + i // len(NAMES)), (i * 7) % 60, round(1.5 + (i % 40) * 2.35, 2))


class Inventory:
    def __init__(self, host, count):
        self.host = host
        self.items = list(products(count))
        self.files = itertools.count(1)
        self.current = None
        self.win = host.window("main", "Inventory (Python)").size(760, 500)
        self.win.add(
            ui.label("Enter a product code or name:"),
            ui.hbox(ui.text_input("query", placeholder="E.g. screw or 100234", stretch=1),
                    ui.button("search", "Search", default=True)),
            ui.checkbox("instock", "Only products in stock"),
            ui.sqlite_table("results", self.write_results(self.items), "SELECT * FROM products", stretch=1),
            ui.hbox(ui.label("", id="status", stretch=1), ui.button("delete", "Delete selected", enabled=False)))
        self.selected = None
        self.details_open = {}   # code -> window: the same product is opened only once
        self.win.on_click("search", self.search)
        self.win.on_submit("query", self.search)
        self.win.on_toggle("instock", self.search)
        self.win.on_row_activated("results", self.details)
        self.win.on_row_selected("results", self.select)
        self.win.on_click("delete", self.confirm_delete)
        self.win.on_close(host.stop)

    def write_results(self, rows):
        """Writes the rows to a new SQLite file (a new name every time: the host keeps the previous one open, chapter 5)."""
        name = "inventory-%d-%d.sqlite" % (os.getpid(), next(self.files))
        path = os.path.join(self.host.cache_dir, name)
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE products ("Code" TEXT, "Name" TEXT, "Stock" INTEGER, "Price" REAL)')
            db.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", rows)
        db.close()
        old, self.current = self.current, path
        if old:
            os.remove(old)   # the host has already switched to the new one or does so at once; on Linux removing an open file is safe
        self.count = len(rows)
        return name

    def search(self, event):
        q = event.text("query").strip().lower()
        rows = [p for p in self.items if (not q or q in p[0] or q in p[1].lower()) and (not event.bool("instock") or p[2] > 0)]
        self.win.set_sqlite_table("results", self.write_results(rows), "SELECT * FROM products")
        self.select(None)
        self.show_status()

    def show_status(self):
        self.win.set_text("status", "%d products" % self.count)

    def select(self, event):
        self.selected = event.row if event else None
        self.win.set_enabled("delete", self.selected is not None)

    def details(self, event):
        r = event.row
        if r["Code"] in self.details_open:
            return
        d = self.host.window("product-" + r["Code"], r["Name"]).size(360, 220).center()
        d.add(ui.group("Product " + r["Code"],
                       ui.label("Name: " + r["Name"]),
                       ui.label("In stock: %s pcs" % r["Stock"]),
                       ui.label("Price: %s €" % r["Price"])),
              ui.spacer(),
              ui.button("close", "Close"))
        def closed():
            self.details_open.pop(r["Code"], None)
        d.on_click("close", lambda e: (d.close(), closed()))
        d.on_close(closed)
        self.details_open[r["Code"]] = d
        d.show()

    def confirm_delete(self, event):
        r = self.selected
        if not r:
            return

        def answered(button):
            if button == "yes":
                self.items = [p for p in self.items if p[0] != r["Code"]]
                self.search(event)
        self.host.message_box("Delete", "Delete %s (%s)?" % (r["Name"], r["Code"]), "question", ("yes", "no"), answered)

    def close(self):
        if self.current and os.path.exists(self.current):
            os.remove(self.current)


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    with qonduit.connect("InventoryPython", "Inventory (Python)") as host:
        app = Inventory(host, count)
        app.win.show()
        app.show_status()
        try:
            host.run()
        finally:
            app.close()


if __name__ == "__main__":
    main()
