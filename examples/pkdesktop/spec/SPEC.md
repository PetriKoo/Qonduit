# PKDesktop – the idea and specification of the program

*Suomeksi: [SPEC.fi.md](SPEC.fi.md)*

This document describes **what the program does**, independent of the programming language. The Java implementation
(`src/pkdesktop/`) is one *reference implementation*. The same idea can be repeated in any language, as long as it
follows this specification and passes the `conformance.xml` tests.

The user-visible texts quoted below are PKDesktop's English texts. They come from the files in this folder
(`strings.xml`, `screens.xml`, `menus.xml`, `types.xml`), so changing the language means editing those files.

Files in this folder:

| File | Contents |
|---|---|
| `SPEC.md` | this document |
| `types.xml` | type definitions (the application-specific part of the program) |
| `demo.xml` | the example desktop when nothing has been saved |
| `icons/` | the types' icon images |
| [`../../protocol.md`](../../../protocol.md) | the protocol between the Qonduit host and modules (C++/Qt host `../../host/`; Qonduit is a project of its own) |
| `logo.png`, `logo-mark.png` | logo (mark + name, for a dark background) and the mark alone |
| `conformance.xml` | language-independent test cases |

---

## 1. Idea

The application resembles a desktop environment rather than an ordinary computer program. The application's data are
**objects** shown as **icons**:

- An object is like a *file*: an icon whose double click opens its data.
- A **container** is like a *folder*: an object that holds other objects. It opens as a sub-window where the contents
  show as icons.
- Objects are moved by dragging an icon into another container's window.

What the objects are (a person, a product, an order…) is not hard-coded in the program but defined by **types**
(`types.xml`). The examples *group + person* and *order + product* are just examples of the same framework.

## 2. Behavior of the user interface

### 2.1 Desktop and windows
- The main view is the **desktop**: the root container (name `Desktop`, type `desktop`), which accepts all
  types. It is not shown as an icon and cannot be deleted.
- A container's contents are shown in a *pane* as icons. Icon = image (the type's icon) + the name below.
- A double click (left button) on a container icon opens the container as a **sub-window** (movable, maximizable,
  minimizable, closable) above the desktop. The same object does not open twice: an already open window is brought to
  the front (and restored if minimized). Windows are always above the icons.
- A double click on a non-container: if the type has an **action** (4.5), it is performed; otherwise the **field
  form** (2.5) opens.
- At the bottom of a container's window the type's **summary** (4.3) is shown if the type has one. The summary is
  updated whenever a change that is saved happens.

### 2.2 Layout
- An icon either has **its own position** (x, y in the pane's coordinates) or not. Without a position the icon is laid
  out automatically: left to right, wrapping when the pane's width would be exceeded. Spacing 5 px.
- Dragging gives the icon its own position. The own position is saved.

### 2.3 Dragging and dropping
- With the left button dragging starts when the mouse has moved at least **4 px** from the press (a smaller movement is
  a click). During the drag the icon is above all windows.
- The **target pane** of the release is the pane under the mouse (the icon itself does not affect the choice). If the
  mouse is not over any pane, the target is the icon's own pane.
- **Moving is the default**, **Ctrl held down at the moment of release makes a copy**.
- A drop is **rejected** (the icon returns to its original place, nothing changes) if
  1. the target container does not accept the object's type (4.2), or
  2. the object is a container and the target is the container itself or a container inside it (a cycle), or
  3. the drop hook (4.4) cancels.
- **Moving** to another pane: the object is removed from the old container and added to the new one at the drop
  position. **Moving within the same pane**: only the position changes (the hook is not run).
- **Copy**: the original returns to its place and a copy is added to the target at the drop position. The copy is a
  **deep copy**: fields are copied, and a container's contents are copied recursively with their positions. The copy
  has no link to the original.
- The hook (4.4) is run on a move to another container, on copying (also into the same container) and on creation from
  the menu; on copying it is run **for the copy**, not the original.

### 2.4 Menus (right button)
- **Empty spot in a pane**: a menu *Uusi `<type>`…* (New `<type>`…) for every registered type the container accepts
  (the order of types = the order in `types.xml`). The choice asks for a name (empty/cancelled = nothing is created),
  creates the object with the type's default fields, runs the hook (cancelling = nothing is created) and places the
  object at the click position.
- **Icon**: the type's `<menu>` (default: *Open*, *Rename…* and *Delete…*).
  Deleting asks for confirmation, closes the windows of the object and its contents and removes the object from its
  container (the contents go with it).

### 2.5 Field form
In the Qonduit implementation the form is a **QML view** following this chapter (`spec/qml/form.qml`, `FormUi`); the
behavior is language-independent:
- One row per field: name, value and an editor matching the field's kind (2.5.2); a scrolling list, Tab moves from field
  to field, Enter to the next one.
- An edit is written into the object and saved at once (with a delay < 0.2 s and when the focus leaves); the form shows
  "Tallennettu" (Saved) for a moment.
- **Undo/redo** (Ctrl+Z, Ctrl+Shift+Z) and a cut/copy/paste menu (right button) belong to every text field.
- **Renaming in place:** the button next to the field's name (or a double click on the name) makes the name editable;
  Enter confirms, Esc cancels; an error (2.5.1) shows below the field, and no question window is needed.
- **Deleting and undoing:** the delete button of a free field deletes the field at once and shows the bar "Field "x"
  deleted – Undo" (10 s); undoing restores the field with its value at the same place. A
  field that belongs to the type's definition (2.5.1) cannot be renamed or deleted; the buttons are disabled and a
  tooltip tells why.
- **New field:** a name field, a value field and a button at the bottom of the form (Ctrl+N moves to the name field);
  an invalid name, an existing name or the name of a type's field (2.5.1) is shown as an error below the field, and
  when adding succeeds, the new field gets the focus.
- **Validation:** an invalid value in a `number` field gets a red border and a note, but it is saved (2.5.2). An image
  field shows a preview.
- The form always shows the type's default fields: a missing field is added empty.
- In a table-style implementation (Field, Value) every change is written into the object at once: the list of fields is
  rebuilt from the table in order, rows whose name is empty (after trimming) are left out, and when the window closes,
  a cell edit in progress is applied to the object first.

### 2.5.1 Renaming
- **Object**: the icon menu's *Rename…* or F2 opens name editing at the icon; Enter confirms, Esc
  cancels and clicking elsewhere confirms. The name is trimmed; an empty name, a name over 128 characters or one with
  control characters is rejected (no change is made). Objects may share a name. The rename is saved at once and updates
  the icon, the container window's title and the field form's title.
- **Field**: on the field form the name is changed in place (2.5). The field keeps its order and value. The name is
  trimmed (1–64 characters, no control characters). Reasons for rejection, in this order: invalid new name, the old
  field does not exist, the name does not change (not an error, no change), **a field that belongs to the type's
  definition** (some `<field>` of the type, a drop question or a summary refers to it by name; it cannot be renamed and
  no other field can be renamed to its name), the new name is already in use. Free fields added by the user can be
  renamed.

### 2.5.2 Field kind (`<field kind="…">`)
The field form chooses the editor and the validation by the field's kind (the value is still always text, chapter 3):
- `text` (default): single-line text.
- `number`: a number (4.1: comma or dot as the decimal separator). The form marks as invalid a value that cannot be
  parsed as a number; an empty value is fine. The validation **does not prevent saving**: the value is saved as it is
  (the summary skips an unparsable value, 4.3).
- `multiline`: multi-line text.
- `image`: the type's icon field (4.6) is always of this kind: the form shows an image preview when the value points to
  a valid image. It cannot be given with the `kind` attribute.
Free fields added by the user are of kind `text`. An unknown `kind` is an error when reading the definitions. The kind
of a field is checked in renaming too, only for the type's fields (2.5.1): the kind belongs to the type's definition.

### 2.6 Saving
- The desktop is saved (format: chapter 5) **after every change** (move, copy, creation, deletion, field change) and
  when the program closes. The save is written first to a temporary file and then moved into place, so an interrupted
  save does not break the old one.
- At startup the saved desktop is loaded. If the file does not exist or is invalid, the contents of `demo.xml` are used.
  An invalid file must not be loaded partially.

### 2.7 Startup and login
The program opens **full screen** (no window frame, the whole display). An alternative windowed mode is for
development. Startup proceeds in stages in the same window:
1. **Splash screen**: a completely black background with `logo.png` in the middle, faded in (about 1.5 s), held (about
   1.3 s) and faded out (about 0.9 s). A click or a key skips the screen.
2. **Login**: the wallpaper (2.8), at the top a large time and date, in the middle a dark glassy card: the mark
   (`logo-mark.png`), a title, **User name** and **Password** and the button *Log in*. In the bottom right
   corner *Shut down*.
   - The user name is pre-filled with the last logged-in user; then the focus is in the password field.
   - Wrong user name or password: the same message for both (*Wrong user name or password.*, not revealing which one was wrong), the password field is cleared and the button is disabled for about
     1 s. For an unknown user name a password hash is still computed, so the response time does not reveal whether the
     user exists.
   - **When there are no users** (first startup), the view is directly in *creation mode*: user name, password and
     password again, and the button *Create user*. Later the creation mode is reached from the link *Create a new
     user*. Creation logs the user in at once. Rules: chapter 5.1.
3. **Welcome screen**: a black background, the mark and the text *Welcome, `<user>`* (about
   1.7 s, can be skipped).
4. **Desktop** (2.8).

> In the Qonduit host the same startup and login work so that the module builds the screens from the host's
> full-screen views and checks the credentials itself (`../../protocol.md` chapter 8, texts in `screens.xml`); the
> behavior (welcome screen, delay after a wrong password, creation mode at first startup, logging out from the menu) is
> as described in this chapter.

### 2.8 Look of the desktop environment
The desktop must look and feel like an operating system's desktop, not an ordinary program window:
- **Wallpaper**: a dark gradient with soft color glows over the whole screen (the same as in the login). The main
  desktop's icons and their texts are light. In folder windows the background is light and the icons dark.
- **Taskbar** at the bottom of the screen (about 48 px high):
  - on the left the *Start* button (mark + text), which opens a menu above the button: the user's name (not
    selectable), *Log out*, *Shut down*;
  - in the middle a button for every open window in opening order (name, at most 20 characters). The active window is
    highlighted. Pressing the button: minimized → restored and activated; active → minimized; other → brought to the
    front and activated;
  - on the right the time (`HH:mm`) and below it the date (`ddd d MMM yyyy`), updating by themselves.
- **Minimizing a window** hides it (it does not stay as an icon on the desktop); it is brought back from the taskbar or
  by opening the object again.
- **Log out**: save, close all windows, return to the login. **Shut down** (also closing the window, e.g. Alt+F4): asks
  for confirmation, saves and closes the program. The login view's *Shut down* closes without asking.
- The buttons of dialogs are *Yes*, *No*, *OK* and *Cancel*.

## 3. Data model

```
Item      name: text            (does not change after creation)
          type: ItemType
          fields: ordered map  text → text
          position: (x, y) or nothing
Container is an Item, plus: children: ordered list of Items
ItemType  id, the icon's file name, container: true/false,
          accepted types (containers only; empty = all),
          default fields: list of names, [icon field], [summary], [drop hook], [action]
```

- **Identity**: an object is an individual of its own, even if the name and fields are the same. The same object is in
  at most one container at a time.
- A new object gets the type's default fields as empty values, in the type's definition order.
- A field's value is always text; interpretation (e.g. as a number) is done only when used (4.1).

## 4. Type definitions (`types.xml`)

```xml
<pkdesktop-types version="1">
  <type id="…" icon="file.png" container="true|false" accepts="id1, id2">
    <field name="…" kind="text|number|multiline"/>   <!-- 0..n default fields; kind optional (default text), SPEC.md 2.5.2 -->
    <icon-field name="Image"/>              <!-- optional: the field's value is the object's own icon (4.6) -->
    <summary template="…" of-type="id" incomplete="…">      <!-- containers only, optional -->
      <value name="…" op="count|sum" of="…" format="number|money"/>
    </summary>
    <on-drop>                               <!-- containers only, optional -->
      <ask field="…" kind="text|positive-number" question="…"
           default="…" required="true|false" error="…"/>
    </on-drop>
    <action kind="count-report"/>           <!-- non-containers only, optional -->
    <menu>                                  <!-- the icon's right-button menu, optional -->
      <item id="open" label="Open"/>        <!-- ids open and delete: the host performs them; the others go to the module -->
      <separator/>  <header label="..."/>
    </menu>
    <background-menu>                       <!-- containers only: own items for the empty spot, optional -->
      <item id="arrange" label="Arrange"/>
    </background-menu>
  </type>
</pkdesktop-types>
```

- `id` is unique. `container` defaults to false. `accepts` is a comma-separated list of type ids (spaces trimmed from
  the ends); missing or empty = all. An unknown id is an error.
- The **order** of types in the file is the menu order. The icon's image is in the `icons/` folder; if the image is not
  found, a grey placeholder is shown (the program must not crash).
- An unknown `kind`, `op` or `format` is an error that the program reports at startup.
- `<menu>` replaces the icon's default menu (*Open*, *Rename…*, *Delete…*); if it is missing, the default is
  used. A menu item's `id` and `label` are required.

### 4.1 Parsing numbers
A field's text is interpreted as a number like this:
1. Remove all characters that are not `0-9 , . -`.
2. Replace `,` with `.`.
3. The result must match the expression `^-?(\d+\.?\d*|\.\d+)$`, otherwise the value is **invalid**.

E.g. `4,50 €` → 4.50, `1.234,50` → invalid, empty → invalid. Calculation is done with **exact decimal arithmetic**
(not binary floating point), so that `0.1 + 0.2 = 0.3` in all implementations.

### 4.2 Acceptance
A container accepts an object if its type's `accepts` list is empty or contains the object's type.

### 4.3 Summary
`template` is a text with placeholders `{name}`:
- `{name}` = the value of some `<value>` element, `{incomplete}` = see below. Other text is copied as it is.

**Rows**: the container's *direct* children. If `of-type` is given, only those of that type.

Every `<value>`:
- `op="count"`: the number of rows.
- `op="sum"`: the sum of the expression `of` over the rows. `of` is a product of factors, separated by `*`. A factor is
  `Field` or `Field?default`. The factor's value = the row's field value as a number (4.1); if the field is missing or
  empty (only spaces = empty), the default is used (if given, otherwise the row is incomplete); if the value is invalid,
  the row is incomplete. E.g. `Price*Quantity?1`.
- `format`: `number` = the exact value without needless zeros and without an exponent, decimal separator `.` (4 → `4`,
  1.50 → `1.5`); `money` = rounded to two decimals (half rounds away from zero), decimal separator `.`, no thousands
  separators (16.7 → `16.70`). Default `number`.

**Incomplete rows**: a row in which a factor of some `sum` value is invalid, or missing without a default, is left out
of **all** values of this summary (also `count`). The placeholder `{incomplete}` is replaced with the text of the
`incomplete` attribute, where `{n}` = the number of incomplete rows, when `n > 0`; otherwise with nothing.

### 4.4 Drop hook (`<on-drop>`)
Run before the object is added to the container (see 2.3). Every `<ask>` is presented in turn in definition order:
- Question text: `question`, where `{item}` = the object's name and `{container}` = the container's name.
- Initial value of the input field: the object's current field value if not empty; otherwise `default` (or empty).
- `kind="positive-number"`: the answer must be a number (4.1) and > 0; otherwise the `error` text is shown and the
  question is asked again (with the previous answer as the initial value).
- `kind="text"`: any text; empty is allowed if `required="false"` (default `true`: an empty answer is asked again).
- An accepted answer, **trimmed**, is saved in the object's field `field` (the field is created if missing).
- **Cancelling** (the user closes the question) cancels the whole addition. Earlier answers already accepted in this
  hook may stay.

### 4.5 Actions (`<action kind="…">`)
A double click on a non-container performs the action. Defined action:
- `count-report`: shows a message with the objects of the whole desktop (recursively) by type:
  ```
  Desktop contents:
    <type id>: <count>
  ```
  A heading line ("Desktop contents:"), then a line for every type that occurs, indented by
  two spaces, the type ids in alphabetical (Unicode code point) order, every line ending in a line break. Containers are
  counted as their own type too.

Adding a new action means defining a new `kind` value in this document and in the implementations.

### 4.6 The object's own icon (`<icon-field name="…"/>`)
A type can name an **icon field**: if the value of the object's field `name` (trimmed) is not empty, it is the object's
own icon, and it replaces the type's `icon`. The field is added as a default field of the type (empty) and belongs to
the type's definition, so it cannot be renamed (2.5.1). A type can have at most one icon field.
- **Value:** the name or path of an image file. A bare name (no path separator) is looked up first in the `spec/icons/`
  folder; if it is not found there or the value is a path, the file is read from the file system (a relative path from
  the desktop file's folder). The value is saved like the other fields (chapter 5), and a copy inherits it.
- **User interface:** the file must be readable as an image (PNG, JPEG, GIF or BMP, at most 512 kB and 1024 × 1024
  pixels). Otherwise (the file does not exist, is invalid or too large) the object shows the type's icon and the user
  is not interrupted. A change of the field updates the icon at once; an empty field restores the type's icon.
- **Dropping an image from a file manager:** an image file can be dragged from another program onto the icon of a type
  with an icon field. The user interface copies the first valid image into the subfolder `images/` of the desktop
  file's folder (a file with the same name and content is reused, one with different content gets `-2`, `-3`… in its
  name), sets the relative path (`images/name.png`) in the field and updates the icon as with a field change. If none of
  the dropped files is a valid image, a notice is shown and nothing changes. Types without an icon field do not take the
  drop.
- **Compatibility:** only the normalization of the name (trimming, empty = no icon) is conformance-tested (`<item-icon>`,
  chapter 6); finding and drawing the file are the user interface's business.

### 4.7 Earlier names (`formerly`)
A `<type>`, `<field>` or `<icon-field>` can have the attribute `formerly`: the id or name it had in an earlier version
of `types.xml` (PKDesktop's types were first named in Finnish, e.g. `henkilö` → `person`, `Määrä` → `Quantity`).
When a saved desktop (chapter 5) is loaded:
- an object whose `type` is some type's `formerly` gets that type;
- a field whose `key` is the `formerly` of one of the object's type's fields is read under the current name, unless the
  object also has a field with the current name (then both are kept as they are);
- other fields (the user's free fields) keep their names.
The next save writes only the current names. `formerly` does not affect anything else (menus, creating, acceptance).

## 5. Storage format

```xml
<desktop>
  <item type="person" name="Petri" x="12" y="34">    <!-- x and y only if it has its own position -->
    <prop key="Phone" value=""/>                     <!-- fields in order -->
    <item …/>                                        <!-- a container's children nested -->
  </item>
</desktop>
```

- The file's root corresponds to the desktop container; its children are `<item>` elements.
- Loading replaces the type's default fields with the file's fields (the file is the truth).
- **Unknown type**: the object is loaded anyway (a type without an icon, without rules; as a container if it has
  children) and saved back unchanged, so no data is lost.
- Every user has a desktop file of their own (chapter 5.1).
- DOCTYPE declarations are forbidden when parsing the XML (security).

### 5.1 Users
Users are stored in the folder `.pkdesktop/` in the user's home directory:
```
.pkdesktop/users.xml                 user data
.pkdesktop/users/<user>/desktop.xml  that user's desktop (chapter 5)
```
```xml
<users last="Petri">      <!-- last = the last logged-in user, pre-filled in the login -->
  <user name="Petri" salt="base64" iterations="600000" hash="base64"/>
</users>
```
- **The password is not stored.** Hash = PBKDF2-HMAC-SHA256, 256 bits, the password encoded as UTF-8, a 16-byte random
  salt, 600 000 iterations for new users (the stored count applies when checking). Constant-time comparison. Salt and
  hash in base64.
- **User name**: 1–32 characters, the expression `[\p{L}\p{N}_-][\p{L}\p{N}_.-]{0,31}` (not starting with a dot, no
  path characters). The user name is unique **case-insensitively**; it is stored as it was created, and the login
  returns the stored form.
- **Password**: at least 6 characters, the repeated entry matches (on creation).
- `users.xml` is written through a temporary file, and on systems where it is possible only the owner can read it
  (`rw-------`).
- A shared `.pkdesktop/desktop.xml` saved before users existed is taken into use for the only user who does not yet
  have a file of their own (migration from the old format).
- **Limitation**: this separates users within the program, but does not protect the files at the operating system
  level (under the same operating system account they can be read).

## 6. Conformance tests (`conformance.xml`)

An implementation must pass all cases (the types are read from `types.xml`):

| Element | Check |
|---|---|
| `<parse input expect>` | parsing a number (4.1); `expect` = a number or `invalid` |
| `<format value as expect>` | formatting (4.3); `as` = `number` or `money` |
| `<password-hash password salt iterations expect>` | PBKDF2 hash (5.1), the result in base64 |
| `<valid-username input expect>` | validity of a user name (5.1), `expect` = `true`/`false` |
| `<summary-case container-type>` | create a container with `<item>` children (format as in chapter 5), compute the summary, compare with the `<expect>` text |
| `<field-valid type field value expect>` | create an object of type `type` and check the value `value` of the field `field` by its kind (2.5.2); `expect` = `true`/`false`; `<field-kind type field expect>` checks the field's kind |
| `<item-icon type value expect>` | create an object of type `type` and set the field `Image` to `value`; the object's own icon (4.6) is `expect` (empty if the type has no icon field or the value is empty) |
| `<report-case>` | create a desktop, produce the text of the `count-report` action, compare with the `<expect>` text |
| `<item-name input expect>` | normalizing an object's name (2.5.1): the trimmed name or `invalid` |
| `<field-name input expect>` | normalizing a field's name (2.5.1): the trimmed name or `invalid` |
| `<field-rename type extra from to expect order?>` | create an object of type `type` and add the free fields `extra` (comma-separated), rename the field `from` to `to`; `expect` = `ok`, `unchanged`, `invalid`, `missing`, `reserved` or `exists`; `order` = the order of the fields after a successful change |
| `<legacy-type input expect>` | the type of a saved id (4.7): the current id, or empty if `input` is neither a current nor an earlier id |
| `<legacy-field type input expect>` | the current name of a saved field `input` of the type `type` (4.7) |

The comparison is an exact string comparison.

## 7. Porting to another language – checklist

1. Read `types.xml` → the type registry (4). Report errors.
2. Implement the data model (3), number parsing and decimal arithmetic (4.1), formatting and the summary (4.3).
3. Implement saving and loading (5) and make sure an unknown type is kept.
4. Implement the pane, the icons and the layout (2.1–2.2).
5. Implement dragging, dropping and hooks (2.3, 4.4), menus (2.4), the form (2.5).
5b. Implement startup, login and users (2.7, 5.1) and the desktop environment (2.8).
6. Run the `conformance.xml` cases; finally compare your own saved file with the one the Java version produces (a file
   started from `demo.xml` and saved has the same content).

## 8. Map of the Java implementation

The reference implementation consists of a UI-independent **engine** (Java), which implements the rules of this
specification, and the **Qonduit** host (C++/Qt), which draws the user interface (chapters 2.1–2.8). The protocol
between them is `../../protocol.md`. The earlier Java/Swing user interface has been removed.

| Concept | Implementation |
|---|---|
| type registry, `types.xml` | `src/pkdesktop/ItemType`, `TypeLoader` |
| data model | `DesktopItem`, `DesktopContainer` |
| numbers, summary | `Numbers`, `SummarySpec` |
| drop questions (data and validation) | `DropPrompts` |
| actions | `Actions` |
| storage (chapter 5) | `DesktopStorage` |
| users, passwords (5.1) | `UserStore` |
| finding files (`spec/`) | `SpecFiles` |
| the spec engine on top of the host: drops, questions, summaries, the form, login, per-user desktops | `src/pkdesktop/app/PKDesktopModule`, `DropRunner` |
| startup (host + module) | `src/pkdesktop/PKDesktop` |
| login and welcome screens (2.7): contents and texts | `src/pkdesktop/app/LoginUi`, `spec/screens.xml` |
| drawing full-screen views, the startup logo, the desktop environment (2.8), icons, windows, dragging (2.1–2.4) | `host/` (C++/Qt) |
| the module interface for Java | `../../java/src/qonduit/client/` |
| tests | `test/pkdesktop/ConformanceTest`, `UserStoreTest`; `tests/` (PKDesktop on top of Qonduit); `../../host/tests/` (host) |
