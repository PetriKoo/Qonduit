# Qonduit Pythonille

*In English: [README.md](README.md)*

Python-asiakas Qonduit-isännälle ([`protocol.md`](../protocol.md)). Vain standardikirjasto, Python 3.8+.
Kirjasto kattaa yhteyden, ikkunat, komponentit, taulukot (myös SQLite), viestiruudut, kysymykset ja QML-komponentin;
muut isännän tapahtumat saa käsiteltäväksi `host.on(event)`-kutsulla ja minkä tahansa komennon voi lähettää `host.send(dict)`-kutsulla.

```python
import qonduit
from qonduit import ui

with qonduit.connect("Varasto") as host:                 # QONDUIT_SOCKET tai $XDG_RUNTIME_DIR/qonduit/qonduit.sock
    win = host.window("main", "Varasto").size(600, 400)
    win.add(ui.hbox(ui.text_input("query", placeholder="Hae...", stretch=1), ui.button("search", "Hae", default=True)),
            ui.table("results", ["Koodi", "Nimi"], [], stretch=1))

    @win.on_click("search")
    def search(event):                                   # event.text("query") = kentän arvo form_statesta
        win.set_table("results", ["Koodi", "Nimi"], hae(event.text("query")))

    win.on_row_activated("results", lambda e: print(e.row))
    win.on_close(host.stop)                              # ikkunan sulkeminen päättää moduulin
    win.show()
    host.run()                                           # tapahtumat, kunnes yhteys päättyy
```

| | |
|---|---|
| `qonduit.connect(app, title=None, socket_path=None)` | yhteys ja kättely → `Host` (`connect_with_retry` odottaa isäntää) |
| `Host` | `window`, `message_box`, `prompt`, `request_shutdown`, `on(event)`, `on_error`, `send`, `run`, `stop`, `cache_dir` |
| `Window` | `size`, `center`, `layout`, `add`, `show`, `on_click`/`on_submit`/`on_change`/`on_toggle`/`on_select`/`on_row_activated`/`on_row_selected`/`on_qml_event`/`on_close`, `set`, `set_text`, `set_enabled`, `focus`, `set_title`, `set_table`, `set_sqlite_table`, `refresh_table`, `set_qml_data`, `set_qml`, `close` |
| `qonduit.ui` | `label`, `text_input`, `text_area`, `button`, `checkbox`, `combo_box`, `table`, `sqlite_table`, `vbox`, `hbox`, `group`, `spacer`, `gap`, `clock`, `image`, `qml`, `component`; lisäargumentit menevät komponenttiin sellaisinaan (`stretch=1`, `tooltip=...`) |

Käsittelijät ajetaan `run()`-silmukan säikeessä; `send()` ja komennot ovat säieturvallisia. Tapahtumakäsittelijät käyvät
myös dekoraattoreina (`@win.on_click("ok")`).

## Esimerkit

Isännän ollessa käynnissä (projektin juuresta):

```bash
python3 python/examples/hello.py            # ikkuna, teksti ja painike
python3 python/examples/inventory.py        # 100 000 tuotetta SQLite-taulukossa, haku, tuoteikkuna, poisto
```

Käynnistä-valikkoon: `~/.config/qonduit/modules/varasto-python.json`:

```json
{"name": "Varasto (Python)", "command": ["python3", "/polku/python/examples/inventory.py"]}
```

Testi oikeaa isäntää vasten: `python3 host/tests/test_python_client.py`.
