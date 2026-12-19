package qonduit.studio;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Properties;
import qonduit.client.DesktopApi;
import qonduit.client.HostClient;

/**
 * The desktop surface. Studio's desktop does not show a folder of files: it shows <b>cards</b>, small things pinned to the desktop of the current activity,
 * a note ("Call Anna") or a program you reach for often. Each activity has its own cards, so switching activity changes the whole desktop.
 *
 * <p>The host draws the icons and handles dragging and selecting, but it owns no data: every create, rename, delete and drop is a <em>request</em>
 * that arrives here, and nothing changes until this class tells the host to change it. That is why all the rules of the desktop are in Java.
 */
final class Cards {

    /** One card. {@code payload} is the id of the program for a pin, empty for a note. */
    private static final class Card {
        final String id;
        int activity;
        final String type;           // "note" or "pin"
        String name;
        Integer x;
        Integer y;
        final String payload;

        Card(String id, int activity, String type, String name, Integer x, Integer y, String payload) {
            this.id = id;
            this.activity = activity;
            this.type = type;
            this.name = name;
            this.x = x;
            this.y = y;
            this.payload = payload;
        }
    }

    private final HostClient host;
    private final DesktopApi desk;
    private final Activities activities;
    private final Apps apps;
    private final Path file = Settings.dir().resolve( "cards.properties" );
    private final List<Card> cards = new ArrayList<>();
    private int shown = -1;                                // the activity whose cards are on the desktop right now
    private int nextId = 1;

    Cards(HostClient host, Activities activities, Apps apps) {
        this.host = host;
        this.desk = host.desktop();
        this.activities = activities;
        this.apps = apps;
        load();
    }

    // --- start: tell the host what kinds of things exist and how to react ---

    void start() {
        desk.type( "note" ).label( "Note" ).icon( "user.png" ).creatable().define();           // creatable: the desktop menu offers "New Note…"
        desk.type( "pin" ).label( "Program" ).icon( "subprogram.png" ).define();

        desk.onCreateRequest( r -> {                                                            // "New Note…" and a name was typed
            if (r.type().equals( "note" ) && r.parentId().equals( DesktopApi.DESKTOP )) add( "note", r.name(), r.x(), r.y(), "" );
        } );
        desk.onOpen( this::open );                                                              // double click or Enter
        desk.onRenameRequest( (id, name) -> {
            Card c = find( id );
            if (c != null && !name.isBlank()) {
                c.name = name.strip();
                desk.rename( id, c.name );                                                      // the host renames only because we say so
                save();
            }
        } );
        desk.onDeleteRequests( this::confirmDelete );
        desk.onDrop( this::drop );
        refresh();
    }

    /** Called whenever activities change: puts the cards of the current activity on the desktop and takes the others off. */
    synchronized void refresh() {
        boolean removedSome = cards.removeIf( c -> c.activity >= activities.count() );          // an activity was removed: its cards go with it
        if (removedSome) save();
        int current = activities.current();
        if (current == shown) return;
        for (Card c : cards) if (c.activity == shown) desk.remove( c.id );
        for (Card c : cards) if (c.activity == current) show( c );
        shown = current;
    }

    private void show(Card c) {
        desk.add( c.id, DesktopApi.DESKTOP, c.type, c.name, c.x, c.y );                       // null position = the host puts it in the next free place
    }

    // --- creating ---

    synchronized void add(String type, String name, Integer x, Integer y, String payload) {
        if (name == null || name.isBlank()) return;
        Card c = new Card( "c" + nextId++, activities.current(), type, name.strip(), x, y, payload );
        cards.add( c );
        show( c );
        save();
    }

    /** Pins a program to the desktop of the current activity (once). */
    synchronized void pin(Apps.App app) {
        for (Card c : cards) if (c.type.equals( "pin" ) && c.payload.equals( app.id() ) && c.activity == activities.current()) return;
        add( "pin", app.name(), null, null, app.id() );
    }

    // --- opening ---

    private synchronized void open(String id) {
        Card c = find( id );
        if (c == null) return;
        if (c.type.equals( "note" )) {
            host.prompt( "Note", "Text:", c.name, answer -> {
                if (answer != null && !answer.isBlank()) {
                    c.name = answer.strip();
                    desk.rename( c.id, c.name );
                    save();
                }
            } );
        } else {
            Apps.App app = apps.find( c.payload );
            String error = app == null ? "the program is not installed any more" : Apps.launch( app );
            if (error != null) host.messageBox( "Cannot start", c.name + ": " + error, "error", List.of( "ok" ), button -> { } );
        }
    }

    // --- deleting: ask first, because a note cannot be brought back ---

    private void confirmDelete(List<String> ids) {
        String text = ids.size() == 1 ? "Delete this card?" : "Delete " + ids.size() + " cards?";
        host.messageBox( "Delete", text, "question", List.of( "yes", "no" ), button -> {
            if (!"yes".equals( button )) return;
            synchronized (this) {
                for (String id : ids) {
                    Card c = find( id );
                    if (c == null) continue;
                    cards.remove( c );
                    desk.remove( id );
                }
                save();
            }
        } );
    }

    // --- dropping: moving cards around the desktop (Ctrl = copy) ---

    private synchronized void drop(DesktopApi.Drop d) {
        if (!d.targetId().equals( DesktopApi.DESKTOP )) {                                       // cards live on the desktop only
            d.reject();
            return;
        }
        for (DesktopApi.DropItem it : d.items()) {
            Card c = find( it.itemId() );
            if (c == null) continue;
            if (d.copy()) {
                add( c.type, c.name, it.x(), it.y(), c.payload );
            } else {
                c.x = it.x();
                c.y = it.y();
                desk.move( c.id, null, c.x, c.y );                                              // state changes first ...
            }
        }
        save();
        d.accept();                                                                             // ... then the answer, exactly once
    }

    private Card find(String id) {
        for (Card c : cards) if (c.id.equals( id )) return c;
        return null;
    }

    // --- memory ---

    private void load() {
        if (!Files.isRegularFile( file )) return;
        Properties p = new Properties();
        try (InputStream in = Files.newInputStream( file )) {
            p.load( new java.io.InputStreamReader( in, java.nio.charset.StandardCharsets.UTF_8 ) );
        } catch (IOException ex) {
            System.err.println( "could not read " + file + ": " + ex.getMessage() );
            return;
        }
        int count = Integer.parseInt( p.getProperty( "count", "0" ) );
        for (int i = 0; i < count; i++) {
            String k = "card." + i + ".";
            if (p.getProperty( k + "name" ) == null) continue;
            Card c = new Card( "c" + nextId++, Integer.parseInt( p.getProperty( k + "activity", "0" ) ), p.getProperty( k + "type", "note" ), p.getProperty( k + "name" ),
                    p.containsKey( k + "x" ) ? Integer.valueOf( p.getProperty( k + "x" ) ) : null, p.containsKey( k + "y" ) ? Integer.valueOf( p.getProperty( k + "y" ) ) : null,
                    p.getProperty( k + "payload", "" ) );
            cards.add( c );
        }
    }

    private void save() {
        Properties p = new Properties();
        p.setProperty( "count", String.valueOf( cards.size() ) );
        for (int i = 0; i < cards.size(); i++) {
            Card c = cards.get( i );
            String k = "card." + i + ".";
            p.setProperty( k + "activity", String.valueOf( c.activity ) );
            p.setProperty( k + "type", c.type );
            p.setProperty( k + "name", c.name );
            if (c.x != null) p.setProperty( k + "x", String.valueOf( c.x ) );
            if (c.y != null) p.setProperty( k + "y", String.valueOf( c.y ) );
            p.setProperty( k + "payload", c.payload );
        }
        try {
            Files.createDirectories( file.getParent() );
            try (OutputStream out = Files.newOutputStream( file )) {
                p.store( new java.io.OutputStreamWriter( out, java.nio.charset.StandardCharsets.UTF_8 ), "Studio: cards" );
            }
        } catch (IOException ex) {
            System.err.println( "could not save " + file + ": " + ex.getMessage() );
        }
    }
}
