package qonduit.studio;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import qonduit.client.HostClient;

/**
 * The bar: Java sends the host a QML file (the look) and data (the facts); the QML sends events back.
 * The host knows nothing about what the bar contains. It only draws the QML, keeps the list of windows in its data and relays events.
 */
final class Bar {

    private final HostClient host;

    Bar(HostClient host) {
        this.host = host;
    }

    void start() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "bar", Look.bar() );
        data.put( "locale", "en" );                    // the language of day and month names
        data.put( "timeFormat", "HH:mm" );             // Qt date/time format strings
        data.put( "dateFormat", "ddd d MMM" );
        host.ui().setShellQml( "taskbar", resource( "bar.qml" ), data );     // "taskbar" is the host's name for the panel
        host.ui().onShellQmlEvent( this::onEvent );                          // events the host does not handle itself arrive here
        host.onError( message -> System.err.println( "host: " + message ) );
        host.ui().onShellQmlError( (target, message) -> System.err.println( "QML error in " + target + ": " + message ) );   // QML mistakes are silent otherwise
    }

    private void onEvent(String name, Object value) {
        switch (name) {
            case "palette" -> System.err.println( "palette requested (stage 4 opens it)" );
            default -> { }
        }
    }

    /** A file that is packed next to the classes (Ant copies everything that is not .java into the jar). */
    static String resource(String name) {
        try (InputStream in = Bar.class.getResourceAsStream( name )) {
            if (in == null) throw new IllegalStateException( "resource missing: " + name );
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( ex );
        }
    }
}
