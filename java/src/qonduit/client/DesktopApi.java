package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * The host's object desktop (protocol.md chapter 7): icons on the desktop, containers as windows, dragging and dropping.
 * The host draws and moves; <b>the module owns the data</b> and decides what happens on a drop.
 *
 * <pre>{@code
 * DesktopApi desk = host.desktop();
 * desk.type("person").icon("user.png").creatable().define();
 * desk.type("group").icon("group.png").container().accepts("person").define();
 * desk.add("g1", "group", "users");
 * desk.add("p1", "g1", "person", "Matti", null, null);
 * desk.onDrop(drop -> { desk.move(drop.itemId(), drop.targetId(), drop.x(), drop.y()); drop.accept(); });
 * }</pre>
 *
 * @author petri
 */
public final class DesktopApi {

    /** The root: the desktop itself is a container with this identifier. */
    public static final String DESKTOP = "desktop";

    private final HostClient host;
    private Consumer<String> onOpen = id -> { };
    private java.util.function.IntConsumer onZoom = d -> { };
    private Consumer<Drop> onDrop = Drop::reject;
    private Consumer<String> onDelete = id -> { };
    private Consumer<List<String>> onDeletes;
    private BiConsumer<String, List<String>> onFiles = (id, files) -> { };
    private BiConsumer<String, String> onRename = (id, name) -> { };
    private Consumer<CreateRequest> onCreate = r -> { };
    private BiConsumer<String, String> onItemMenu = (item, id) -> { };
    private Consumer<BackgroundAction> onBackground = a -> { };
    private Consumer<String> onContainerOpen = id -> { };
    private BiConsumer<String, List<String>> onBackgroundFiles = (id, files) -> { };
    private Consumer<ClipboardRequest> onClipboardRequest = r -> { };
    private Consumer<Monitors> onMonitors = m -> { };
    private volatile Monitors monitors = new Monitors( List.of(), "" );
    private final java.util.ArrayDeque<Consumer<Clipboard>> clipboardWaiters = new java.util.ArrayDeque<>();

    DesktopApi(HostClient host) {
        this.host = host;
    }

    /** A type definition (chainable); sent by {@link TypeBuilder#define()}. */
    public final class TypeBuilder {
        private final Map<String, Object> map = new LinkedHashMap<>();

        private TypeBuilder(String id) {
            map.put( "action", "define_type" );
            map.put( "type", id );
        }

        public TypeBuilder label(String label) { map.put( "label", label ); return this; }

        /** The image's file name in the host's {@code spec/icons/} directory (or a name given with {@link DesktopApi#defineIcon}). */
        public TypeBuilder icon(String file) { map.put( "icon", file ); return this; }

        /** The type is a container: it opens as a window holding other objects. */
        public TypeBuilder container() { map.put( "container", true ); return this; }

        /** The types the container accepts (no call = all). */
        public TypeBuilder accepts(String... types) { map.put( "accepts", List.of( types ) ); return this; }

        /**
         * The icon's right-button menu for this type (replaces the default Open, Delete…). The identifiers {@code open} and
         * {@code delete} are performed by the host (like a double click and a delete request); the others come as {@link DesktopApi#onItemMenu}.
         */
        public TypeBuilder menu(List<Map<String, Object>> items) { map.put( "menu", items ); return this; }

        /** Own items in the container's empty spot menu (after the creation items; no submenus). */
        public TypeBuilder backgroundMenu(List<Map<String, Object>> items) { map.put( "background_menu", items ); return this; }

        /** The type is offered in the menu "New ...". */
        public TypeBuilder creatable() { map.put( "creatable", true ); return this; }

        /** Files can be dropped from a file manager onto icons of this type ({@link DesktopApi#onFilesDropped}). */
        public TypeBuilder acceptsFiles() { map.put( "accepts_files", true ); return this; }

        public void define() { host.send( map ); }
    }

    public TypeBuilder type(String id) { return new TypeBuilder( id ); }

    /** Adds an object to the desktop at an automatic position. */
    public void add(String id, String type, String name) { add( id, DESKTOP, type, name, null, null ); }

    /** Adds an object to a container; {@code x} and {@code y} can be null (automatic position). */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        host.send( m );
    }

    /** Adds an object with its own icon (a name given to {@link #defineIcon}; empty or unknown = the type's icon). */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y, String icon) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        if (icon != null) m.put( "icon", icon );
        host.send( m );
    }

    /**
     * Sends an icon of the module's own to the host (PNG, JPEG, GIF or BMP, at most 512 kB and 1024×1024 px; at most 500 icons
     * per module). {@code name} (letters, digits, dot, underscore, dash; at most 64 characters) is the identifier used as the icon
     * of a type ({@link TypeBuilder#icon}) and of an object ({@link #setIcon}). Sending the same name again replaces the image and
     * updates the icons at once; the icons go away with the module. Icons are per module: another module's images are not visible.
     */
    public void defineIcon(String name, byte[] image) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "define_icon" );
        m.put( "icon", name );
        m.put( "data", java.util.Base64.getEncoder().encodeToString( image ) );
        host.send( m );
    }

    /** Reads an image from a file and sends it ({@link #defineIcon(String, byte[])}). */
    public void defineIcon(String name, java.nio.file.Path file) throws java.io.IOException {
        defineIcon( name, java.nio.file.Files.readAllBytes( file ) );
    }

    /** Changes the object's own icon (a name given to {@link #defineIcon}); an empty string restores the type's icon. */
    public void setIcon(String id, String icon) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "icon", icon );
        host.send( m );
    }

    /** Removes the object and its contents. */
    public void remove(String id) { host.send( item( "item_remove", id ) ); }

    /** Moves the object to another container and/or position ({@code parentId} null = the same container). */
    public void move(String id, String parentId, Integer x, Integer y) {
        Map<String, Object> m = item( "item_move", id );
        if (parentId != null) m.put( "parent_id", parentId );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        host.send( m );
    }

    /**
     * Orders this module's objects in a container: the given ids move into the given order (the rest stay before them). {@code auto}
     * removes the fixed positions, so the icons line up in rows automatically. {@code parentId} {@code null} = the desktop.
     */
    public void arrange(String parentId, List<String> ids, boolean auto) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_arrange" );
        if (parentId != null) m.put( "parent_id", parentId );
        m.put( "ids", ids );
        if (auto) m.put( "auto", true );
        host.send( m );
    }

    /** A request to change the icon size (Ctrl+wheel on a pane): +1 larger, −1 smaller. The size is theme, so the module decides (set_theme: icon_size etc.). */
    public void onIconZoom(java.util.function.IntConsumer handler) { this.onZoom = handler; }

    public void rename(String id, String name) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "name", name );
        host.send( m );
    }

    /** The status line at the bottom of a container's window (e.g. a summary). */
    public void status(String id, String text) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "status", text );
        host.send( m );
    }

    /** Own items in the desktop's empty spot menu (after the creation items; no submenus). An empty list removes them. */
    public void setDesktopMenu(List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_desktop_menu" );
        m.put( "items", items );
        host.send( m );
    }

    /**
     * Whether the desktop background takes files the user drops from a file manager ({@link #onBackgroundFilesDropped}). Dropping on
     * the background of container windows works when the container's type is defined with {@link TypeBuilder#acceptsFiles()}.
     */
    public void acceptFilesOnDesktop(boolean on) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "desktop_options" );
        m.put( "accepts_files", on );
        host.send( m );
    }

    /** Adds an object with an icon reference ({@code theme:<name>} or {@code path:/path}; otherwise like {@link #add(String, String, String, String, Integer, Integer, String)}) and a tooltip. */
    public void add(String id, String parentId, String type, String name, Integer x, Integer y, String icon, String tooltip) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        if (x != null && y != null) { m.put( "x", x ); m.put( "y", y ); }
        if (icon != null) m.put( "icon", icon );
        if (tooltip != null) m.put( "tooltip", tooltip );
        host.send( m );
    }

    /** Changes the object's tooltip (empty = "type: name"). */
    public void setTooltip(String id, String tooltip) {
        Map<String, Object> m = item( "item_update", id );
        m.put( "tooltip", tooltip );
        host.send( m );
    }

    // --- events ---

    /** The user opened a container's window (double click, Enter, menu): a good moment to fill the contents lazily (e.g. a folder's files). */
    public void onContainerOpen(Consumer<String> handler) { this.onContainerOpen = handler; }

    /** Files were dropped on a container's background ({@link #acceptFilesOnDesktop}, or a container type with {@link TypeBuilder#acceptsFiles()}): the container's id and the paths. */
    public void onBackgroundFilesDropped(BiConsumer<String, List<String>> handler) { this.onBackgroundFiles = handler; }

    /**
     * A clipboard shortcut on an icon pane (Ctrl+C, Ctrl+X, Ctrl+V): {@code op} is {@code copy} or {@code cut} ({@code items} = the selected
     * objects) or {@code paste} ({@code containerId} = the container or {@link #DESKTOP}). The module sets ({@link #setClipboard}) or gets
     * ({@link #getClipboard}) the files.
     */
    public void onClipboardRequest(Consumer<ClipboardRequest> handler) { this.onClipboardRequest = handler; }

    /**
     * Monitors: after subscribing and whenever the monitors or the primary monitor change. The primary monitor has the taskbar and
     * the root desktop ({@link #DESKTOP}); other monitors can be given a desktop of their own ({@link #setMonitorDesktop}).
     */
    public void onMonitors(Consumer<Monitors> handler) {
        this.onMonitors = handler;
        host.send( new LinkedHashMap<>( Map.of( "action", "subscribe_monitors" ) ) );   // the host sends the data now and on every change
    }

    /** The latest information about the monitors (empty until the host has sent it). */
    public Monitors monitors() { return monitors; }

    /** Chooses the primary monitor by name (the taskbar and the root desktop move there); empty = the host's default. */
    public void setPrimaryMonitor(String name) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_primary_monitor" );
        m.put( "name", name == null ? "" : name );
        host.send( m );
    }

    /**
     * Gives a monitor a desktop of its own: the contents of a container object ({@code containerId}, of a container type) are shown as a
     * full-monitor icon pane with a wallpaper of its own. The container is best hidden ({@link #addHidden}). An empty id removes the
     * monitor's desktop.
     */
    public void setMonitorDesktop(String monitor, String containerId) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_monitor_desktop" );
        m.put( "monitor", monitor );
        m.put( "container_id", containerId == null ? "" : containerId );
        host.send( m );
    }

    /** Adds a hidden object: it shows in no pane (used as a monitor's desktop container); its children show when the container is a monitor's desktop. */
    public void addHidden(String id, String parentId, String type, String name) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "item_add" );
        m.put( "item_id", id );
        m.put( "parent_id", parentId );
        m.put( "type", type );
        m.put( "name", name );
        m.put( "hidden", true );
        host.send( m );
    }

    /** Puts files on the system clipboard (other programs can paste them; {@code cut} = to be moved). Absolute paths only. */
    public void setClipboard(List<String> files, boolean cut) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "clipboard_set" );
        m.put( "files", files );
        m.put( "cut", cut );
        host.send( m );
    }

    /** Gets the clipboard's files; the answer comes to the handler (an empty list if the clipboard has no local files). */
    public void getClipboard(Consumer<Clipboard> handler) {
        synchronized (clipboardWaiters) {
            clipboardWaiters.add( handler );
        }
        host.send( new LinkedHashMap<>( Map.of( "action", "clipboard_get" ) ) );
    }

    /** An own item of an icon menu was chosen: (the object's id, the item's id). */
    public void onItemMenu(BiConsumer<String, String> handler) { this.onItemMenu = handler; }

    /** An own item of an empty spot menu was chosen. */
    public void onBackgroundMenu(Consumer<BackgroundAction> handler) { this.onBackground = handler; }

    /**
     * Files were dropped from a file manager onto an object's icon (only for types with {@link TypeBuilder#acceptsFiles()}): the
     * object's id and the files' absolute paths (at most 100, local only). The module decides what to do with them.
     */
    public void onFilesDropped(BiConsumer<String, List<String>> handler) { this.onFiles = handler; }

    /** A double click or Enter on a non-container. (The host opens a container as a window itself.) */
    public void onOpen(Consumer<String> handler) { this.onOpen = handler; }

    /** A drop: the handler must call {@link Drop#accept()} or {@link Drop#reject()} exactly once. */
    public void onDrop(Consumer<Drop> handler) { this.onDrop = handler; }

    /**
     * The user asked to delete an object (menu or Delete). Confirmation and deletion belong to the module. When several
     * selected objects are deleted, this handler is called for each one; use {@link #onDeleteRequests} to ask once.
     */
    public void onDeleteRequest(Consumer<String> handler) { this.onDelete = handler; }

    /** Like {@link #onDeleteRequest}, but gets all the objects deleted at once (one request, one confirmation). */
    public void onDeleteRequests(Consumer<List<String>> handler) { this.onDeletes = handler; }

    /**
     * The user asked to rename an object (the menu's *Rename…* or F2): the object's id and the proposed name. The module decides:
     * when it accepts, it calls {@link #rename}; otherwise nothing happens (the host does not change the name itself).
     */
    public void onRenameRequest(BiConsumer<String, String> handler) { this.onRename = handler; }

    /** The user chose "New ..." from the menu and gave a name. The module creates the object ({@link #add}). */
    public void onCreateRequest(Consumer<CreateRequest> handler) { this.onCreate = handler; }

    /**
     * A drop request. When accepting, send the state changes first ({@link #move}, {@link #add}) and then
     * {@link #accept()}; a rejection leaves everything as it was.
     */
    public final class Drop {
        private final int dropId;
        private final String itemId;
        private final String targetId;
        private final int x;
        private final int y;
        private final boolean copy;
        private final List<DropItem> items;
        private boolean answered;

        private Drop(int dropId, String itemId, String targetId, int x, int y, boolean copy, List<DropItem> items) {
            this.items = items;
            this.dropId = dropId;
            this.itemId = itemId;
            this.targetId = targetId;
            this.x = x;
            this.y = y;
            this.copy = copy;
        }

        /** The dragged (primary) object; when several selected objects are dropped, see {@link #items()}. */
        public String itemId() { return itemId; }

        /**
         * All the dropped objects with their positions in the target (the first is {@link #itemId()}); one if only one object is
         * selected. Accept or reject the whole drop at once.
         */
        public List<DropItem> items() { return items; }

        /** The target container's id or {@link DesktopApi#DESKTOP}. */
        public String targetId() { return targetId; }

        public int x() { return x; }

        public int y() { return y; }

        /** Ctrl was held down: make a copy instead of moving. */
        public boolean copy() { return copy; }

        public void accept() { answer( true ); }

        public void reject() { answer( false ); }

        private void answer(boolean accepted) {
            if (answered) return;
            answered = true;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put( "action", "drop_result" );
            m.put( "drop_id", dropId );
            m.put( "accepted", accepted );
            host.send( m );
        }
    }

    /** One dropped object and its position in the target. */
    public record DropItem(String itemId, int x, int y) { }

    /** An own item of an empty spot menu: the container ({@link #DESKTOP} or an object's id), the item's id and the click position. */
    public record BackgroundAction(String containerId, String id, int x, int y) { }

    /** One monitor: name, position and size in the desktop's coordinates, and whether it is the primary one. */
    public record Monitor(String name, int x, int y, int width, int height, boolean primary) { }

    /** The monitors and the primary monitor's name. */
    public record Monitors(List<Monitor> list, String primary) { }

    /** A clipboard shortcut: {@code op} copy, cut or paste. */
    public record ClipboardRequest(String op, List<String> items, String containerId) { }

    /** The clipboard's files and whether they are to be moved (cut). */
    public record Clipboard(List<String> files, boolean cut) { }

    /** A request to create an object (menu "New ..."). */
    public record CreateRequest(String parentId, String type, String name, int x, int y) { }

    private static Map<String, Object> item(String action, String id) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", action );
        m.put( "item_id", id );
        return m;
    }

    // --- internal: HostClient passes on the events ---

    boolean dispatch(String event, Map<String, Object> m) {
        switch (event) {
            case "item_open" -> onOpen.accept( str( m, "item_id" ) );
            case "icon_zoom" -> onZoom.accept( num( m, "direction" ) );
            case "container_open" -> onContainerOpen.accept( str( m, "item_id" ) );
            case "clipboard_request" -> {
                List<String> items = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) for (Object o : l) items.add( String.valueOf( o ) );
                onClipboardRequest.accept( new ClipboardRequest( str( m, "op" ), items, m.containsKey( "container_id" ) ? str( m, "container_id" ) : null ) );
            }
            case "monitors" -> {
                List<Monitor> list = new ArrayList<>();
                if (m.get( "monitors" ) instanceof List<?> l) {
                    for (Object o : l) {
                        if (o instanceof Map<?, ?> mm) list.add( new Monitor( String.valueOf( mm.get( "name" ) ), mm.get( "x" ) instanceof Number x ? x.intValue() : 0,
                                mm.get( "y" ) instanceof Number y ? y.intValue() : 0, mm.get( "width" ) instanceof Number w ? w.intValue() : 0,
                                mm.get( "height" ) instanceof Number h ? h.intValue() : 0, Boolean.TRUE.equals( mm.get( "primary" ) ) ) );
                    }
                }
                monitors = new Monitors( List.copyOf( list ), String.valueOf( m.get( "primary" ) ) );
                onMonitors.accept( monitors );
            }
            case "clipboard" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                Consumer<Clipboard> w;
                synchronized (clipboardWaiters) {
                    w = clipboardWaiters.poll();
                }
                if (w != null) w.accept( new Clipboard( files, Boolean.TRUE.equals( m.get( "cut" ) ) ) );
            }
            case "background_files_dropped" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                onBackgroundFiles.accept( str( m, "container_id" ), files );
            }
            case "item_delete_request" -> {
                List<String> ids = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) for (Object o : l) ids.add( String.valueOf( o ) );
                if (ids.isEmpty()) ids.add( str( m, "item_id" ) );
                if (onDeletes != null) onDeletes.accept( ids );
                else for (String id : ids) onDelete.accept( id );
            }
            case "item_files_dropped" -> {
                List<String> files = new ArrayList<>();
                if (m.get( "files" ) instanceof List<?> l) for (Object o : l) files.add( String.valueOf( o ) );
                onFiles.accept( str( m, "item_id" ), files );
            }
            case "item_rename_request" -> onRename.accept( str( m, "item_id" ), str( m, "name" ) );
            case "item_menu" -> onItemMenu.accept( str( m, "item_id" ), str( m, "id" ) );
            case "background_menu" -> onBackground.accept( new BackgroundAction( str( m, "container_id" ), str( m, "id" ), num( m, "x" ), num( m, "y" ) ) );
            case "item_create_request" -> onCreate.accept( new CreateRequest( str( m, "parent_id" ), str( m, "type" ), str( m, "name" ),
                    num( m, "x" ), num( m, "y" ) ) );
            case "item_drop" -> {
                List<DropItem> items = new ArrayList<>();
                if (m.get( "items" ) instanceof List<?> l) {
                    for (Object o : l) if (o instanceof Map<?, ?> im) items.add( new DropItem( String.valueOf( im.get( "item_id" ) ),
                            im.get( "x" ) instanceof Number x ? x.intValue() : 0, im.get( "y" ) instanceof Number y ? y.intValue() : 0 ) );
                }
                if (items.isEmpty()) items.add( new DropItem( str( m, "item_id" ), num( m, "x" ), num( m, "y" ) ) );
                Drop drop = new Drop( num( m, "drop_id" ), str( m, "item_id" ), str( m, "target_id" ), num( m, "x" ), num( m, "y" ),
                        Boolean.TRUE.equals( m.get( "copy" ) ), List.copyOf( items ) );
                try {
                    onDrop.accept( drop );
                } catch (RuntimeException ex) {
                    drop.reject();   // an error in the handler must not leave the host waiting
                    throw ex;
                }
            }
            default -> { return false; }
        }
        return true;
    }

    private static String str(Map<String, Object> m, String key) { return String.valueOf( m.get( key ) ); }

    private static int num(Map<String, Object> m, String key) { return m.get( key ) instanceof Number n ? n.intValue() : 0; }
}
