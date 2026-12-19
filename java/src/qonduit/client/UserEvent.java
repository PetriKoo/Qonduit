package qonduit.client;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Käyttäjän toiminta isännän ikkunassa (protokolla 3.4).
 *
 * @param windowId   ikkuna, jossa tapahtui
 * @param targetId   komponentti, jota käytettiin
 * @param actionType esim. {@code button_click}, {@code text_submitted}, {@code table_row_activated}
 * @param formState  kaikkien syöttökenttien arvot tapahtumahetkellä
 * @param raw        koko viesti sellaisenaan
 * @author petri
 */
public record UserEvent(String windowId, String targetId, String actionType, Map<String, Object> formState,
                        Map<String, Object> raw) {

    /** Syöttökentän (text_input, text_area, combo_box) arvo tai tyhjä merkkijono. */
    public String text(String id) {
        Object v = formState.get( id );
        return v == null ? "" : v.toString();
    }

    /** Valintaruudun tila. */
    public boolean bool(String id) { return Boolean.TRUE.equals( formState.get( id ) ); }

    /** Tapahtuman oma arvo (esim. text_submitted, checkbox_toggled, selection_changed). */
    public Object value() { return raw.get( "value" ); }

    /** Taulukon rivi: sarakkeen otsikko → arvo (tyhjä, jos tapahtuma ei koske taulukkoa). */
    public Map<String, String> row() {
        Map<String, String> row = new LinkedHashMap<>();
        if (raw.get( "row" ) instanceof Map<?, ?> m) m.forEach( (k, v) -> row.put( String.valueOf( k ), String.valueOf( v ) ) );
        return row;
    }

    public int rowIndex() {
        return raw.get( "row_index" ) instanceof Number n ? n.intValue() : -1;
    }
}
