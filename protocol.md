# Qonduit – host–module protocol (version 2.14)

*Suomeksi: [protocol.fi.md](protocol.fi.md) (may lag behind; this English version is the reference).*

Qonduit is a "dumb" desktop host (C++/Qt, directory `host/`): it draws the desktop, the taskbar and the windows, but
knows nothing about business logic. **Modules** are separate processes (e.g. Java) that tell the host which windows
and components to show, and receive the user's events back. A module can be written in any language that can use a
Unix socket and JSON.

This document is the single source of the protocol: both the host and the module libraries implement it.

## 1. Connection

- **Unix domain socket**: `$XDG_RUNTIME_DIR/qonduit/qonduit.sock` (directory permissions 0700). The host sets the
  environment variable `QONDUIT_SOCKET` for the modules it starts; a module uses it when it is set.
- Only the owner of the directory can reach the socket. The protocol does no other authentication.
- **Framing**: every message is one JSON object **on one line** (UTF-8, ending in `\n`).
  The maximum line length is 16 MiB; a longer line closes the connection.
- Module → host messages have the field `"action"`. Host → module messages have the field `"event"`.
- Unknown fields are ignored (fields added later do not break old modules).
- Any module message may carry an optional `"request_id"` (string); the host repeats it in a possible `error` reply.

## 2. Handshake

The first message **is** `hello`. Other messages before it are rejected (`error`, and the connection is closed).

```json
{"action":"hello","protocol_version":"1.0","app":"inventory","title":"Inventory"}
```

The host replies:

```json
{"event":"welcome","protocol_version":"2.14","client_id":1,
 "host":{"name":"qonduit","version":"0.1"},"cache_dir":"/run/user/1000/qonduit/cache"}
```

- The major version (before the dot) must match, otherwise `error` (`code":"version"`) and the connection closes.
  The minor version may differ: an older module works with a newer host.
  Version 1.1 added the object desktop (chapter 7) and the `prompt` command, 1.2 login (chapter 8), 1.3 theme and
  texts (chapter 9) and 1.4 menus (chapter 10); they are optional, so older modules keep working. Version 2.0 replaced
  the host's login screen (chapter 8, 1.2) with full-screen views (`create_screen`): an incompatible change, hence major
  version 2. Version 2.1 added X11 window management, 2.2 its events, commands and rules for the module, and 2.3
  shortcuts and workspaces (chapter 12). 2.4 added selecting several objects (7.8): `item_drop` and
  `item_delete_request` got the field `items`. 2.5 added renaming an object (7.9), 2.6 the module's own icons (7.10),
  2.7 dropping files from a file manager (7.11), 2.8 the QML component (chapter 13), 2.9 the window's `center` option,
  2.10 QML for the taskbar and the start menu (13.6, including the shutdown confirmation), 2.11 icon references, the
  icon's tooltip, `container_open`, files dropped on the desktop background and the file clipboard (7.14), 2.12
  separate desktops on several monitors (7.15), 2.13 the taskbar's window menu (chapter 14), and 2.14 the window menu in
  the title bar, the commands *always on top*, *on all workspaces*, *force close*, `move_by` and `resize_by`, and
  forwarding unknown events from the taskbar QML to the module (`shell_qml_event`, 13.6).
- `cache_dir` is the directory where the module writes large table files (chapter 5).

## 3. Windows and components

### 3.1 `create_window`

```json
{"action":"create_window","window_id":"win1","title":"Inventory – product search",
 "width":800,"height":600,"layout":"vbox",
 "components":[
   {"type":"label","id":"lbl","text":"Enter a product code or name:"},
   {"type":"text_input","id":"q","placeholder":"E.g. 100234..."},
   {"type":"button","id":"go","text":"Search products"},
   {"type":"table_view","id":"tbl","stretch":1,
    "data_source":{"type":"inline","columns":["Code","Name"],"rows":[["1","Screw"]]}}
 ]}
```

- `window_id`: the module's own identifier (1–128 characters), unique within the module. A new window with the same
  identifier cannot be created before the previous one is closed (`error`, `code":"duplicate_window"`).
- `width`, `height` in pixels (default 640 × 480, limits 100–16384).
- `layout`: `vbox` (default) or `hbox`; `components` is a list of components.
- An invalid definition is rejected as a whole (`error`, `code":"bad_window"`); a window is never created partially.

`center` (optional, boolean): the window opens in the middle of the work area instead of cascading (version 2.9; e.g.
dialogs). `debug_state` reports the windows' position and size (`x`, `y`, `width`, `height`).

### 3.2 Components

Common fields: `type` (required), `id` (required for interactive components, unique in the window), `enabled`
(default true), `visible` (default true), `tooltip`, `stretch` (integer, default 0), `style` (a named style; the look
comes from the theme, see 8.3), `width`, `height`, `min_height` (px), `align` (`left`/`center`/`right` in a
container), `text_align` (text of a label or a clock), `autofocus` (true: focus goes here when the window or view
opens); containers also have `margins` (`[left, top, right, bottom]`) and `spacing`.

| `type` | Fields | Input in `form_state` |
|---|---|---|
| `label` | `text` | – |
| `text_input` | `text`, `placeholder`, `password`, `read_only`, `notify_changes` | string |
| `text_area` | `text`, `placeholder`, `read_only`, `notify_changes` | string |
| `button` | `text`, `default` | – |
| `checkbox` | `text`, `checked` | boolean |
| `combo_box` | `items` (list of strings), `selected` (index or text) | selected text |
| `table_view` | `data_source` (chapter 5) | – |
| `vbox`, `hbox` | `components`, `spacing` | – (children included) |
| `group` | `title`, `layout` (`vbox`/`hbox`), `components` | – (children included) |
| `qml` | `id` (required), `source` (QML text, required), `data`? (initial values, object), `background`? (color), `stretch` (default 1) | – (not in `form_state`; events `qml_event`, chapter 13) |
| `spacer` | `stretch` (default 1), `size` (fixed size in px; then it does not stretch) | – |
| `clock` | `format` (Qt format, e.g. `HH:mm`), `id`? | – (updates itself, language from the `locale` text) |
| `image` | `file` (name in the spec directory or in the cache directory's `images/`), `width`, `height` (px or `"20%"` of the screen) | – |

Limits: at most 16 levels of nesting and 5 000 components per window.

### 3.3 Other commands

| `action` | Fields | Effect |
|---|---|---|
| `close_window` | `window_id` | closes the window (no `window_closed` event: the module closed it itself) |
| `set_title` | `window_id`, `title` | changes the title |
| `set_property` | `window_id`, `target_id`, `property`, `value` | changes a component's property (below) |
| `set_table` | `window_id`, `target_id`, `data_source` | replaces a table's content |
| `refresh_table` | `window_id`, `target_id` | runs the SQLite query again (the content updates) |
| `message_box` | `message_id`, `title`, `text`, `kind`, `buttons` | shows a message box (3.5) |

**`set_property`** – supported properties:

| `property` | Components | Value |
|---|---|---|
| `text` | label, button, checkbox, text_input, text_area | string |
| `placeholder` | text_input, text_area | string |
| `checked` | checkbox | boolean |
| `items` | combo_box | list of strings (replaces) |
| `selected` | combo_box | index or text |
| `enabled`, `visible` | all | boolean |
| `tooltip` | all | string |
| `focus` | all focusable | `true` moves the focus |

Unknown window, component or property → `error` (`code":"not_found"` / `"bad_property"`).

### 3.4 Events (host → module)

User actions arrive as one event type, `user_action`:

```json
{"event":"user_action","action_type":"button_click","window_id":"win1","target_id":"go",
 "form_state":{"q":"Screwdriver"}}
```

`form_state` holds the current values of **all** input components of the window (text_input, text_area, checkbox,
combo_box), keyed by `id`.

| `action_type` | When | Extra fields |
|---|---|---|
| `button_click` | a button was pressed | – |
| `text_submitted` | Enter in a text_input | `value` |
| `text_changed` | the text changed (only if `notify_changes` is true) | `value` |
| `checkbox_toggled` | a checkbox changed | `value` (boolean) |
| `selection_changed` | a combo_box selection changed | `value` (text), `index` |
| `table_row_activated` | a table row was double-clicked or Enter was pressed | `row` (object: column → value), `row_index` |
| `table_selection_changed` | a table's selection changed | `row`, `row_index` |

Other events:

| `event` | Fields | When |
|---|---|---|
| `window_closed` | `window_id`, `reason` (`user`) | the user closed the window |
| `message_box_result` | `message_id`, `button` | a message box was answered (3.5) |
| `error` | `code`, `message`, `request_id`?, `window_id`?, `target_id`? | a command was rejected |
| `shutdown` | – | the host is closing; the module should end |

### 3.5 Message box

```json
{"action":"message_box","message_id":"m1","title":"Delete","text":"Delete the row?",
 "kind":"question","buttons":["yes","no"]}
```
`kind`: `info`, `question`, `warning`, `error`. `buttons`: a list of `ok`, `cancel`, `yes`, `no` (default `["ok"]`).
Reply: `{"event":"message_box_result","message_id":"m1","button":"yes"}`. Closing the box without choosing gives
`cancel` (or `no`/`ok` if `cancel` is not offered). A message box does not block anything else (it is not modal for the
whole host).

## 4. Module life cycle and isolation

- When the connection ends (the module exits or crashes), the host **closes all the module's windows and message
  boxes** and says so in the taskbar. Other modules and the desktop carry on normally.
- The user can close a window; the module gets `window_closed`. The module decides itself what happens next.
- The host can start modules from the start menu (chapter 6). A module can also be started elsewhere.

## 5. Table data source

`data_source` is either **inline** (small tables) or **sqlite** (large tables, which do not go through the socket).

```json
{"type":"inline","columns":["Code","Name"],"rows":[["1","Screw"],["2","Nail"]]}
```

```json
{"type":"sqlite","file":"inv101.sqlite","query":"SELECT code, name, stock_qty FROM search_results"}
```

- **sqlite**: the module writes an SQLite file into the `cache_dir` directory and sends only the file name and the
  query. The host opens the file **read-only** and reads the rows lazily, so even hundreds of thousands of rows show
  at once.
- **Safety limits (enforced by the host):**
  - `file` is either a bare file name or a path that **lies inside `cache_dir`**; any other path is rejected (`error`,
    `code":"forbidden_path"`).
  - `query` is a single `SELECT` statement (not several statements); anything else is rejected (`error`,
    `code":"forbidden_query"`).
- The host keeps the table's query open, and in SQLite's default mode (rollback journal) that **blocks writers**
  (`database is locked`). Two ways to update data work:
  1. write a new file under a new name and switch to it with `set_table` (recommended), or
  2. use SQLite's **WAL mode** (`PRAGMA journal_mode=WAL`) and call `refresh_table` after the changes.
- The query's column names are the table's headers.

## 6. Starting modules (host)

The host reads module definitions from the files `~/.config/qonduit/modules/*.json`:

```json
{"name":"Inventory","command":["java","-jar","/path/inventory.jar"],"cwd":"/path"}
```

They show in the start menu. Choosing one starts the command as a separate process and sets the environment variable
`QONDUIT_SOCKET` for it. `cwd` is optional.

## 7. Object desktop (version 1.1)

The host contains an **object desktop** as part of itself: the desktop has icons (objects), **containers** open like
folders into sub-windows, and icons are dragged from one container to another. The host takes care of drawing,
dragging and windows; **the module owns the data and decides the rules** (what happens on a drop).
This is the same idea as `SPEC.md`: objects, containers, types, moving and Ctrl-copy.

### 7.1 Concepts

- **Type** (`define_type`): the kind of an object (person, product, order...). It gives the icon, whether the object is
  a container and which types the container accepts. Types are per module.
- **Object** (`item_add`): `item_id` is the module's own identifier (1–128 characters, unique within the module).
- **Root**: the desktop itself is a container whose `parent_id` is `"desktop"` (default). It accepts everything.
  Several modules can add objects to the desktop; a container can only hold objects of the same module.
- An object's position in a container is either **its own** (`x`,`y` in pixels in the container's window) or not
  (then the layout is automatic: left to right, wrapping by the window's width).

### 7.2 Commands (module → host)

| `action` | Fields | Effect |
|---|---|---|
| `define_type` | `type`, `label`?, `icon`?, `container`?, `accepts`?, `creatable`? | defines a type (below) |
| `item_add` | `item_id`, `type`, `name`, `parent_id`?, `x`?, `y`?, `icon`? | adds an object (`icon`: the object's own icon, 7.10) |
| `item_remove` | `item_id` | removes the object and its contents; open container windows close |
| `item_move` | `item_id`, `parent_id`?, `x`?, `y`? | moves the object (to another container and/or position) |
| `item_arrange` | `ids`, `parent_id`?, `auto`? | orders the own module's objects in a container (default the desktop): the given identifiers move into the given order (the rest stay before them); `auto` removes the fixed positions of all the own module's objects, so the icons line up in rows (7.13) |
| `item_update` | `item_id`, `name`?, `status`?, `icon`? | changes the name, the text of the status line at the bottom of the container's window, or the object's own icon (7.10; empty = the type's icon) |
| `define_icon` | `icon`, `data` | sends the module's own icon (7.10) |
| `drop_result` | `drop_id`, `accepted` | answer to a drop (7.4) |
| `prompt` | `prompt_id`, `title`, `text`, `default`? | asks the user for a text (7.5) |

**`define_type`**: `icon` is the name of an icon: first the image the module sent itself (`define_icon`, 7.10), then a
file in the host's `spec/icons/` or `cache_dir/icons/` directory (a name only, not a path); a missing image is replaced
by a placeholder. A monochrome dark icon is lightened automatically on a dark desktop. `container` (default false)
makes the type a container; `accepts` is a list of types the container accepts (empty or missing = all); `creatable`
(default false) puts the type in the menu *New `<label>`…* (7.6). `accepts_files` (default false) allows dropping files
on icons of this type (7.11).

**Errors** (`error`): `duplicate_item`, `not_found` (object or parent), `bad_type` (unknown type), `not_container`
(the parent is not a container), `bad_item` (invalid field), `forbidden` (moving a container into itself).

### 7.3 User actions (host → module)

| `event` | Fields | When |
|---|---|---|
| `item_open` | `item_id` | double click, Enter or the menu's *Open* on a **non-container** (a container opens as the host's own window) |
| `item_drop` | `drop_id`, `item_id`, `target_id`, `x`, `y`, `copy` | an icon was dropped in a container (7.4) |
| `item_delete_request` | `item_id` | the menu's *Delete…* or the Delete key |
| `item_create_request` | `parent_id`, `type`, `name`, `x`, `y` | the menu's *New `<type>`…* and a name was given |
| `prompt_result` | `prompt_id`, `value` | a question was answered (`null` if cancelled) |

The host **does not change data itself**: drops, deletes and creations are requests that the module answers with
commands (`item_move`, `item_add`, `item_remove`).

### 7.4 Dragging and dropping

- Dragging starts when the mouse has moved at least 4 px from the press; the icon follows the mouse above all windows.
  The target pane (the desktop or a container window) is highlighted **green** if it accepts the type, otherwise
  **red**.
- **Local rules** (enforced by the host without the module): the target accepts the type (`accepts`), the target
  belongs to the same module, and a container is not put inside itself or its own contents. Otherwise the icon returns
  to its place and the module gets nothing.
- Otherwise the host sends an `item_drop` event. `target_id` is the target container's identifier or `"desktop"`;
  `x`,`y` is the drop position in the target's coordinates; `copy` is true if Ctrl was held down at the moment of
  release. A move within the same pane (only the position changes) is also an `item_drop`.
- The module must answer **exactly once** with the command `drop_result` (`accepted`: true/false). If it accepts, it
  must send the state changes (`item_move` for a move, `item_add` for a new copy) **before** the `drop_result`. A
  rejection leaves everything as it was (the icon stays in its original place throughout). If no answer arrives within
  10 seconds, the host treats the drop as rejected and says so in the taskbar.

### 7.8 Selecting several objects (version 2.4)

Several icons can be selected in a pane (the desktop or a container window): Ctrl- or Shift-click adds to or removes
from the selection, dragging from an empty spot draws a selection rectangle (Ctrl/Shift adds to the earlier
selection), Ctrl+A selects all and Esc clears the selection. Dragging a selected icon drags the whole selection (the
ghost shows the count), and Delete or the menu's *Delete…* applies to the whole selection. The selection is the host's
state and sends no events; the module only gets the requests based on it:

- `item_drop` now always has the field `items`: a list of `{"item_id", "x", "y"}` for all the objects being dropped
  (the first is the dragged object, whose data is also in the fields `item_id`, `x` and `y`). The icons' relative
  layout is kept: each one's position is the dragged object's position + the offset between the objects (not
  negative). A drop is a whole: the module answers with one `drop_result` and accepts or rejects all. The host sends
  the drop only if the target accepts **all** the objects; otherwise it rejects it itself. Objects owned by different
  modules produce one `item_drop` per owner. An old module that reads only `item_id` moves only the dragged object.
- `item_delete_request` has the field `items` (the identifiers of the objects to delete, the first also in
  `item_id`); one request per owner, so the module can ask for confirmation once.

**Long press** (touch screen): when the left mouse button (or a finger) is held on an icon or on an empty spot of a
pane for `long_press` milliseconds (theme, chapter 9; default 800, 0 = off) without moving, the same menu opens as with
the right button (the icon's menu, or the empty spot's menu). Moving past the drag threshold or releasing before the
time limit cancels it, so dragging and the selection rectangle work as before. A long press selects the icon like the
right button does (it leaves an already selected icon alone).

Test commands (`--allow-debug`, `container_id` = `desktop` or the identifier of an open container): `debug_select`
(`item_ids`, `additive`?), `debug_select_rect` (`x`, `y`, `width`, `height`, `additive`?), `debug_pane_key` (`key`:
`ctrl+a`, `escape`, `delete`, `return`), `debug_selection` (reply `debug_selection`: `selected`), `debug_mouse`
(`container_id`, `item_id`?, `type`: `press`/`move`/`release`, `x`, `y`: a mouse event for an icon or a pane),
`debug_popup` (reply `debug_popup`: `open`, `items`; `close`: closes the menu), `debug_drop_selection` (`item_id`,
`target_id`, `x`, `y`, `copy`: as if the user dragged the selection) and `debug_drop` with the field `items` for
dropping several objects.

### 7.9 Renaming an object (version 2.5)

The user can rename an object with the icon menu's *Rename…* (identifier `rename`; part of the default menu, and
`define_type`'s `menu` can contain it) or with F2 (one selected icon). The host opens an edit field over the icon's
name: Enter and leaving the field confirm, Esc cancels. The host **does not change the name itself**: it sends the
owning module the event

| `event` | Fields | When |
|---|---|---|
| `item_rename_request` | `item_id`, `name` | the user confirmed a new name (trimmed; an empty or unchanged name is not sent) |

and the name changes only when the module confirms it with `item_update` (`name`). The module decides whether the name
is accepted (e.g. validation, `SPEC.md` 2.5.1); when it rejects, it does nothing. Test commands: `debug_rename`
(`item_id`, `name`: sends the request directly), `debug_rename_edit` (`item_id`, `text`, `finish`:
`enter`/`escape`/`blur`: opens the edit field, types the text and finishes it) and the field `rename_editors` in the
`debug_scene` reply (icons whose name is being edited); `debug_pane_key` also understands the key `f2`.

### 7.10 The module's own icons (version 2.6)

A module can send its icons directly in the protocol, so the host does not need to find them on disk (also icons
created at run time, such as product pictures). `define_icon` (`icon`, `data`) registers an image: `icon` is an
identifier (Unicode letters and digits, dot, underscore, dash; 1–64 characters, no path and no leading dot) and `data`
the image encoded in base64. The identifier is used as an icon in two places: the type's `icon` (`define_type`) and
the **object's** own `icon` (`item_add` and `item_update`; an empty string restores the type's icon). The object's icon
wins over the type's icon.

- **Image requirements:** PNG, JPEG, GIF or BMP (not SVG), at most 512 kB, at most 1024×1024 px; the image is scaled
  to the icon size (`icon_size`, chapter 9) keeping the aspect ratio. A monochrome dark symbol is lightened on a dark
  desktop like file icons; a colored image is not changed. At most 500 icons and 16 MB decoded in total per module.
  Error: `bad_icon`; an invalid `icon` name in an object's field: `bad_item`.
- **Replacing:** sending the same identifier again replaces the image and redraws the icons that use it at once.
- **Namespace:** icons are per module. Another module's images are not visible, and two modules can use the same
  identifier for different images. Icons are removed when the module ends.
- **Lookup:** the object's icon = the object's own `icon` if it is found (a module image or a file in the host's
  `icons/`), otherwise the type's `icon`, otherwise a placeholder (the type's first letter).

Testing: the objects in the `debug_scene` reply have `icon` (the object's own identifier) and `icon_source` (`module`,
`file` or `placeholder`). The PKDesktop module sends its types' icons itself (from `spec/icons`) and
[`IconDemo`](java/src/qonduit/demo/IconDemo.java) draws product icons in the program.

### 7.11 Dropping files from a file manager (version 2.7)

The user can drag files from another program (e.g. a file manager; X11 XDND drop, `text/uri-list`) onto an icon on the
desktop or in a container's window. The host accepts the drop only if the object's type has `accepts_files: true` in
`define_type` and the drop holds at least one **local** file (other addresses are skipped). An accepting icon is
highlighted green during the drop, and the target becomes selected. The host does not read the files or decide
anything about them: it sends the object's owner the event

| `event` | Fields | When |
|---|---|---|
| `item_files_dropped` | `item_id`, `files` | files were dropped on an icon; `files` holds the files' absolute paths in drop order (at most 100) |

and the module decides what to do with them (e.g. the PKDesktop module copies the first valid image into the desktop's
`images` folder and sets it in the object's icon field, `SPEC.md` 4.6). Types without `accepts_files` do not take the
drop, so the user interface shows a refusal. Dropping on an empty area or on managed windows of other programs is not
supported. Test command (`--allow-debug`): `debug_drop_files` (`item_id`, `files`, `remote`?: adds a non-local address;
the icon's container window must be open; reply `debug_file_drop`: `accepted`) simulates the drop with Qt's drop
events.

### 7.14 File-based desktop (version 2.11)

Additions with which a module can show real files and folders from disk (PKDesktop's `--session` mode,
`SessionModule`):

- **Icon references.** An object's `icon` (`item_add`, `item_update`) and a menu item's `icon` (10.1) can be, besides
  the name of the module's own icon (7.10), `theme:<name>` (an icon from the user's icon theme, name
  `[A-Za-z0-9._+-]`, at most 128 characters) or `path:/absolute/path.png` (an image file on the host's machine; the host
  reads the file and scales it to the icon size). When the icon is not found, the type's icon is used. An invalid
  reference is rejected (`bad_item`, in a menu `bad_menu`).
- **`tooltip`** (`item_add`, `item_update`): the icon's own tooltip text (line breaks allowed) instead of the type and
  the name.
- **`container_open`** (`item_id`; host → module): the user opened a container as a window (or opened an already open
  one again). The module can fill the container only now (e.g. a folder's contents) and update its contents.
- **`desktop_options`** (`accepts_files`): the desktop background takes files dropped from a file manager (7.11).
  Dropping on the background of a container's window works for container types with `accepts_files`. Event
  `background_files_dropped` (`container_id`, `files`, `x`, `y`): `container_id` is the container's identifier or
  `desktop`. A drop meant for an icon that does not take files goes to the background of its container.
- **The start menu** can have an `icon` field in items and submenus, and the menu scrolls if it does not fit on the
  screen. The menu's QML searches all items with the typed text.
- **Clipboard.** On an icon pane Ctrl+C, Ctrl+X and Ctrl+V send the module owning the objects the event
  `clipboard_request` (`op`: `copy` or `cut` and `items`; `paste` and `container_id`, which goes to the container's
  owner, on the desktop to the `desktop_options` module). The module sets the clipboard with the command
  **`clipboard_set`** (`files`: absolute paths, `cut`) — the host writes `text/uri-list`,
  `x-special/gnome-copied-files` and `text/plain`, so other programs can paste — and reads it with the command
  **`clipboard_get`**, which the host answers with the event `clipboard` (`files`, `cut`). Only a module that uses
  object types or the `desktop_options` option may use these (`not_allowed`). The host does not copy files itself.
- **Shortcuts:** `wm_set_keys` also knows the multimedia keys (`XF86AudioRaiseVolume`, `XF86AudioLowerVolume`,
  `XF86AudioMute`, `XF86AudioMicMute`, `XF86AudioPlay/Stop/Prev/Next`, `XF86MonBrightnessUp/Down`, `XF86Sleep`,
  `XF86PowerOff`).
- **Keyboard in popups:** when the host is itself the window manager, Qt does not give a `Qt::Popup` window Qt Quick
  keyboard focus. QML popups (the start menu, the context menu) get the native keys as the `host` object's signal
  `keyPressed(key, text, modifiers)` (QML: `Connections { target: host; function onKeyPressed(key, text, modifiers)
  {...} }`; `key` is `Qt.Key_*`), and a click outside closes the window. Test: `host/tests/test_popupkeys.py` (real X11
  input).

Tests: `host/tests/test_refs.py` (host) and `tests/test_session.py` (SessionModule against the real host, temporary home
directory).

### 7.15 Desktops on several monitors (version 2.12)

With several monitors every monitor has **a desktop of its own**: its own wallpaper and its own icon pane. The taskbar
is only on the **primary monitor**, and the windows' work area (`wm_area`, now with `x` and `y` too), maximizing and
default positions are on the primary monitor above the taskbar (on other monitors the whole monitor). With one monitor
nothing changes.

- **`subscribe_monitors`** (module → host): subscribes to monitor information; the reply is an immediate `monitors`
  event, and the same event is sent whenever the monitors or the primary monitor change.
- **`monitors`** (host → module): reply to the subscription and whenever the monitors or the primary monitor change:
  `monitors`: a list of `{name, x, y, width, height, primary}` (global desktop coordinates) and `primary` (the primary
  monitor's name). With the `--monitors` option the names are `M1`, `M2`…
- **`set_primary_monitor`** (`name`; empty = the host's default): chooses the primary monitor; the taskbar and the root
  desktop (`desktop`) move there and `wm_area` updates. Unknown name: `not_found`.
- **`set_monitor_desktop`** (`monitor`, `container_id`; an empty identifier removes): a monitor (not the primary)
  gets one of the module's container objects as its desktop, and the container's contents show as a full-monitor icon
  pane. The primary monitor always shows the root desktop. Errors: `not_found` (unknown or not a container),
  `not_allowed` (the monitor belongs to another module, or the module has no object types).
- **`hidden: true`** (`item_add`, `item_update`): the object does not show in any pane; its children still show when it
  is a monitor's desktop. A monitor's desktop container is best hidden.

The icons of a monitor's desktop work as in a container's window (dragging, selecting, renaming, menus, dropping
files). The PKDesktop session keeps each monitor's files in the folder `<desktop folder>/.PKDesktop/monitor-<monitor>`
and offers "Set as primary monitor: …" in the empty spot's menu (the choice is remembered in the settings,
`primary.monitor`). Java: `DesktopApi.onMonitors`, `setPrimaryMonitor`, `setMonitorDesktop`, `addHidden`. Tests:
`host/tests/test_desktops.py` and `test_session_monitors.py`.

### 7.13 Arranging and icon size

- **`item_arrange`** (`ids`, `parent_id`?, `auto`?): the layout order is the order in which objects were added, and
  objects with a fixed position (`x`, `y`) stay where they are. The command moves the given objects, in order, to the
  end of the queue (the rest stay before them), and `auto: true` removes the positions, so the result is tidy rows in
  the given order. Only the own module's objects and within one container; errors: `not_found` (unknown object or
  container) and `bad_request` (object in another container, `ids` not a list). PKDesktop uses this in the empty spot
  menus of the desktop and containers: "Arrange by name/type" and "Automatic layout" (the same order is also sorted into
  the module's own model and saved).
- **`icon_zoom`** (`direction`: 1 or −1; host → module): the user turned the mouse wheel with Ctrl held down on an icon
  pane. The icons' size is theme (9.2: `icon_size`, `icon_width`, `icon_height`), so the host only asks: the event is
  sent to all modules that have types, and the module decides and sends the new sizes with a `set_theme` message
  (PKDesktop scales 75–200 % and offers "Larger/Smaller icons" and "Default size" in the desktop menu).
- Testing: `debug_wheel` (`container_id`, `delta`, `ctrl`), `debug_scene`'s `order` (container id → the children's
  identifiers). Test: `host/tests/test_arrange.py`.

### 7.12 Large numbers of objects

The host is sized for tens of thousands of objects (at most 100 000 per module, unlimited in total). For the user and
the module this shows as follows:

- **Scrolling:** a pane's (the desktop or a container window) contents scroll vertically when the icons do not fit: the
  mouse wheel, a scroll bar at the right edge, and PageUp, PageDown and Ctrl+Home/End. The automatic layout fills rows
  by the pane's width; fixed positions (`x`, `y`) are in layout coordinates (origin at the top left of the contents,
  not of the visible area), so they stay put regardless of scrolling. The `x`,`y` of drops, creations and the empty
  spot's menu are the same layout coordinates.
- **Virtualization:** only the visible icons (and a row around them) are widgets, and they are recycled while
  scrolling, so memory and painting do not grow with the number of objects. Selection (Ctrl+A, selection rectangle,
  group drop), renaming and dropping work for invisible objects too; renaming scrolls the object into view.
- **Efficiency:** adding, moving and removing an object take constant time (removal does not walk the siblings), and
  the pane's layout is computed once, a moment (20 ms) after the changes, so sending thousands of `item_add` messages
  in a row is fast. When a module ends, all its objects are removed in linear time. Measured (offscreen): adding and
  laying out 50 000 objects in under a second, 20 000 removals in under a second.
- **The module's responsibility:** `debug_scene` and the other test commands that return the whole state are O(n);
  the module's own storage (PKDesktop writes the whole desktop file after every change) scales accordingly.

Test commands (`--allow-debug`): `debug_pane_info` (`container_id`: reply `debug_pane_info`: `total` objects,
`visible_icons` icon widgets, `scroll_y`, `content_height`, `view_height`) and `debug_scroll` (`container_id`, `y`:
scrolls and replies like `debug_pane_info`).

### 7.5 Question

`prompt` shows a text question (it does not block anything else); the answer arrives as the event `prompt_result`
(`value` is a string, or `null` if the user cancelled). With it a module can, for example, ask for a quantity during a
drop: drop → `item_drop` → `prompt` → `prompt_result` → `item_move` + `drop_result`.

### 7.6 Menus

The empty spot's menu offers *New `<label>`…* for all `creatable` types that the target accepts (on the desktop the
types of all modules, in a container the accepted types of its module). After asking for the name the host sends an
`item_create_request`. The icon's menu: *Open*, *Rename…* (7.9) and *Delete…* (`item_delete_request`). Confirming a
delete belongs to the module (e.g. `message_box`).

### 7.7 When a module ends

When a module ends, its objects are removed from the desktop and its container windows are closed (like windows,
chapter 4). The host does not store object data: storage is the module's responsibility, and the module sends the
contents again when it starts.

## 8. Full-screen views (version 2.0)

A module can show a **full-screen view**: a page covering the whole shell (the desktop and the taskbar), whose
contents are built from the same components as a window's (3.2). This way, for example, login, welcome and lock
screens are the module's code: **the host knows nothing about logging in**, it only draws the view and passes on the
input. User names, passwords and desktop files belong to the module (`SPEC.md` chapter 5.1). The texts and timings of
PKDesktop's login and welcome screens are in the file [`screens.xml`](examples/pkdesktop/spec/screens.xml), the look in
the theme (`theme.xml`).

### 8.1 `create_screen`

Fields: `screen_id` (required, unique in the same namespace as `window_id`; the same identifier twice gives the error
`duplicate_window`), `layout` and `components` as in `create_window`, and:

| Field | Default | Meaning |
|---|---|---|
| `background` | `"wallpaper"` | the theme's wallpaper or a color (`"#102030"`) |
| `fade_in`, `fade_out` | 0 | fading in/out, ms (0–10000) |
| `hold` | 0 | > 0: the view closes by itself after this time (ms, at most 3 600 000) |
| `dismiss` | `"none"` | `click`, `key` or `any`: the user can close the view with the mouse and/or a key |
| `margins` | `[0,0,0,0]` | `[left, top, right, bottom]`, px |
| `spacing` | the style's default | space between components, px (0–200) |

**Keyboard:** when a full-screen view opens, the host takes the keyboard focus from the active program window to the
view (2.14; otherwise e.g. text typed into a search palette would go to the program) and gives it back to the same
window when the last view closes. Test: `host/tests/test_screenfocus.py`.

An invalid value gives a `bad_window` error and creates nothing. Components work as in a window: `set_property`,
`user_action` events (`button_click`, `text_submitted`...), `close_window` and `set_title` (no effect) use the view's
identifier as `window_id`. A button with `default: true` is activated by Enter; `autofocus` chooses the component to
focus. A new view comes on top of the earlier ones.

### 8.2 Closing

- The module closes a view with the command `close_window`; no event follows.
- When a view closes by itself or because of the user, the module gets a `window_closed` event whose `reason` is
  `timeout` (`hold` elapsed) or `dismissed` (a click or a key according to the `dismiss` setting).
- When the module ends, its views go away (like windows, chapter 4).

### 8.3 Named styles

`style` picks a look from the theme: `clock_big`, `clock_small`, `title`, `subtitle`, `muted`, `text`, `error`,
`welcome` (labels and the clock), `card` (container: a glassy card), `field` (`text_input`) and `primary`, `link`,
`bottom_button` (`button`). Colors and sizes (`card_bg`, `card_radius`, `accent`, `clock_big_size`...) are in the
theme (chapter 9), so the module decides neither pixels nor colors.

### 8.4 Shutdown request

`request_shutdown` (`confirm`, default true) shuts the desktop down: with a confirmation like the start menu's *Shut
down* (the host's own QML window `shutdown`, chapter 13: colors from the theme and texts from the language pack
`shutdown.title`, `shutdown.question`, `button.yes`, `button.no`; the default and Esc are *No*; if the window's QML is
missing, a Qt dialog is used), or at once (`confirm: false`). Modules get the `shutdown` event as before.

### 8.5 Login as the module's task

Login is thus an ordinary view of the module (in PKDesktop the look is QML, chapter 13: `spec/qml/login.qml` and
`welcome.qml`; the module gives the QML its texts, colors and state with `host.data` and gets the events `submit`,
`toggle` and `shutdown`): the PKDesktop module shows the screen (`login`), checks the credentials itself, closes the
screen, shows the welcome screen (`welcome`: an image sized in `%`, `fade_in`/`hold`/`fade_out`, `dismiss: any`) and
then sends the objects. Logging out is a start menu item that the module defines itself (chapter 10) and from which it
gets a `menu_action` event. The password travels only through the module's socket; the host neither stores nor logs
it, and the module should store only a hash (e.g. PBKDF2) and clear the received characters after use.

## 9. Theme and texts (version 1.3)

The host's **look and all user interface texts can be set by the module**. The host has built-in defaults (it works
without a module), and a module overrides the ones it wants. The settings are **layers**: every module has a layer of
its own, partial updates accumulate, a newer module's layer wins over an older one's, and when a module ends its layer
goes away and the defaults (or other modules' settings) return. Changes show at once in windows that are already open.

| `action` | Fields | Effect |
|---|---|---|
| `set_theme` | `theme` (object) | sets parts of the theme (9.1) |
| `set_strings` | `strings` (object: key → text) | sets texts (9.2) |

**Errors:** an invalid value (wrong type, range or color) rejects **the whole message** (`error`, `code` `bad_theme` or
`bad_strings`, and nothing changes). Unknown keys are skipped and reported with the error `unknown_theme_keys` or
`unknown_string_keys` (the known keys are applied), so a newer module works with an older host.

### 9.1 Theme

```json
{"action":"set_theme","theme":{
  "colors":{"accent":"#E11D48"},
  "metrics":{"taskbar_height":56},
  "wallpaper":{"type":"image","file":"sky.png","mode":"fill"}}}
```

**Colors** (`colors`): `#RGB`, `#RRGGBB`, `#RRGGBBAA`, `rgb(r,g,b)`, `rgba(r,g,b,a)` (a = 0..1 or a percentage) or a
color name.

| Key | Default | Use |
|---|---|---|
| `accent` | `#4F7CFFFF` | accent color (buttons, selection, focus) |
| `accent_hover` | `#6B92FFFF` | hover shade of the accent |
| `button_disabled` | `#5A6078FF` | background of a disabled button |
| `card_bg` | `#0E1226AF` | background of a card (`card`) |
| `card_border` | `#FFFFFF26` | border of a card (`card`) |
| `desktop_icon_tint` | `#EBEEFFFF` | tint of monochrome icons on a dark background |
| `desktop_text` | `#F0F3FFFF` | icon names on the desktop |
| `drop_accept` | `#3CC878FF` | border of a drop target (accepts) |
| `drop_deny` | `#EB5050FF` | border of a drop target (rejects) |
| `error` | `#FF8C8CFF` | color of error messages |
| `field_bg` | `#FFFFFF14` | background of an input field |
| `field_bg_focus` | `#FFFFFF22` | background of a focused field |
| `field_border` | `#FFFFFF2D` | border of an input field |
| `frame_active` | `#308CC6FF` | a window's title bar, active (all windows, other programs' too) |
| `frame_active_text` | `#FFFFFFFF` | text of the active title bar |
| `frame_inactive` | `#EFEFEFFF` | title bar of an inactive window |
| `frame_inactive_text` | `#000000FF` | text of an inactive title bar |
| `notice` | `#FBBF24FF` | the taskbar's notice text |
| `panel_bg` | `#F4F5FAFF` | background of a container window |
| `panel_text` | `#1E2130FF` | icon names in a container window |
| `splash_bg` | `#000000FF` | background of the splash screen |
| `taskbar_active` | `#FFFFFF28` | the active window's button |
| `taskbar_bg` | `#0C0F20EB` | background of the taskbar |
| `taskbar_border` | `#FFFFFF1E` | top edge of the taskbar |
| `taskbar_hover` | `#FFFFFF2D` | hover of a taskbar button |
| `taskbar_text` | `#FFFFFFFF` | text of the taskbar |
| `taskbar_text_muted` | `#B4BCDCFF` | the taskbar's date |
| `text` | `#EBEEFFFF` | main text on dark surfaces |
| `text_muted` | `#A0A8C8FF` | dim text (captions) |

**Sizes** (`metrics`, integers):

| Key | Default | Range | Use |
|---|---|---|---|
| `card_radius` | 28 | 0–60 | rounding of a card's corners (px) |
| `clock_big_size` | 84 | 24–200 | font size of the big clock (`clock_big`) (px) |
| `control_radius` | 14 | 0–30 | rounding of fields and buttons (px) |
| `icon_height` | 98 | 48–300 | height of an icon's cell (px) |
| `icon_margin` | 10 | 0–100 | icons' margin and automatic spacing (px) |
| `icon_size` | 48 | 16–128 | size of an icon's image (px) |
| `icon_width` | 92 | 48–300 | width of an icon's cell (px) |
| `taskbar_height` | 48 | 24–200 | height of the taskbar (px) |

**Timings** (`timing`, milliseconds):

| Key | Default | Range | Use |
|---|---|---|---|
| `drop_timeout` | 10000 | 1000–120000 | how long the module is waited for on a drop |
| `long_press` | 800 | 0–10000 | a long press (ms) on an icon or an empty spot opens the menu like the right button (touch screen); 0 = off |
| `notice_duration` | 6000 | 500–60000 | how long a taskbar notice shows |
| `splash_fade_in` | 1500 | 0–10000 | fading in of the splash screen |
| `splash_fade_out` | 900 | 0–10000 | fading out of the splash screen |
| `splash_hold` | 1300 | 0–10000 | how long the splash screen stays |

**Font** (`font`): `family` (text, empty = the system default) and `size` (integer 0–48 pt, 0 = default).

**Flags** (`flags`, booleans, all `true` by default): `taskbar_visible` (the whole taskbar), `taskbar_start` (the
start button), `taskbar_windows` (window buttons) and `taskbar_clock` (the clock). By hiding parts a module can build
a taskbar of its own or remove it.

**Wallpaper** (`wallpaper`): `type` (`gradient`, the default, or `image`), `from` and `to` (the ends of the gradient),
`glows` (a list of at most 8 soft color glows: `x`, `y` 0–1 relative to the screen, `radius` 0.05–3 (relative to the
screen's larger side) and `color`), `file` and `mode`. The image is looked up **by name** (a file name only, no path)
in the directories `spec/wallpapers/` and `cache_dir/wallpapers/`; `mode` is `fill` (fills, the default), `fit`,
`center` or `tile`. If the image is not found, the gradient is used. Default: `from` `#090D1FFF`, `to` `#1E1B4BFF` and
three glows (`spec/theme.xml`).

### 9.2 Texts

Key → text. `{name}` is replaced at run time. Texts are at most 500 characters. The time format keys (`*_format`) are
Qt format strings (`HH:mm`, `yyyy-MM-dd`, `dddd d. MMMM`), and `locale` is a language code for the names in dates
(`en`, `fi`...). The built-in defaults are English; a module sends its own language.

| Key | Default | Placeholders |
|---|---|---|
| `button.cancel` | Cancel | – |
| `button.no` | No | – |
| `button.ok` | OK | – |
| `button.yes` | Yes | – |
| `clock.date_format` | yyyy-MM-dd | – |
| `clock.time_format` | HH:mm | – |
| `item.delete` | Delete… | – |
| `item.rename` | Rename… | – |
| `item.name_label` | Name: | – |
| `item.new` | New {type}… | type |
| `item.new_title` | New {type} | type |
| `item.open` | Open | – |
| `locale` | en | – |
| `menu.host_name` | Qonduit | – |
| `menu.no_modules` | (no modules) | – |
| `menu.shutdown` | Shut down | – |
| `notice.drop_invalid` | Invalid drop | – |
| `notice.drop_rejected` | «{name}» does not accept this type | name |
| `notice.drop_timeout` | The module did not answer the drop | – |
| `notice.module_ended` | {app} ended | app |
| `notice.module_start_failed` | Starting the module failed: {name} | name |
| `shutdown.question` | Shut down Qonduit? | – |
| `shutdown.title` | Shut down | – |
| `taskbar.start` | Start | – |
| `window.above` | Always on top | – |
| `window.close` | Close | – |
| `window.maximize` | Maximize | – |
| `window.minimize` | Minimize | – |
| `window.restore` | Restore | – |

The `window.*` texts are used in the minimal menu of the taskbar's window menu (chapter 14) and as the tooltips of the
window frame's buttons.

### 9.3 Definition files

The language-independent definition holds the defaults as XML: [`theme.xml`](examples/pkdesktop/spec/theme.xml) and
[`strings.xml`](examples/pkdesktop/spec/strings.xml). The PKDesktop module sends them to the host when it starts, so
**changing the look or the language only takes editing these files**. Their default values are the same as the host's
built-in ones (a test makes sure of it).


## 10. Menus and the taskbar (version 1.4)

Menus are defined by the **module**, and the host draws them. The host's built-in menus (the icon's *Open*, *Rename…*
and *Delete…*, the empty spot's *New …*, and the start menu's list of modules and *Shut down*) are used only when the
module has not defined its own.

### 10.1 Menu items

A menu is a list of items. Every item is an object:

| Field | Meaning |
|---|---|
| `type` | `item` (default, selectable), `separator`, `header` (a non-selectable heading) or `submenu` |
| `label` | text (required for all but a separator; at most 200 characters) |
| `id` | identifier of a selectable item (at most 128 characters); it comes to the module in the event |
| `action` | an action the host performs instead of an `id`; supported: `shutdown` (shut down with confirmation) |
| `enabled` | `false` = shown grey (default `true`) |
| `icon` | optional icon: `theme:<name>` or `path:/path` (7.14) |
| `check`, `checked` | check mark (2.14; `item` only): `check` is `"check"` (a tick) or `"radio"`, `checked` (default `false`) gives the state; the module updates the state by sending the menu again. The QML menu (`contextmenu`) draws the mark |
| `items` | the items of a `submenu` |

An `item` must have an `id` or an `action`. Limits: at most 4 nested levels and 300 items. An invalid menu is rejected
as a whole (`error`, `code` `bad_menu`).

### 10.2 Start menu

| `action` | Fields | Effect |
|---|---|---|
| `set_start_menu` | `items` | sets the module's part of the start menu (replaces the same module's earlier part; an empty list removes the part) |

The parts of several modules show one after another with a separator between them; when a module ends, its part goes
away. On a selection the host sends the part's owner the event `{"event":"menu_action","menu":"start","id":"..."}`
(the host handles `action` items itself). When no module has defined a menu, the host's own shows (a heading, the
`~/.config/qonduit/modules/*.json` modules and *Shut down*).

### 10.3 The icon's menu

`define_type` gets the field `menu` (a list of items). It replaces the default (*Open*, *Rename…*, *Delete…*). The
identifier **`rename`** opens name editing (7.9). The identifiers **`open`** (like a double click: a container opens as
the host's window, anything else sends `item_open`) and **`delete`** (sends `item_delete_request`) are performed by the
host; the others come to the module as `{"event":"item_menu","item_id":"...","id":"..."}`. The menu is read every time
it opens, so redefining the type updates it.

### 10.4 The empty spot's menu

The empty spot's menu has first the creation items *New `<type>`…* (from the `creatable` types, protocol 7.6) and after
them, behind a separator, the module's own items:

- for a container: `define_type`'s field `background_menu` (container types only);
- for the desktop: the command `set_desktop_menu` (`items`; the items of several modules one after another, they go
  away when the module ends).

These menus have no submenus (`bad_menu`). A selection gives the owner
`{"event":"background_menu","container_id":"desktop"|<identifier>,"id":"...","x":..,"y":..}` (the click position in
the container's coordinates).

### 10.5 Parts of the taskbar

The parts of the taskbar (`taskbar_visible`, `taskbar_start`, `taskbar_windows`, `taskbar_clock`) are hidden with the
theme's flags (9.1). A module can thus hide the whole bar, or just the clock, and build windows of its own instead.

## 11. Testing

The host can be started in test mode with `--allow-debug`, and then it also supports these commands (for testing only):
`debug_click` (`window_id`, `target_id`), `debug_activate_row` (`window_id`, `target_id`, `row`), `debug_screenshot`
(`path`), `debug_widgets` (`window_id`: returns the event `debug_widgets` with the components' texts),
`debug_close_window` (`window_id`: as if the user closed the window), `debug_theme` (returns the current theme and
texts), `debug_ui` (returns the current texts and sizes of the host's user interface), `debug_start_menu` /
`debug_start_click` (`id`), `debug_item_menu` / `debug_item_menu_click` (`item_id`, `id`) and `debug_background_menu` /
`debug_background_menu_click` (`container_id`, `id`, `x`, `y`) for inspecting and choosing in menus,
`debug_screen_dismiss` (`window_id`, `kind`: `click`/`key` – simulates a click or a key on a view, reply
`debug_dismiss` with the field `closed`), `debug_type` (`window_id`, `target_id`, `text`: types into a field) and
`debug_state` (returns the event `debug_state` with the windows and views (`screen`: true), open questions and message
boxes), and for the object desktop `debug_drop` (`item_id`, `target_id`, `x`, `y`, `copy`), `debug_open` (`item_id`),
`debug_request_delete` (`item_id`), `debug_request_create` (`parent_id`, `type`, `name`) and `debug_scene` (returns
the event `debug_scene` about the objects and the open container windows).
A module can thus test the protocol without a display (`QT_QPA_PLATFORM=offscreen`).

## 12. Window management (X11, versions 2.1–2.3)

Qonduit can act as an **X11 window manager**: other programs' windows come to the desktop as windows just like the
modules' windows (frame, title, minimizing, a taskbar button). Management starts when the shell is visible, and only
if no other window manager is running (otherwise the host works as before) and the platform is X11 (`--no-wm` turns it
off). Wayland sessions are not supported. Division of labor: the host handles the fast things (frames, dragging,
resizing, focus), **the module decides the rules** (placement, size, state, frame, taskbar) and can control windows
with commands. When window management is not in use, all `wm_*` commands answer with the error `no_wm`.

### 12.1 Mechanism (version 2.1)

- **Focus:** a new window is activated; a click inside a window activates it, and the click is still passed to the
  program. The keyboard follows the active window. Qonduit's own window (e.g. a login field) gets the keyboard back
  with a click.
- **Closing:** the frame's close button sends `WM_DELETE_WINDOW` (the program can ask about saving); if the program
  does not support it, its connection is killed. The window goes away when the program closes it or dies, or hides it
  itself (withdraw).
- **Size and position:** a window gets the size it asks for (not below 120×60 px) unless a rule says otherwise; the
  default position is cascading. The program's later size and position requests (`ConfigureRequest`) do not change
  the frame; the program is told the geometry in effect.
- **Title:** `_NET_WM_NAME` or `WM_NAME`; changes are followed.
- **Exclusions:** `_NET_WM_WINDOW_TYPE_DOCK` and `_DESKTOP` windows are shown as they are, without a frame;
  override-redirect windows (menus, tooltips) and Qonduit's own windows (dialogs) are not managed. Windows opened before
  Qonduit are taken under management at startup. When Qonduit ends, the managed windows are returned to the root and
  stay alive.
- **EWMH:** `_NET_SUPPORTING_WM_CHECK` (name `Qonduit`), `_NET_CLIENT_LIST`, `_NET_ACTIVE_WINDOW` (also as client
  messages: `wmctrl -a`), `_NET_CLOSE_WINDOW` (`wmctrl -c`), `_NET_NUMBER_OF_DESKTOPS` (1), `WM_STATE` and
  `WM_CHANGE_STATE` (minimizing).
- **Docks (struts):** the `_NET_WM_STRUT_PARTIAL` (or `_NET_WM_STRUT`) of a `_NET_WM_WINDOW_TYPE_DOCK` window reserves
  an edge: the host moves the desktop and the taskbar out from under it (with several docks, the largest demand on each
  edge), publishes `_NET_WORKAREA` and gives the area back when the dock goes away; maximized windows fill only the
  remaining area. `debug_wm` reports `struts`. Test: `host/tests/test_strut.py`.
- **Attention and full screen:** the urgency flag of `WM_HINTS` and `_NET_WM_STATE_DEMANDS_ATTENTION` mark the window
  (`urgent` in the wm description and in the taskbar's `tasks` list), and the QML bar highlights the button; activating
  acknowledges it (the active window is not marked). `_NET_WM_STATE_MAXIMIZED_*` is handled as maximizing.
  `_NET_WM_STATE_FULLSCREEN` (as a message or as the program's own property before mapping; also the rule `state:
  fullscreen`) fills the whole screen: the window is maximized, the module's QML frame hides its title bar and border
  (`WindowFrame::setChrome`; Qt's own frame stays visible), the taskbar and the docks' edge reservations give way as long
  as the full-screen window is active and visible, and `_NET_WM_STATE` tells the program the state. The state is undone
  on removal, when another window is activated and when the window closes. `fullscreen` shows in the wm description.
- **Size hints:** the minimum and maximum size of `WM_NORMAL_HINTS` (`PMinSize`, `PMaxSize`) limit the window's initial
  size, dragging from the frame's edges, `wm_move_resize` and the non-maximized size; a change of the hints (with the
  limits included) is followed. Qt rewrites an embedded window's hints itself without limits, so removing the limits
  afterwards is not followed. Resize increments (`PResizeInc`, `PBaseSize`) and the aspect ratio (`PAspect`) are
  enforced when the user drags the window by an edge or a corner of the frame (the opposite edge stays put); rules
  (12.3) and the module's commands (`wm_move_resize`) give an exact size limited only by the minimum and maximum.
  `min_size`, `max_size` and `resize_inc` show in the wm description. Test: `host/tests/test_wmhints.py`.
- **Placement without a rule:** if the program has set the window's position (`WM_NORMAL_HINTS` USPosition or
  PPosition; PPosition alone at 0,0 does not count), the position is respected and clamped to the work area; otherwise
  windows cascade. A `notification` window (`_NET_WM_WINDOW_TYPE_NOTIFICATION`) is by default frameless, without a
  taskbar button and focus, at the requested position; rules override these.
- **Window type:** a window is `splash` if it has `_NET_WM_WINDOW_TYPE_SPLASH` (a splash image); `dialog` if it has
  `WM_TRANSIENT_FOR` or `_NET_WM_WINDOW_TYPE_DIALOG`; otherwise `normal`.

### 12.2 Events and commands (version 2.2)

Window description (`window`): `xid`, `title`, `class` (the WM_CLASS class), `instance`, `type`
(`normal`/`dialog`/`splash`/`notification`), `x`, `y`, `width`, `height` (the **client area**, the program's own
content without the frame, in desktop area coordinates), `state` (`normal`, `maximized`, `minimized`), `visible` (also
false for a window on another workspace), `active`, `decorated`, `taskbar`, `workspace` (from 0, -1 = all) and `frame`
(`left`, `top`, `right`, `bottom`: the frame's edges around the client area in px; use them to lay out windows frame
included).

| `action` | Fields | Effect |
|---|---|---|
| `wm_subscribe` | – | starts sending window events; first `wm_area` and a `wm_window_added` for every existing window |
| `wm_unsubscribe` | – | stops the events (also when the connection ends) |
| `wm_list` | – | reply `wm_windows`: `windows` and `area` |
| `wm_set_rules` | `rules` | the module's window rules (12.3); replaces this module's earlier ones; error `bad_rules` |
| `wm_move_resize` | `xid`, `x`?, `y`?, `width`?, `height`? | sets the client area's position and/or size (width, height ≥ 50); returns a maximized or minimized window to normal |
| `wm_state` | `xid`, `state` | `normal`, `maximized` or `minimized` |
| `wm_activate` | `xid` | brings the window to the front and focuses it |
| `wm_close` | `xid` | asks the program to close the window (12.1); the removal comes as an event |

Errors: `no_wm`, `bad_rules`, `not_found` (unknown `xid`), `bad_wm_command` (invalid value).

| `event` | Fields | When |
|---|---|---|
| `wm_area` | `width`, `height` | at the start of the subscription and when the desktop area's size changes (the windows' coordinate system, excluding the taskbar) |
| `wm_window_added` | `window` | a new window (the rules have already been applied) |
| `wm_window_removed` | `xid` | the window was closed, or the program died or hid it |
| `wm_window_changed` | `xid`, `title` | the title changed |
| `wm_window_activated` | `xid` | the active window changed (0 = no window of another program, e.g. Qonduit's own) |
| `wm_window_state` | `xid`, `state` | the state changed (also the user's minimizing and maximizing from the frame) |
| `wm_window_above` | `xid`, `above` | "always on top" changed (2.14; chapter 14) |

Position and size changes while the user drags send no event; `wm_list` gives the current geometry.

### 12.3 Window rules

`wm_set_rules` takes a list of rules. A rule is an object whose fields are `match` (conditions) and actions:

| Field | Value | Meaning |
|---|---|---|
| `match.class` | string | WM_CLASS class or instance, case-insensitive |
| `match.title_contains` | string | the title contains the text (case-insensitive) |
| `match.type` | `normal`/`dialog`/`splash`/`notification` | window type |
| `place` | `cascade` (default), `center`, `client`, `top_left`, `top_right`, `bottom_left`, `bottom_right` | placement in the desktop area; `client` = the position the program asked for |
| `x`, `y` | integers (given together) | a fixed position (wins over `place`) |
| `workspace` | -1–15 | the workspace the window opens on (-1 = all; a number too large is clamped to the last workspace); it opens hidden if that is not the current one |
| `width`, `height` | 50–16384 | size (client area) |
| `state` | `normal`, `maximized`, `minimized`, `fullscreen` | initial state; `fullscreen` fills the desktop area without a frame (the taskbar stays visible) |
| `decorated` | boolean | false: no frame and no title bar (no dragging) |
| `taskbar` | boolean | false: no button in the taskbar |

A rule without conditions (no `match`) matches everything. **Resolution:** across layers (one per module, newest
first) and the rules of a layer (in order), every property is set by the first matching rule that defines it. At most
500 rules. An unknown field or an invalid value rejects the whole list (`bad_rules`, and the earlier rules stay). When
a module ends, its rules are cancelled. The PKDesktop module reads its rules from the file
[`windows.xml`](examples/pkdesktop/spec/windows.xml).

### 12.3b Several monitors

With several monitors the shell covers the whole desktop (the union of all monitors; a frameless window), and the
taskbar is at its bottom edge. The monitors come from Qt or from the option `--monitors "x,y,WxH;x,y,WxH"` (desktop
area coordinates; useful when Qt does not see the monitors, e.g. plain Xinerama). In multi-monitor mode maximizing
(`maximized`, also `fullscreen`) fills **the monitor the window is on**, and restoring remembers the previous size and
position; setting the size with a command or the user dragging removes the fill. Edge snapping works with the
monitor's edges: left/right edge = half of the monitor, top edge = fill the monitor. With one monitor Qt's own
maximizing is used. Test: `host/tests/test_monitors.py`.

### 12.4 Look of the frames

The title bar colors of all windows (the modules' own too) come from the theme: `frame_active`, `frame_active_text`,
`frame_inactive`, `frame_inactive_text` (chapter 9). Changing the theme updates the open windows. The title bar can be
replaced by the module's QML (chapter 13.6, `windowframe`).

### 12.5 Shortcuts (version 2.3)

| `action` | Fields | Effect |
|---|---|---|
| `wm_set_keys` | `keys` | sets the module's global shortcuts; replaces this module's earlier ones; error `bad_keys` |

`keys` is a list of objects `{"id": "...", "key": "Super+Shift+Return"}`. A combination is modifiers (`Ctrl`, `Alt`,
`Shift`, `Super`; also `Mod1`, `Mod4`, `Win`, `Meta`) and one key: a letter, a digit, `F1`–`F12`, `Return`, `Tab`,
`Escape`, `Space`, `BackSpace`, `Delete`, `Insert`, `Home`, `End`, `PageUp`, `PageDown`, `Left`, `Right`, `Up`, `Down`,
`Print`, `minus`, `plus`, `comma`, `period`, `slash`, `backslash`, `equal`, `semicolon`, `apostrophe`, `grave`. The host
grabs the combinations for the whole screen (also when another program's window is active), and Caps Lock or Num Lock
do not prevent them. On a press the module gets the event `wm_key` (`id`); only the module owning the combination gets
it.

- At most 200 entries; `id` 1–64 characters and unique; the same combination twice (e.g. `Super+a` and `super+A`) is
  an error. An invalid list is rejected as a whole and the earlier keys stay.
- If two modules grab the same combination, the newer layer wins; when it ends, the older one takes effect again. If
  some other X program has already grabbed the combination, the host sends the event `wm_key_failed` (`ids`: the
  identifiers of the failed entries); the other entries work.
- When a module ends, its shortcuts are cancelled.

### 12.6 Workspaces (version 2.3)

A window has a workspace (from 0) or shows on all of them (-1). Only the windows of the current workspace are visible
and in the taskbar; the others are hidden (the state `normal`/`maximized` is kept, and a minimized window stays
minimized when coming back). There is one workspace by default. When there are several, the taskbar has workspace
buttons. Workspaces apply to other programs' windows; the modules' own windows always show.

| `action` | Fields | Effect |
|---|---|---|
| `wm_set_workspaces` | `count` (1–16), `names`? | sets the number and names of workspaces (at most 32 characters; a missing name is a number); reducing moves windows to the last remaining one |
| `wm_workspace` | `index` | switches workspace; activates the workspace's previous active (or topmost) window |
| `wm_move_to_workspace` | `xid`, `workspace` | moves the window to a workspace (-1 = all) |

Events: `wm_workspace` (`index`, `count`, `names`; at once on subscription and after every change) and
`wm_window_workspace` (`xid`, `workspace`). Errors: `bad_wm_command`, `not_found`. EWMH: `_NET_NUMBER_OF_DESKTOPS`,
`_NET_CURRENT_DESKTOP` (also as a client message: `wmctrl -s`) and `_NET_WM_DESKTOP` (also as a client message).

### 12.7 Layouts and policy in Java

Layouts (grid, master + stack...) are not the host's job: the module computes the rectangles and places the windows
with `wm_move_resize`. In the Java library `WmLayouts` (grid, master + stack) and `HostWm.placeOuter` (places a window
frame included, using the description's `frame` edges) do this. The PKDesktop module implements a whole policy based on
the file [`keys.xml`](examples/pkdesktop/spec/keys.xml)
([`WmPolicy`](examples/pkdesktop/src/pkdesktop/app/WmPolicy.java)): workspaces, shortcuts, cycling windows,
maximizing, closing and switching the layout per workspace.

### 12.8 Testing

Test commands (`--allow-debug`): `debug_wm` (reply `debug_wm`: `enabled` and `windows`), `debug_wm_close` and
`debug_wm_activate` (`xid`). Tests: `host/tests/test_wm.py` (Xephyr, xterm, xdotool, wmctrl).

## 13. QML component (version 2.8)

The component `qml` shows a **QML layout** inside a window (or a full-screen view): the look, animations and
composition are QML, the logic stays in the module. The module sends the QML text in the component's field `source`;
the host runs it with Qt Quick (software rendering, so Xephyr and environments without GL work; `QONDUIT_QML_GL=1` uses
the GPU; the Controls style is Basic).

```json
{"type": "qml", "id": "ui", "data": {"count": 0},
 "source": "import QtQuick\nRectangle { color: 'navy'\n  Text { text: host.data.count; color: 'white' }\n  MouseArea { anchors.fill: parent; onClicked: host.send('add') } }"}
```

- **Fields:** `id` and `source` are required; `data` (object) gives the initial values of `host.data`; `background`
  (color) is the background (default the window's color); `stretch` is 1 by default. The QML root must be a visual item
  (`Item`, `Rectangle`...). Error: `bad_qml` (line:column in the message), and the window is not created.
- **The `host` object** is the QML's only link to the module:
  - `host.data` is a map of values set by the module; bindings (`text: host.data.count`) update when the module
    changes it.
  - `host.send(name, value)` sends the module an event: `user_action` whose `action_type` is `qml_event`, `target_id`
    the component's `id`, with the extra fields `name` (1–64 characters) and `value` (the JS value as JSON: object,
    array, string, number, boolean or null; the value may be at most 64 kB, otherwise the event is dropped).
    `form_state` has nothing for it (QML is not an input field).
  - A QML run-time error or warning is sent to the module as the event `user_action` (`action_type` `qml_error`, field
    `message`), at most 20 times per component.
- **Settings from the module** (`set_property`, `target_id` = the component): `data` (object; merges: the given keys
  change, the others stay, null removes a key), `data.<key>` (one value; null removes) and `source` (replaces the QML;
  the error `bad_qml` keeps the old one). Any other property: `bad_property`.
- **Limits:** QML text at most 256 kB.
- **Sandbox** (protects against mistakes and clumsy workarounds; not a security boundary against a malicious process of
  the same user, because the module runs with the user's rights anyway, see chapter 1):
  - Allowed imports (in the header, version and `as` allowed): `QtQuick`, `QtQuick.Controls`, `QtQuick.Layouts`,
    `QtQuick.Shapes`, `QtQml`, `QtQml.Models`. Other imports, file/directory imports, `pragma` and `.import` are
    rejected.
  - Forbidden identifiers: `XMLHttpRequest`, `createQmlObject`, `createComponent`, `Qt.include`, `openUrlExternally`,
    `WorkerScript`, `LocalStorage`, `eval(`, `Function(`.
  - The network is blocked (a network resource, e.g. `Image { source: "http://…" }`, ends in an error), and the URL
    guard allows only `qrc:` and `data:` addresses and Qt's own modules: `file:` addresses (also `Image`, `Loader`)
    fail.
- **Use:** in a window and in a full-screen view (`create_screen`), and mixed with other components. Java:
  `Ui.qml(id, source).data(Map)`, `HostWindow.onQmlEvent`, `onQmlError`, `setQmlData`, `setQml`; example
  [`QmlDemo`](java/src/qonduit/demo/QmlDemo.java).

`debug_shutdown_dialog` (`answer`?: `yes`, `no`, `escape`, `enter`) returns the state of the shutdown confirmation
(`open`, `title`, `question`, `buttons`, `default_focus`) and answers it. Test commands (`--allow-debug`; `object` =
the item's `objectName`, empty = the root; the item is looked up in both the QObject tree and the visual item tree, so
Repeater delegates are found): `debug_qml_set` (`object`, `property`, `value`), `debug_qml_invoke` (`object`,
`method`, e.g. `click`; a disabled item is skipped), `debug_qml_type` (`object`, `text`, `replace`?: the item gets the
focus and receives the text as key presses) and `debug_qml_key` (`object`, `key`: `return`, `enter`, `escape`, `tab`,
`backtab`, `up`, `down`, `delete`, `backspace`, `ctrl+a`, `ctrl+z`, `ctrl+shift+z`), and `debug_qml` (`window_id`,
`target_id`, `object`?, `property`?: reply `debug_qml`: `status` (QQuickWidget: 0 null, 1 ready, 2 loading, 3 error),
`width`, `height` and `value` = a property of the root object) and `debug_qml_click` (`window_id`, `target_id`, `x`,
`y`: a mouse click on the component). Test: `host/tests/test_qml.py`.


### 13.6 QML for the taskbar and the start menu (version 2.10)

The host contains no taskbar or start menu look of its own: they come from the module. The message `set_shell_qml`
(`target`: `taskbar`, `startmenu`, `shutdown`, `rename`, `newname`, `contextmenu`, `windowframe`, `iconpane`,
`statusbar`, `dragghost`, `tooltip`, `wallpaper` or `dialog`; `source`?: QML text; `data`?: an object merged into the
`host.data` values) sets the look. An error (`bad_qml`: unknown target, invalid QML, `data` without a `taskbar` QML sent
earlier) is reported, and nothing changes. The setting is per module and layered (like the theme): the QML in effect
is the one of the module that set the newest source, `data` merges from the lowest layer to the highest, and when a
module's connection drops its layer goes away and the previous one returns. When there are no layers, the host uses a
fallback based on Qt widgets (the bar) and QMenu. Open windows update their frames to the new QML; if the layers go
away completely, they keep the last one. Without a module QML the host uses the fallbacks otherwise too, so the host
works on its own as well (chapter 6).

- **`taskbar`** (example [`spec/qml/taskbar.qml`](examples/pkdesktop/spec/qml/taskbar.qml)): the host updates the
  `host.data` values `colors` (the theme's `taskbar_*`, `accent`, `notice`), `flags` (`visible`, `start`, `windows`,
  `clock`), `height`, `startText`, `startIcon` (data URL), `notice`, `tasks` (`[{id, title, active, urgent}]`,
  `tasksNonce`) and `workspaces` (`{count, current, names}`, `wsNonce`). The module's data: the clock's `locale`,
  `timeFormat`, `dateFormat` (the QML keeps the time itself). Events for the host (`host.send`): `start` (`x`: the
  button's left edge), `task` (`id`), `taskMenu` (`id`, `x`, `y`: the right button on a window button, chapter 14),
  `workspace` (`index`); the host carries them out itself (restoring/minimizing a window, switching workspace, the
  menu). **Other events** (2.14; e.g. a launcher button of its own, `host.send("launch", {id: "xterm"})`) the host
  forwards to the module that set the QML as the event
  `{"event":"shell_qml_event","target":"taskbar","name":…,"value":…}`, so the panel's own parts (launchers, volume,
  battery…) are entirely QML and Java. Data flows the other way in the `data` field of `set_shell_qml`.
- **Notification area** (`tray`, `trayNonce` in the `taskbar` QML's data; chapter 13.7): the host shows the icons of
  programs running on the desktop if the taskbar QML draws them.
- **`startmenu`** (example [`spec/qml/startmenu.qml`](examples/pkdesktop/spec/qml/startmenu.qml)): a popup above the
  bar. `host.data.items` is the content of the `set_start_menu` message as rows (`kind`: `item`, `separator`, `header`,
  `submenu` + `children`; `label`, `enabled`, `ref`), `colors` from the theme; the module's `data` merges. Events:
  `choose` (`ref`: a choice → the host closes the menu and sends `menu_action`) and `close`.
- **`shutdown`** (example [`spec/qml/shutdown.qml`](examples/pkdesktop/spec/qml/shutdown.qml)): the modal window of
  the shutdown confirmation (440×190). `host.data`: `colors` (`panel_bg`, `panel_text`, `accent`, `accent_hover`),
  `title`, `question`, `yes`, `no` (from the language pack); the module's `data` merges. Event: `answer` (`{button:
  "yes" | "no"}`); `yes` sends the `shutdown` event. Without a module QML the host shows a Qt dialog.
- **`rename`** (example [`spec/qml/rename.qml`](examples/pkdesktop/spec/qml/rename.qml)): an object's name editor over
  the icon's name (width at least 110 px, height 26 px). `host.data`: `colors` (`field_bg`, `field_bg_focus`,
  `field_border`, `accent`, `text`, `desktop_text`, `error`), `text` (the current name), `maxLength` (128); the module's
  `data` merges. Events: `commit` (`{text}`, Enter) and `cancel` (Esc); losing the focus confirms the name (the host
  reads the field whose `objectName` is `field`). The host sends `item_rename_request` only if the name changed. Without
  a module QML, or on a QML load error, a QLineEdit is used.
- **`newname`** (example [`spec/qml/newname.qml`](examples/pkdesktop/spec/qml/newname.qml)): asking for a new object's
  name when the user picks a creation item (`New …`) from a menu. A modal window (420×200). `host.data`: `colors`
  (`panel_bg`, `panel_text`, `accent`, `accent_hover`, `field_border`), `title` ("New {type}"), `label`, `ok`,
  `cancel` (from the language pack), `text` (initial value, empty); the module's `data` merges. Answer: `answer`
  (`{button: "ok", value}` or `{button: "cancel"}`); the host sends `item_create_request` only when the name (trimmed)
  is not empty. One question at a time. Without a module QML or on a load error a QInputDialog is used.
- **`contextmenu`** (example [`spec/qml/contextmenu.qml`](examples/pkdesktop/spec/qml/contextmenu.qml)): the object's
  menu and the menu of an empty spot on the desktop or in a container (chapter 10) as a popup at the mouse position
  (kept inside the screen). `host.data`: `items` (rows as in `startmenu`: `kind` `item`/`separator`/`header`/`submenu` +
  `children`, `label`, `enabled`, `ref`; in notification area menus also the optional `icon` (data URL), `shortcut`
  (e.g. `Ctrl+Q`), `check` (`check`/`radio`) and `checked`), `colors` (`panel_bg`, `panel_text`, `accent`,
  `field_border`); the module's `data` merges. Events: `choose` (`ref`) and `close`; the host closes the menu and carries
  out the choice (`item_menu`, `background_menu` or `item_create_request`). One menu at a time; without a module QML or
  on a load error a QMenu is used.
- **`windowframe`** (example [`spec/qml/windowframe.qml`](examples/pkdesktop/spec/qml/windowframe.qml)): the title bar
  of a window (its own top-level X window, `FrameWindow`). New windows (the modules' windows, the objects' container
  windows and other programs' X11 windows whose rule does not forbid a frame) get their frame from the QML; windows
  already open keep theirs. The window is a frameless window containing the title bar and the content, so window
  management (sizes, the frame sizes `frame`, `decorated`) works as before. The whole surface of the frame (border and
  title bar) is QML (colors from the theme); the host places the window's content inside the border and the title,
  handles resizing from the edges and corners (the border has no QML mouse areas) and carries out the events.
  `host.data`: `colors` (`frame_active`, `frame_active_text`, `frame_inactive`, `frame_inactive_text`, `accent`),
  `title`, `active`, `maximized`; the module's `data` can give `titleHeight` (default 30) and `border` (default 4).
  Events: `activate`, `move` (`dx`, `dy`), `moveEnd` (`x`, `y`: the drag ended; a drag that ended at the left or right
  edge of the desktop area snaps the window to a half, and one that ended at the top edge maximizes it), `minimize`,
  `maximize` (also a double click), `close`. Without a module QML or on a load error Qt's own frame is used.
- **`iconpane`** (example [`spec/qml/iconpane.qml`](examples/pkdesktop/spec/qml/iconpane.qml)): the icon pane of the
  desktop and of container windows. The QML draws the icons, names, the selection, the selection rectangle and the
  drop highlight; the host computes the layout (fixed and automatic positions, wrapping, scrolling, virtualization)
  and handles the input (clicks, Ctrl/Shift, dragging and dropping, dropping files, long press, the rectangle drag,
  scrolling, menus, keys): the icons' widgets are a transparent input layer above the QML, so the behavior is the same
  as with the fallback painting. The QML is transparent (the wallpaper or the pane's color comes from the host).
  `host.data`: `items` (the visible icons ±1 row: `key`, `x`, `y` in layout coordinates, `name`, `icon` data URL; the
  list changes only when the set, a name or an image changes, and `itemsNonce` grows), `scrollY`, `scrollbar`
  (`visible`, `x`, `w`, `h`, `thumbY`, `thumbH`, `hover`, `pressed`: a Qt scroll bar handles the input, i.e. dragging,
  paging and the wheel, and the QML draws the bar accordingly), `selected` (`{key: true}`), `dragActive`, `fileHover`
  (a key or empty), `band` (`active`, `x`, `y`, `w`, `h` in the pane's coordinates), `dropState`
  (`none`/`accept`/`deny`), `isRoot`, `onDark`, `colors` (`accent`, `drop_accept`, `drop_deny`, `desktop_text`,
  `panel_text`), `cellW`, `cellH`, `iconSize`; the module's `data` merges. Keyboard: the arrows move the focus (Shift
  extends the selection, up/down move to the nearest icon in that direction), Home/End select the first and the last,
  typing selects by the start of the name (a pause over 0.8 s starts over, the same letter repeated cycles) and the
  target is scrolled into view. The drag ghost is still drawn in the host. The QML sends no events. Without a module
  QML or on a load error the pane draws the icons itself.
- **`statusbar`** (example [`spec/qml/statusbar.qml`](examples/pkdesktop/spec/qml/statusbar.qml)): the status line of
  a container window (the object's `status` text, e.g. an order's summary). `host.data`: `text`, `colors` (`panel_bg`,
  `panel_text`, `field_border`, `accent`); the module's `data` can give `height` (default 26). The line is hidden when
  the text is empty; without QML a QLabel is used. In tests `@statusbar:<container id>`.
- **`dragghost`** (example [`spec/qml/dragghost.qml`](examples/pkdesktop/spec/qml/dragghost.qml)): the ghost of the
  dragged icon above all windows. `host.data`: `icon` (data URL), `name`, `count` (the number of dragged objects; above
  1 shows a badge), `colors`, `cellW`, `cellH`, `iconSize`. The view is transparent and does not take the mouse; the
  host moves it. Without QML the ghost is drawn in C++.
- **`tooltip`** (example [`spec/qml/tooltip.qml`](examples/pkdesktop/spec/qml/tooltip.qml)): a tooltip at the mouse
  lingering over an icon. `host.data`: `text`, `colors` (`panel_bg`, `panel_text`, `field_border`). The view's size is
  the root object's size; the host places it under the mouse inside the screen and hides it on leaving, on a press and
  after 10 seconds. Without QML Qt's tooltip is used.
- **`wallpaper`** (example [`spec/qml/wallpaper.qml`](examples/pkdesktop/spec/qml/wallpaper.qml)): the desktop's
  wallpaper. `host.data.wallpaper`: `type` (`gradient`/`image`), `mode` (`fill`/`fit`/`center`/`tile`), `from`, `to`,
  `glows` (`x`, `y`, `radius`, `color`) and `image` (data URL; the host reads the file from the theme's search
  directories). It updates when the theme changes; windows and icons are drawn on top of it. Without QML the host draws
  the background itself.
- **`dialog`** (example [`spec/qml/dialog.qml`](examples/pkdesktop/spec/qml/dialog.qml); the same file as in
  PKDesktop's own windows): the window of the host's `message_box` and `prompt` commands (frameless, non-modal,
  centered). `host.data`: `title`, `text`, `kind`, `input`, `initial`, `buttons` (`id`, `label` from the language pack),
  `defaultId`, `cancelId`, `colors`. The answer `answer {button, value}` becomes a `message_box_result` or a
  `prompt_result` event; Esc is cancel and Enter the default button. Without QML a QMessageBox and a QInputDialog are
  used. In tests `@dialog`; `debug_answer_box` and `debug_answer_prompt` answer these too.
- Testing: in the `debug_qml*` commands `window_id` is `@taskbar`, `@startmenu` or `@rename` (an open name editor),
  `@wallpaper`, `@dialog`, `@dragghost`, `@tooltip` (open views), `@statusbar:<container id>`, `@iconpane` (the
  desktop's pane) or `@iconpane:<container id>`, `@frame` (the active window's title bar) or `@frame:<title>`,
  `@contextmenu` (an open context menu; `debug_popup` lists its rows) or `@newname` (an open name question; opened with
  `debug_background_menu_click` when `dialog` is true). Test: `host/tests/test_taskbar.py`. Java: `HostUi.setShellQml`,
  `ShellUi`.

**Errors:** QML load and run-time errors (warnings included) are sent to the module whose QML is in effect as the
event `shell_qml_error` (`target`, `message`), at most 20 times per target. The host still works with the fallback, so
without this event the error would go unnoticed. Java: `HostUi.onShellQmlError`. Test: `host/tests/test_shellqml.py`.

### 13.7 Notification area (system tray)

The host implements the notification area in two ways; the icons are drawn by the taskbar QML
([`spec/qml/taskbar.qml`](examples/pkdesktop/spec/qml/taskbar.qml)), and the host only handles the buses:

- **StatusNotifierItem (D-Bus, session bus)** – modern programs. The host is `org.kde.StatusNotifierWatcher` and the
  host if nobody else is (otherwise a client: it joins the existing watcher as a host and shows its icons). Each icon's
  `Id`, `Title`, `Status`, `IconName`/`IconPixmap` (+ `IconThemePath`), `AttentionIconName`, `ToolTip`, `Menu` and
  `ItemIsMenu` are read, and the change signals (`NewIcon`, `NewTitle`, `NewStatus`, `NewToolTip`, …) update them;
  `Passive` hides the icon, `NeedsAttention` highlights it; the tooltip is the `ToolTip`'s title and text (HTML markup
  removed), and `OverlayIconName`/`OverlayIconPixmap` is drawn in the icon's bottom right corner. The icon goes away
  when the program leaves the bus. The left button calls `Activate(x, y)`, the middle button `SecondaryActivate`, the
  wheel and the horizontal wheel `Scroll` (`vertical`/`horizontal`) and the right button the menu: a
  `com.canonical.dbusmenu` menu (`GetLayout`, `AboutToShow`, `Event … "clicked"`) is shown as the host's context menu
  (`contextmenu` QML, chapter 13.6; icons `icon-data`/`icon-name`, shortcuts `shortcut`, check and radio marks
  `toggle-type`/`toggle-state`; `LayoutUpdated` fetches an open menu again), otherwise the program's `ContextMenu(x, y)`
  is called. An item's `ItemIsMenu` opens the menu with the left button too.
- **XEmbed (`_NET_SYSTEM_TRAY_S0`)** – old programs (Wine, GTK2, Qt4). Needs X11 window management. The host takes the
  selection (if another tray manager does not already exist), sends the `MANAGER` announcement, accepts
  `_NET_SYSTEM_TRAY_OPCODE` dock requests, embeds the icon at 24×24 in a native widget above the taskbar
  (`XEMBED_EMBEDDED_NOTIFY`, `_XEMBED_INFO`) and removes it when it goes away.

The `taskbar` QML's `host.data.tray` is a list of `{id, appId, category, title, tip, icon (data URL), status,
hasMenu}`, ordered by category (`ApplicationStatus`, `Communications`, `SystemServices`, `Hardware`, others; within a
group in registration order); XEmbed icons also have `embed: true` (no image: a slot). The QML sends the events
`tray {id, button: "left"|"right"|"middle"|"scroll"|"hscroll", x, y, delta}` (x, y = the icon's bottom left corner in
the bar's coordinates) and the XEmbed slot's `trayGeometry {id, x, y, w, h}`. A module can hide icons and set the order
with the `taskbar` data: `trayHidden` (a list of `appId`s) and `trayOrder` (a list of `appId`s whose icons come first;
the rest after them). Keyboard: the icons are in the Tab order, Enter/Space activates, Menu or Shift+F10 opens the menu
and ←/→ move the focus between icons. Without a module `taskbar` QML the icons show in the widget fallback bar as
buttons (the left, middle and right buttons and the wheel work the same); XEmbed icons need the QML bar. **ARGB icons:**
if the X server has the Composite and Damage extensions, the host announces a 32-bit visual
(`_NET_SYSTEM_TRAY_VISUAL`) and draws icons with an alpha channel (the window is redirected manually, the content is
fetched from Damage events and drawn against the bar's background); otherwise the icons are ordinary 24-bit ones.

Options: `--no-tray` or the environment variable `QONDUIT_TRAY=0` turns the whole notification area off (the tests use
it by default, so the host does not join the user's session). Testing: `debug_tray` returns `{running, mode: "watcher"
| "client", items}`, `debug_tray_click` (`id`, `button`, `delta`) takes the same route as the bar's button; an icon's QML
items are `tray:<id>` and `tray:x<xid>` (`click`, `rightClick`, `middleClick`). Tests: `host/tests/test_tray.py` (its
own dbus-daemon, python3-gi simulations) and `host/tests/test_xembed.py` (Xephyr, python3-xcffib).

## 14. Window menu and window commands (version 2.13, extended in 2.14)

The right mouse button on a taskbar window button **or on a window's title bar** (2.14) opens a menu with commands for
the window (close, force close, minimize, maximize, move, always on top…). Following the principle "the host is dumb",
**the module decides the menu's contents**: the host reports the click, shows the menu the module sends and carries out
the commands the module gives. Without a subscriber the host shows a minimum menu of its own (*Minimize*/*Restore*,
*Maximize*, *Close*; texts from the language pack keys `window.minimize`, `window.restore`, `window.maximize`,
`window.above` and `window.close`; *Always on top* has a check mark), so the right button also works on its own.

A window is identified by `task_id`: a stable integer the host gives the window when it is created (not the row number
in the taskbar). It applies both to the modules' own windows and to other programs' (X11) windows.

| Message | Direction | Fields |
|---|---|---|
| `task_menu_subscribe` / `task_menu_unsubscribe` (`action`) | module → host | no fields. The subscriber gets `task_menu_request` events; if there are several subscribers, the newest gets the request. The subscription ends when the connection drops |
| `task_menu_request` (`event`) | host → subscriber | `task_id`, `title`, `minimized`, `maximized`, `active`, `above` (2.14), `owner` (`module` or `x11`), `x`, `y` (the menu's position, the shell's global coordinates), for an X11 window also `xid`, `workspace` (-1 = all) and `sticky` (2.14; `workspace` = -1) |
| `popup_menu` (`action`) | module → host | `menu` (`"task"`), `ref` (`task_id`), `items` (the format of chapter 10.1; submenus allowed), `x`?, `y`? (when missing, the position of the last request) |
| `menu_action` (`event`) | host → module | `menu` (`"task"`), `ref` (`task_id`), `id` (the chosen item). Only items with an `id` send the event |
| `task_command` (`action`) | module → host | `task_id`, `command`, plus the command's fields: `workspace`, `on`, `dx`, `dy`, `dw`, `dh` |

**Commands** (`command`): `activate` (restores a minimized window and activates it), `close` (like the title bar's
close), `minimize`, `restore` (restores a minimized window or undoes maximizing), `maximize` (fills the work area of
the monitor the window is on), `snap_left` and `snap_right` (the left or right half of the monitor; undoes maximizing
and restores a minimized window) and `to_workspace` (`workspace`: from 0 or -1 = all; only for other programs'
windows, chapter 12.6). Version 2.14 added:

| `command` | Fields | Effect |
|---|---|---|
| `above` | `on`? | **Always on top**: the window stays above ordinary windows (the taskbar is still above it), also when another window is activated. Without `on` it toggles. For a program's window the host updates `_NET_WM_STATE_ABOVE`, and the program can ask for the same itself (a `_NET_WM_STATE` message or the initial state); the field `above` in the wm description and the event `wm_window_above` (`xid`, `above`) |
| `sticky` | `on`? | **On all workspaces** (`workspace` -1) or only on the current one; without `on` it toggles. Only for other programs' windows |
| `kill` | – | **Force close**: `XKillClient` cuts the program's X connection, and if the program's process (`_NET_WM_PID`) still exists after 1.5 s, it is ended with SIGKILL. The process is not touched unless `WM_CLIENT_MACHINE` is this machine and the identifier is sensible (not Qonduit itself or its parent). Only for other programs' windows; the program gets no chance to save anything, so the menu must keep this apart from *Close* |
| `move_by` | `dx`, `dy` | Moves the window. The title bar always stays reachable (a window cannot be moved completely off the desktop). For a maximized or minimized window `bad_command` |
| `resize_by` | `dw`, `dh` | Resizes; the frame's minimum size (140×80) and the program's `WM_NORMAL_HINTS` limit the result. For a maximized or minimized window `bad_command` |

Moving and resizing as commands (and not as a "move mode" built into the host) also make moving with the keyboard the
module's business: the module temporarily reserves the arrow keys as shortcuts (`wm_set_keys`, chapter 12.5) and
gives `move_by` commands.

**Errors** (`error`): `not_found` (unknown or already closed `task_id`), `bad_command` (unknown command;
`to_workspace`, `sticky` or `kill` for a module's own window; invalid workspace; `move_by`/`resize_by` for a maximized
window), `bad_menu` (invalid or empty menu, as in chapter 10.1), `bad_request` (missing `task_id` or `ref`, a `menu`
other than `"task"`).

**Flow:**

1. A window button in the QML bar (`taskbar.qml`, chapter 13.6) sends the host the event `taskMenu`, and the title bar
   of the window frame (`windowframe.qml`) the event `menu`; in the fallback bar the same comes from the button's
   context menu request.
2. The host sends the subscriber a `task_menu_request` (or shows the minimum menu if there is no subscriber).
3. The module answers with `popup_menu`; the host draws the menu with the `contextmenu` QML (chapter 13.6; without it
   with QMenu).
4. On a choice the host sends `menu_action`, and the module gives a `task_command`.

The host does not answer `popup_menu` if the menu does not open (e.g. another popup menu was opened in between); the
module should not wait for it. Testing: `debug_task_menu` (`row`: the taskbar row from 0) takes the same route as the
right button (error `not_found` if there is no such row); in the QML bar the button's item is `task:<row>`
(`rightClick`). In the title bar the item is `titlebar-menu` (`rightClick`, `window_id` `@frame` or `@frame:<title>`).
Tests: `host/tests/test_taskmenu.py` and `test_taskmenu_x11.py` (Xephyr).
