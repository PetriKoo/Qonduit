package pkhost.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

/**
 * Isännän X11-ikkunanhallinta moduulin hallittavana (spec/host-protocol.md luku 12): moduuli saa tapahtumat muiden
 * ohjelmien ikkunoista, voi siirtää ja sulkea niitä ja määrätä säännöt, joilla uudet ikkunat sijoitetaan. Isäntä hoitaa
 * nopeat asiat (kehykset, raahaus, kohdistus); moduuli päättää säännöt. Kun ikkunanhallinta ei ole käytössä (ei X11 tai
 * toinen hallitsija käynnissä), kutsut eivät tee mitään ja {@link #available()} on epätosi vasta ensimmäisen virheen jälkeen.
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
     * Hallittu ikkuna. Koordinaatit ovat asiakasalueen (ohjelman oma sisältö, ilman kehystä) paikka ja koko työpöytäalueella.
     *
     * @param xid     X11-ikkunan tunnus
     * @param type    {@code normal} tai {@code dialog}
     * @param state   {@code normal}, {@code maximized} tai {@code minimized}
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

    /** Kehyksen reunat asiakasalueen ympärillä (px): vasen, ylä, oikea, ala. */
    public record Frame(int left, int top, int right, int bottom) { }

    /** Suorakulmio työpöytäalueella. */
    public record Rect(int x, int y, int width, int height) { }

    /** Työtilat: nykyinen (0 alkaen), lukumäärä ja nimet. */
    public record Workspaces(int index, int count, List<String> names) { }

    /** Työpöytäalueen koko (ikkunoiden koordinaatisto). */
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

    // --- tilaus ja tila ---

    /** Alkaa vastaanottaa ikkunatapahtumat; isäntä kertoo ensin alueen koon ja olemassa olevat ikkunat. */
    public void subscribe() { send( "wm_subscribe", null ); }

    public void unsubscribe() { send( "wm_unsubscribe", null ); }

    /** Tunnetut ikkunat (päivittyy tapahtumista tilauksen aikana). */
    public List<Window> windows() { return new ArrayList<>( windows.values() ); }

    public Window window(long xid) { return windows.get( xid ); }

    public Area area() { return area; }

    /** Epätosi, jos isäntä on ilmoittanut, ettei ikkunanhallinta ole käytössä. */
    public boolean available() { return !unavailable; }

    /** Pyytää ikkunaluettelon erikseen (vastaus tulee takaisinkutsuun). */
    public void list(Consumer<List<Window>> callback) {
        synchronized (pendingLists) { pendingLists.add( callback ); }
        send( "wm_list", null );
    }

    // --- tapahtumat ---

    /** Uusi ikkuna (tilauksen alussa myös olemassa olevat). */
    public void onWindowAdded(Consumer<Window> handler) { this.onAdded = handler; }

    public void onWindowRemoved(Consumer<Long> handler) { this.onRemoved = handler; }

    /** Otsikko, tila tai aktiivisuus muuttui (ikkunan uusi tila). */
    public void onWindowChanged(Consumer<Window> handler) { this.onChanged = handler; }

    public void onAreaChanged(Consumer<Area> handler) { this.onArea = handler; }

    /** Nykyinen työtila vaihtui tai työtilojen määrä muuttui. */
    public void onWorkspaceChanged(Consumer<Workspaces> handler) { this.onWorkspace = handler; }

    /** Ikkunan työtila muuttui (ikkunan uusi tila on {@link #window}). */
    public Workspaces workspaces() { return workspaces; }

    /** Pikanäppäin ({@link #setKeys}) painettu: kohdan tunnus. */
    public void onKey(Consumer<String> handler) { this.onKey = handler; }

    /** Joidenkin näppäinyhdistelmien kaappaus epäonnistui (toinen ohjelma käyttää niitä): kohtien tunnukset. */
    public void onKeyFailed(Consumer<List<String>> handler) { this.onKeyFailed = handler; }

    // --- komennot ---

    /**
     * Asettaa ikkunasäännöt (kerros tälle moduulille; korvaa aiemmat, perutaan moduulin päättyessä). Rakenna säännöt
     * {@link WmRule}-luokalla. Virheellinen lista hylätään kokonaan.
     */
    public void setRules(List<Map<String, Object>> rules) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "rules", rules );
        send( "wm_set_rules", m );
    }

    /**
     * Asettaa pikanäppäimet (tunnus → yhdistelmä, esim. {@code "Super+Shift+Return"}; muokkaimet Ctrl, Alt, Shift, Super).
     * Korvaa tämän moduulin aiemmat; painalluksesta tulee {@link #onKey}. Virheellinen lista hylätään kokonaan.
     */
    public void setKeys(Map<String, String> keys) {
        List<Map<String, Object>> list = new ArrayList<>();
        keys.forEach( (id, combo) -> list.add( Map.of( "id", id, "key", combo ) ) );
        send( "wm_set_keys", Map.of( "keys", list ) );
    }

    /** Asettaa työtilojen määrän (1–16) ja nimet (puuttuvat nimet ovat numeroita). */
    public void setWorkspaces(int count, List<String> names) { send( "wm_set_workspaces", Map.of( "count", count, "names", names ) ); }

    /** Vaihtaa työtilaa (0 alkaen). */
    public void switchWorkspace(int index) { send( "wm_workspace", Map.of( "index", index ) ); }

    /** Siirtää ikkunan työtilaan (-1 = näkyy kaikissa). */
    public void moveToWorkspace(long xid, int workspace) { send( "wm_move_to_workspace", Map.of( "xid", xid, "workspace", workspace ) ); }

    /**
     * Asettaa ikkunan <em>kehys mukaan lukien</em> annettuun suorakulmioon (kehyksen reunat vähennetään asiakasalueesta);
     * sopii asetteluihin, joissa ikkunat eivät saa mennä päällekkäin.
     */
    public void placeOuter(Window w, Rect outer) {
        Frame f = w.frame();
        moveResize( w.xid(), outer.x() + f.left(), outer.y() + f.top(), Math.max( 50, outer.width() - f.left() - f.right() ),
                Math.max( 50, outer.height() - f.top() - f.bottom() ) );
    }

    /** Asettaa asiakasalueen paikan ja/tai koon (null = ei muutosta). */
    public void moveResize(long xid, Integer x, Integer y, Integer width, Integer height) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "xid", xid );
        if (x != null) m.put( "x", x );
        if (y != null) m.put( "y", y );
        if (width != null) m.put( "width", width );
        if (height != null) m.put( "height", height );
        send( "wm_move_resize", m );
    }

    /** {@code normal}, {@code maximized} tai {@code minimized}. */
    public void setState(long xid, String state) { send( "wm_state", Map.of( "xid", xid, "state", state ) ); }

    public void activate(long xid) { send( "wm_activate", Map.of( "xid", xid ) ); }

    /** Pyytää ohjelmaa sulkemaan ikkunan (se voi kysyä tallennusta); poistuminen tulee tapahtumana. */
    public void close(long xid) { send( "wm_close", Map.of( "xid", xid ) ); }

    private void send(String action, Map<String, Object> fields) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", action );
        if (fields != null) m.putAll( fields );
        host.send( m );
    }

    // --- isännän viestit ---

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
