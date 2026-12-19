package qonduit.studio;

import java.util.LinkedHashMap;
import java.util.Map;
import qonduit.client.HostClient;
import qonduit.client.HostWm;

/**
 * The keyboard. The host grabs the key combinations we give it (a window manager is the only program that can, because keyboard focus belongs to
 * the other programs) and tells us which one was pressed. What each one MEANS is decided here.
 */
final class Shortcuts {

    private final HostWm wm;
    private final Activities activities;
    private final Map<String, Runnable> actions = new LinkedHashMap<>();    // key id -> what to do
    private final Map<String, String> combos = new LinkedHashMap<>();       // key id -> "Super+1"

    private final Runnable palette;

    Shortcuts(HostClient host, Activities activities, Runnable palette) {
        this.wm = host.wm();
        this.activities = activities;
        this.palette = palette;
    }

    private void bind(String id, String combo, Runnable action) {
        combos.put( id, combo );
        actions.put( id, action );
    }

    void start() {
        for (int i = 0; i < Activities.MAX; i++) {
            int index = i;
            bind( "go" + (i + 1), "Super+" + (i + 1), () -> activities.switchTo( index ) );                 // Super+1 ... switch activity
            bind( "send" + (i + 1), "Super+Shift+" + (i + 1), () -> activities.sendActiveTo( index ) );     // Super+Shift+1 ... send the window there
        }
        bind( "next", "Super+Right", () -> activities.switchTo( (activities.current() + 1) % activities.count() ) );
        bind( "prev", "Super+Left", () -> activities.switchTo( (activities.current() + activities.count() - 1) % activities.count() ) );
        bind( "palette", "Super+space", palette );                                                          // the palette
        bind( "close", "Super+q", () -> { HostWm.Window w = activities.activeWindow(); if (w != null) wm.close( w.xid() ); } );   // asks politely: the program may ask to save
        bind( "maximize", "Super+f", () -> {
            HostWm.Window w = activities.activeWindow();
            if (w != null) wm.setState( w.xid(), w.state().equals( "maximized" ) ? "normal" : "maximized" );
        } );
        wm.onKey( id -> {
            Runnable r = actions.get( id );
            if (r != null) r.run();
        } );
        wm.onKeyFailed( ids -> System.err.println( "keys already taken by another program: " + ids ) );
        wm.setKeys( combos );
    }
}
