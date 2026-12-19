package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;

/**
 * Tehtäväpalkin, Käynnistä-valikon, sammutusvahvistuksen ja olion nimen muokkauksen uuden olion nimikyselyn ja kontekstivalikoiden ikkunakehyksen ja ikonipaneelin ulkoasu: lähettää isännälle QML:n (spec/qml/taskbar.qml, startmenu.qml, shutdown.qml, rename.qml, newname.qml, contextmenu.qml, windowframe.qml, iconpane.qml, statusbar.qml, dragghost.qml, tooltip.qml, wallpaper.qml ja dialog.qml) sekä kellon kielen ja muodot
 * (spec/screens.xml). Isäntä vain näyttää ne; valikon sisältö tulee {@code set_start_menu}-viestillä ({@link MenuSettings}).
 *
 * @author petri
 */
final class ShellUi {

    private ShellUi() { }

    static void apply(HostClient host, ScreenSettings texts, ShellSettings settings) {
        Map<String, Object> clock = new LinkedHashMap<>();
        String locale = texts.text( "taskbar.locale" );
        clock.put( "locale", locale.equals( "taskbar.locale" ) ? "fi" : locale );
        clock.put( "timeFormat", texts.text( "taskbar.clock_time_format" ) );
        clock.put( "dateFormat", texts.text( "taskbar.clock_date_format" ) );
        clock.put( "trayHidden", settings.trayHidden() );   // ilmoitusalueen piilotukset ja järjestys settings.properties-tiedostosta
        clock.put( "trayOrder", settings.trayOrder() );
        host.ui().setShellQml( "taskbar", read( "taskbar.qml" ), clock );
        host.ui().setShellQml( "startmenu", read( "startmenu.qml" ), null );
        host.ui().setShellQml( "shutdown", read( "shutdown.qml" ), null );
        host.ui().setShellQml( "rename", read( "rename.qml" ), null );
        host.ui().setShellQml( "newname", read( "newname.qml" ), null );
        host.ui().setShellQml( "contextmenu", read( "contextmenu.qml" ), null );
        Map<String, Object> frame = new LinkedHashMap<>();   // ikkunakehyksen mitat settings.properties-tiedostosta: frame.title_height (oletus 30), frame.border (oletus 4)
        putInt( frame, "titleHeight", settings.get( "frame.title_height" ) );
        putInt( frame, "border", settings.get( "frame.border" ) );
        host.ui().setShellQml( "windowframe", read( "windowframe.qml" ), frame.isEmpty() ? null : frame );
        host.ui().setShellQml( "iconpane", read( "iconpane.qml" ), null );
        host.ui().setShellQml( "statusbar", read( "statusbar.qml" ), null );
        host.ui().setShellQml( "dragghost", read( "dragghost.qml" ), null );
        host.ui().setShellQml( "tooltip", read( "tooltip.qml" ), null );
        host.ui().setShellQml( "wallpaper", read( "wallpaper.qml" ), null );
        host.ui().setShellQml( "dialog", read( "dialog.qml" ), null );
    }

    private static void putInt(Map<String, Object> target, String key, String value) {
        if (value == null) return;
        try {
            target.put( key, Integer.parseInt( value.trim() ) );
        } catch (NumberFormatException ex) {
            // virheellinen arvo: oletus
        }
    }

    private static String read(String name) {
        try (InputStream in = SpecFiles.open( "qml/" + name )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/" + name + " puuttuu: " + ex.getMessage(), ex );
        }
    }
}
