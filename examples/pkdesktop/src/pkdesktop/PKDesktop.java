package pkdesktop;

import java.io.File;
import java.net.URISyntaxException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import pkdesktop.app.PKDesktopModule;
import pkdesktop.app.SessionModule;

/**
 * Starting PKDesktop: starts the Qonduit host (C++/Qt, {@code qonduit-host}) and runs the PKDesktop module (the spec
 * engine) on top of it in the same Java process. The host draws the full screen, the login, the windows and
 * dragging; the module owns the data and the rules.
 *
 * <p>Usage: {@code java -jar dist/PKDesktop.jar [options]}. The host's options: {@code --windowed} (in an ordinary
 * window), {@code --no-splash}, {@code --no-wm} (no X11 window management), {@code --allow-debug}, {@code --spec-dir <folder>}. Other options go to the module:
 * {@code --users-dir <folder>} (user data elsewhere) and {@code --file <file>} (no login, one desktop).
 * {@code --session}: an ordinary desktop environment (installed programs in the menu, icons of the ~/Työpöytä folder) instead of the object model.
 * The host's location: the environment variable {@code QONDUIT_BIN}, otherwise Qonduit's {@code host/build/qonduit-host} (PKDesktop is
 * in Qonduit's folder {@code examples/pkdesktop}) relative to the jar or the working directory, otherwise PATH. PKDesktop's
 * {@code spec/} is given as the host's resource folder ({@code --spec-dir}), unless it was given as an option or in an environment variable
 * {@code QONDUIT_SPEC}.
 *
 * @author petri
 */
public final class PKDesktop {

    private static final Set<String> HOST_FLAGS = Set.of( "--windowed", "--no-splash", "--allow-debug", "--no-wm" );
    private static final Set<String> HOST_OPTIONS = Set.of( "--spec-dir" );

    private PKDesktop() { }

    public static void main(String[] args) throws Exception {
        // An unhandled exception in a thread stays in the log (in a session stderr is written to the ~/.cache/pkdesktop/session.log file)
        Thread.setDefaultUncaughtExceptionHandler( (t, ex) -> {
            System.err.println( stamp() + " Unhandled exception in thread " + t.getName() + ":" );
            ex.printStackTrace();
        } );
        List<String> hostArgs = new ArrayList<>();
        List<String> moduleArgs = new ArrayList<>();
        for (int i = 0; i < args.length; i++) {
            String a = args[i];
            if (a.equals( "--help" ) || a.equals( "-h" )) {
                System.out.println( "PKDesktop [--init-user-spec] [--windowed] [--no-splash] [--no-wm] [--spec-dir kansio] [--users-dir kansio | --file tiedosto.xml | --session [--no-autostart]]" );
                return;
            }
            if (a.equals( "--init-user-spec" )) {
                initUserSpec();
                return;
            }
            if (a.equals( "--version" )) {
                System.out.println( "PKDesktop " + version() );
                return;
            }
            if (HOST_FLAGS.contains( a )) {
                hostArgs.add( a );
            } else if (HOST_OPTIONS.contains( a ) && i + 1 < args.length) {
                hostArgs.add( a );
                hostArgs.add( args[++i] );
            } else {
                moduleArgs.add( a );
            }
        }

        boolean session = moduleArgs.remove( "--session" );
        Path hostBin = findHost();
        if (hostBin == null) {
            System.err.println( "The Qonduit host (qonduit-host) was not found.\n"
                    + "Build it: ant build-host   (at Qonduit's root: ant host)\n"
                    + "Needs Qt 6 (Widgets, Network, Sql), CMake and g++. Another location: the environment variable QONDUIT_BIN." );
            System.exit( 1 );
        }

        if (!hostArgs.contains( "--spec-dir" ) && System.getenv( "QONDUIT_SPEC" ) == null) {
            Path spec = findSpec();
            if (spec != null) {
                hostArgs.add( "--spec-dir" );
                hostArgs.add( spec.toString() );
            }
        }
        List<String> cmd = new ArrayList<>();
        cmd.add( hostBin.toString() );
        cmd.addAll( hostArgs );
        Process host = new ProcessBuilder( cmd ).inheritIO().start();
        // If the Java process is ended (e.g. SIGTERM or Ctrl-C), the host is shut down cleanly
        Runtime.getRuntime().addShutdownHook( new Thread( () -> stop( host ) ) );

        int code;
        try {
            if (session) SessionModule.run( moduleArgs.toArray( new String[0] ) );
            else PKDesktopModule.run( moduleArgs.toArray( new String[0] ) );
            code = host.waitFor();   // the module ends when the host closes
            logExit( code );
        } catch (Exception ex) {
            if (host.isAlive()) {
                System.err.println( "The PKDesktop module failed: " + ex );
                ex.printStackTrace();
            } else {
                System.err.println( "The host ended during startup (code " + host.exitValue() + ")" );
            }
            stop( host );
            code = 1;
        }
        System.exit( code );
    }

    /** Copies the editable default files to the user's own spec folder (existing ones are not overwritten). */
    private static void initUserSpec() throws java.io.IOException {
        Path dir = SpecFiles.userDir();
        for (String f : List.of( "theme.xml", "strings.xml", "screens.xml", "menus.xml", "keys.xml", "keys-session.xml", "windows.xml",
                "qml/windowframe.qml", "qml/taskbar.qml", "qml/startmenu.qml", "qml/contextmenu.qml", "qml/iconpane.qml", "qml/wallpaper.qml" )) {
            Path target = dir.resolve( f );
            if (Files.exists( target ) || SpecFiles.url( f ) == null) continue;
            Files.createDirectories( target.getParent() );
            try (var in = SpecFiles.open( f )) {
                Files.copy( in, target );
            }
            System.out.println( "Copied: " + target );
        }
        System.out.println( "Edit the files in the folder " + dir + " and log in again. Remove a file to bring the default back." );
    }

    private static String stamp() {
        return java.time.LocalDateTime.now().format( java.time.format.DateTimeFormatter.ofPattern( "yyyy-MM-dd HH:mm:ss" ) );
    }

    /** Logs the host's exit: the code, and those above 128 are signals (134 = abort, 139 = segmentation fault, 143 = SIGTERM). */
    private static void logExit(int code) {
        String how = code == 0 ? "normal exit" : code > 128 ? "crashed on signal " + ( code - 128 ) + ( code == 134 ? " (abort)" : code == 139 ? " (segmentation fault)" : code == 143 ? " (SIGTERM)" : "" ) : "exit code " + code;
        System.err.println( stamp() + " Qonduit ended: " + how );
    }

    /** The version from the VERSION file shipped with the jar ("dev" if run without it). */
    static String version() {
        try (var in = PKDesktop.class.getResourceAsStream( "/VERSION" )) {
            return in == null ? "dev" : new String( in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8 ).trim();
        } catch (java.io.IOException ex) {
            return "dev";
        }
    }

    private static void stop(Process host) {
        if (!host.isAlive()) return;
        host.destroy();   // SIGTERM: the host notifies the modules and cleans up the socket
        try {
            if (!host.waitFor( 3, TimeUnit.SECONDS )) host.destroyForcibly();
        } catch (InterruptedException ex) {
            host.destroyForcibly();
            Thread.currentThread().interrupt();
        }
    }

    /** Finds the host program: QONDUIT_BIN, near the jar/classes, from the working directory, from PATH. */
    static Path findHost() {
        List<Path> candidates = new ArrayList<>();
        String env = System.getenv( "QONDUIT_BIN" );
        if (env != null && !env.isBlank()) candidates.add( Path.of( env ) );
        try {
            Path code = Path.of( PKDesktop.class.getProtectionDomain().getCodeSource().getLocation().toURI() );
            Path base = Files.isDirectory( code ) ? code.getParent() : code.getParent();   // build/classes or dist
            if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "../../host/build/qonduit-host" ) );   // examples/pkdesktop -> Qonduit's root
        } catch (URISyntaxException | RuntimeException ex) {
            // the code's location could not be found out: go on with the other places
        }
        candidates.add( Path.of( "../../host/build/qonduit-host" ).toAbsolutePath() );   // working directory examples/pkdesktop
        candidates.add( Path.of( "host/build/qonduit-host" ).toAbsolutePath() );         // working directory Qonduit's root
        String path = System.getenv( "PATH" );
        if (path != null) {
            for (String dir : path.split( File.pathSeparator )) {
                if (!dir.isBlank()) candidates.add( Path.of( dir, "qonduit-host" ) );
            }
        }
        for (Path c : candidates) {
            if (Files.isRegularFile( c ) && Files.isExecutable( c )) return c.toAbsolutePath().normalize();
        }
        return null;
    }

    /** Finds PKDesktop's spec/ folder as the host's resource folder: near the jar/classes, then from the working directory. */
    static Path findSpec() {
        List<Path> candidates = new ArrayList<>();
        try {
            Path code = Path.of( PKDesktop.class.getProtectionDomain().getCodeSource().getLocation().toURI() );
            Path base = code.getParent();   // build/classes -> build, dist/PKDesktop.jar -> dist
            if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "spec" ) );
        } catch (URISyntaxException | RuntimeException ex) {
            // the code's location could not be found out: go on with the working directory
        }
        candidates.add( Path.of( "spec" ).toAbsolutePath() );
        candidates.add( Path.of( "examples/pkdesktop/spec" ).toAbsolutePath() );
        for (Path c : candidates) {
            if (Files.isRegularFile( c.resolve( "logo.png" ) )) return c.toAbsolutePath().normalize();
        }
        return null;
    }
}
