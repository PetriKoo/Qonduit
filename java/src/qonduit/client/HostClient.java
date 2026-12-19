package qonduit.client;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.StandardProtocolFamily;
import java.net.UnixDomainSocketAddress;
import java.nio.channels.Channels;
import java.nio.channels.SocketChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Consumer;

/**
 * Yhteys Qonduit-työpöytäisäntään (protocol.md). Esimerkki:
 *
 * <pre>{@code
 * try (HostClient host = HostClient.connect("varasto")) {
 *     HostWindow w = host.window("main", "Varasto").size(600, 400)
 *         .add(Ui.button("go", "Hae"));
 *     w.onClick("go", e -> System.out.println("painettu"));
 *     w.show();
 *     host.run();   // odottaa tapahtumia, kunnes yhteys päättyy
 * }
 * }</pre>
 *
 * @author petri
 */
public final class HostClient implements AutoCloseable {

    public static final String PROTOCOL_VERSION = "2.14";

    private final SocketChannel channel;
    private final BufferedReader in;
    private final OutputStream out;
    private final Map<String, HostWindow> windows = new ConcurrentHashMap<>();
    private final Map<String, Consumer<String>> messageBoxes = new ConcurrentHashMap<>();
    private final Map<String, Consumer<String>> prompts = new ConcurrentHashMap<>();
    private final Map<String, List<Consumer<Map<String, Object>>>> listeners = new ConcurrentHashMap<>();
    private final DesktopApi desktop = new DesktopApi( this );
    private final HostUi ui = new HostUi( this );
    private final HostWm wm = new HostWm( this );
    private String cacheDir = "";
    private int nextMessage = 1;
    private volatile boolean stopped;
    private Consumer<String> errorHandler = msg -> System.err.println( "Qonduit-virhe: " + msg );

    private HostClient(SocketChannel channel) {
        this.channel = channel;
        this.in = new BufferedReader( new InputStreamReader( Channels.newInputStream( channel ), StandardCharsets.UTF_8 ) );
        this.out = Channels.newOutputStream( channel );
    }

    /** Socketin oletuspolku: ympäristömuuttuja QONDUIT_SOCKET, muuten käyttäjän runtime-kansio. */
    public static Path defaultSocket() {
        String env = System.getenv( "QONDUIT_SOCKET" );
        if (env != null && !env.isBlank()) return Path.of( env );
        String runtime = System.getenv( "XDG_RUNTIME_DIR" );
        if (runtime == null || runtime.isBlank()) runtime = "/tmp/runtime-" + System.getProperty( "user.name" );
        return Path.of( runtime, "qonduit", "qonduit.sock" );
    }

    public static HostClient connect(String app) throws IOException {
        return connect( defaultSocket(), app );
    }

    /** Yhteys ei onnistunut (isäntä ei ole käynnissä tai ei vielä kuuntele). Kättelyvirheet ovat tavallisia IOException-virheitä. */
    public static final class HostUnavailableException extends IOException {
        HostUnavailableException(String message, Throwable cause) { super( message, cause ); }
    }

    /**
     * Yhdistää ja yrittää uudelleen enintään {@code timeoutMillis} millisekuntia, jos isäntä ei vielä kuuntele
     * (esimerkiksi kun moduuli ja isäntä käynnistetään yhtä aikaa).
     */
    public static HostClient connectWithRetry(String app, long timeoutMillis) throws IOException {
        long end = System.currentTimeMillis() + timeoutMillis;
        while (true) {
            try {
                return connect( app );
            } catch (HostUnavailableException ex) {
                if (System.currentTimeMillis() >= end) throw ex;
                try {
                    Thread.sleep( 200 );
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    throw ex;
                }
            }
        }
    }

    public static HostClient connect(Path socket, String app) throws IOException {
        SocketChannel ch = SocketChannel.open( StandardProtocolFamily.UNIX );
        try {
            ch.connect( UnixDomainSocketAddress.of( socket ) );
        } catch (IOException ex) {
            ch.close();
            throw new HostUnavailableException( "Qonduitiin ei saatu yhteyttä (" + socket + "). Onko isäntä käynnissä? " + ex.getMessage(), ex );
        }
        HostClient client = new HostClient( ch );
        Map<String, Object> hello = new LinkedHashMap<>();
        hello.put( "action", "hello" );
        hello.put( "protocol_version", PROTOCOL_VERSION );
        hello.put( "app", app );
        hello.put( "title", app );
        client.send( hello );

        String line = client.in.readLine();
        if (line == null) throw new IOException( "Isäntä katkaisi yhteyden kättelyssä" );
        Map<String, Object> reply = Json.parseObject( line );
        if (!"welcome".equals( reply.get( "event" ) )) {
            client.close();
            throw new IOException( "Kättely epäonnistui: " + reply.get( "message" ) );
        }
        client.cacheDir = String.valueOf( reply.get( "cache_dir" ) );
        return client;
    }

    /** Kansio, johon suuret SQLite-taulukkotiedostot kirjoitetaan (protokolla luku 5). */
    public String cacheDir() { return cacheDir; }

    /** Isännän oliotyöpöytä (ikonit, säiliöt, raahaus ja pudotus). */
    public DesktopApi desktop() { return desktop; }

    /** Isännän ulkoasu ja tekstit (teema ja kielipaketti). */
    public HostUi ui() { return ui; }

    /** Isännän X11-ikkunanhallinta: muiden ohjelmien ikkunat, säännöt ja komennot (protokolla luku 12). */
    public HostWm wm() { return wm; }

    /** Kysyy käyttäjältä tekstin; {@code onResult} saa vastauksen tai null, jos käyttäjä perui. */
    public void prompt(String title, String text, String defaultValue, Consumer<String> onResult) {
        String id = "p" + nextMessage++;
        prompts.put( id, onResult );
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "prompt" );
        m.put( "prompt_id", id );
        m.put( "title", title );
        m.put( "text", text );
        m.put( "default", defaultValue == null ? "" : defaultValue );
        send( m );
    }

    /** Uusi ikkuna; luodaan isäntään vasta kutsulla {@link HostWindow#show()}. */
    public HostWindow window(String id, String title) {
        return new HostWindow( this, id, title, false );
    }

    /**
     * Täysruudun näkymä (kirjautuminen, tervetuloruutu, lukitus...): peittää koko kuoren ja sisältö rakennetaan samoilla
     * komponenteilla kuin ikkunan. Käytä {@link HostWindow#background}, {@link HostWindow#fade}, {@link HostWindow#dismiss}.
     * Luodaan isäntään vasta kutsulla {@link HostWindow#show()}.
     */
    public HostWindow screen(String id) {
        return new HostWindow( this, id, id, true );
    }

    /** Pyytää sammuttamaan työpöydän: {@code confirm} = näytä varmistus (kuten Käynnistä-valikon Sammuta), muuten heti. */
    public void requestShutdown(boolean confirm) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "request_shutdown" );
        m.put( "confirm", confirm );
        send( m );
    }

    /**
     * Kuuntelee mitä tahansa isännän tapahtumaa nimellä ({@code event}-kenttä), esim. {@code shell_qml_event} tai uudemman isännän
     * tapahtuma, jolle kirjastossa ei ole omaa metodia. Käsittelijä saa koko viestin, ja se ajetaan ennen kirjaston omaa käsittelyä
     * {@link #run()}-säikeessä. Samalle tapahtumalle voi olla useita kuuntelijoita.
     */
    public void on(String event, Consumer<Map<String, Object>> handler) {
        listeners.computeIfAbsent( event, k -> new CopyOnWriteArrayList<>() ).add( handler );
    }

    /** Virheilmoitukset isännältä (oletus: stderr). */
    public void onError(Consumer<String> handler) { this.errorHandler = handler; }

    /** Viestiruutu; {@code onResult} saa painetun napin (ok, cancel, yes, no). */
    public void messageBox(String title, String text, String kind, List<String> buttons, Consumer<String> onResult) {
        String id = "m" + nextMessage++;
        messageBoxes.put( id, onResult );
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "message_box" );
        m.put( "message_id", id );
        m.put( "title", title );
        m.put( "text", text );
        m.put( "kind", kind );
        m.put( "buttons", buttons );
        send( m );
    }

    /** Lähettää komennon (yksi JSON-rivi). Turvallinen kutsua mistä säikeestä tahansa. */
    public void send(Map<String, Object> message) {
        byte[] bytes = ( Json.write( message ) + "\n" ).getBytes( StandardCharsets.UTF_8 );
        try {
            synchronized (out) {
                out.write( bytes );
                out.flush();
            }
        } catch (IOException ex) {
            throw new IllegalStateException( "Yhteys isäntään katkesi", ex );
        }
    }

    /**
     * Käsittelee tapahtumia, kunnes yhteys päättyy, isäntä sulkeutuu tai {@link #stop()} kutsutaan.
     * Käsittelijät ajetaan tässä säikeessä.
     */
    public void run() throws IOException {
        try {
            String line;
            while (( line = in.readLine() ) != null) {
                if (line.isBlank()) continue;
                Map<String, Object> m = Json.parseObject( line );
                String event = String.valueOf( m.get( "event" ) );
                List<Consumer<Map<String, Object>>> own = listeners.get( event );
                if (own != null) for (Consumer<Map<String, Object>> l : own) l.accept( m );
                switch (event) {
                    case "user_action" -> {
                        HostWindow w = windows.get( String.valueOf( m.get( "window_id" ) ) );
                        if (w != null) w.dispatch( toEvent( m ) );
                    }
                    case "window_closed" -> {
                        HostWindow w = windows.get( String.valueOf( m.get( "window_id" ) ) );
                        if (w != null) w.closedByUser( String.valueOf( m.getOrDefault( "reason", "user" ) ) );
                    }
                    case "message_box_result" -> {
                        Consumer<String> c = messageBoxes.remove( String.valueOf( m.get( "message_id" ) ) );
                        if (c != null) c.accept( String.valueOf( m.get( "button" ) ) );
                    }
                    case "prompt_result" -> {
                        Consumer<String> c = prompts.remove( String.valueOf( m.get( "prompt_id" ) ) );
                        Object v = m.get( "value" );
                        if (c != null) c.accept( v == null ? null : v.toString() );
                    }
                    case "error" -> {
                        if ("no_wm".equals( m.get( "code" ) )) wm.markUnavailable();   // ei virhe: ikkunanhallinta ei vain ole käytössä
                        else errorHandler.accept( m.get( "code" ) + ": " + m.get( "message" ) );
                    }
                    case "shutdown" -> { return; }
                    default -> { if (!desktop.dispatch( event, m ) && !ui.dispatch( event, m ) && !wm.dispatch( event, m )) { /* tuntemattomat tapahtumat ohitetaan (protokolla luku 1) */ } }
                }
            }
        } catch (IOException ex) {
            if (!stopped) throw ex;   // tarkoituksella suljettu yhteys on tavallinen lopetus, ei virhe
        }
    }

    /** Lopettaa moduulin siististi: sulkee yhteyden, jolloin {@link #run()} palaa. Turvallinen kutsua käsittelijästä. */
    public void stop() {
        stopped = true;
        try {
            channel.close();
        } catch (IOException ignored) { }
    }

    @SuppressWarnings("unchecked")
    private static UserEvent toEvent(Map<String, Object> m) {
        Object fs = m.get( "form_state" );
        return new UserEvent( String.valueOf( m.get( "window_id" ) ), String.valueOf( m.get( "target_id" ) ),
                String.valueOf( m.get( "action_type" ) ), fs instanceof Map ? (Map<String, Object>) fs : Map.of(), m );
    }

    void register(HostWindow w) { windows.put( w.id(), w ); }

    void unregister(HostWindow w) { windows.remove( w.id() ); }

    @Override
    public void close() throws IOException {
        stopped = true;
        channel.close();
    }
}
