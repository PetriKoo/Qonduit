package qonduit.client;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * The host's look and texts (protocol.md chapter 9): colors, sizes, timings, font, wallpaper and all the host's
 * user interface texts can be set by the module. The settings are layers: when the module ends, its changes are
 * undone. Partial updates accumulate.
 *
 * <pre>{@code
 * host.ui().setTheme(Map.of("colors", Map.of("accent", "#E11D48")));
 * host.ui().setStrings(Map.of("taskbar.start", "Start"));
 * }</pre>
 *
 * @author petri
 */
public final class HostUi {

    private final HostClient host;
    private Consumer<String> onMenuAction = id -> { };
    private java.util.function.BiConsumer<String, String> onShellQmlError = (target, message) -> System.err.println( "QML error (" + target + "): " + message );

    HostUi(HostClient host) {
        this.host = host;
    }

    /**
     * Sets a part of the theme or the whole theme: {@code colors}, {@code metrics}, {@code timing}, {@code font},
     * {@code wallpaper}, {@code flags}. An invalid value rejects the whole message (the host answers with an error), unknown
     * keys are ignored.
     */
    public void setTheme(Map<String, Object> theme) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_theme" );
        m.put( "theme", theme );
        host.send( m );
    }

    /**
     * Sets the module's part of the start menu (replaces the earlier one). The parts of several modules show one after
     * another with a separator; an empty list removes the part. Build the items with {@link Menu}. A choice comes as an
     * {@link #onMenuAction} event.
     */
    public void setStartMenu(List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_start_menu" );
        m.put( "items", items );
        host.send( m );
    }

    /**
     * The QML look of a shell part such as the taskbar ({@code taskbar}) or the start menu ({@code startmenu}) (protocol 13.6).
     * {@code source} and {@code data} are optional ({@code null} = no change); data merges with the earlier data. The host
     * returns to its own default when the module disconnects.
     */
    public void setShellQml(String target, String source, Map<String, Object> data) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_shell_qml" );
        m.put( "target", target );
        if (source != null) m.put( "source", source );
        if (data != null) m.put( "data", data );
        host.send( m );
    }

    /** A start menu item was chosen (the item's {@code id}). */
    public void onMenuAction(Consumer<String> handler) { this.onMenuAction = handler; }

    /**
     * An error in the QML of the host's own views ({@code shell_qml_error}): the target ({@code taskbar}, {@code iconpane}, …)
     * and the message. Sent to the module whose QML is in effect; by default the error is printed to stderr.
     */
    public void onShellQmlError(java.util.function.BiConsumer<String, String> handler) { this.onShellQmlError = handler; }

    boolean dispatch(String event, Map<String, Object> m) {
        if (event.equals( "shell_qml_error" )) {
            onShellQmlError.accept( String.valueOf( m.get( "target" ) ), String.valueOf( m.get( "message" ) ) );
            return true;
        }
        if (!event.equals( "menu_action" )) return false;
        onMenuAction.accept( String.valueOf( m.get( "id" ) ) );
        return true;
    }

    /** Sets the host's texts (key → text; {@code {name}} placeholders are replaced at run time). */
    public void setStrings(Map<String, String> strings) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_strings" );
        m.put( "strings", strings );
        host.send( m );
    }
}
