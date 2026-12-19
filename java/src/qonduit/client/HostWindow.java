package qonduit.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * Yksi isännän ikkuna. Rakenna komponentit, lisää tapahtumankäsittelijät ja kutsu {@link #show()}.
 * Käsittelijät ajetaan {@link HostClient#run()}-metodia suorittavassa säikeessä.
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

    /** Ikkuna avautuu työpöytäalueen keskelle porrastuksen sijaan (vain ikkunoille; esim. valintaikkunat). */
    public HostWindow center(boolean center) {
        this.center = center;
        return this;
    }

    // --- täysruudun näkymän asetukset (host.screen(...)) ---

    /** Taustana {@code wallpaper} (teeman taustakuva, oletus) tai väri (esim. {@code #000000}). */
    public HostWindow background(String background) { this.background = background; return this; }

    /** Häivytys sisään, pito ja häivytys ulos (ms). Pito &gt; 0: näkymä sulkeutuu itsestään. */
    public HostWindow fade(int in, int hold, int out) {
        this.fadeIn = in;
        this.hold = hold;
        this.fadeOut = out;
        return this;
    }

    /** Sulkeutuu käyttäjän klikkauksesta ({@code click}), näppäimestä ({@code key}) tai kummasta tahansa ({@code any}); oletus {@code none}. */
    public HostWindow dismiss(String mode) { this.dismiss = mode; return this; }

    /** Näkymän reunukset: vasen, ylä, oikea, ala (px). */
    public HostWindow margins(int left, int top, int right, int bottom) {
        this.margins = new int[] { left, top, right, bottom };
        return this;
    }

    public HostWindow spacing(int px) { this.spacing = px; return this; }

    /** Ajetaan, kun näkymä sulkeutuu itsestään tai käyttäjästä; parametri on syy ({@code dismissed} tai {@code timeout}). */
    public HostWindow onDismissed(java.util.function.Consumer<String> handler) {
        this.onDismissed = handler;
        return this;
    }

    /** Ikkunan päälayout: {@code vbox} (oletus) tai {@code hbox}. */
    public HostWindow layout(String layout) {
        this.layout = layout;
        return this;
    }

    public HostWindow add(Ui.Component component) {
        components.add( component.toMap() );
        return this;
    }

    // --- tapahtumat ---

    /** Käsittelijä tietyn tyyppiselle tapahtumalle tietystä komponentista. */
    public HostWindow on(String actionType, String targetId, Consumer<UserEvent> handler) {
        handlers.put( actionType + ":" + targetId, handler );
        return this;
    }

    public HostWindow onClick(String buttonId, Consumer<UserEvent> handler) { return on( "button_click", buttonId, handler ); }

    /** Enter tekstikentässä. */
    public HostWindow onSubmit(String inputId, Consumer<UserEvent> handler) { return on( "text_submitted", inputId, handler ); }

    public HostWindow onChange(String inputId, Consumer<UserEvent> handler) { return on( "text_changed", inputId, handler ); }

    public HostWindow onToggle(String checkboxId, Consumer<UserEvent> handler) { return on( "checkbox_toggled", checkboxId, handler ); }

    public HostWindow onSelect(String comboId, Consumer<UserEvent> handler) { return on( "selection_changed", comboId, handler ); }

    /** Taulukon rivi kaksoisklikattu tai Enter. */
    public HostWindow onRowActivated(String tableId, Consumer<UserEvent> handler) { return on( "table_row_activated", tableId, handler ); }

    public HostWindow onRowSelected(String tableId, Consumer<UserEvent> handler) { return on( "table_selection_changed", tableId, handler ); }

    /** Ajetaan, kun käyttäjä sulkee ikkunan. */
    public HostWindow onClose(Runnable handler) {
        this.onClose = handler;
        return this;
    }

    // --- komennot ---

    /** Luo ikkunan isäntään. */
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

    /** Asettaa komponentin ominaisuuden (text, checked, items, selected, enabled, visible, tooltip, focus...). */
    public void set(String targetId, String property, Object value) {
        host.send( command( "set_property" ).with( "target_id", targetId ).with( "property", property ).with( "value", value ).map );
    }

    // --- QML-komponentti (protokolla luku 13) ---

    /** QML-komponentin tapahtuma: {@code host.send(nimi, arvo)} QML:ssä. Arvo on JSON-arvo (Map, List, merkkijono, luku, totuusarvo tai null). */
    public HostWindow onQmlEvent(String qmlId, BiConsumer<String, Object> handler) {
        return on( "qml_event", qmlId, e -> handler.accept( String.valueOf( e.raw().get( "name" ) ), e.value() ) );
    }

    /** QML:n ajonaikainen virhe (varoitus tai poikkeus), enintään 20 kertaa komponenttia kohden. */
    public HostWindow onQmlError(String qmlId, Consumer<String> handler) {
        return on( "qml_error", qmlId, e -> handler.accept( String.valueOf( e.raw().get( "message" ) ) ) );
    }

    /** Päivittää QML:n {@code host.data}-arvoja: annetut avaimet muuttuvat, muut säilyvät, null poistaa avaimen. Sitomukset päivittyvät. */
    public void setQmlData(String qmlId, Map<String, Object> data) { set( qmlId, "data", data ); }

    /** Asettaa yhden {@code host.data}-arvon. */
    public void setQmlData(String qmlId, String key, Object value) { set( qmlId, "data." + key, value ); }

    /** Korvaa QML-komponentin lähdekoodin (virhe jättää vanhan ennalleen; isäntä vastaa virheellä {@code bad_qml}). */
    public void setQml(String qmlId, String source) { set( qmlId, "source", source ); }

    public void setText(String targetId, String text) { set( targetId, "text", text ); }

    public void setEnabled(String targetId, boolean enabled) { set( targetId, "enabled", enabled ); }

    public void focus(String targetId) { set( targetId, "focus", true ); }

    /** Vaihtaa pienen taulukon sisällön. */
    public void setTable(String tableId, List<String> columns, List<? extends List<?>> rows) {
        host.send( command( "set_table" ).with( "target_id", tableId ).with( "data_source", Ui.inlineSource( columns, rows ) ).map );
    }

    /** Vaihtaa suuren taulukon SQLite-lähteeksi (tiedosto isännän välimuistikansiossa). */
    public void setSqliteTable(String tableId, String file, String query) {
        host.send( command( "set_table" ).with( "target_id", tableId ).with( "data_source", Ui.sqliteSource( file, query ) ).map );
    }

    /** Ajaa SQLite-taulukon kyselyn uudelleen. */
    public void refreshTable(String tableId) {
        host.send( command( "refresh_table" ).with( "target_id", tableId ).map );
    }

    /** Sulkee ikkunan. */
    public void close() {
        if (shown) host.send( command( "close_window" ).map );
        shown = false;
        host.unregister( this );
    }

    // --- sisäinen ---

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
