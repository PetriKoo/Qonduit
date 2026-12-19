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
 * Työpöydän omat asetukset tiedostossa {@code settings.properties} (käyttäjätietojen {@code host}-kansiossa tai {@code --file}-tiedoston vieressä):
 * <ul>
 *   <li>{@code zoom} – ikonikoon taso 0–4 (75–200 %, oletus 1 = 100 %); tallentuu, kun ikonikokoa muutetaan</li>
 *   <li>{@code tray.hidden} – ilmoitusalueelta piilotettavat ohjelmat (StatusNotifierItemin {@code Id}, pilkuilla erotettuna)</li>
 *   <li>{@code tray.order} – ilmoitusalueen kuvakkeiden järjestys ({@code Id}-tunnukset; mainitut ensin, loput perään)</li>
 * </ul>
 * Puuttuva tai virheellinen tiedosto tarkoittaa oletuksia.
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
                System.err.println( "Asetuksia ei voitu lukea (" + file + "): " + ex.getMessage() );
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

    /** Yleinen tekstiasetus ({@code null}, jos puuttuu). */
    String get(String key) { return props.getProperty( key ); }

    /** Asettaa tekstiasetuksen ({@code null} poistaa) ja tallentaa. */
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
                props.store( new java.io.OutputStreamWriter( out, java.nio.charset.StandardCharsets.UTF_8 ), "PKDesktop – työpöydän asetukset" );
            }
        } catch (IOException ex) {
            System.err.println( "Asetuksia ei voitu tallentaa (" + file + "): " + ex.getMessage() );
        }
    }
}
