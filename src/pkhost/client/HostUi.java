package pkhost.client;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * Isännän ulkoasu ja tekstit (spec/host-protocol.md luku 9): värit, mitat, ajat, fontti, taustakuva ja kaikki isännän
 * käyttöliittymätekstit ovat moduulin määrättävissä. Asetukset ovat kerroksia: kun moduuli päättyy, sen muutokset
 * perutaan. Osittaiset päivitykset kertyvät.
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
    private java.util.function.BiConsumer<String, String> onShellQmlError = (target, message) -> System.err.println( "QML-virhe (" + target + "): " + message );

    HostUi(HostClient host) {
        this.host = host;
    }

    /**
     * Asettaa teeman osan tai koko teeman: {@code colors}, {@code metrics}, {@code timing}, {@code font},
     * {@code wallpaper}, {@code flags}. Virheellinen arvo hylkää koko viestin (isäntä vastaa virheellä), tuntemattomat
     * avaimet ohitetaan.
     */
    public void setTheme(Map<String, Object> theme) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_theme" );
        m.put( "theme", theme );
        host.send( m );
    }

    /**
     * Asettaa moduulin osan Käynnistä-valikosta (korvaa aiemman). Useamman moduulin osat näkyvät peräkkäin erottimella;
     * tyhjä lista poistaa osan. Rakenna kohdat {@link Menu}-luokalla. Valinnasta tulee {@link #onMenuAction}-tapahtuma.
     */
    public void setStartMenu(List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_start_menu" );
        m.put( "items", items );
        host.send( m );
    }

    /**
     * Tehtäväpalkin ({@code taskbar}) tai Käynnistä-valikon ({@code startmenu}) QML-ulkoasu (protokolla 13.6). {@code source} ja {@code data} ovat valinnaisia
     * ({@code null} = ei muutosta); data yhdistyy aiempaan. Isäntä palaa omaan oletukseensa, kun moduuli katkaisee yhteyden.
     */
    public void setShellQml(String target, String source, Map<String, Object> data) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_shell_qml" );
        m.put( "target", target );
        if (source != null) m.put( "source", source );
        if (data != null) m.put( "data", data );
        host.send( m );
    }

    /** Käynnistä-valikon kohta valittu (kohdan {@code id}). */
    public void onMenuAction(Consumer<String> handler) { this.onMenuAction = handler; }

    /**
     * Isännän omien näkymien QML:n virhe ({@code shell_qml_error}): kohde ({@code taskbar}, {@code iconpane}, …) ja viesti. Lähetetään sille moduulille,
     * jonka QML on voimassa; oletuksena virhe tulostetaan virhevirtaan.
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

    /** Asettaa isännän tekstejä (avain → teksti; {@code {nimi}}-paikanvaraajat korvataan ajon aikana). */
    public void setStrings(Map<String, String> strings) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "action", "set_strings" );
        m.put( "strings", strings );
        host.send( m );
    }
}
