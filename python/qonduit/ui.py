"""Building blocks for the components of a window's contents (protocol.md chapter 3.2).

Components are ordinary dicts that travel to the host as JSON as they are. The functions' extra keyword arguments are
added to the component as they are, so all the protocol's fields are available:

    ui.text_input("query", placeholder="E.g. screw", stretch=1)
    ui.button("save", "Save", default=True, tooltip="Ctrl+S")
    ui.label("Status", id="status", style="muted")
"""

__all__ = [
    "component", "label", "text_input", "text_area", "button", "checkbox", "combo_box", "table", "sqlite_table",
    "inline_source", "sqlite_source", "vbox", "hbox", "group", "spacer", "gap", "clock", "image", "qml",
]


def component(type_, id=None, **fields):
    """Any component: type, identifier and the protocol's fields."""
    c = {"type": type_}
    if id is not None:
        c["id"] = id
    c.update({k: v for k, v in fields.items() if v is not None})
    return c


def label(text, id=None, **fields):
    """A text. The identifier is needed only if the text is changed later (Window.set_text)."""
    return component("label", id, text=text, **fields)


def text_input(id, text=None, placeholder=None, **fields):
    """A single-line text field (password=True hides the characters, notify_changes=True sends the changes)."""
    return component("text_input", id, text=text, placeholder=placeholder, **fields)


def text_area(id, text=None, placeholder=None, **fields):
    """A multi-line text field."""
    return component("text_area", id, text=text, placeholder=placeholder, **fields)


def button(id, text, **fields):
    """A button (default=True: Enter presses it)."""
    return component("button", id, text=text, **fields)


def checkbox(id, text, checked=False, **fields):
    """A checkbox."""
    return component("checkbox", id, text=text, checked=checked, **fields)


def combo_box(id, items, selected=None, **fields):
    """A drop-down list; selected is an index or a text."""
    return component("combo_box", id, items=list(items), selected=selected, **fields)


def inline_source(columns, rows):
    """The data source of a small table (protocol.md chapter 5): columns and rows, the values are turned into text."""
    return {"type": "inline", "columns": list(columns), "rows": [[_cell(v) for v in row] for row in rows]}


def sqlite_source(file, query):
    """The data source of a large table: an SQLite file in the host's cache directory (Host.cache_dir) and one SELECT."""
    return {"type": "sqlite", "file": file, "query": query}


def table(id, columns=(), rows=(), **fields):
    """A table whose contents are given directly (inline)."""
    return component("table_view", id, data_source=inline_source(columns, rows), **fields)


def sqlite_table(id, file, query, **fields):
    """A table whose rows the host reads from an SQLite file (hundreds of thousands of rows at once)."""
    return component("table_view", id, data_source=sqlite_source(file, query), **fields)


def vbox(*children, **fields):
    """A vertical container."""
    return component("vbox", components=list(children), **fields)


def hbox(*children, **fields):
    """A horizontal container."""
    return component("hbox", components=list(children), **fields)


def group(title, *children, layout="vbox", **fields):
    """A titled group (frame)."""
    return component("group", title=title, layout=layout, components=list(children), **fields)


def spacer(stretch=1, **fields):
    """Stretching empty space."""
    return component("spacer", stretch=stretch, **fields)


def gap(px, **fields):
    """Fixed-size empty space."""
    return component("spacer", size=px, **fields)


def clock(format="HH:mm", **fields):
    """A clock that updates itself (Qt format)."""
    return component("clock", format=format, **fields)


def image(file, **fields):
    """An image from the host's resource directory or from the cache directory's images/ folder."""
    return component("image", file=file, **fields)


def qml(id, source, data=None, **fields):
    """A QML component (protocol.md chapter 13): the look in QML, the logic in the module (host.data, host.send)."""
    return component("qml", id, source=source, data=data, **fields)


def _cell(v):
    return "" if v is None else str(v)
