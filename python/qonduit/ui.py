"""Komponenttien rakennuspalikat ikkunan sisällölle (protocol.md luku 3.2).

Komponentit ovat tavallisia sanakirjoja, jotka kulkevat sellaisenaan JSONina isännälle. Funktioiden nimetyt
lisäargumentit lisätään komponenttiin sellaisinaan, joten kaikki protokollan kentät ovat käytettävissä:

    ui.text_input("query", placeholder="Esim. ruuvi", stretch=1)
    ui.button("save", "Tallenna", default=True, tooltip="Ctrl+S")
    ui.label("Tila", id="status", style="muted")
"""

__all__ = [
    "component", "label", "text_input", "text_area", "button", "checkbox", "combo_box", "table", "sqlite_table",
    "inline_source", "sqlite_source", "vbox", "hbox", "group", "spacer", "gap", "clock", "image", "qml",
]


def component(type_, id=None, **fields):
    """Mikä tahansa komponentti: tyyppi, tunniste ja protokollan kentät."""
    c = {"type": type_}
    if id is not None:
        c["id"] = id
    c.update({k: v for k, v in fields.items() if v is not None})
    return c


def label(text, id=None, **fields):
    """Teksti. Tunniste tarvitaan vain, jos tekstiä vaihdetaan myöhemmin (Window.set_text)."""
    return component("label", id, text=text, **fields)


def text_input(id, text=None, placeholder=None, **fields):
    """Yksirivinen tekstikenttä (password=True piilottaa merkit, notify_changes=True lähettää muutokset)."""
    return component("text_input", id, text=text, placeholder=placeholder, **fields)


def text_area(id, text=None, placeholder=None, **fields):
    """Monirivinen tekstikenttä."""
    return component("text_area", id, text=text, placeholder=placeholder, **fields)


def button(id, text, **fields):
    """Painike (default=True: Enter painaa sitä)."""
    return component("button", id, text=text, **fields)


def checkbox(id, text, checked=False, **fields):
    """Valintaruutu."""
    return component("checkbox", id, text=text, checked=checked, **fields)


def combo_box(id, items, selected=None, **fields):
    """Pudotusvalikko; selected on indeksi tai teksti."""
    return component("combo_box", id, items=list(items), selected=selected, **fields)


def inline_source(columns, rows):
    """Pienen taulukon datalähde (protocol.md luku 5): sarakkeet ja rivit, arvot muutetaan teksteiksi."""
    return {"type": "inline", "columns": list(columns), "rows": [[_cell(v) for v in row] for row in rows]}


def sqlite_source(file, query):
    """Suuren taulukon datalähde: SQLite-tiedosto isännän välimuistikansiossa (Host.cache_dir) ja yksi SELECT."""
    return {"type": "sqlite", "file": file, "query": query}


def table(id, columns=(), rows=(), **fields):
    """Taulukko, jonka sisältö annetaan suoraan (inline)."""
    return component("table_view", id, data_source=inline_source(columns, rows), **fields)


def sqlite_table(id, file, query, **fields):
    """Taulukko, jonka rivit isäntä lukee SQLite-tiedostosta (satojatuhansia rivejä heti)."""
    return component("table_view", id, data_source=sqlite_source(file, query), **fields)


def vbox(*children, **fields):
    """Pystysuora säiliö."""
    return component("vbox", components=list(children), **fields)


def hbox(*children, **fields):
    """Vaakasuora säiliö."""
    return component("hbox", components=list(children), **fields)


def group(title, *children, layout="vbox", **fields):
    """Otsikoitu ryhmä (kehys)."""
    return component("group", title=title, layout=layout, components=list(children), **fields)


def spacer(stretch=1, **fields):
    """Venyvä tyhjä tila."""
    return component("spacer", stretch=stretch, **fields)


def gap(px, **fields):
    """Kiinteän kokoinen tyhjä tila."""
    return component("spacer", size=px, **fields)


def clock(format="HH:mm", **fields):
    """Kello, joka päivittyy itse (Qt:n muotoilu)."""
    return component("clock", format=format, **fields)


def image(file, **fields):
    """Kuva isännän resurssikansiosta tai välimuistikansion images/-kansiosta."""
    return component("image", file=file, **fields)


def qml(id, source, data=None, **fields):
    """QML-komponentti (protocol.md luku 13): ulkoasu QML:nä, logiikka moduulissa (host.data, host.send)."""
    return component("qml", id, source=source, data=data, **fields)


def _cell(v):
    return "" if v is None else str(v)
