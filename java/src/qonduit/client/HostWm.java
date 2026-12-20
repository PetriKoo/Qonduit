package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

/**
 * The host's X11 window management, controlled by the module (protocol.md chapter 12): the module gets events about other
 * programs' windows, can move and close them and set the rules by which new windows are placed. The host handles the
 * fast things (frames, dragging, focus); the module decides the rules. When window management is not in use (no X11, or
 * another manager is running), the calls do nothing, and {@link #available()} becomes false after the first error.
 *
 * <pre>{@code
 * host.wm().setRules(List.of(WmRule.match().windowType("dialog").place("center").toMap()));
 * host.wm().onWindowAdded(w -> System.out.println(w.title()));
 * host.wm().subscribe();
 * }</pre>
 *
 * @author petri
 */
public final class HostWm {

    /**
     * A managed window. The coordinates are the position and size of the client area (the program's own content, without
     * the frame) in the desktop area.
     *
     * @param xid     the X11 window id
     * @param type    {@code normal} or {@code dialog}
     * @param state   {@code normal}, {@code maximized} or {@code minimized}
     */
    public record Window(long xid, String title, String wmClass, String instance, String type, int x, int y, int width, int height,
                         String state, boolean visible, boolean active, boolean decorated, boolean taskbar, int workspace, Frame frame) {

        static Window of(Map<?, ?> m) {
            Map<?, ?> f = m.get( "frame" ) instanceof Map<?, ?> fm ? fm : Map.of();
            return new Window( num( m.get( "xid" ) ), str( m.get( "title" ) ), str( m.get( "class" ) ), str( m.get( "instance" ) ),
                    str( m.get( "type" ) ), (int) num( m.get( "x" ) ), (int) num( m.get( "y" ) ), (int) num( m.get( "width" ) ),
                    (int) num( m.get( "height" ) ), str( m.get( "state" ) ), Boolean.TRUE.equals( m.get( "visible" ) ),
                    Boolean.TRUE.equals( m.get( "active" ) ), !Boolean.FALSE.equals( m.get( "decorated" ) ),
                    !Boolean.FALSE.equals( m.get( "taskbar" ) ), (int) num( m.get( "workspace" ) ),
                    new Frame( (int) num( f.get( "left" ) ), (int) num( f.get( "top" ) ), (int) num( f.get( "right" ) ), (int) num( f.get( "bottom" ) ) ) );
        }

        public Window withTitle(String t) { return new Window( xid, t, wmClass, instance, type, x, y, width, height, state, visible, active, decorated, taskbar, workspace, frame ); }

        public Window withState(String s) { return new Window( xid, title, wmClass, instance, type, x, y, width, height, s, !"minimized".equals( s ), active, decorated, taskbar, workspace, frame ); }

        public Window withActive(boolean a) { return new Window( xid, title, wmClass, instance, type, x, y, width, height, state, visible, a, decorated, taskbar, workspace, frame ); }

        public Window withWorkspace(int w) { return new Window( xid, title, wmClass, instance, type, x, y, width, height, state, visible, active, decorated, taskbar, w, frame ); }
    }

    /** The frame's edges around the client area (px): left, top, right, bottom. */
    public record Frame(int left, int top, int right, int bottom) { }

    /** A rectangle in the desktop area. */
    public record Rect(int x, int y, int width, int height) { }

    /** Workspaces: the current one (from 0), the count and the names. */
    public record Workspaces(int index, int count, List<String> names) { }

    /** The size of the desktop area (the windows' coordinate system). */
    public record Area(int x, int y, int width, int height) {
        public Area(int width, int height) { this( 0, 0, width, height ); }
    }

    private final HostClient host;
    private final Map<Long, Window> windows = new ConcurrentHashMap<>();
    private volatile Area area = new Area( 0, 0 );
    private volatile boolean unavailable;
    private Consumer<Window> onAdded = w -> { };
    private Consumer<Long> onRemoved = x -> { };
    private Consumer<Window> onChanged = w -> { };
    private Consumer<Area> onArea = a -> { };
    private volatile Workspaces workspaces = new Workspaces( 0, 1, List.of( "1" ) );
    private Consumer<Workspaces> onWorkspace = w -> { };
    private Consumer<String> onKey = id -> { };
    private Consumer<List<String>> onKeyFailed = ids -> { };
    private final List<Consumer<List<Window>>> pendingLists = new ArrayList<>();

    HostWm(HostClient host) {
        this.host = host;
    }

    // --- subscription and state ---

    /** Starts receiving window events; the host first tells the area's size and the existing windows. */
    public void subscribe() { send( "wm_subscribe", null ); }

    public void unsubscribe() { send( "wm_unsubscribe", null ); }

    /** The known windows (updated from the events during the subscription). */
    public List<Window> windows() { return new ArrayList<>( windows.values() ); }

    public Window window(long xid) { return windows.get( xid ); }

    public Area area() { return area; }

    /** False if the host has said that window management is not in use. */
    public boolean available() { return !unavailable; }

    /** Asks for the window list separately (the answer comes to the callback). */
    public void list(Consumer<List<Window>> callback) {
        synchronized (pendingLists) { pendingLists.add( callback ); }
        send( "wm_list", null );
    }

    // --- events ---

    /** A new window (at the start of the subscription also the existing ones). */
    public void onWindowAdded(Consumer<Window> handler) { this.onAdded = handler; }

    public void onWindowRemoved(Consumer<Long> handler) { this.onRemoved = handler; }

    /** The title, state or activity changed (the window's new state). */
    public void onWindowChanged(Consumer<Window> handler) { this.onChanged = handler; }

    public void onAreaChanged(Consumer<Area> handler) { this.onArea = handler; }

    /** The current workspace or the number of workspaces changed. */
    public void onWorkspaceChanged(Consumer<Workspaces> handler) { this.onWorkspace = handler; }

    /** A window's workspace changed (the window's new state is in {@link #window}). */
    public Workspaces workspaces() { return workspaces; }

    /** A shortcut ({@link #setKeys}) was pressed: the entry's id. */
    public void onKey(Consumer<String> handler) { this.onKey = handler; }

    /** Grabbing some key combinations failed (another program uses them): the entries' ids. */
    public void onKeyFailed(Consumer<List<String>> handler) { this.onKeyFailed = handler; }

    // --- commands ---

    /**
     * Sets the window rules (a layer for this module; replaces the earlier ones, cancelled when the module ends). Build the
     * rules with {@link WmRule}. An invalid list is rejected as a whole.
     */
    public void setRules(List<Map<String, Object>> rules) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "rules", rules );
        send( "wm_set_rules", m );
    }

    /**
     * Sets the shortcuts (id → combination, e.g. {@code "Super+Shift+Return"}; modifiers Ctrl, Alt, Shift, Super).
     * Replaces this module's earlier ones; a press comes as {@link #onKey}. An invalid list is rejected as a whole.
     */
    public void setKeys(Map<String, String> keys) {
        List<Map<String, Object>> list = new ArrayList<>();
        keys.forEach( (id, combo) -> list.add( Map.of( "id", id, "key", combo ) ) );
        send( "wm_set_keys", Map.of( "keys", list ) );
    }

    /** Sets the number of workspaces (1–16) and their names (missing names are numbers). */
    public void setWorkspaces(int count, List<String> names) { send( "wm_set_workspaces", Map.of( "count", count, "names", names ) ); }

    /** Switches the workspace (from 0). */
    public void switchWorkspace(int index) { send( "wm_workspace", Map.of( "index", index ) ); }

    /** Moves a window to a workspace (-1 = shows on all). */
    public void moveToWorkspace(long xid, int workspace) { send( "wm_move_to_workspace", Map.of( "xid", xid, "workspace", workspace ) ); }

    /**
     * Places a window <em>frame included</em> in the given rectangle (the frame's edges are subtracted from the client area);
     * suits layouts where windows must not overlap.
     */
    public void placeOuter(Window w, Rect outer) {
        Frame f = w.frame();
        moveResize( w.xid(), outer.x() + f.left(), outer.y() + f.top(), Math.max( 50, outer.width() - f.left() - f.right() ),
                Math.max( 50, outer.height() - f.top() - f.bottom() ) );
    }

    /** Sets the client area's position and/or size (null = no change). */
    public void moveResize(long xid, Integer x, Integer y, Integer width, Integer height) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "xid", xid );
        if (x != null) m.put( "x", x );
        if (y != null) m.put( "y", y );
        if (width != null) m.put( "width", width );
        if (height != null) m.put( "height", height );
        send( "wm_move_resize", m );
    }

    /** {@code normal}, {@code maximized} or {@code minimized}. */
    public void setState(long xid, String state) { send( "wm_state", Map.of( "xid", xid, "state", state ) ); }

    public void activate(long xid) { send( "wm_activate", Map.of( "xid", xid ) ); }

    /** Asks the program to close the window (it may ask about saving); the removal comes as an event. */
    public void close(long xid) { send( "wm_close", Map.of( "xid", xid ) ); }

    private void send(String action, Map<String, Object> fields) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", action );
        if (fields != null) m.putAll( fields );
        host.send( m );
    }

    // --- messages from the host ---

    void markUnavailable() { unavailable = true; }

    boolean dispatch(String event, Map<String, Object> m) {
        switch (event) {
            case "wm_area" -> {
                area = new Area( m.get( "x" ) == null ? 0 : (int) num( m.get( "x" ) ), m.get( "y" ) == null ? 0 : (int) num( m.get( "y" ) ), (int) num( m.get( "width" ) ), (int) num( m.get( "height" ) ) );
                onArea.accept( area );
            }
            case "wm_window_added" -> {
                Window w = Window.of( (Map<?, ?>) m.get( "window" ) );
                windows.put( w.xid(), w );
                onAdded.accept( w );
            }
            case "wm_window_removed" -> {
                long xid = num( m.get( "xid" ) );
                windows.remove( xid );
                onRemoved.accept( xid );
            }
            case "wm_window_changed" -> update( num( m.get( "xid" ) ), w -> w.withTitle( str( m.get( "title" ) ) ) );
            case "wm_window_state" -> update( num( m.get( "xid" ) ), w -> w.withState( str( m.get( "state" ) ) ) );
            case "wm_window_workspace" -> update( num( m.get( "xid" ) ), w -> w.withWorkspace( (int) num( m.get( "workspace" ) ) ) );
            case "wm_window_activated" -> {
                long xid = num( m.get( "xid" ) );
                for (Window w : new ArrayList<>( windows.values() )) {
                    boolean active = w.xid() == xid;
                    if (w.active() != active) update( w.xid(), x -> x.withActive( active ) );
                }
            }
            case "wm_workspace" -> {
                List<String> names = new ArrayList<>();
                if (m.get( "names" ) instanceof List<?> l) for (Object o : l) names.add( str( o ) );
                workspaces = new Workspaces( (int) num( m.get( "index" ) ), (int) num( m.get( "count" ) ), names );
                onWorkspace.accept( workspaces );
            }
            case "wm_key" -> onKey.accept( str( m.get( "id" ) ) );
            case "wm_key_failed" -> {
                List<String> ids = new ArrayList<>();
                if (m.get( "ids" ) instanceof List<?> l) for (Object o : l) ids.add( str( o ) );
                onKeyFailed.accept( ids );
            }
            case "wm_windows" -> {
                List<Window> list = new ArrayList<>();
                if (m.get( "windows" ) instanceof List<?> l) for (Object o : l) list.add( Window.of( (Map<?, ?>) o ) );
                Consumer<List<Window>> cb;
                synchronized (pendingLists) { cb = pendingLists.isEmpty() ? null : pendingLists.remove( 0 ); }
                if (cb != null) cb.accept( list );
            }
            default -> { return false; }
        }
        return true;
    }

    private void update(long xid, java.util.function.UnaryOperator<Window> change) {
        Window old = windows.get( xid );
        if (old == null) return;
        Window now = change.apply( old );
        windows.put( xid, now );
        onChanged.accept( now );
    }

    private static long num(Object o) { return o instanceof Number n ? n.longValue() : 0; }

    private static String str(Object o) { return o == null ? "" : o.toString(); }
}
