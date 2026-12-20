package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;
import qonduit.client.HostWindow;
import qonduit.client.Ui;

/**
 * The module's own dialogs and prompts as QML (spec/qml/dialog.qml): a notice, a question and a text prompt. They are ordinary windows
 * (centered on the desktop), not the host's dialogs, so the look comes from the theme and the file dialog.qml. Closing the window
 * from the border is a cancel. The windows are not modal: they stay open until they are answered or closed.
 *
 * @author petri
 */
final class Dialogs {

    private final HostClient host;
    private final ScreenSettings texts;
    private final Map<String, HostWindow> open = new HashMap<>();
    private int counter;

    Dialogs(HostClient host, ScreenSettings texts) {
        this.host = host;
        this.texts = texts;
    }

    /**
     * Shows a notice or a question. {@code kind}: info, question, warning or error; {@code buttons}: the buttons' ids (ok, yes, no, cancel),
     * the first is the default (Enter). The result is the button's id; closing the window is a cancel ({@code cancel}, otherwise {@code no}, otherwise the first).
     */
    void message(String title, String text, String kind, List<String> buttons, Consumer<String> result) {
        show( title, text, kind, buttons, false, "", (button, value) -> result.accept( button ) );
    }

    /** A text prompt: the result is the typed text, or {@code null} if the user cancelled. */
    void prompt(String title, String text, String initial, Consumer<String> result) {
        show( title, text, "question", List.of( "ok", "cancel" ), true, initial, (button, value) -> result.accept( button.equals( "ok" ) ? value : null ) );
    }

    /** Closes all open windows without answering (e.g. when logging out). */
    void closeAll() {
        for (HostWindow w : new ArrayList<>( open.values() )) w.close();
        open.clear();
    }

    private static String qml() {
        try (InputStream in = SpecFiles.open( "qml/dialog.qml" )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/dialog.qml is missing: " + ex.getMessage(), ex );
        }
    }

    private void show(String title, String text, String kind, List<String> buttons, boolean input, String initial, java.util.function.BiConsumer<String, String> done) {
        String cancelId = buttons.contains( "cancel" ) ? "cancel" : buttons.contains( "no" ) ? "no" : buttons.get( 0 );
        List<Map<String, Object>> buttonData = new ArrayList<>();
        for (String id : buttons) buttonData.add( Map.of( "id", id, "label", texts.text( "button." + id ) ) );
        Map<String, Object> data = new LinkedHashMap<>();
        data.put( "colors", QmlTheme.colors() );
        data.put( "kind", kind );
        data.put( "text", text );
        data.put( "input", input );
        data.put( "initial", initial );
        data.put( "buttons", buttonData );
        data.put( "defaultId", buttons.get( 0 ) );
        data.put( "cancelId", cancelId );
        // An estimate of the size: the width by the long rows, the height by the number of rows (a long report scrolls)
        int longest = 0, lines = 0;
        for (String line : text.split( "\n", -1 )) {
            longest = Math.max( longest, line.length() );
            lines += 1 + line.length() / 56;
        }
        int width = longest > 56 ? 560 : 440;
        int height = Math.max( 190, Math.min( 520, 140 + lines * 21 + (input ? 46 : 0) ) );
        String id = "dialog-" + (++counter);
        boolean[] answered = { false };
        HostWindow w = host.window( id, title ).size( width, height ).center( true ).add( Ui.qml( "ui", qml() ).data( data ) );
        w.onQmlEvent( "ui", (name, value) -> {
            if (!name.equals( "answer" ) || answered[0] || !(value instanceof Map<?, ?> m)) return;
            answered[0] = true;
            open.remove( id );
            w.close();
            done.accept( String.valueOf( m.get( "button" ) ), m.get( "value" ) == null ? "" : m.get( "value" ).toString() );
        } );
        w.onQmlError( "ui", msg -> System.err.println( "QML error (window): " + msg ) );
        w.onClose( () -> {   // the border's close button = cancel
            open.remove( id );
            if (!answered[0]) {
                answered[0] = true;
                done.accept( cancelId, "" );
            }
        } );
        open.put( id, w );
        w.show();
    }
}
