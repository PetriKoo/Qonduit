package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * One window of the host. Build the components, add event handlers and call {@link #show()}.
 * The handlers run in the thread that runs {@link HostClient#run()}.
 *
 * @author petri
 */
public final class HostWindow {

    private final HostClient host;
    private final String id;
    private String title;
    private int width = 640;
    private int height = 480;
    private String layout = "vbox";
    private final List<Map<String, Object>> components = new ArrayList<>();
    private final Map<String, Consumer<UserEvent>> handlers = new LinkedHashMap<>();
    private Runnable onClose = () -> { };
    private boolean shown;
    private boolean screen;
    private boolean center;
    private String background = "wallpaper";
    private int fadeIn;
    private int hold;
    private int fadeOut;
    private String dismiss = "none";
    private int[] margins;
    private Integer spacing;
    private java.util.function.Consumer<String> onDismissed = reason -> { };

    HostWindow(HostClient host, String id, String title, boolean screen) {
        this.host = host;
        this.id = id;
        this.title = title;
        this.screen = screen;
    }

    public String id() { return id; }

    public HostWindow size(int width, int height) {
        this.width = width;
        this.height = height;
        return this;
    }

    /** The window opens in the middle of the desktop area instead of cascading (windows only; e.g. dialogs). */
    public HostWindow center(boolean center) {
        this.center = center;
        return this;
    }

    // --- settings of a full-screen view (host.screen(...)) ---

    /** The background: {@code wallpaper} (the theme's wallpaper, the default) or a color (e.g. {@code #000000}). */
    public HostWindow background(String background) { this.background = background; return this; }

    /** Fade in, hold and fade out (ms). Hold &gt; 0: the view closes by itself. */
    public HostWindow fade(int in, int hold, int out) {
        this.fadeIn = in;
        this.hold = hold;
        this.fadeOut = out;
        return this;
    }

    /** Closes on the user's click ({@code click}), key ({@code key}) or either ({@code any}); default {@code none}. */
    public HostWindow dismiss(String mode) { this.dismiss = mode; return this; }

    /** The view's margins: left, top, right, bottom (px). */
    public HostWindow margins(int left, int top, int right, int bottom) {
        this.margins = new int[] { left, top, right, bottom };
        return this;
    }

    public HostWindow spacing(int px) { this.spacing = px; return this; }

    /** Run when the view closes by itself or because of the user; the parameter is the reason ({@code dismissed} or {@code timeout}). */
    public HostWindow onDismissed(java.util.function.Consumer<String> handler) {
        this.onDismissed = handler;
        return this;
    }

    /** The window's main layout: {@code vbox} (default) or {@code hbox}. */
    public HostWindow layout(String layout) {
        this.layout = layout;
        return this;
    }

    public HostWindow add(Ui.Component component) {
        components.add( component.toMap() );
        return this;
    }

    // --- events ---

    /** A handler for an event of a given type from a given component. */
    public HostWindow on(String actionType, String targetId, Consumer<UserEvent> handler) {
        handlers.put( actionType + ":" + targetId, handler );
        return this;
    }

    public HostWindow onClick(String buttonId, Consumer<UserEvent> handler) { return on( "button_click", buttonId, handler ); }

    /** Enter in a text field. */
    public HostWindow onSubmit(String inputId, Consumer<UserEvent> handler) { return on( "text_submitted", inputId, handler ); }

    public HostWindow onChange(String inputId, Consumer<UserEvent> handler) { return on( "text_changed", inputId, handler ); }

    public HostWindow onToggle(String checkboxId, Consumer<UserEvent> handler) { return on( "checkbox_toggled", checkboxId, handler ); }

    public HostWindow onSelect(String comboId, Consumer<UserEvent> handler) { return on( "selection_changed", comboId, handler ); }

    /** A table row was double-clicked or Enter was pressed. */
    public HostWindow onRowActivated(String tableId, Consumer<UserEvent> handler) { return on( "table_row_activated", tableId, handler ); }

    public HostWindow onRowSelected(String tableId, Consumer<UserEvent> handler) { return on( "table_selection_changed", tableId, handler ); }

    /** Run when the user closes the window. */
    public HostWindow onClose(Runnable handler) {
        this.onClose = handler;
        return this;
    }

    // --- commands ---

    /** Creates the window in the host. */
    public HostWindow show() {
        Map<String, Object> m = new LinkedHashMap<>();
        if (screen) {
            m.put( "action", "create_screen" );
            m.put( "screen_id", id );
            m.put( "background", background );
            m.put( "fade_in", fadeIn );
            m.put( "hold", hold );
            m.put( "fade_out", fadeOut );
            m.put( "dismiss", dismiss );
            if (margins != null) m.put( "margins", java.util.List.of( margins[0], margins[1], margins[2], margins[3] ) );
            if (spacing != null) m.put( "spacing", spacing );
        } else {
            m.put( "action", "create_window" );
            m.put( "window_id", id );
            m.put( "title", title );
            m.put( "width", width );
            m.put( "height", height );
            if (center) m.put( "center", true );
        }
        m.put( "layout", layout );
        m.put( "components", components );
        host.send( m );
        shown = true;
        host.register( this );
        return this;
    }

    public void setTitle(String title) {
        this.title = title;
        if (shown) host.send( command( "set_title" ).with( "title", title ).map );
    }

    /** Sets a component's property (text, checked, items, selected, enabled, visible, tooltip, focus...). */
    public void set(String targetId, String property, Object value) {
        host.send( command( "set_property" ).with( "target_id", targetId ).with( "property", property ).with( "value", value ).map );
    }

    // --- QML component (protocol chapter 13) ---

    /** An event of a QML component: {@code host.send(name, value)} in QML. The value is a JSON value (Map, List, string, number, boolean or null). */
    public HostWindow onQmlEvent(String qmlId, BiConsumer<String, Object> handler) {
        return on( "qml_event", qmlId, e -> handler.accept( String.valueOf( e.raw().get( "name" ) ), e.value() ) );
    }

    /** A QML run-time error (warning or exception), at most 20 times per component. */
    public HostWindow onQmlError(String qmlId, Consumer<String> handler) {
        return on( "qml_error", qmlId, e -> handler.accept( String.valueOf( e.raw().get( "message" ) ) ) );
    }

    /** Updates the QML's {@code host.data} values: the given keys change, the others stay, null removes a key. Bindings update. */
    public void setQmlData(String qmlId, Map<String, Object> data) { set( qmlId, "data", data ); }

    /** Sets one {@code host.data} value. */
    public void setQmlData(String qmlId, String key, Object value) { set( qmlId, "data." + key, value ); }

    /** Replaces the QML component's source (an error keeps the old one; the host answers with the error {@code bad_qml}). */
    public void setQml(String qmlId, String source) { set( qmlId, "source", source ); }

    public void setText(String targetId, String text) { set( targetId, "text", text ); }

    public void setEnabled(String targetId, boolean enabled) { set( targetId, "enabled", enabled ); }

    public void focus(String targetId) { set( targetId, "focus", true ); }

    /** Replaces the contents of a small table. */
    public void setTable(String tableId, List<String> columns, List<? extends List<?>> rows) {
        host.send( command( "set_table" ).with( "target_id", tableId ).with( "data_source", Ui.inlineSource( columns, rows ) ).map );
    }

    /** Switches a large table to an SQLite source (a file in the host's cache directory). */
    public void setSqliteTable(String tableId, String file, String query) {
        host.send( command( "set_table" ).with( "target_id", tableId ).with( "data_source", Ui.sqliteSource( file, query ) ).map );
    }

    /** Runs the SQLite table's query again. */
    public void refreshTable(String tableId) {
        host.send( command( "refresh_table" ).with( "target_id", tableId ).map );
    }

    /** Closes the window. */
    public void close() {
        if (shown) host.send( command( "close_window" ).map );
        shown = false;
        host.unregister( this );
    }

    // --- internal ---

    void dispatch(UserEvent e) {
        Consumer<UserEvent> h = handlers.get( e.actionType() + ":" + e.targetId() );
        if (h != null) h.accept( e );
    }

    void closedByUser(String reason) {
        shown = false;
        host.unregister( this );
        onClose.run();
        onDismissed.accept( reason );
    }

    private Cmd command(String action) {
        return new Cmd( action );
    }

    private final class Cmd {
        final Map<String, Object> map = new LinkedHashMap<>();

        Cmd(String action) {
            map.put( "action", action );
            map.put( "window_id", id );
        }

        Cmd with(String key, Object value) {
            map.put( key, value );
            return this;
        }
    }
}
