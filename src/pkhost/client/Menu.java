package pkhost.client;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Valikkojen rakennuspalikat (spec/host-protocol.md luku 10): Käynnistä-valikko, ikonien valikot ja työpöydän tyhjän
 * kohdan valikko. Isäntä piirtää valikon, moduuli päättää sisällön ja saa tapahtuman, kun kohta valitaan.
 *
 * <pre>{@code
 * host.ui().setStartMenu(List.of(
 *     Menu.header("Petri"), Menu.separator(),
 *     Menu.item("logout", "Kirjaudu ulos"), Menu.action("shutdown", "Sammuta")));
 * }</pre>
 *
 * @author petri
 */
public final class Menu {

    private Menu() { }

    /** Valittava kohta; valinnasta tulee tapahtuma tunnisteella {@code id}. */
    public static Map<String, Object> item(String id, String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "item" );
        m.put( "id", id );
        m.put( "label", label );
        return m;
    }

    /** Kohta, jonka isäntä suorittaa itse; tuettu toiminto: {@code shutdown} (sammutus varmistuksella). */
    public static Map<String, Object> action(String action, String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "item" );
        m.put( "action", action );
        m.put( "label", label );
        return m;
    }

    /** Ei-valittava otsikkorivi. */
    public static Map<String, Object> header(String label) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "header" );
        m.put( "label", label );
        return m;
    }

    public static Map<String, Object> separator() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "separator" );
        return m;
    }

    /** Alivalikko (ei tuettu tyhjän kohdan valikoissa). */
    public static Map<String, Object> submenu(String label, List<Map<String, Object>> items) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put( "type", "submenu" );
        m.put( "label", label );
        m.put( "items", new ArrayList<>( items ) );
        return m;
    }

    /** Kopio kohdasta kuvakkeella: {@code theme:<nimi>} (kuvaketeeman nimi, esim. {@code firefox}) tai {@code path:/polku/kuva.png}. */
    public static Map<String, Object> withIcon(Map<String, Object> entry, String icon) {
        Map<String, Object> m = new LinkedHashMap<>( entry );
        if (icon != null && !icon.isBlank()) m.put( "icon", icon );
        return m;
    }

    /** Kopio kohdasta, joka näkyy mutta on harmaana (ei valittavissa). */
    public static Map<String, Object> disabled(Map<String, Object> entry) {
        Map<String, Object> m = new LinkedHashMap<>( entry );
        m.put( "enabled", false );
        return m;
    }
}
