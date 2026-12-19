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
 * PKDesktopin käynnistys: käynnistää Qonduit-isännän (C++/Qt, {@code qonduit-host}) ja suorittaa sen päällä
 * PKDesktop-moduulin (speksimoottori) samassa Java-prosessissa. Isäntä piirtää kokoruudun, kirjautumisen, ikkunat ja
 * raahauksen; moduuli omistaa tiedot ja säännöt.
 *
 * <p>Käyttö: {@code java -jar dist/PKDesktop.jar [valinnat]}. Isännän valinnat: {@code --windowed} (tavalliseen
 * ikkunaan), {@code --no-splash}, {@code --no-wm} (ei X11-ikkunanhallintaa), {@code --allow-debug}, {@code --spec-dir <kansio>}. Muut valinnat menevät moduulille:
 * {@code --users-dir <kansio>} (käyttäjätiedot muualle) ja {@code --file <tiedosto>} (ei kirjautumista, yksi työpöytä).
 * {@code --session}: tavallinen työpöytäympäristö (asennetut ohjelmat valikossa, ~/Työpöytä-kansion ikonit) olio-mallin sijaan.
 * Isännän sijainti: ympäristömuuttuja {@code QONDUIT_BIN}, muuten Qonduitin {@code host/build/qonduit-host} (PKDesktop on
 * Qonduitin kansiossa {@code examples/pkdesktop}) jarin tai työhakemiston suhteen, muuten PATH. Isännän resurssikansioksi
 * annetaan PKDesktopin {@code spec/} ({@code --spec-dir}), ellei sitä ole annettu valintana tai ympäristömuuttujassa
 * {@code QONDUIT_SPEC}.
 *
 * @author petri
 */
public final class PKDesktop {

    private static final Set<String> HOST_FLAGS = Set.of( "--windowed", "--no-splash", "--allow-debug", "--no-wm" );
    private static final Set<String> HOST_OPTIONS = Set.of( "--spec-dir" );

    private PKDesktop() { }

    public static void main(String[] args) throws Exception {
        // Käsittelemätön virhe säikeessä jää lokiin (istunnossa stderr kirjoitetaan ~/.cache/pkdesktop/session.log-tiedostoon)
        Thread.setDefaultUncaughtExceptionHandler( (t, ex) -> {
            System.err.println( stamp() + " Käsittelemätön virhe säikeessä " + t.getName() + ":" );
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
            System.err.println( "Qonduit-isäntää (qonduit-host) ei löytynyt.\n"
                    + "Rakenna se: ant build-host   (Qonduitin juuressa: ant host)\n"
                    + "Vaatii Qt 6:n (Widgets, Network, Sql), CMaken ja g++:n. Muu sijainti: ympäristömuuttuja QONDUIT_BIN." );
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
        // Jos Java-prosessi lopetetaan (esim. SIGTERM tai Ctrl-C), isäntä sammutetaan siististi
        Runtime.getRuntime().addShutdownHook( new Thread( () -> stop( host ) ) );

        int code;
        try {
            if (session) SessionModule.run( moduleArgs.toArray( new String[0] ) );
            else PKDesktopModule.run( moduleArgs.toArray( new String[0] ) );
            code = host.waitFor();   // moduuli päättyy, kun isäntä sulkeutuu
            logExit( code );
        } catch (Exception ex) {
            if (host.isAlive()) {
                System.err.println( "PKDesktop-moduuli epäonnistui: " + ex );
                ex.printStackTrace();
            } else {
                System.err.println( "Isäntä päättyi käynnistyksessä (koodi " + host.exitValue() + ")" );
            }
            stop( host );
            code = 1;
        }
        System.exit( code );
    }

    /** Kopioi muokattavat oletustiedostot käyttäjän omaan spec-kansioon (olemassa olevia ei ylikirjoiteta). */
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
            System.out.println( "Kopioitu: " + target );
        }
        System.out.println( "Muokkaa tiedostoja kansiossa " + dir + " ja kirjaudu uudelleen. Poista tiedosto, niin oletus palaa käyttöön." );
    }

    private static String stamp() {
        return java.time.LocalDateTime.now().format( java.time.format.DateTimeFormatter.ofPattern( "yyyy-MM-dd HH:mm:ss" ) );
    }

    /** Kirjaa isännän päättymisen: koodi, ja yli 128 olevat ovat signaaleja (134 = abort, 139 = segmentointivirhe, 143 = SIGTERM). */
    private static void logExit(int code) {
        String how = code == 0 ? "normaali sulkeutuminen" : code > 128 ? "kaatui signaaliin " + ( code - 128 ) + ( code == 134 ? " (abort)" : code == 139 ? " (segmentointivirhe)" : code == 143 ? " (SIGTERM)" : "" ) : "virhekoodi " + code;
        System.err.println( stamp() + " Qonduit päättyi: " + how );
    }

    /** Versio jarin mukana tulevasta VERSION-tiedostosta ("dev", jos ajetaan ilman sitä). */
    static String version() {
        try (var in = PKDesktop.class.getResourceAsStream( "/VERSION" )) {
            return in == null ? "dev" : new String( in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8 ).trim();
        } catch (java.io.IOException ex) {
            return "dev";
        }
    }

    private static void stop(Process host) {
        if (!host.isAlive()) return;
        host.destroy();   // SIGTERM: isäntä ilmoittaa moduuleille ja siivoaa socketin
        try {
            if (!host.waitFor( 3, TimeUnit.SECONDS )) host.destroyForcibly();
        } catch (InterruptedException ex) {
            host.destroyForcibly();
            Thread.currentThread().interrupt();
        }
    }

    /** Etsii isäntäohjelman: QONDUIT_BIN, jarin/luokkien läheltä, työhakemistosta, PATHista. */
    static Path findHost() {
        List<Path> candidates = new ArrayList<>();
        String env = System.getenv( "QONDUIT_BIN" );
        if (env != null && !env.isBlank()) candidates.add( Path.of( env ) );
        try {
            Path code = Path.of( PKDesktop.class.getProtectionDomain().getCodeSource().getLocation().toURI() );
            Path base = Files.isDirectory( code ) ? code.getParent() : code.getParent();   // build/classes tai dist
            if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "../../host/build/qonduit-host" ) );   // examples/pkdesktop -> Qonduitin juuri
        } catch (URISyntaxException | RuntimeException ex) {
            // koodin sijaintia ei saatu selville: jatketaan muilla paikoilla
        }
        candidates.add( Path.of( "../../host/build/qonduit-host" ).toAbsolutePath() );   // työhakemisto examples/pkdesktop
        candidates.add( Path.of( "host/build/qonduit-host" ).toAbsolutePath() );         // työhakemisto Qonduitin juuri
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

    /** Etsii PKDesktopin spec/-kansion isännän resurssikansioksi: jarin/luokkien läheltä, sitten työhakemistosta. */
    static Path findSpec() {
        List<Path> candidates = new ArrayList<>();
        try {
            Path code = Path.of( PKDesktop.class.getProtectionDomain().getCodeSource().getLocation().toURI() );
            Path base = code.getParent();   // build/classes -> build, dist/PKDesktop.jar -> dist
            if (base != null && base.getParent() != null) candidates.add( base.getParent().resolve( "spec" ) );
        } catch (URISyntaxException | RuntimeException ex) {
            // koodin sijaintia ei saatu selville: jatketaan työhakemistolla
        }
        candidates.add( Path.of( "spec" ).toAbsolutePath() );
        candidates.add( Path.of( "examples/pkdesktop/spec" ).toAbsolutePath() );
        for (Path c : candidates) {
            if (Files.isRegularFile( c.resolve( "logo.png" ) )) return c.toAbsolutePath().normalize();
        }
        return null;
    }
}
