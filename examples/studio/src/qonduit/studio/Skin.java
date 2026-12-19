package qonduit.studio;

import java.util.Map;
import qonduit.client.HostClient;

/** Gives the desktop its character: the words, the window frames, the questions and a theme that follows the current activity. */
final class Skin {

    private final HostClient host;
    private int applied = -1;                       // the activity whose theme is on the screen

    Skin(HostClient host) {
        this.host = host;
    }

    void start(int activity) {
        host.ui().setStrings( Look.strings() );
        // The title bar of every window is QML that Java sends. The numbers are the bar's height and the border width in pixels.
        host.ui().setShellQml( "windowframe", Bar.resource( "frame.qml" ), Map.of( "titleHeight", 28, "border", 3 ) );
        // Questions and message boxes (host.prompt, host.messageBox) are QML too; without it the host shows Qt's own plain dialogs.
        host.ui().setShellQml( "dialog", Bar.resource( "dialog.qml" ), Map.of( "look", Look.bar( activity ) ) );
        follow( activity );
    }

    /** Called whenever the current activity may have changed; the theme is only sent when it did. Theme updates are merged by the host. */
    void follow(int activity) {
        if (activity == applied) return;
        applied = activity;
        host.ui().setTheme( Look.theme( activity ) );
        host.ui().setShellQml( "dialog", null, Map.of( "look", Look.bar( activity ) ) );   // data is merged: an open question recolors too
    }
}
