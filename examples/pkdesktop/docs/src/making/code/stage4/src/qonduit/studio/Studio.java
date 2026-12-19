package qonduit.studio;

import java.io.IOException;
import java.util.Map;
import qonduit.client.HostClient;

/**
 * Studio: a desktop built around activities. This is its entry point and the place where the parts are connected.
 * Stage 4 adds the palette.
 */
public final class Studio {

    private Studio() { }

    public static void main(String[] args) throws IOException {
        run( args );
    }

    /** Runs the desktop until the host ends. */
    public static void run(String[] args) throws IOException {
        try (HostClient host = HostClient.connectWithRetry( "Studio", 10_000 )) {      // connect (retry: the host may still be starting)
            host.onError( message -> System.err.println( "host: " + message ) );        // the host reports every mistake of ours here

            host.ui().setTheme( Look.theme() );                                         // how the host draws: colors, wallpaper
            host.ui().setStrings( Map.of( "taskbar.start", "Studio" ) );               // the few words the host draws itself

            Activities activities = new Activities( host );                             // the idea of the desktop
            Palette palette = new Palette( host, activities );                          // its launcher
            Bar bar = new Bar( host, activities, palette::toggle );                     // its bar
            activities.onChange( bar::push );                                           // whenever activities change, the bar redraws
            bar.start();
            activities.start();                                                         // tell the window manager about the workspaces
            new Shortcuts( host, activities, palette::toggle ).start();                                  // the keyboard

            host.run();                                                                 // serve events until the host ends
        }
    }
}
