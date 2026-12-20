package pkdesktop.app;

import java.util.LinkedHashMap;
import java.util.Map;
import qonduit.client.HostClient;

/**
 * The icon size: the theme's icon dimensions are scaled by level (75–200 %) and sent to the host; the level is saved in {@link ShellSettings}.
 *
 * @author petri
 */
final class IconZoom {

    private static final double[] LEVELS = {0.75, 1.0, 1.25, 1.5, 2.0};

    private final HostClient host;
    private final ShellSettings settings;
    private int index = 1;

    IconZoom(HostClient host, ShellSettings settings) {
        this.host = host;
        this.settings = settings;
    }

    /** Takes the saved level into use (does not save again). */
    void restore() {
        if (settings.zoom() != 1) set( settings.zoom(), false );
    }

    void step(int direction) { set( index + direction, true ); }

    void reset() { set( 1, true ); }

    private void set(int level, boolean persist) {
        index = Math.max( 0, Math.min( LEVELS.length - 1, level ) );
        if (persist) settings.setZoom( index );
        double f = LEVELS[index];
        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put( "icon_size", (int) Math.round( QmlTheme.metric( "icon_size", 48 ) * f ) );
        metrics.put( "icon_width", (int) Math.round( QmlTheme.metric( "icon_width", 92 ) * f ) );
        metrics.put( "icon_height", (int) Math.round( QmlTheme.metric( "icon_height", 98 ) * f ) );
        host.ui().setTheme( Map.of( "metrics", metrics ) );
    }
}
