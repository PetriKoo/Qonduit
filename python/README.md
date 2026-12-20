# Qonduit for Python

*Suomeksi: [README.fi.md](README.fi.md)*

A Python client for the Qonduit host ([`protocol.md`](../protocol.md)). Standard library only, Python 3.8+.
The library covers the connection, windows, components, tables (SQLite too), message boxes, questions and the QML
component. Any other host event can be handled with `host.on(event)`, and any command can be sent with `host.send(dict)`.

```python
import qonduit
from qonduit import ui

with qonduit.connect("Inventory") as host:              # QONDUIT_SOCKET or $XDG_RUNTIME_DIR/qonduit/qonduit.sock
    win = host.window("main", "Inventory").size(600, 400)
    win.add(ui.hbox(ui.text_input("query", placeholder="Search...", stretch=1), ui.button("search", "Search", default=True)),
            ui.table("results", ["Code", "Name"], [], stretch=1))

    @win.on_click("search")
    def search(event):                                   # event.text("query") = the field's value from form_state
        win.set_table("results", ["Code", "Name"], find(event.text("query")))

    win.on_row_activated("results", lambda e: print(e.row))
    win.on_close(host.stop)                              # closing the window ends the module
    win.show()
    host.run()                                           # handle events until the connection ends
```

| | |
|---|---|
| `qonduit.connect(app, title=None, socket_path=None)` | connect and handshake → `Host` (`connect_with_retry` waits for the host) |
| `Host` | `window`, `message_box`, `prompt`, `request_shutdown`, `on(event)`, `on_error`, `send`, `run`, `stop`, `cache_dir` |
| `Window` | `size`, `center`, `layout`, `add`, `show`, `on_click`/`on_submit`/`on_change`/`on_toggle`/`on_select`/`on_row_activated`/`on_row_selected`/`on_qml_event`/`on_close`, `set`, `set_text`, `set_enabled`, `focus`, `set_title`, `set_table`, `set_sqlite_table`, `refresh_table`, `set_qml_data`, `set_qml`, `close` |
| `qonduit.ui` | `label`, `text_input`, `text_area`, `button`, `checkbox`, `combo_box`, `table`, `sqlite_table`, `vbox`, `hbox`, `group`, `spacer`, `gap`, `clock`, `image`, `qml`, `component`; extra keyword arguments go into the component as they are (`stretch=1`, `tooltip=...`) |

Handlers run in the thread of the `run()` loop; `send()` and the commands are thread-safe. Event handlers also work as
decorators (`@win.on_click("ok")`).

## Examples

With the host running (from the repository root):

```bash
python3 python/examples/hello.py            # a window with a text and a button
python3 python/examples/inventory.py        # 100 000 products in an SQLite table: search, product window, delete
```

To put one in the start menu, create `~/.config/qonduit/modules/inventory-python.json`:

```json
{"name": "Inventory (Python)", "command": ["python3", "/path/to/python/examples/inventory.py"]}
```

The examples' user interface is in Finnish. Test against the real host: `python3 host/tests/test_python_client.py`.
