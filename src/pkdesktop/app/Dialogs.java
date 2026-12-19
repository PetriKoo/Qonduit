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
 * Moduulin omat valinta- ja kysymysikkunat QML:nä (spec/qml/dialog.qml): ilmoitus, kysymys ja tekstikysely. Ne ovat tavallisia ikkunoita
 * (keskitetty työpöydälle), eivät isännän valintaikkunoita, joten ulkoasu tulee teemasta ja tiedostosta dialog.qml. Ikkunan sulkeminen
 * reunuksesta on peruutus. Ikkunat eivät ole modaalisia: ne pysyvät auki, kunnes ne vastataan tai suljetaan.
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
     * Näyttää ilmoituksen tai kysymyksen. {@code kind}: info, question, warning tai error; {@code buttons}: painikkeiden tunnukset (ok, yes, no, cancel),
     * ensimmäinen on oletus (Enter). Tulos on painikkeen tunnus; ikkunan sulkeminen on peruutus ({@code cancel}, muuten {@code no}, muuten ensimmäinen).
     */
    void message(String title, String text, String kind, List<String> buttons, Consumer<String> result) {
        show( title, text, kind, buttons, false, "", (button, value) -> result.accept( button ) );
    }

    /** Tekstikysely: tulos on kirjoitettu teksti tai {@code null}, jos käyttäjä perui. */
    void prompt(String title, String text, String initial, Consumer<String> result) {
        show( title, text, "question", List.of( "ok", "cancel" ), true, initial, (button, value) -> result.accept( button.equals( "ok" ) ? value : null ) );
    }

    /** Sulkee kaikki avoimet ikkunat vastaamatta (esim. uloskirjautuessa). */
    void closeAll() {
        for (HostWindow w : new ArrayList<>( open.values() )) w.close();
        open.clear();
    }

    private static String qml() {
        try (InputStream in = SpecFiles.open( "qml/dialog.qml" )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/dialog.qml puuttuu: " + ex.getMessage(), ex );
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
        // Koko arvio: leveys pitkien rivien mukaan, korkeus rivimäärän mukaan (pitkä raportti vierittyy)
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
        w.onQmlError( "ui", msg -> System.err.println( "QML-virhe (ikkuna): " + msg ) );
        w.onClose( () -> {   // reunuksen sulkupainike = peruutus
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
