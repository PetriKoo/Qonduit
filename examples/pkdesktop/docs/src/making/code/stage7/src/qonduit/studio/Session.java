package qonduit.studio;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * Everything a desktop does around its own windows when a user logs in: tell the system which desktop this is, start the invisible helpers that
 * programs expect (notifications, password prompts, clipboard), and start the programs the user asked for at login.
 */
final class Session {

    static final String DESKTOP = "Studio";                 // what XDG_CURRENT_DESKTOP says: programs and autostart entries choose by it

    /** Environment added to every program Studio starts. */
    static final Map<String, String> ENV = Map.of(
            "XDG_CURRENT_DESKTOP", DESKTOP,
            "XDG_SESSION_DESKTOP", DESKTOP,
            "_JAVA_AWT_WM_NONREPARENTING", "1" );          // Java Swing programs (NetBeans, IntelliJ) misplace their windows under other window managers otherwise

    private Session() { }

    /** Runs in a background thread: nothing here may delay the desktop from appearing. */
    static void start(Map<String, String> env, boolean autostart) {
        Thread t = new Thread( () -> {
            exportEnvironment();
            ensure( "notifications", List.of( "dunst", "xfce4-notifyd", "mate-notification-daemon" ), "dunst|notifyd|notification-daemon" );
            ensure( "password prompts", List.of( "lxpolkit", "polkit-gnome-authentication-agent-1", "/usr/libexec/polkit-gnome-authentication-agent-1",
                    "/usr/lib/policykit-1-gnome/polkit-gnome-authentication-agent-1", "polkit-mate-authentication-agent-1", "lxqt-policykit-agent" ), "polkit.*agent|lxpolkit|policykit.*agent" );
            ensure( "clipboard", List.of( "xfce4-clipman", "copyq", "parcellite", "clipit" ), "clipman|copyq|parcellite|clipit" );
            if (autostart) autostart( env );
        }, "studio-session" );
        t.setDaemon( true );
        t.start();
    }

    /**
     * Programs that the system starts on demand over D-Bus (desktop portals, many services) do not inherit our environment. This copies the
     * important variables to where they look for them.
     */
    static void exportEnvironment() {
        if (!exists( "dbus-update-activation-environment" )) return;
        List<String> cmd = new ArrayList<>( List.of( "dbus-update-activation-environment", "--systemd" ) );
        cmd.addAll( List.of( "DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "LANG" ) );
        run( cmd, Map.of() );
    }

    /**
     * Starts the first installed program of a kind, unless one is already running. Why "unless": two notification daemons cannot both own
     * the D-Bus name, and two clipboard managers fight; if the login manager or the user already started one, ours would be the second.
     */
    private static void ensure(String what, List<String> candidates, String runningPattern) {
        if (running( runningPattern )) return;
        for (String c : candidates) {
            if (exists( c )) {
                run( List.of( c ), ENV );
                System.err.println( "started " + c + " for " + what );
                return;
            }
        }
    }

    // --- autostart: ~/.config/autostart and /etc/xdg/autostart (the freedesktop.org autostart specification) ---

    private static void autostart(Map<String, String> env) {
        String home = env.getOrDefault( "HOME", System.getProperty( "user.home" ) );
        List<Path> dirs = new ArrayList<>();
        dirs.add( Path.of( env.getOrDefault( "XDG_CONFIG_HOME", home + "/.config" ), "autostart" ) );
        for (String d : env.getOrDefault( "XDG_CONFIG_DIRS", "/etc/xdg" ).split( ":" )) if (!d.isBlank()) dirs.add( Path.of( d, "autostart" ) );
        Map<String, Path> byName = new LinkedHashMap<>();                       // a file in the user's folder hides a system file of the same name
        for (Path dir : dirs) {
            if (!Files.isDirectory( dir )) continue;
            try (Stream<Path> files = Files.list( dir )) {
                for (Path f : (Iterable<Path>) files.filter( p -> p.toString().endsWith( ".desktop" ) )::iterator) byName.putIfAbsent( f.getFileName().toString(), f );
            } catch (java.io.IOException ex) {
                // unreadable folder: skipped
            }
        }
        for (Path f : byName.values()) {
            Map<String, String> e = Apps.read( f );
            if (e.get( "Exec" ) == null || "true".equals( e.get( "Hidden" ) )) continue;                         // Hidden=true disables an entry
            if (e.containsKey( "OnlyShowIn" ) && !contains( e.get( "OnlyShowIn" ), DESKTOP )) continue;         // OnlyShowIn=GNOME; does not start here
            if (e.containsKey( "NotShowIn" ) && contains( e.get( "NotShowIn" ), DESKTOP )) continue;
            if (e.containsKey( "TryExec" ) && !exists( e.get( "TryExec" ) )) continue;                          // the program is not installed
            String error = Apps.launch( new Apps.App( f.getFileName().toString(), e.getOrDefault( "Name", f.getFileName().toString() ), e.get( "Exec" ), "true".equals( e.get( "Terminal" ) ) ) );
            if (error != null) System.err.println( "autostart failed (" + f.getFileName() + "): " + error );
        }
    }

    private static boolean contains(String list, String value) {
        for (String s : list.split( ";" )) if (s.strip().equals( value )) return true;
        return false;
    }

    // --- small helpers ---

    /** An absolute path that is executable, or a name that is found in PATH. */
    static boolean exists(String program) {
        if (program.startsWith( "/" )) return Files.isExecutable( Path.of( program ) );
        String path = System.getenv( "PATH" );
        if (path == null) return false;
        for (String dir : path.split( ":" )) if (!dir.isBlank() && Files.isExecutable( Path.of( dir, program ) )) return true;
        return false;
    }

    /** Is a process whose command line matches the pattern already running? (pgrep; if it cannot be asked, assume yes: better not to start twice.) */
    private static boolean running(String pattern) {
        if (!exists( "pgrep" )) return true;
        try {
            Process p = new ProcessBuilder( "pgrep", "-f", pattern ).redirectOutput( ProcessBuilder.Redirect.DISCARD ).start();
            return p.waitFor() == 0;
        } catch (java.io.IOException | InterruptedException ex) {
            return true;
        }
    }

    private static void run(List<String> cmd, Map<String, String> extraEnv) {
        try {
            ProcessBuilder pb = new ProcessBuilder( cmd ).redirectErrorStream( true ).redirectOutput( ProcessBuilder.Redirect.DISCARD );
            pb.environment().putAll( extraEnv );
            pb.start();
        } catch (java.io.IOException ex) {
            System.err.println( "could not start " + cmd.get( 0 ) + ": " + ex.getMessage() );
        }
    }
}
