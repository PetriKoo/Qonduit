package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * Kirjautumis- ja tervetuloruutu täysruudun näkyminä: ulkoasu on QML:ää (spec/qml/login.qml ja welcome.qml), logiikka tässä luokassa.
 * Moduuli antaa QML:lle tekstit, värit ja tilan ({@code host.data}) ja saa tapahtumat ({@code submit}, {@code toggle}, {@code shutdown});
 * isäntä ei tiedä kirjautumisesta mitään (protokolla luvut 8 ja 13). Tunnukset tarkistaa {@link Handler}.
 *
 * @author petri
 */
final class LoginUi {

    /** Kirjautumisen ratkaisija: palauttaa virheilmoituksen tai null, jos onnistui. */
    interface Handler {
        /** @param create true = luo käyttäjä; salasanat ovat tyhjennettäviä taulukoita */
        String attempt(boolean create, String username, char[] password, char[] confirm);
    }

    private static final String SCREEN = "login";
    private static final String TRANSPARENT = "#00000000";

    private final HostClient host;
    private final ScreenSettings texts;
    private final ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor( r -> {
        Thread t = new Thread( r, "login-retry" );
        t.setDaemon( true );
        return t;
    } );
    private HostWindow window;
    private HostWindow welcomeWindow;
    private HostWindow covered;   // kirjautumisruutu, joka suljetaan, kun tervetuloruutu peittää sen
    private boolean createMode;
    private boolean firstRun;
    private String lastUser;
    private Handler handler;
    private int modeNonce;
    private int passwordNonce;

    LoginUi(HostClient host, ScreenSettings texts) {
        this.host = host;
        this.texts = texts;
    }

    /** Näyttää kirjautumisruudun; {@code firstRun} = ei vielä käyttäjiä (suoraan luontitilaan). */
    void show(boolean firstRun, String lastUser, Handler handler) {
        closeCovered();
        close();
        this.firstRun = firstRun;
        this.lastUser = lastUser;
        this.handler = handler;
        this.createMode = firstRun;
        build();
    }

    private synchronized void closeCovered() {
        if (covered != null) {
            HostWindow c = covered;
            covered = null;
            c.close();
        }
    }

    void close() {
        if (window != null) {
            HostWindow w = window;
            window = null;
            w.close();
        }
    }

    // --- QML:n tiedot ---

    /** QML-tiedosto spec/qml-kansiosta. */
    private static String qml(String name) {
        try (InputStream in = SpecFiles.open( "qml/" + name )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/" + name + " puuttuu: " + ex.getMessage(), ex );
        }
    }

    /** Tilan mukaiset tekstit ja valinnat (otsikko, painike, linkki, vahvistuskenttä); vaihtuvat kirjautumisen ja luonnin välillä. */
    private Map<String, Object> modeData() {
        String mode = firstRun ? "_first" : createMode ? "_create" : "";
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "title", texts.text( "login.title" + mode ) );
        m.put( "subtitle", texts.text( "login.subtitle" + mode ) );
        m.put( "submit", texts.text( createMode ? "login.submit_create" : "login.submit" ) );
        m.put( "link", texts.text( createMode ? "login.link_back" : "login.link_create" ) );
        m.put( "showConfirm", createMode );
        m.put( "showLink", !firstRun );
        m.put( "username", createMode || lastUser == null ? "" : lastUser );
        m.put( "focusPassword", !createMode && lastUser != null );
        m.put( "modeNonce", ++modeNonce );
        m.put( "error", "" );
        m.put( "busy", false );
        return m;
    }

    private void build() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "colors", QmlTheme.colors() );
        data.put( "cardRadius", QmlTheme.metric( "card_radius", 28 ) );
        data.put( "controlRadius", QmlTheme.metric( "control_radius", 14 ) );
        data.put( "clockBigSize", QmlTheme.metric( "clock_big_size", 84 ) );
        data.put( "locale", texts.text( "login.locale" ).equals( "login.locale" ) ? "fi" : texts.text( "login.locale" ) );
        data.put( "timeFormat", texts.text( "login.clock_time_format" ) );
        data.put( "dateFormat", texts.text( "login.clock_date_format" ) );
        data.put( "usernamePlaceholder", texts.text( "login.username" ) );
        data.put( "passwordPlaceholder", texts.text( "login.password" ) );
        data.put( "confirmPlaceholder", texts.text( "login.confirm" ) );
        data.put( "shutdown", texts.text( "login.shutdown" ) );
        data.put( "passwordNonce", passwordNonce );
        data.putAll( modeData() );

        HostWindow w = host.screen( SCREEN ).add( Ui.qml( "ui", qml( "login.qml" ) ).data( data ).background( TRANSPARENT ).autofocus( true ) );
        w.onQmlEvent( "ui", (name, value) -> {
            switch (name) {
                case "submit" -> submit( w, value instanceof Map<?, ?> m ? m : Map.of() );
                case "toggle" -> {
                    createMode = !createMode;
                    w.setQmlData( "ui", modeData() );
                }
                case "shutdown" -> host.requestShutdown( true );
                default -> { }
            }
        } );
        w.onQmlError( "ui", msg -> System.err.println( "QML-virhe (kirjautuminen): " + msg ) );
        window = w;
        w.show();
    }

    private static String str(Map<?, ?> m, String key) {
        Object v = m.get( key );
        return v == null ? "" : v.toString();
    }

    private void submit(HostWindow w, Map<?, ?> input) {
        if (window != w) return;
        String username = str( input, "username" ).trim();
        char[] password = str( input, "password" ).toCharArray();
        char[] confirm = str( input, "confirm" ).toCharArray();
        w.setQmlData( "ui", "error", "" );   // vanha virhe pois heti
        String error;
        try {
            if (createMode && !Arrays.equals( password, confirm )) error = texts.text( "login.mismatch" );
            else error = handler.attempt( createMode, username, password, confirm );
        } catch (RuntimeException ex) {
            error = String.valueOf( ex.getMessage() );
        } finally {
            Arrays.fill( password, '\0' );
            Arrays.fill( confirm, '\0' );
        }
        if (error == null) return;   // onnistui: kutsuja sulkee ruudun
        int delay = texts.number( "login.retry_delay" );
        Map<String, Object> failed = new LinkedHashMap<>();
        failed.put( "error", error );
        failed.put( "passwordNonce", ++passwordNonce );
        if (delay > 0) failed.put( "busy", true );   // tauko väärän salasanan jälkeen hidastaa arvailua
        w.setQmlData( "ui", failed );
        if (delay > 0) timer.schedule( () -> { if (window == w) w.setQmlData( "ui", "busy", false ); }, delay, TimeUnit.MILLISECONDS );
    }

    /**
     * Tervetuloruutu: logo ja tervehdys, häviää itsestään tai klikkauksesta; {@code done} ajetaan sen jälkeen.
     * Kirjautumisruutu jää alle ja suljetaan vasta, kun tervetuloruutu on häivytetty täysin peittäväksi, jotta työpöytä
     * (jonka sisältö ladataan sillä aikaa) ei vilahda näkyviin.
     */
    void welcome(String user, Runnable done) {
        closeCovered();
        HostWindow underneath = window;
        window = null;
        covered = underneath;
        if (welcomeWindow != null) welcomeWindow.close();   // edellinen tervetuloruutu ehti vielä näkyä
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "colors", QmlTheme.colors() );
        data.put( "greeting", texts.text( "welcome.greeting", "user", user ) );
        data.put( "logoPercent", texts.number( "welcome.logo_width_percent" ) );
        data.put( "logo", logoDataUrl() );
        HostWindow w = host.screen( "welcome" )
                .fade( texts.number( "welcome.fade_in" ), texts.number( "welcome.hold" ), texts.number( "welcome.fade_out" ) )
                .dismiss( "any" )
                .add( Ui.qml( "ui", qml( "welcome.qml" ) ).data( data ).background( TRANSPARENT ) );
        w.onQmlError( "ui", msg -> System.err.println( "QML-virhe (tervetuloruutu): " + msg ) );
        w.onDismissed( reason -> {
            if (welcomeWindow == w) welcomeWindow = null;
            if (done != null) done.run();
        } );
        welcomeWindow = w;
        w.show();
        if (underneath != null) {
            timer.schedule( () -> { synchronized (this) { if (covered == underneath) closeCovered(); } },
                    texts.number( "welcome.fade_in" ) + 150L, TimeUnit.MILLISECONDS );
        }
    }

    /** Logo data-osoitteena: QML:n hiekkalaatikko ei lue tiedostoja, joten kuva kulkee datana. */
    private String logoDataUrl() {
        try (InputStream in = SpecFiles.open( texts.text( "welcome.logo" ) )) {
            return "data:image/png;base64," + Base64.getEncoder().encodeToString( in.readAllBytes() );
        } catch (IOException ex) {
            System.err.println( "Logoa ei voitu lukea: " + ex.getMessage() );
            return "";
        }
    }
}
