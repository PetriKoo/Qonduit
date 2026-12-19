package qonduit.studio;

import java.util.Map;

/**
 * The look of the desktop: everything the host draws on its own is colored by a theme map that Java sends.
 * Studio's character: the whole desktop is tinted by the color of the current activity, so you always know where you are.
 */
final class Look {

    private Look() { }

    private static final String[] COLORS = { "#8B5CF6", "#22D3EE", "#F472B6", "#FBBF24", "#34D399", "#FB7185", "#60A5FA", "#A3E635", "#F97316" };

    /** The color of activity i (it repeats after nine). */
    static String color(int i) { return COLORS[i % COLORS.length]; }

    /** Mixes two #RRGGBB colors: t = 0 gives a, t = 1 gives b. */
    static String mix(String a, String b, double t) {
        int ca = Integer.parseInt( a.substring( 1 ), 16 ), cb = Integer.parseInt( b.substring( 1 ), 16 );
        int r = (int) Math.round( ((ca >> 16) & 255) * (1 - t) + ((cb >> 16) & 255) * t );
        int g = (int) Math.round( ((ca >> 8) & 255) * (1 - t) + ((cb >> 8) & 255) * t );
        int bl = (int) Math.round( (ca & 255) * (1 - t) + (cb & 255) * t );
        return String.format( "#%02X%02X%02X", r, g, bl );
    }

    /** Colors of the bar and the palette (a plain map: QML reads them from host.data). */
    static Map<String, Object> bar(int activity) {
        String tint = color( activity );
        return Map.of( "bg", mix( "#14121C", tint, 0.10 ), "text", "#F3F0FF", "muted", "#9A94B8", "accent", tint );
    }

    /** The theme for an activity: dark surfaces with a little of the activity's color in them, and the color itself as the accent. Colors are #RRGGBBAA. */
    static Map<String, Object> theme(int activity) {
        String tint = color( activity );
        String base = "#14121C";
        return Map.of(
                "colors", Map.of(
                        "accent", tint + "FF",
                        "taskbar_bg", mix( base, tint, 0.10 ) + "F2",
                        "taskbar_text", "#F3F0FFFF",
                        "frame_active", mix( base, tint, 0.28 ) + "FF",
                        "frame_active_text", "#FFFFFFFF",
                        "frame_inactive", mix( base, tint, 0.08 ) + "FF",
                        "frame_inactive_text", "#9A94B8FF" ),
                "wallpaper", Map.of(
                        "type", "gradient", "mode", "fill",
                        "from", mix( "#0C0B12", tint, 0.06 ) + "FF", "to", mix( "#1A1530", tint, 0.30 ) + "FF" ) );
    }

    /** The words the host draws itself (everything else is drawn from our own texts). */
    static Map<String, String> strings() {
        return Map.ofEntries(
                Map.entry( "taskbar.start", "Studio" ), Map.entry( "window.minimize", "Minimize" ), Map.entry( "window.maximize", "Maximize" ),
                Map.entry( "window.restore", "Restore" ), Map.entry( "window.close", "Close" ), Map.entry( "window.above", "Always on top" ),
                Map.entry( "shutdown.title", "Log out" ), Map.entry( "shutdown.question", "Log out of Studio?" ),
                Map.entry( "button.yes", "Yes" ), Map.entry( "button.no", "No" ), Map.entry( "button.ok", "OK" ), Map.entry( "button.cancel", "Cancel" ) );
    }
}
