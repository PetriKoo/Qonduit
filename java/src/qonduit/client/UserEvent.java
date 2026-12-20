package qonduit.client;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * A user action in a host window (protocol 3.4).
 *
 * @param windowId   the window where it happened
 * @param targetId   the component that was used
 * @param actionType e.g. {@code button_click}, {@code text_submitted}, {@code table_row_activated}
 * @param formState  the values of all input fields at the time of the event
 * @param raw        the whole message as it is
 * @author petri
 */
public record UserEvent(String windowId, String targetId, String actionType, Map<String, Object> formState,
                        Map<String, Object> raw) {

    /** The value of an input field (text_input, text_area, combo_box) or an empty string. */
    public String text(String id) {
        Object v = formState.get( id );
        return v == null ? "" : v.toString();
    }

    /** The state of a checkbox. */
    public boolean bool(String id) { return Boolean.TRUE.equals( formState.get( id ) ); }

    /** The event's own value (e.g. text_submitted, checkbox_toggled, selection_changed). */
    public Object value() { return raw.get( "value" ); }

    /** A table row: column header → value (empty if the event is not about a table). */
    public Map<String, String> row() {
        Map<String, String> row = new LinkedHashMap<>();
        if (raw.get( "row" ) instanceof Map<?, ?> m) m.forEach( (k, v) -> row.put( String.valueOf( k ), String.valueOf( v ) ) );
        return row;
    }

    public int rowIndex() {
        return raw.get( "row_index" ) instanceof Number n ? n.intValue() : -1;
    }
}
