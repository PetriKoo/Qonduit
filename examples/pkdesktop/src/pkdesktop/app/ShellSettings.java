package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Properties;

/**
 * The desktop's own settings in the file {@code settings.properties} (in the user data's {@code host} folder or next to the {@code --file} file):
 * <ul>
 *   <li>{@code zoom} – the icon size level 0–4 (75–200 %, default 1 = 100 %); saved when the icon size is changed</li>
 *   <li>{@code tray.hidden} – the programs hidden from the notification area (the StatusNotifierItem's {@code Id}, comma-separated)</li>
 *   <li>{@code tray.order} – the order of the notification area's icons ({@code Id}s; the mentioned ones first, the rest after)</li>
 * </ul>
 * A missing or invalid file means the defaults.
 *
 * @author petri
 */
final class ShellSettings {

    private final Path file;
    private final Properties props = new Properties();

    ShellSettings(Path file) {
        this.file = file;
        if (file != null && Files.isRegularFile( file )) {
            try (InputStream in = Files.newInputStream( file )) {
                props.load( new java.io.InputStreamReader( in, java.nio.charset.StandardCharsets.UTF_8 ) );
            } catch (IOException | IllegalArgumentException ex) {
                System.err.println( "The settings could not be read (" + file + "): " + ex.getMessage() );
            }
        }
    }

    int zoom() {
        try {
            return Math.max( 0, Math.min( 4, Integer.parseInt( props.getProperty( "zoom", "1" ).trim() ) ) );
        } catch (NumberFormatException ex) {
            return 1;
        }
    }

    void setZoom(int level) {
        props.setProperty( "zoom", String.valueOf( level ) );
        save();
    }

    /** A general text setting ({@code null} if missing). */
    String get(String key) { return props.getProperty( key ); }

    /** Sets a text setting ({@code null} removes) and saves. */
    void set(String key, String value) {
        if (value == null) props.remove( key ); else props.setProperty( key, value );
        save();
    }

    boolean flag(String key) { return "true".equals( props.getProperty( key ) ); }

    void setFlag(String key, boolean on) { set( key, on ? "true" : null ); }

    List<String> trayHidden() { return list( "tray.hidden" ); }

    List<String> trayOrder() { return list( "tray.order" ); }

    private List<String> list(String key) {
        List<String> out = new ArrayList<>();
        for (String s : props.getProperty( key, "" ).split( "," )) if (!s.isBlank()) out.add( s.trim() );
        return out;
    }

    private void save() {
        if (file == null) return;
        try {
            if (file.getParent() != null) Files.createDirectories( file.getParent() );
            try (OutputStream out = Files.newOutputStream( file )) {
                props.store( new java.io.OutputStreamWriter( out, java.nio.charset.StandardCharsets.UTF_8 ), "PKDesktop – desktop settings" );
            }
        } catch (IOException ex) {
            System.err.println( "The settings could not be saved (" + file + "): " + ex.getMessage() );
        }
    }
}
