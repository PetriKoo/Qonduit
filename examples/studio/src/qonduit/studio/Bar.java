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
    private final Activities activities;
    private final Runnable openPalette;

    Bar(HostClient host, Activities activities, Runnable openPalette) {
        this.host = host;
        this.activities = activities;
        this.openPalette = openPalette;
    }

    void start() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "bar", Look.bar( activities.current() ) );
        data.put( "locale", "en" );                    // the language of day and month names
        data.put( "timeFormat", "HH:mm" );             // Qt date/time format strings
        data.put( "dateFormat", "ddd d MMM" );
        data.put( "activities", activities.forBar() );
        host.ui().setShellQml( "taskbar", resource( "bar.qml" ), data );     // "taskbar" is the host's name for the panel
        host.on( "shell_qml_event", m -> onEvent( String.valueOf( m.get( "name" ) ), m.get( "value" ) ) );   // events the host does not handle itself arrive here
        host.onError( message -> System.err.println( "host: " + message ) );
        host.ui().onShellQmlError( (target, message) -> System.err.println( "QML error in " + target + ": " + message ) );   // QML mistakes are silent otherwise
    }

    /** Sends the current activities to the QML (data is merged: nothing else changes). */
    void push() {
        host.ui().setShellQml( "taskbar", null, Map.of( "activities", activities.forBar(), "bar", Look.bar( activities.current() ) ) );
    }

    @SuppressWarnings("unchecked")
    private void onEvent(String name, Object value) {
        Map<String, Object> v = value instanceof Map ? (Map<String, Object>) value : Map.of();
        int index = v.get( "index" ) instanceof Number n ? n.intValue() : -1;
        switch (name) {
            case "activity" -> activities.switchTo( index );
            case "addActivity" -> host.prompt( "New activity", "Name:", "", activities::add );              // the host draws the question, the answer comes back here
            case "renameActivity" -> {
                if (index >= 0 && index < activities.count()) host.prompt( "Rename activity", "New name:", activities.name( index ), answer -> activities.rename( index, answer ) );
            }
            case "removeActivity" -> {
                if (!activities.removeLast()) System.err.println( "the last activity can only be removed when it has no windows" );
            }
            case "palette" -> openPalette.run();                                                            // the launcher button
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
