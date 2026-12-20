package pkdesktop.app;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Stream;

/**
 * Installed programs according to the freedesktop.org specifications: {@code .desktop} files from the folders {@code $XDG_DATA_HOME/applications} and
 * {@code $XDG_DATA_DIRS/*}{@code /applications} (and Flatpak's and Snap's exports). Reads the names (by language), icons, categories and the run command
 * ({@code Exec}, field codes) and starts the programs. Other desktop environments find the same files.
 *
 * @author petri
 */
final class AppEntries {

    /** One program. {@code icon} is the icon's name or an absolute path (empty = no icon). */
    record Entry(String id, Path file, String name, String genericName, String comment, String exec, String icon, List<String> categories,
                 boolean terminal, String workDir, boolean noDisplay, boolean hidden, List<String> onlyShowIn, List<String> notShowIn, String tryExec,
                 Map<String, String> raw) { }

    private AppEntries() { }

    // --- lookup ---

    /** The program folders in order of priority (the user's own first). */
    static List<Path> applicationDirs(Map<String, String> env, Path home) {
        List<Path> dirs = new ArrayList<>();
        String dataHome = env.get( "XDG_DATA_HOME" );
        Path dh = dataHome != null && !dataHome.isBlank() ? Path.of( dataHome ) : home.resolve( ".local/share" );
        dirs.add( dh.resolve( "applications" ) );
        String dataDirs = env.get( "XDG_DATA_DIRS" );
        for (String d : ( dataDirs != null && !dataDirs.isBlank() ? dataDirs : "/usr/local/share:/usr/share" ).split( ":" )) {
            if (!d.isBlank()) dirs.add( Path.of( d ).resolve( "applications" ) );
        }
        for (String extra : List.of( "/var/lib/flatpak/exports/share", home + "/.local/share/flatpak/exports/share", "/var/lib/snapd/desktop" )) {
            Path p = Path.of( extra ).resolve( "applications" );
            if (!dirs.contains( p )) dirs.add( p );
        }
        return dirs;
    }

    /** Reads all programs to show; the first file of a same-named id wins. Hidden ones and those not belonging to the environment are left out. */
    static List<Entry> scan(List<Path> dirs, String desktopName, Locale locale) {
        Map<String, Entry> byId = new LinkedHashMap<>();
        Set<String> seen = new java.util.HashSet<>();
        for (Path dir : dirs) {
            if (!Files.isDirectory( dir )) continue;
            try (Stream<Path> files = Files.walk( dir, 4 )) {
                for (Path f : (Iterable<Path>) files.filter( p -> p.getFileName().toString().endsWith( ".desktop" ) && Files.isRegularFile( p ) )::iterator) {
                    String id = dir.relativize( f ).toString().replace( '/', '-' );
                    if (!seen.add( id )) continue;   // an earlier folder hides a later one
                    Entry e = parse( f, id, locale );
                    if (e != null && shown( e, desktopName )) byId.put( id, e );
                }
            } catch (IOException | java.io.UncheckedIOException ex) {
                // the folder could not be read: skipped
            }
        }
        return new ArrayList<>( byId.values() );
    }

    /** Whether the program belongs in the menu: Type=Application, not Hidden nor NoDisplay, OnlyShowIn/NotShowIn and TryExec are satisfied. */
    static boolean shown(Entry e, String desktopName) {
        if (e.hidden() || e.noDisplay() || e.exec().isBlank()) return false;
        if (!e.onlyShowIn().isEmpty() && e.onlyShowIn().stream().noneMatch( s -> s.equalsIgnoreCase( desktopName ) )) return false;
        if (e.notShowIn().stream().anyMatch( s -> s.equalsIgnoreCase( desktopName ) )) return false;
        if (!e.tryExec().isBlank() && !executableExists( e.tryExec() )) return false;
        return true;
    }

    static boolean executableExists(String cmd) {
        if (cmd.startsWith( "/" )) return Files.isExecutable( Path.of( cmd ) );
        String path = System.getenv( "PATH" );
        if (path == null) return false;
        for (String d : path.split( ":" )) if (!d.isBlank() && Files.isExecutable( Path.of( d, cmd ) )) return true;
        return false;
    }

    // --- parsing ---

    /** Reads one file; null if it is not a valid application ({@code Type=Application}). */
    static Entry parse(Path file, String id, Locale locale) {
        List<String> lines;
        try {
            lines = Files.readAllLines( file, StandardCharsets.UTF_8 );
        } catch (IOException ex) {   // also invalid UTF-8 (MalformedInputException)
            try {
                lines = Files.readAllLines( file, StandardCharsets.ISO_8859_1 );
            } catch (IOException ex2) {
                return null;
            }
        }
        Map<String, String> raw = new LinkedHashMap<>();
        boolean inEntry = false;
        for (String line : lines) {
            String l = line.strip();
            if (l.isEmpty() || l.startsWith( "#" )) continue;
            if (l.startsWith( "[" )) {
                if (inEntry) break;   // a second group (Desktop Action ...) begins
                inEntry = l.equals( "[Desktop Entry]" );
                continue;
            }
            if (!inEntry) continue;
            int eq = l.indexOf( '=' );
            if (eq <= 0) continue;
            raw.putIfAbsent( l.substring( 0, eq ).strip(), unescape( l.substring( eq + 1 ).strip() ) );
        }
        if (!"Application".equals( raw.get( "Type" ) )) return null;
        String name = localized( raw, "Name", locale );
        if (name == null || name.isBlank()) return null;
        name = name.replace( "\\;", ";" );   // \; is an escape only in list fields
        return new Entry( id, file, name, nz( localized( raw, "GenericName", locale ) ).replace( "\\;", ";" ), nz( localized( raw, "Comment", locale ) ).replace( "\\;", ";" ), nz( raw.get( "Exec" ) ),
                nz( raw.get( "Icon" ) ), list( raw.get( "Categories" ) ), bool( raw.get( "Terminal" ) ), nz( raw.get( "Path" ) ), bool( raw.get( "NoDisplay" ) ),
                bool( raw.get( "Hidden" ) ), list( raw.get( "OnlyShowIn" ) ), list( raw.get( "NotShowIn" ) ), nz( raw.get( "TryExec" ) ), raw );
    }

    /** The value by language: key[lang_COUNTRY], key[lang], default (a simplified order following the specification). */
    static String localized(Map<String, String> raw, String key, Locale locale) {
        String lang = locale.getLanguage(), country = locale.getCountry();
        List<String> tries = new ArrayList<>();
        if (!lang.isEmpty() && !country.isEmpty()) tries.add( key + "[" + lang + "_" + country + "]" );
        if (!lang.isEmpty()) tries.add( key + "[" + lang + "]" );
        tries.add( key );
        for (String t : tries) if (raw.containsKey( t )) return raw.get( t );
        return null;
    }

    private static String nz(String s) { return s == null ? "" : s; }

    private static boolean bool(String s) { return "true".equalsIgnoreCase( s ) || "1".equals( s ); }

    /** A semicolon-separated list ({@code \;} is a literal semicolon). */
    static List<String> list(String s) {
        List<String> out = new ArrayList<>();
        if (s == null) return out;
        StringBuilder cur = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt( i );
            if (c == '\\' && i + 1 < s.length() && s.charAt( i + 1 ) == ';') { cur.append( ';' ); i++; }
            else if (c == ';') { if (cur.length() > 0) out.add( cur.toString() ); cur.setLength( 0 ); }
            else cur.append( c );
        }
        if (cur.length() > 0) out.add( cur.toString() );
        return out;
    }

    /** The string's escape codes: \s space, \n, \t, \r and \\ (the semicolon escape stays for parsing lists). */
    static String unescape(String s) {
        if (s.indexOf( '\\' ) < 0) return s;
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt( i );
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt( ++i );
                switch (n) {
                    case 's' -> sb.append( ' ' );
                    case 'n' -> sb.append( '\n' );
                    case 't' -> sb.append( '\t' );
                    case 'r' -> sb.append( '\r' );
                    case '\\' -> sb.append( '\\' );
                    case ';' -> sb.append( "\\;" );
                    default -> sb.append( c ).append( n );
                }
            } else {
                sb.append( c );
            }
        }
        return sb.toString();
    }

    // --- environment and autostart ---

    /** The language from the environment variables ({@code LC_ALL}, {@code LC_MESSAGES}, {@code LANG}; e.g. {@code fi_FI.UTF-8}); the default is English. */
    static Locale localeFromEnv(Map<String, String> env) {
        for (String key : List.of( "LC_ALL", "LC_MESSAGES", "LANG" )) {
            String v = env.get( key );
            if (v == null || v.isBlank() || v.equals( "C" ) || v.equals( "POSIX" )) continue;
            int cut = v.length();
            for (char c : new char[] { '.', '@' }) { int i = v.indexOf( c ); if (i >= 0 && i < cut) cut = i; }
            return Locale.forLanguageTag( v.substring( 0, cut ).replace( '_', '-' ) );
        }
        return Locale.ENGLISH;
    }

    /**
     * The programs to start at the beginning of the session: {@code $XDG_CONFIG_HOME/autostart} and {@code $XDG_CONFIG_DIRS/autostart}; the same file name in the own folder hides
     * the system's. {@code Hidden=true} skips, {@code OnlyShowIn}, {@code NotShowIn} and {@code TryExec} are taken into account ({@code NoDisplay} does not prevent).
     */
    static List<Entry> autostart(Map<String, String> env, Path home, String desktopName, Locale locale) {
        List<Path> dirs = new ArrayList<>();
        String cfg = env.get( "XDG_CONFIG_HOME" );
        dirs.add( ( cfg != null && !cfg.isBlank() ? Path.of( cfg ) : home.resolve( ".config" ) ).resolve( "autostart" ) );
        String cfgDirs = env.get( "XDG_CONFIG_DIRS" );
        for (String d : ( cfgDirs != null && !cfgDirs.isBlank() ? cfgDirs : "/etc/xdg" ).split( ":" )) if (!d.isBlank()) dirs.add( Path.of( d ).resolve( "autostart" ) );
        Map<String, Entry> byName = new LinkedHashMap<>();
        Set<String> seen = new java.util.HashSet<>();
        for (Path dir : dirs) {
            if (!Files.isDirectory( dir )) continue;
            try (Stream<Path> files = Files.list( dir )) {
                for (Path f : (Iterable<Path>) files.filter( p -> p.getFileName().toString().endsWith( ".desktop" ) ).sorted()::iterator) {
                    String id = f.getFileName().toString();
                    if (!seen.add( id )) continue;
                    Entry e = parse( f, id, locale );
                    if (e == null || e.hidden() || e.exec().isBlank()) continue;
                    if (!e.onlyShowIn().isEmpty() && e.onlyShowIn().stream().noneMatch( x -> x.equalsIgnoreCase( desktopName ) )) continue;
                    if (e.notShowIn().stream().anyMatch( x -> x.equalsIgnoreCase( desktopName ) )) continue;
                    if (!e.tryExec().isBlank() && !executableExists( e.tryExec() )) continue;
                    byName.put( id, e );
                }
            } catch (IOException | java.io.UncheckedIOException ex) {
                // the folder could not be read: skipped
            }
        }
        return new ArrayList<>( byName.values() );
    }

    // --- categories ---

    private static final List<String> MAIN = List.of( "AudioVideo", "Development", "Education", "Game", "Graphics", "Network", "Office", "Science", "Settings", "System", "Utility" );

    /** The program's main menu category (the menu specification): the first known main category in its Categories list; Audio and Video belong to AudioVideo; otherwise {@code Other}. */
    static String mainCategory(Entry e) {
        for (String c : e.categories()) {
            if (MAIN.contains( c )) return c;
            if (c.equals( "Audio" ) || c.equals( "Video" )) return "AudioVideo";
        }
        return "Other";
    }

    static List<String> mainCategories() { return MAIN; }

    // --- running ---

    /**
     * Builds the run command from the {@code Exec} line: quotes and escapes, field codes (%f %F %u %U are replaced with the given files or removed, %i = --icon name,
     * %c = the program's name, %k = the .desktop file's path, %% = %, deprecated codes are removed).
     */
    static List<String> command(Entry e, List<String> files) {
        List<String> tokens = tokenize( e.exec() );
        List<String> out = new ArrayList<>();
        for (String t : tokens) {
            switch (t) {
                case "%f" -> { if (!files.isEmpty()) out.add( files.get( 0 ) ); }
                case "%F" -> out.addAll( files );
                case "%u" -> { if (!files.isEmpty()) out.add( toUrl( files.get( 0 ) ) ); }
                case "%U" -> { for (String f : files) out.add( toUrl( f ) ); }
                case "%i" -> { if (!e.icon().isBlank()) { out.add( "--icon" ); out.add( e.icon() ); } }
                default -> {
                    String x = t.replace( "%c", e.name() ).replace( "%k", e.file().toString() ).replace( "%%", "\u0000" );
                    x = x.replaceAll( "%[fFuUdDnNvm]", "" ).replace( "%i", "" ).replace( '\u0000', '%' );
                    if (!x.isEmpty() || t.isEmpty()) out.add( x );
                }
            }
        }
        return out;
    }

    private static String toUrl(String f) { return f.contains( "://" ) ? f : Path.of( f ).toUri().toString(); }

    /** The Exec line into words: spaces separate, "quotes" group and inside them \" \` \$ \\ are escapes. */
    static List<String> tokenize(String exec) {
        List<String> out = new ArrayList<>();
        StringBuilder cur = new StringBuilder();
        boolean inQuote = false, has = false;
        for (int i = 0; i < exec.length(); i++) {
            char c = exec.charAt( i );
            if (inQuote) {
                if (c == '\\' && i + 1 < exec.length() && "\"`$\\".indexOf( exec.charAt( i + 1 ) ) >= 0) { cur.append( exec.charAt( ++i ) ); }
                else if (c == '"') inQuote = false;
                else cur.append( c );
            } else if (c == '"') {
                inQuote = true;
                has = true;
            } else if (c == ' ' || c == '\t') {
                if (cur.length() > 0 || has) { out.add( cur.toString() ); cur.setLength( 0 ); has = false; }
            } else if (c == '\\' && i + 1 < exec.length()) {   // the Exec line's own escape outside quotes (\\ -> \)
                cur.append( exec.charAt( ++i ) );
            } else {
                cur.append( c );
            }
        }
        if (cur.length() > 0 || has) out.add( cur.toString() );
        return out;
    }

    private static final List<String[]> TERMINALS = List.of(
            new String[] { "x-terminal-emulator", "-e" }, new String[] { "gnome-terminal", "--" }, new String[] { "konsole", "-e" },
            new String[] { "xfce4-terminal", "-x" }, new String[] { "mate-terminal", "-x" }, new String[] { "lxterminal", "-e" }, new String[] { "xterm", "-e" } );

    /** Opens a terminal in the given folder (the first terminal program found). Returns an error or null. */
    static String openTerminal(Path dir, Map<String, String> extraEnv) {
        for (String t : List.of( "x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "mate-terminal", "lxterminal", "alacritty", "kitty", "xterm" )) {
            if (executableExists( t )) return run( List.of( t ), dir.toString(), extraEnv );
        }
        return "No terminal found";
    }

    /** Starts a program detached (the output is discarded); {@code files} replace the field codes. Returns an error text or null. */
    static String launch(Entry e, List<String> files, Map<String, String> extraEnv) {
        List<String> cmd = command( e, files );
        if (cmd.isEmpty()) return "Empty run command";
        if (e.terminal()) {
            List<String> wrapped = null;
            for (String[] t : TERMINALS) {
                if (executableExists( t[0] )) {
                    wrapped = new ArrayList<>( List.of( t ) );
                    wrapped.addAll( cmd );
                    break;
                }
            }
            if (wrapped == null) return "No terminal found (Terminal=true)";
            cmd = wrapped;
        }
        return run( cmd, e.workDir(), extraEnv );
    }

    /** Starts a command detached; on an error returns a text. */
    static String run(List<String> cmd, String workDir, Map<String, String> extraEnv) {
        ProcessBuilder pb = new ProcessBuilder( cmd );
        if (workDir != null && !workDir.isBlank() && Files.isDirectory( Path.of( workDir ) )) pb.directory( Path.of( workDir ).toFile() );
        pb.environment().putAll( extraEnv );
        pb.redirectInput( ProcessBuilder.Redirect.from( new java.io.File( "/dev/null" ) ) );
        pb.redirectOutput( ProcessBuilder.Redirect.DISCARD );
        pb.redirectError( ProcessBuilder.Redirect.DISCARD );
        try {
            pb.start();
            return null;
        } catch (IOException ex) {
            return ex.getMessage();
        }
    }
}
