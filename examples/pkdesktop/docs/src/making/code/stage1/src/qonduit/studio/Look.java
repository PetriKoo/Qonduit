package qonduit.studio;

import java.util.Map;

/** The look of the desktop: everything the host draws on its own is colored by a theme map that Java sends. */
final class Look {

    private Look() { }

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
