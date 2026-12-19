package qonduit.studio;

import java.io.IOException;
import java.util.Map;
import qonduit.client.HostClient;
import qonduit.client.Ui;

/**
 * Studio: a desktop built around activities. This is its entry point.
 * Stage 1 proved the loop; stage 2 gives the desktop its own bar.
 */
public final class Studio {

    private Studio() { }

    public static void main(String[] args) throws IOException {
        run( args );
    }

    /** Runs the desktop until the host ends. */
    public static void run(String[] args) throws IOException {
        try (HostClient host = HostClient.connectWithRetry( "Studio", 10_000 )) {      // 1. connect (retry: the host may still be starting)
            host.onError( message -> System.err.println( "host: " + message ) );        // the host reports every mistake of ours here

            host.ui().setTheme( Look.theme() );                                         // 2. how the host draws: colors, wallpaper
            host.ui().setStrings( Map.of( "taskbar.start", "Studio" ) );               //    the few words the host draws itself

            new Bar( host ).start();                                                    // 3. our own bar replaces the host's taskbar

            host.window( "hello", "Hello, Studio" )                                     // 4. one window, described in Java
                    .size( 380, 140 ).center( true )
                    .add( Ui.label( "greeting", "This window was described by Java." ) )
                    .show();

            host.run();                                                                 // 5. serve events until the host ends
        }
    }
}
