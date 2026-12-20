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
 * A connection to the Qonduit desktop host (protocol.md). Example:
 *
 * <pre>{@code
 * try (HostClient host = HostClient.connect("inventory")) {
 *     HostWindow w = host.window("main", "Inventory").size(600, 400)
 *         .add(Ui.button("go", "Search"));
 *     w.onClick("go", e -> System.out.println("pressed"));
 *     w.show();
 *     host.run();   // waits for events until the connection ends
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
    private Consumer<String> errorHandler = msg -> System.err.println( "Qonduit error: " + msg );

    private HostClient(SocketChannel channel) {
        this.channel = channel;
        this.in = new BufferedReader( new InputStreamReader( Channels.newInputStream( channel ), StandardCharsets.UTF_8 ) );
        this.out = Channels.newOutputStream( channel );
    }

    /** The default socket path: the environment variable QONDUIT_SOCKET, otherwise the user's runtime directory. */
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

    /** The connection failed (the host is not running or not listening yet). Handshake errors are ordinary IOExceptions. */
    public static final class HostUnavailableException extends IOException {
        HostUnavailableException(String message, Throwable cause) { super( message, cause ); }
    }

    /**
     * Connects, retrying for at most {@code timeoutMillis} milliseconds if the host is not listening yet
     * (for example when the module and the host are started at the same time).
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
            throw new HostUnavailableException( "Could not connect to Qonduit (" + socket + "). Is the host running? " + ex.getMessage(), ex );
        }
        HostClient client = new HostClient( ch );
        Map<String, Object> hello = new LinkedHashMap<>();
        hello.put( "action", "hello" );
        hello.put( "protocol_version", PROTOCOL_VERSION );
        hello.put( "app", app );
        hello.put( "title", app );
        client.send( hello );

        String line = client.in.readLine();
        if (line == null) throw new IOException( "The host closed the connection during the handshake" );
        Map<String, Object> reply = Json.parseObject( line );
        if (!"welcome".equals( reply.get( "event" ) )) {
            client.close();
            throw new IOException( "Handshake failed: " + reply.get( "message" ) );
        }
        client.cacheDir = String.valueOf( reply.get( "cache_dir" ) );
        return client;
    }

    /** The directory where large SQLite table files are written (protocol chapter 5). */
    public String cacheDir() { return cacheDir; }

    /** The host's object desktop (icons, containers, dragging and dropping). */
    public DesktopApi desktop() { return desktop; }

    /** The host's look and texts (theme and language pack). */
    public HostUi ui() { return ui; }

    /** The host's X11 window management: other programs' windows, rules and commands (protocol chapter 12). */
    public HostWm wm() { return wm; }

    /** Asks the user for a text; {@code onResult} gets the answer, or null if the user cancelled. */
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

    /** A new window; created in the host only by {@link HostWindow#show()}. */
    public HostWindow window(String id, String title) {
        return new HostWindow( this, id, title, false );
    }

    /**
     * A full-screen view (login, welcome screen, lock...): covers the whole shell, and its contents are built from the same
     * components as a window's. Use {@link HostWindow#background}, {@link HostWindow#fade}, {@link HostWindow#dismiss}.
     * Created in the host only by {@link HostWindow#show()}.
     */
    public HostWindow screen(String id) {
        return new HostWindow( this, id, id, true );
    }

    /** Asks to shut the desktop down: {@code confirm} = show a confirmation (like the start menu's Shut down), otherwise at once. */
    public void requestShutdown(boolean confirm) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "request_shutdown" );
        m.put( "confirm", confirm );
        send( m );
    }

    /**
     * Listens to any host event by name (the {@code event} field), e.g. {@code shell_qml_event} or an event of a newer host
     * that the library has no method for. The handler gets the whole message, and it runs before the library's own handling
     * in the {@link #run()} thread. One event can have several listeners.
     */
    public void on(String event, Consumer<Map<String, Object>> handler) {
        listeners.computeIfAbsent( event, k -> new CopyOnWriteArrayList<>() ).add( handler );
    }

    /** Error messages from the host (default: stderr). */
    public void onError(Consumer<String> handler) { this.errorHandler = handler; }

    /** A message box; {@code onResult} gets the pressed button (ok, cancel, yes, no). */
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

    /** Sends a command (one JSON line). Safe to call from any thread. */
    public void send(Map<String, Object> message) {
        byte[] bytes = ( Json.write( message ) + "\n" ).getBytes( StandardCharsets.UTF_8 );
        try {
            synchronized (out) {
                out.write( bytes );
                out.flush();
            }
        } catch (IOException ex) {
            throw new IllegalStateException( "The connection to the host was lost", ex );
        }
    }

    /**
     * Handles events until the connection ends, the host closes or {@link #stop()} is called.
     * The handlers run in this thread.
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
                        if ("no_wm".equals( m.get( "code" ) )) wm.markUnavailable();   // not an error: window management is just not in use
                        else errorHandler.accept( m.get( "code" ) + ": " + m.get( "message" ) );
                    }
                    case "shutdown" -> { return; }
                    default -> { if (!desktop.dispatch( event, m ) && !ui.dispatch( event, m ) && !wm.dispatch( event, m )) { /* unknown events are ignored (protocol chapter 1) */ } }
                }
            }
        } catch (IOException ex) {
            if (!stopped) throw ex;   // a connection closed on purpose is a normal end, not an error
        }
    }

    /** Ends the module cleanly: closes the connection, and then {@link #run()} returns. Safe to call from a handler. */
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
