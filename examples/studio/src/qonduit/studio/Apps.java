package qonduit.studio;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * The installed programs. Every graphical program installs a "desktop entry" (a small text file ending in .desktop) that says what it is called
 * and how to start it. This class reads them, searches them, and starts them. (PKDesktop's own AppEntries does the same in full; here we write
 * the essentials ourselves, because that is how you learn what a launcher needs.)
 */
final class Apps {

    /** One program: file name, display name and the command line from Exec=. */
    record App(String id, String name, String exec, boolean terminal) { }

    private final List<App> apps = new ArrayList<>();

    /** Reads all desktop entries (the user's own first: the first file of a name wins). */
    void scan(Map<String, String> env) {
        apps.clear();
        String home = env.getOrDefault( "HOME", System.getProperty( "user.home" ) );
        List<Path> dirs = new ArrayList<>();
        dirs.add( Path.of( env.getOrDefault( "XDG_DATA_HOME", home + "/.local/share" ), "applications" ) );
        for (String d : env.getOrDefault( "XDG_DATA_DIRS", "/usr/local/share:/usr/share" ).split( ":" )) if (!d.isBlank()) dirs.add( Path.of( d, "applications" ) );
        Map<String, App> byId = new LinkedHashMap<>();
        for (Path dir : dirs) {
            if (!Files.isDirectory( dir )) continue;
            try (Stream<Path> files = Files.walk( dir, 3 )) {
                for (Path f : (Iterable<Path>) files.filter( p -> p.toString().endsWith( ".desktop" ) )::iterator) {
                    String id = dir.relativize( f ).toString().replace( '/', '-' );
                    if (byId.containsKey( id )) continue;
                    App app = parse( id, f );
                    if (app != null) byId.put( id, app );
                }
            } catch (IOException | java.io.UncheckedIOException ex) {
                // an unreadable folder is skipped
            }
        }
        apps.addAll( byId.values() );
        apps.sort( (a, b) -> a.name().compareToIgnoreCase( b.name() ) );
    }

    /** The keys of the [Desktop Entry] group of a file (empty when it cannot be read). */
    static Map<String, String> read(Path file) {
        Map<String, String> v = new LinkedHashMap<>();
        boolean inEntry = false;
        try {
            for (String line : Files.readAllLines( file, StandardCharsets.UTF_8 )) {
                String l = line.strip();
                if (l.startsWith( "[" )) inEntry = l.equals( "[Desktop Entry]" );
                else if (inEntry && !l.startsWith( "#" ) && l.indexOf( '=' ) > 0) v.putIfAbsent( l.substring( 0, l.indexOf( '=' ) ).strip(), l.substring( l.indexOf( '=' ) + 1 ).strip() );
            }
        } catch (IOException | RuntimeException ex) {
            return Map.of();
        }
        return v;
    }

    /** A program from a file; null when it is not a program that should be shown. */
    private static App parse(String id, Path file) {
        Map<String, String> v = read( file );
        if (!"Application".equals( v.get( "Type" ) ) || "true".equals( v.get( "NoDisplay" ) ) || "true".equals( v.get( "Hidden" ) )) return null;
        if (v.get( "Name" ) == null || v.get( "Exec" ) == null) return null;
        return new App( id, v.get( "Name" ), v.get( "Exec" ), "true".equals( v.get( "Terminal" ) ) );
    }

    List<App> all() { return apps; }

    /** The program with this id (its file name), or null. */
    App find(String id) {
        for (App a : apps) if (a.id().equals( id )) return a;
        return null;
    }

    /** The programs that match what was typed, best first. */
    List<App> search(String query, int max) {
        record Hit(App app, int score) { }
        List<Hit> hits = new ArrayList<>();
        for (App a : apps) {
            int s = score( a.name().toLowerCase(), query.toLowerCase().strip() );
            if (s > 0) hits.add( new Hit( a, s ) );
        }
        hits.sort( (x, y) -> y.score() != x.score() ? y.score() - x.score() : x.app().name().compareToIgnoreCase( y.app().name() ) );
        List<App> out = new ArrayList<>();
        for (Hit h : hits) if (out.size() < max) out.add( h.app() );
        return out;
    }

    /** 100 = starts with it, 80 = a word starts with it, 60 = contains it, 30 = the letters occur in this order ("ffx" finds "firefox"), 0 = no match. */
    static int score(String name, String q) {
        if (q.isEmpty()) return 0;
        if (name.startsWith( q )) return 100;
        if (name.contains( " " + q )) return 80;
        if (name.contains( q )) return 60;
        int at = 0;
        for (char c : q.toCharArray()) {
            at = name.indexOf( c, at );
            if (at < 0) return 0;
            at++;
        }
        return 30;
    }

    /** Starts a program, detached. The line from Exec= is given to a shell after the placeholders (%f, %U...) were removed. */
    static String launch(App app) {
        String line = app.exec().replace( "%%", "\u0000" ).replaceAll( "%[fFuUdDnNickvm]", "" ).replace( '\u0000', '%' ).strip();
        if (app.terminal()) line = "x-terminal-emulator -e " + line;
        try {
            ProcessBuilder pb = new ProcessBuilder( "sh", "-c", line ).redirectErrorStream( true ).redirectOutput( ProcessBuilder.Redirect.DISCARD );
            pb.environment().putAll( Session.ENV );                      // every program learns that it runs in Studio
            pb.start();
            return null;
        } catch (IOException ex) {
            return ex.getMessage();
        }
    }
}
