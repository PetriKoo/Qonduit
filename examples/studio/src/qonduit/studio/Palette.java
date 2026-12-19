package qonduit.studio;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.HostWm;
import qonduit.client.Ui;

/**
 * The palette: one place to find anything. Type, and it lists the open windows, the installed programs and a few commands that match;
 * Enter does the first (or the selected) one. It replaces three things other desktops have separately: a start menu, a window switcher and a run dialog.
 */
final class Palette {

    /** What a result does. {@code kind} is shown in the QML ("window", "app", "command"). */
    private record Result(String kind, String title, String subtitle, Runnable run, Consumer<Boolean> pin) { }

    private final HostClient host;
    private final Activities activities;
    private final Apps apps;
    private final String qml = Bar.resource( "palette.qml" );
    private HostWindow screen;                                   // null while the palette is closed
    private List<Result> results = List.of();
    private Consumer<Apps.App> onPin = app -> { };

    Palette(HostClient host, Activities activities, Apps apps) {
        this.host = host;
        this.activities = activities;
        this.apps = apps;
        apps.scan( System.getenv() );
    }

    /** What to do when the user pins a program (Studio puts a card on the desktop). */
    void onPin(Consumer<Apps.App> handler) { this.onPin = handler; }

    synchronized void toggle() {
        if (screen != null) close(); else open();
    }

    private void open() {
        apps.scan( System.getenv() );                            // programs may have been installed since the last time: reading a few folders is cheap
        HostWindow w = host.screen( "palette" )
                .background( "#D0100E18" )                       // the screen's own background: a dark, see-through veil (this one is Qt's #AARRGGBB: alpha first)
                .add( Ui.qml( "ui", qml ).background( "#00000000" )   // the QML view itself must be transparent too, or it would cover the veil
                        .data( Map.of( "colors", Look.bar( activities.current() ), "results", List.of(), "nonce", 0 ) ) );
        w.onQmlEvent( "ui", this::onEvent );
        w.onQmlError( "ui", message -> System.err.println( "QML error in palette: " + message ) );
        screen = w;
        w.show();
        results = collect( "" );
        push();
    }

    synchronized void close() {
        if (screen == null) return;
        HostWindow w = screen;
        screen = null;
        w.close();
    }

    private int nonce;

    private void push() {
        if (screen == null) return;
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Result r : results) rows.add( Map.of( "kind", r.kind(), "title", r.title(), "subtitle", r.subtitle(), "pinnable", r.pin() != null ) );
        screen.setQmlData( "ui", Map.of( "results", rows, "nonce", ++nonce ) );
    }

    // --- what the QML tells us ---

    private synchronized void onEvent(String name, Object value) {
        switch (name) {
            case "query" -> {
                results = collect( String.valueOf( value ) );
                push();
            }
            case "run" -> {
                int i = value instanceof Number n ? n.intValue() : -1;
                if (i >= 0 && i < results.size()) {
                    Result r = results.get( i );
                    close();                                     // close first: the thing we start may want the screen
                    r.run().run();
                }
            }
            case "pin" -> {
                int i = value instanceof Number n ? n.intValue() : -1;
                if (i >= 0 && i < results.size() && results.get( i ).pin() != null) results.get( i ).pin().accept( true );
            }
            case "close" -> close();
            default -> { }
        }
    }

    // --- what the palette finds ---

    private List<Result> collect(String query) {
        List<Result> out = new ArrayList<>();
        // 1. open windows: matching ones, or all of them when nothing is typed
        for (HostWm.Window w : host.wm().windows()) {
            if (!w.type().equals( "normal" )) continue;
            if (!query.isBlank() && Apps.score( w.title().toLowerCase(), query.toLowerCase().strip() ) == 0) continue;
            String where = w.workspace() >= 0 && w.workspace() < activities.count() ? activities.name( w.workspace() ) : "all activities";
            out.add( new Result( "window", w.title(), "switch to this window - " + where, () -> goTo( w ), null ) );
        }
        // 2. programs: only when something is typed (hundreds of them would bury the windows)
        if (!query.isBlank()) {
            for (Apps.App a : apps.search( query, 6 )) {
                out.add( new Result( "app", a.name(), "start in " + activities.name( activities.current() ), () -> {
                    String error = Apps.launch( a );
                    if (error != null) System.err.println( "could not start " + a.name() + ": " + error );
                }, shown -> onPin.accept( a ) ) );
            }
        }
        // 3. commands
        for (Result c : commands()) {
            if (query.isBlank() || Apps.score( c.title().toLowerCase(), query.toLowerCase().strip() ) > 0) out.add( c );
        }
        return out.size() > 9 ? out.subList( 0, 9 ) : out;
    }

    private void goTo(HostWm.Window w) {
        if (w.workspace() >= 0) host.wm().switchWorkspace( w.workspace() );       // first the activity the window lives in ...
        host.wm().activate( w.xid() );                                            // ... then the window itself (this also restores a minimized one)
    }

    private List<Result> commands() {
        return List.of(
                new Result( "command", "New activity", "a new group of windows", () -> host.prompt( "New activity", "Name:", "", activities::add ), null ),
                new Result( "command", "Lock screen", "loginctl lock-session", () -> run( "loginctl", "lock-session" ), null ),
                new Result( "command", "Suspend", "systemctl suspend", () -> run( "systemctl", "suspend" ), null ),
                new Result( "command", "Log out", "end the session", this::confirmLogout, null ) );
    }

    private static void run(String... command) {
        try {
            new ProcessBuilder( command ).redirectErrorStream( true ).redirectOutput( ProcessBuilder.Redirect.DISCARD ).start();
        } catch (IOException ex) {
            System.err.println( "could not run " + command[0] + ": " + ex.getMessage() );
        }
    }

    /** Asks in Studio's own message box (dialog.qml) and only then ends the session; the host's own confirmation would be a plain Qt dialog. */
    private void confirmLogout() {
        host.messageBox( "Log out", "Log out of Studio?", "question", java.util.List.of( "yes", "no" ),
                button -> { if ("yes".equals( button )) host.requestShutdown( false ); } );
    }
}
