package pkdesktop.app;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * The theme's values for QML: colors in the form #AARRGGBB (theme.xml uses the form #RRGGBBAA) and dimensions. A missing theme has defaults,
 * so the QML's {@code host.data.colors} is always full.
 *
 * @author petri
 */
final class QmlTheme {

    private QmlTheme() { }

    private static final String[] DEFAULTS = { "text", "#EBEEFF", "text_muted", "#A0A8C8", "accent", "#4F7CFF", "accent_hover", "#6B92FF", "error", "#FF8C8C",
        "card_bg", "#AF0E1226", "card_border", "#26FFFFFF", "field_bg", "#14FFFFFF", "field_bg_focus", "#22FFFFFF",
        "field_border", "#2DFFFFFF", "button_disabled", "#5A6078", "taskbar_hover", "#2DFFFFFF", "panel_bg", "#F4F5FA", "panel_text", "#1E2130" };

    static Map<String, Object> colors() {
        Map<String, Object> out = new LinkedHashMap<>();
        for (int i = 0; i + 1 < DEFAULTS.length; i += 2) out.put( DEFAULTS[i], DEFAULTS[i + 1] );
        try {
            Map<String, Object> theme = UiSettings.theme();
            if (theme != null && theme.get( "colors" ) instanceof Map<?, ?> m) {
                for (Map.Entry<?, ?> e : m.entrySet()) out.put( String.valueOf( e.getKey() ), argb( String.valueOf( e.getValue() ) ) );
            }
        } catch (Exception ex) {
            System.err.println( "Reading the theme's colors failed: " + ex );
        }
        return out;
    }

    static String argb(String rrggbbaa) {
        return rrggbbaa.length() == 9 && rrggbbaa.startsWith( "#" ) ? "#" + rrggbbaa.substring( 7 ) + rrggbbaa.substring( 1, 7 ) : rrggbbaa;
    }

    static long metric(String key, long fallback) {
        try {
            Map<String, Object> theme = UiSettings.theme();
            if (theme != null && theme.get( "metrics" ) instanceof Map<?, ?> m && m.get( key ) instanceof Number n) return n.longValue();
        } catch (Exception ex) {
            // default
        }
        return fallback;
    }
}
