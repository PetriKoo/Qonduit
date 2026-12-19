package qonduit.studio;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import qonduit.client.HostClient;
import qonduit.client.HostWm;

/**
 * Activities: the idea of Studio. An activity is a named group of windows ("Work", "Home", "Play"); only the windows of the current
 * activity are visible. The host already has workspaces, so an activity <em>is</em> a workspace with a name and a color - Java adds the meaning.
 */
final class Activities {

    static final int MAX = 9;                           // Super+1 ... Super+9

    private final HostClient host;
    private final HostWm wm;
    private final Path file;                            // ~/.config/studio/activities.properties
    private final List<String> names = new ArrayList<>();
    private int current;
    private Runnable onChange = () -> { };

    Activities(HostClient host) {
        this.host = host;
        this.wm = host.wm();
        this.file = Settings.dir().resolve( "activities.properties" );
        load();
    }

    // --- state ---

    int count() { return names.size(); }

    int current() { return current; }

    String name(int i) { return names.get( i ); }

    /** Called whenever anything about the activities changes (the bar redraws). */
    void onChange(Runnable r) { this.onChange = r; }

    private void load() {
        Properties p = new Properties();
        if (Files.isRegularFile( file )) {
            try (InputStream in = Files.newInputStream( file )) {
                p.load( new java.io.InputStreamReader( in, java.nio.charset.StandardCharsets.UTF_8 ) );
            } catch (IOException ex) {
                System.err.println( "could not read " + file + ": " + ex.getMessage() );
            }
        }
        for (String n : p.getProperty( "names", "Work;Home;Play" ).split( ";" )) if (!n.isBlank() && names.size() < MAX) names.add( n.strip() );
        if (names.isEmpty()) names.add( "Main" );
        try {
            current = Math.max( 0, Math.min( names.size() - 1, Integer.parseInt( p.getProperty( "current", "0" ) ) ) );
        } catch (NumberFormatException ex) {
            current = 0;
        }
    }

    private void save() {
        Properties p = new Properties();
        p.setProperty( "names", String.join( ";", names ) );
        p.setProperty( "current", String.valueOf( current ) );
        try {
            Files.createDirectories( file.getParent() );
            try (OutputStream out = Files.newOutputStream( file )) {
                p.store( new java.io.OutputStreamWriter( out, java.nio.charset.StandardCharsets.UTF_8 ), "Studio: activities" );
            }
        } catch (IOException ex) {
            System.err.println( "could not save " + file + ": " + ex.getMessage() );
        }
    }

    // --- the window manager side ---

    /** Tells the window manager how many workspaces exist and what they are called, and starts following it. */
    void start() {
        wm.onWindowAdded( w -> onChange.run() );
        wm.onWindowRemoved( xid -> onChange.run() );
        wm.onWindowChanged( w -> onChange.run() );                     // title, state, activity, which workspace it is on
        wm.onWorkspaceChanged( ws -> {                                 // the user (or a hotkey) switched
            if (ws.index() != current && ws.index() < names.size()) {
                current = ws.index();
                save();
            }
            onChange.run();
        } );
        wm.setWorkspaces( names.size(), names );
        wm.subscribe();                                                // from now on we hear about every window
        if (current != 0) wm.switchWorkspace( current );
    }

    void switchTo(int index) {
        if (index >= 0 && index < names.size()) wm.switchWorkspace( index );
    }

    /** Moves the active window to another activity (it disappears from this one). */
    void sendActiveTo(int index) {
        HostWm.Window w = activeWindow();
        if (w != null && index >= 0 && index < names.size()) wm.moveToWorkspace( w.xid(), index );
    }

    HostWm.Window activeWindow() {
        for (HostWm.Window w : wm.windows()) if (w.active() && w.visible()) return w;
        return null;
    }

    /** How many program windows live in an activity. */
    int windowsIn(int index) {
        int n = 0;
        for (HostWm.Window w : wm.windows()) if (w.workspace() == index && w.type().equals( "normal" )) n++;
        return n;
    }

    // --- changing the set of activities ---

    void add(String name) {
        if (name == null || name.isBlank() || names.size() >= MAX) return;
        names.add( name.strip() );
        wm.setWorkspaces( names.size(), names );
        save();
        onChange.run();
    }

    void rename(int index, String name) {
        if (name == null || name.isBlank() || index < 0 || index >= names.size()) return;
        names.set( index, name.strip() );
        wm.setWorkspaces( names.size(), names );
        save();
        onChange.run();
    }

    /** Only the last activity can go, and only when it has no windows: removing one from the middle would renumber the workspaces of running programs. */
    boolean removeLast() {
        int last = names.size() - 1;
        if (last < 1 || windowsIn( last ) > 0) return false;
        if (current == last) wm.switchWorkspace( last - 1 );
        names.remove( last );
        wm.setWorkspaces( names.size(), names );
        save();
        onChange.run();
        return true;
    }

    /** What the bar shows: [{name, color, count, current}]. */
    List<Map<String, Object>> forBar() {
        List<Map<String, Object>> list = new ArrayList<>();
        for (int i = 0; i < names.size(); i++) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put( "name", names.get( i ) );
            m.put( "color", Look.color( i ) );
            m.put( "count", windowsIn( i ) );
            m.put( "current", i == current );
            list.add( m );
        }
        return list;
    }
}
