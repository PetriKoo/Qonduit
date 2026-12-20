package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;
import qonduit.client.HostWm;
import qonduit.client.WmLayouts;

/**
 * The window management policy in Java: the shortcuts and workspaces are read from the file spec/keys.xml, and the module implements
 * the actions (switching workspace, moving, closing, maximizing, cycling, layouts in a grid or master + stack) with the host's
 * general commands ({@link HostWm}). The host handles only the mechanism: key grabbing, hiding and the frames.
 *
 * @author petri
 */
final class WmPolicy {

    private static final List<String> LAYOUTS = List.of( "float", "grid", "main_stack" );

    private record Binding(String combo, String action, String arg) { }

    private final HostClient host;
    private final HostWm wm;
    private final Map<String, Binding> bindings = new LinkedHashMap<>();
    private final List<Long> order = new ArrayList<>();            // the windows in the order of arrival
    private final Map<Integer, String> layouts = new java.util.HashMap<>();   // workspace -> layout
    private int count = 1;
    private List<String> names = List.of();
    private final Map<String, java.util.function.Consumer<String>> custom;   // the module's own actions (action -> arg)

    private WmPolicy(HostClient host, Map<String, java.util.function.Consumer<String>> custom) {
        this.custom = custom;
        this.host = host;
        this.wm = host.wm();
    }

    /** Starts the policy if spec/keys.xml is found. An error in the file does not prevent starting. */
    static void start(HostClient host) {
        start( host, null, Map.of() );
    }

    /**
     * Like {@link #start(HostClient)}, but reads besides the basic keys the file {@code extraKeys} (e.g. keys-session.xml) and implements their
     * actions with the handlers of the {@code custom} map (action name -> argument).
     */
    static void start(HostClient host, String extraKeys, Map<String, java.util.function.Consumer<String>> custom) {
        try {
            WmPolicy p = new WmPolicy( host, custom );
            boolean base = p.load( "keys.xml" );
            boolean extra = extraKeys != null && p.load( extraKeys );
            if (base || extra) p.run();
        } catch (Exception ex) {
            System.err.println( "Reading the window management settings failed (spec/keys.xml): " + ex );
        }
    }

    private boolean load(String file) throws Exception {
        if (SpecFiles.url( file ) == null) return false;
        Document doc;
        try (InputStream in = SpecFiles.open( file )) {
            doc = SpecFiles.parseXml( in );
        } catch (IOException ex) {
            return false;
        }
        for (Node n = doc.getDocumentElement().getFirstChild(); n != null; n = n.getNextSibling()) {
            if (!(n instanceof Element e)) continue;
            if (e.getTagName().equals( "workspaces" )) {
                count = Integer.parseInt( e.getAttribute( "count" ).trim() );
                names = e.hasAttribute( "names" ) ? List.of( e.getAttribute( "names" ).split( "\\s*,\\s*" ) ) : List.of();
            } else if (e.getTagName().equals( "key" )) {
                bindings.put( "k" + bindings.size(), new Binding( e.getAttribute( "combo" ), e.getAttribute( "action" ), e.getAttribute( "arg" ) ) );
            }
        }
        return true;
    }

    private void run() {
        wm.onWindowAdded( w -> {
            if (!order.contains( w.xid() )) order.add( w.xid() );
            relayoutAll();
        } );
        wm.onWindowRemoved( xid -> {
            order.remove( xid );
            relayoutAll();
        } );
        wm.onWindowChanged( w -> relayoutAll() );
        wm.onAreaChanged( a -> relayoutAll() );
        wm.onWorkspaceChanged( ws -> relayoutAll() );
        wm.onKey( this::onKey );
        wm.onKeyFailed( ids -> System.err.println( "Shortcuts already used by another program: " + ids.stream().map( id -> bindings.get( id ).combo() ).toList() ) );
        Map<String, String> keys = new LinkedHashMap<>();
        bindings.forEach( (id, b) -> keys.put( id, b.combo() ) );
        wm.setWorkspaces( count, names );
        wm.setKeys( keys );
        wm.subscribe();
    }

    // --- actions ---

    private void onKey(String id) {
        Binding b = bindings.get( id );
        if (b == null) return;
        HostWm.Window active = active();
        int cur = wm.workspaces().index();
        switch (b.action()) {
            case "workspace" -> wm.switchWorkspace( intArg( b ) );
            case "next_workspace" -> wm.switchWorkspace( (cur + 1) % count );
            case "prev_workspace" -> wm.switchWorkspace( (cur + count - 1) % count );
            case "move_to_workspace" -> {
                if (active != null) wm.moveToWorkspace( active.xid(), intArg( b ) );
            }
            case "close" -> {
                if (active != null) wm.close( active.xid() );
            }
            case "maximize" -> {
                if (active != null) wm.setState( active.xid(), active.state().equals( "maximized" ) ? "normal" : "maximized" );
            }
            case "minimize" -> {
                if (active != null) wm.setState( active.xid(), "minimized" );
            }
            case "cycle" -> cycle( cur, active );
            case "layout_next" -> setLayout( cur, LAYOUTS.get( (LAYOUTS.indexOf( layouts.getOrDefault( cur, "float" ) ) + 1) % LAYOUTS.size() ) );
            case "layout" -> {
                if (LAYOUTS.contains( b.arg() )) setLayout( cur, b.arg() );
            }
            case "launch" -> launch( b.arg() );
            default -> {
                java.util.function.Consumer<String> h = custom.get( b.action() );
                if (h != null) h.accept( b.arg() );
                else System.err.println( "Unknown shortcut action: " + b.action() );
            }
        }
    }

    private static int intArg(Binding b) {
        try {
            return Integer.parseInt( b.arg().trim() );
        } catch (NumberFormatException ex) {
            return 0;
        }
    }

    private HostWm.Window active() {
        for (HostWm.Window w : wm.windows()) if (w.active() && w.visible()) return w;
        return null;
    }

    /** The current workspace's visible windows in the order of arrival. */
    private List<HostWm.Window> inWorkspace(int ws) {
        List<HostWm.Window> list = new ArrayList<>();
        for (long xid : order) {
            HostWm.Window w = wm.window( xid );
            if (w != null && (w.workspace() == ws || w.workspace() < 0) && !w.state().equals( "minimized" )) list.add( w );
        }
        return list;
    }

    private void cycle(int ws, HostWm.Window active) {
        List<HostWm.Window> list = inWorkspace( ws );
        if (list.size() < 2) return;
        int i = 0;
        for (int k = 0; k < list.size(); k++) if (active != null && list.get( k ).xid() == active.xid()) i = k;
        wm.activate( list.get( (i + 1) % list.size() ).xid() );
    }

    private void setLayout(int ws, String layout) {
        layouts.put( ws, layout );
        relayoutAll();
    }

    private void launch(String command) {
        if (command.isBlank()) return;
        try {
            new ProcessBuilder( command.trim().split( "\\s+" ) ).inheritIO().start();
        } catch (IOException ex) {
            System.err.println( "Starting the program failed (" + command + "): " + ex.getMessage() );
        }
    }

    // --- layout ---

    /** Lays out the current workspace's ordinary windows by the chosen layout (float = does nothing). */
    private void relayoutAll() {
        int ws = wm.workspaces().index();
        String layout = layouts.getOrDefault( ws, "float" );
        if (layout.equals( "float" ) || wm.area().width() == 0) return;
        List<HostWm.Window> tiled = new ArrayList<>();
        for (HostWm.Window w : inWorkspace( ws )) if (w.type().equals( "normal" ) && w.decorated() && w.state().equals( "normal" )) tiled.add( w );
        List<HostWm.Rect> cells = layout.equals( "grid" ) ? WmLayouts.grid( tiled.size(), wm.area() ) : WmLayouts.mainStack( tiled.size(), wm.area(), 0.6 );
        for (int i = 0; i < tiled.size(); i++) {
            wm.placeOuter( tiled.get( i ), cells.get( i ) );   // the geometry is not updated as events, so it is always set
        }
    }
}
