package pkdesktop.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import pkdesktop.SpecFiles;
import qonduit.client.HostClient;

/**
 * The look of the taskbar, the Start menu, the shutdown confirmation, renaming an object, the new object's name prompt, the context menus, the window frame and the icon pane: sends the host the QML (spec/qml/taskbar.qml, startmenu.qml, shutdown.qml, rename.qml, newname.qml, contextmenu.qml, windowframe.qml, iconpane.qml, statusbar.qml, dragghost.qml, tooltip.qml, wallpaper.qml and dialog.qml) and the clock's language and formats
 * (spec/screens.xml). The host only shows them; the menu's contents come with the {@code set_start_menu} message ({@link MenuSettings}).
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
        clock.put( "trayHidden", settings.trayHidden() );   // the notification area's hidden items and order from the settings.properties file
        clock.put( "trayOrder", settings.trayOrder() );
        host.ui().setShellQml( "taskbar", read( "taskbar.qml" ), clock );
        host.ui().setShellQml( "startmenu", read( "startmenu.qml" ), null );
        host.ui().setShellQml( "shutdown", read( "shutdown.qml" ), null );
        host.ui().setShellQml( "rename", read( "rename.qml" ), null );
        host.ui().setShellQml( "newname", read( "newname.qml" ), null );
        host.ui().setShellQml( "contextmenu", read( "contextmenu.qml" ), null );
        Map<String, Object> frame = new LinkedHashMap<>();   // the window frame's dimensions from the settings.properties file: frame.title_height (default 30), frame.border (default 4)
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
            // an invalid value: the default
        }
    }

    private static String read(String name) {
        try (InputStream in = SpecFiles.open( "qml/" + name )) {
            return new String( in.readAllBytes(), StandardCharsets.UTF_8 );
        } catch (IOException ex) {
            throw new IllegalStateException( "spec/qml/" + name + " is missing: " + ex.getMessage(), ex );
        }
    }
}
