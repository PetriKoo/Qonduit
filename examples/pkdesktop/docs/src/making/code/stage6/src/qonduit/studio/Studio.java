package qonduit.studio;

import java.io.IOException;
import qonduit.client.HostClient;

/**
 * Studio: a desktop built around activities. This is its entry point and the place where the parts are connected.
 * Stage 6 gives it a character: a theme that follows the activity, and its own window frames.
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

            Activities activities = new Activities( host );                             // the idea of the desktop
            Skin skin = new Skin( host );                                               // its character: colors, words, window frames
            skin.start( activities.current() );
            Apps apps = new Apps();                                                     // the installed programs
            Palette palette = new Palette( host, activities, apps );                    // its launcher
            Cards cards = new Cards( host, activities, apps );                          // its desktop surface
            palette.onPin( cards::pin );                                                // the palette's pin button puts a program on the desktop
            Bar bar = new Bar( host, activities, palette::toggle );                     // its bar
            activities.onChange( () -> {                                                // whenever activities change ...
                skin.follow( activities.current() );                                    //   the colors follow
                bar.push();                                                             //   the bar redraws
                cards.refresh();                                                        //   and the desktop shows the cards of the current activity
            } );
            bar.start();
            cards.start();
            activities.start();                                                         // tell the window manager about the workspaces
            new Shortcuts( host, activities, palette::toggle ).start();                                  // the keyboard

            host.run();                                                                 // serve events until the host ends
        }
    }
}
