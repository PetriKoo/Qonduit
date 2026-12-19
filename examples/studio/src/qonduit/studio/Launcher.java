package qonduit.studio;

import java.io.File;
import java.net.URISyntaxException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.TimeUnit;

/**
 * One command starts the whole desktop: the Qonduit host ({@code qonduit-host}) with Studio's resource folder, then the Studio module.
 * When the host ends, so does the module, and when this process is stopped the host is shut down too.
 *
 * <p>Usage: {@code java -jar dist/Studio.jar [--windowed] [--no-splash] [--no-wm] [--allow-debug] [--spec-dir dir] [--no-autostart]}.
 * The host is looked for in {@code QONDUIT_BIN}, next to the Qonduit checkout ({@code ../../host/build/qonduit-host}) and in {@code PATH}.
 */
public final class Launcher {

    private static final Set<String> HOST_FLAGS = Set.of( "--windowed", "--no-splash", "--allow-debug", "--no-wm" );
    private static final Set<String> HOST_OPTIONS = Set.of( "--spec-dir" );

    private Launcher() { }

    public static void main(String[] args) throws Exception {
        List<String> hostArgs = new ArrayList<>();
        List<String> moduleArgs = new ArrayList<>();
        for (int i = 0; i < args.length; i++) {
            String a = args[i];
            if (a.equals( "--help" ) || a.equals( "-h" )) {
                System.out.println( "Studio [--windowed] [--no-splash] [--no-wm] [--allow-debug] [--spec-dir dir] [--no-autostart]" );
                return;
            }
            if (HOST_FLAGS.contains( a )) hostArgs.add( a );
            else if (HOST_OPTIONS.contains( a ) && i + 1 < args.length) {
                hostArgs.add( a );
                hostArgs.add( args[++i] );
            } else moduleArgs.add( a );
        }
        Path hostBin = findHost();
        if (hostBin == null) {
            System.err.println( "The Qonduit host (qonduit-host) was not found.\n"
                    + "Build it in the Qonduit root with: ant host   (or set QONDUIT_BIN to its path)" );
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
        Runtime.getRuntime().addShutdownHook( new Thread( () -> stop( host ) ) );   // Ctrl-C or SIGTERM: the host goes down cleanly too

        int code;
        try {
            Studio.run( moduleArgs.toArray( new String[0] ) );   // returns when the host ends
            code = host.waitFor();
        } catch (Exception ex) {
            if (host.isAlive()) {
                System.err.println( "Studio failed: " + ex );
                ex.printStackTrace();
            } else {
                System.err.println( "The host ended while starting (exit code " + host.exitValue() + ")" );
            }
            stop( host );
            code = 1;
        }
        System.exit( code );
    }

    private static void stop(Process host) {
        if (!host.isAlive()) return;
        host.destroy();   // SIGTERM: the host tells its modules and removes its socket
        try {
            if (!host.waitFor( 3, TimeUnit.SECONDS )) host.destroyForcibly();
        } catch (InterruptedException ex) {
            host.destroyForcibly();
            Thread.currentThread().interrupt();
        }
    }

    /** The folder that holds the jar (dist) or the classes (build/classes -> build); its parent is examples/studio. */
    private static Path codeBase() {
        try {
            Path code = Path.of( Launcher.class.getProtectionDomain().getCodeSource().getLocation().toURI() );
            return code.getParent();
        } catch (URISyntaxException | RuntimeException ex) {
            return null;
        }
    }

    static Path findHost() {
        List<Path> candidates = new ArrayList<>();
        String env = System.getenv( "QONDUIT_BIN" );
        if (env != null && !env.isBlank()) candidates.add( Path.of( env ) );
        Path base = codeBase();
        if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "../../host/build/qonduit-host" ) );
        candidates.add( Path.of( "../../host/build/qonduit-host" ).toAbsolutePath() );   // working directory examples/studio
        candidates.add( Path.of( "host/build/qonduit-host" ).toAbsolutePath() );         // working directory: the Qonduit root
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

    /** Studio's resource folder for the host (logo, default dialogs and menus as QML): next to the jar, then the working directory. */
    static Path findSpec() {
        List<Path> candidates = new ArrayList<>();
        Path base = codeBase();
        if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "spec" ) );
        candidates.add( Path.of( "spec" ).toAbsolutePath() );
        candidates.add( Path.of( "examples/studio/spec" ).toAbsolutePath() );
        for (Path c : candidates) {
            if (Files.isRegularFile( c.resolve( "logo.png" ) )) return c.toAbsolutePath().normalize();
        }
        return null;
    }
}
