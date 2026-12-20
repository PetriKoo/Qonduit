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
 * The login and welcome screens as full-screen views: the look is QML (spec/qml/login.qml and welcome.qml), the logic in this class.
 * The module gives the QML the texts, colors and state ({@code host.data}) and gets the events ({@code submit}, {@code toggle}, {@code shutdown});
 * the host knows nothing about logging in (protocol chapters 8 and 13). {@link Handler} checks the credentials.
 *
 * @author petri
 */
final class LoginUi {

    /** The login resolver: returns an error message, or null if it succeeded. */
    interface Handler {
        /** @param create true = create a user; the passwords are clearable arrays */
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
    private HostWindow covered;   // the login screen, which is closed when the welcome screen covers it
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

    /** Shows the login screen; {@code firstRun} = no users yet (straight to creation mode). */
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

    // --- the QML's data ---

    /** A QML file from the spec/qml folder. */
    private static String qml(String name) {
        try (InputStream in = SpecFiles.open( "qml/" + name )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/" + name + " is missing: " + ex.getMessage(), ex );
        }
    }

    /** The texts and choices by the state (title, button, link, confirmation field); they change between login and creation. */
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
        w.onQmlError( "ui", msg -> System.err.println( "QML error (login): " + msg ) );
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
        w.setQmlData( "ui", "error", "" );   // the old error away at once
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
        if (error == null) return;   // succeeded: the caller closes the screen
        int delay = texts.number( "login.retry_delay" );
        Map<String, Object> failed = new LinkedHashMap<>();
        failed.put( "error", error );
        failed.put( "passwordNonce", ++passwordNonce );
        if (delay > 0) failed.put( "busy", true );   // a pause after a wrong password slows down guessing
        w.setQmlData( "ui", failed );
        if (delay > 0) timer.schedule( () -> { if (window == w) w.setQmlData( "ui", "busy", false ); }, delay, TimeUnit.MILLISECONDS );
    }

    /**
     * The welcome screen: the logo and a greeting, disappears by itself or on a click; {@code done} is run after it.
     * The login screen stays below and is closed only when the welcome screen has faded to fully opaque, so the desktop
     * (whose contents are loaded meanwhile) does not flash into view.
     */
    void welcome(String user, Runnable done) {
        closeCovered();
        HostWindow underneath = window;
        window = null;
        covered = underneath;
        if (welcomeWindow != null) welcomeWindow.close();   // the previous welcome screen was still showing
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "colors", QmlTheme.colors() );
        data.put( "greeting", texts.text( "welcome.greeting", "user", user ) );
        data.put( "logoPercent", texts.number( "welcome.logo_width_percent" ) );
        data.put( "logo", logoDataUrl() );
        HostWindow w = host.screen( "welcome" )
                .fade( texts.number( "welcome.fade_in" ), texts.number( "welcome.hold" ), texts.number( "welcome.fade_out" ) )
                .dismiss( "any" )
                .add( Ui.qml( "ui", qml( "welcome.qml" ) ).data( data ).background( TRANSPARENT ) );
        w.onQmlError( "ui", msg -> System.err.println( "QML error (welcome screen): " + msg ) );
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

    /** The logo as a data address: QML's sandbox does not read files, so the image travels as data. */
    private String logoDataUrl() {
        try (InputStream in = SpecFiles.open( texts.text( "welcome.logo" ) )) {
            return "data:image/png;base64," + Base64.getEncoder().encodeToString( in.readAllBytes() );
        } catch (IOException ex) {
            System.err.println( "The logo could not be read: " + ex.getMessage() );
            return "";
        }
    }
}
