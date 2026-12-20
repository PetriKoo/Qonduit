package pkdesktop.app;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Everyday helper programs in the session: screen locking, power management, volume, brightness, media control, screenshot and background services
 * (notification daemon, polkit agent). For each action common programs are tried in order and the first installed one is used,
 * so it works on different distributions without settings.
 *
 * @author petri
 */
final class SessionTools {

    private SessionTools() { }

    private static List<String> c(String... words) { return List.of( words ); }

    private static final List<List<String>> LOCK = List.of(
            c( "light-locker-command", "-l" ), c( "xscreensaver-command", "-lock" ), c( "xflock4" ), c( "mate-screensaver-command", "-l" ),
            c( "gnome-screensaver-command", "-l" ), c( "dm-tool", "lock" ), c( "i3lock" ), c( "slock" ), c( "loginctl", "lock-session" ) );

    private static final Map<String, List<List<String>>> ACTIONS = Map.ofEntries(
            Map.entry( "lock", LOCK ),
            Map.entry( "suspend", List.of( c( "systemctl", "suspend" ), c( "loginctl", "suspend" ) ) ),
            Map.entry( "reboot", List.of( c( "systemctl", "reboot" ), c( "loginctl", "reboot" ) ) ),
            Map.entry( "poweroff", List.of( c( "systemctl", "poweroff" ), c( "loginctl", "poweroff" ) ) ),
            Map.entry( "volume-up", List.of( c( "wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+" ), c( "pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%" ), c( "amixer", "-q", "set", "Master", "5%+" ) ) ),
            Map.entry( "volume-down", List.of( c( "wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-" ), c( "pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%" ), c( "amixer", "-q", "set", "Master", "5%-" ) ) ),
            Map.entry( "volume-mute", List.of( c( "wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle" ), c( "pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle" ), c( "amixer", "-q", "set", "Master", "toggle" ) ) ),
            Map.entry( "mic-mute", List.of( c( "wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle" ), c( "pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle" ), c( "amixer", "-q", "set", "Capture", "toggle" ) ) ),
            Map.entry( "brightness-up", List.of( c( "brightnessctl", "set", "5%+" ), c( "light", "-A", "5" ), c( "xbacklight", "-inc", "5" ) ) ),
            Map.entry( "brightness-down", List.of( c( "brightnessctl", "set", "5%-" ), c( "light", "-U", "5" ), c( "xbacklight", "-dec", "5" ) ) ),
            Map.entry( "media-play", List.of( c( "playerctl", "play-pause" ) ) ),
            Map.entry( "media-next", List.of( c( "playerctl", "next" ) ) ),
            Map.entry( "media-prev", List.of( c( "playerctl", "previous" ) ) ),
            Map.entry( "media-stop", List.of( c( "playerctl", "stop" ) ) ),
            Map.entry( "screenshot", List.of( c( "spectacle", "-r" ), c( "gnome-screenshot", "-i" ), c( "xfce4-screenshooter" ), c( "flameshot", "gui" ), c( "mate-screenshot", "-i" ) ) ) );

    /** Runs the named action (see {@link #ACTIONS}) with the first installed program. Returns an error or null. */
    static String perform(String action, Map<String, String> env) {
        List<List<String>> options = ACTIONS.get( action );
        if (options == null) return "Unknown action: " + action;
        for (List<String> cmd : options) {
            if (AppEntries.executableExists( cmd.get( 0 ) )) return AppEntries.run( cmd, null, env );
        }
        return "No program found for the action " + action + " (tried: " + options.stream().map( o -> o.get( 0 ) ).distinct().toList() + ")";
    }

    static boolean known(String action) { return ACTIONS.containsKey( action ); }

    // --- background services ---

    private static final List<String> NOTIFIERS = List.of( "dunst", "xfce4-notifyd", "mate-notification-daemon", "notification-daemon", "deadd-notification-center" );
    private static final List<String> NOTIFIER_PATHS = List.of( "/usr/lib/x86_64-linux-gnu/xfce4/notifyd/xfce4-notifyd", "/usr/lib/xfce4/notifyd/xfce4-notifyd",
            "/usr/libexec/mate-notification-daemon", "/usr/lib/mate-notification-daemon/mate-notification-daemon", "/usr/lib/notification-daemon/notification-daemon" );

    private static final List<String> POLKIT_AGENTS = List.of( "/usr/lib/policykit-1-gnome/polkit-gnome-authentication-agent-1", "/usr/libexec/polkit-gnome-authentication-agent-1",
            "/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1", "/usr/libexec/polkit-mate-authentication-agent-1", "/usr/lib/mate-polkit/polkit-mate-authentication-agent-1",
            "/usr/lib/x86_64-linux-gnu/libexec/polkit-kde-authentication-agent-1", "/usr/lib/polkit-kde-authentication-agent-1", "/usr/bin/lxpolkit", "/usr/bin/lxqt-policykit-agent",
            "/usr/lib/xfce-polkit/xfce-polkit" );

    /** Starts a notification daemon if nobody answers to the name {@code org.freedesktop.Notifications} (applications' notifications would otherwise get lost). */
    static void ensureNotificationDaemon(Map<String, String> env) {
        if (!AppEntries.executableExists( "dbus-send" ) || nameHasOwner( "org.freedesktop.Notifications" )) return;
        for (String n : NOTIFIERS) if (AppEntries.executableExists( n )) { AppEntries.run( List.of( n ), null, env ); return; }
        for (String p : NOTIFIER_PATHS) if (Files.isExecutable( Path.of( p ) )) { AppEntries.run( List.of( p ), null, env ); return; }
    }

    /** Starts a polkit agent (a password prompt for actions needing admin rights), unless one is already running. */
    static void ensurePolkitAgent(Map<String, String> env) {
        if (processRunning( "polkit.*agent|policykit.*agent|xfce-polkit|lxpolkit" )) return;
        for (String p : POLKIT_AGENTS) if (Files.isExecutable( Path.of( p ) )) { AppEntries.run( List.of( p ), null, env ); return; }
    }

    private static final List<String> CLIPBOARD_MANAGERS = List.of( "xfce4-clipman", "copyq", "parcellite", "clipit", "klipper", "diodon" );

    /**
     * Starts a clipboard manager, unless one is already running: in X11 the clipboard's contents disappear when the copying program closes, and the manager keeps them
     * (and keeps a history). The first installed known program is used.
     */
    static void ensureClipboardManager(Map<String, String> env) {
        if (processRunning( "(^|/)(" + String.join( "|", CLIPBOARD_MANAGERS ) + ")( |$)" )) return;
        for (String c : CLIPBOARD_MANAGERS) {
            if (AppEntries.executableExists( c )) {
                AppEntries.run( List.of( c ), null, env );
                return;
            }
        }
    }

    /** Brings the display's and the environment's data to the programs activated by D-Bus and systemd's user session (e.g. portals and applications that start via D-Bus). */
    static void exportEnvironment() {
        if (!AppEntries.executableExists( "dbus-update-activation-environment" )) return;
        List<String> cmd = new ArrayList<>( List.of( "dbus-update-activation-environment", "--systemd" ) );
        for (String k : List.of( "DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "LANG" )) cmd.add( k );
        AppEntries.run( cmd, null, Map.of( "XDG_CURRENT_DESKTOP", SessionModule.DESKTOP_NAME, "XDG_SESSION_DESKTOP", SessionModule.DESKTOP_NAME ) );
    }

    private static boolean nameHasOwner(String name) {
        try {
            Process p = new ProcessBuilder( "dbus-send", "--session", "--dest=org.freedesktop.DBus", "--print-reply", "/org/freedesktop/DBus",
                    "org.freedesktop.DBus.NameHasOwner", "string:" + name ).redirectErrorStream( true ).start();
            String out = new String( p.getInputStream().readAllBytes(), java.nio.charset.StandardCharsets.UTF_8 );
            p.waitFor( 3, java.util.concurrent.TimeUnit.SECONDS );
            return out.contains( "boolean true" ) || out.isBlank();   // the bus cannot be found out: not started
        } catch (java.io.IOException | InterruptedException ex) {
            return true;
        }
    }

    private static boolean processRunning(String pattern) {
        if (!AppEntries.executableExists( "pgrep" )) return true;   // cannot know: not started
        try {
            Process p = new ProcessBuilder( "pgrep", "-f", pattern ).redirectOutput( ProcessBuilder.Redirect.DISCARD ).start();
            return p.waitFor() == 0;
        } catch (java.io.IOException | InterruptedException ex) {
            return true;
        }
    }
}
