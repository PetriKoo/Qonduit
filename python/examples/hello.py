#!/usr/bin/env python3
"""The smallest possible Qonduit module in Python: a window with a text and a button. Pressing the button updates the text.

Run while the host is running:  python3 python/examples/hello.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # the qonduit package without installing
import qonduit  # noqa: E402
from qonduit import ui  # noqa: E402


def main():
    with qonduit.connect("HelloPython") as host:                     # 1. connect to the host
        clicks = 0

        win = host.window("main", "Hello Python").size(320, 160)     # 2. describe the window: title, size, contents
        win.add(ui.label("Hello world!", id="greeting"),
                ui.button("hello", "Press me"))

        @win.on_click("hello")                                       # 3. react to the user
        def clicked(event):
            nonlocal clicks
            clicks += 1
            win.set_text("greeting", "Pressed %d times" % clicks)

        win.on_close(host.stop)                                      # closing the window ends the module

        win.show()                                                   # 4. show the window
        host.run()                                                   # 5. handle events until the connection ends


if __name__ == "__main__":
    main()
