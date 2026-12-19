package qonduit.studio;

import java.util.Map;

/** The look of the desktop: everything the host draws on its own is colored by a theme map that Java sends. */
final class Look {

    private Look() { }

    /** Colors of the bar (a plain map: QML reads them from host.data.bar). */
    static Map<String, Object> bar() {
        return Map.of( "bg", "#14121C", "text", "#F3F0FF", "muted", "#9A94B8", "accent", "#8B5CF6" );
    }

    private static final String[] COLORS = { "#8B5CF6", "#22D3EE", "#F472B6", "#FBBF24", "#34D399", "#FB7185", "#60A5FA", "#A3E635", "#F97316" };

    /** The color of activity i (it repeats after nine). */
    static String color(int i) { return COLORS[i % COLORS.length]; }

    /** A dark theme with a violet accent. Colors are #RRGGBBAA. Missing keys keep the host's defaults. */
    static Map<String, Object> theme() {
        return Map.of(
                "colors", Map.of(
                        "accent", "#8B5CF6FF",
                        "taskbar_bg", "#14121CF0",
                        "taskbar_text", "#F3F0FFFF",
                        "frame_active", "#2A2540FF",
                        "frame_active_text", "#FFFFFFFF",
                        "frame_inactive", "#1B1828FF",
                        "frame_inactive_text", "#9A94B8FF" ),
                "wallpaper", Map.of(
                        "type", "gradient", "mode", "fill",
                        "from", "#120F1DFF", "to", "#2B1B4DFF" ) );
    }
}
