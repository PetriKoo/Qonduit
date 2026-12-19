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
 * Asennetut ohjelmat freedesktop.org-määritysten mukaan: {@code .desktop}-tiedostot kansioista {@code $XDG_DATA_HOME/applications} ja
 * {@code $XDG_DATA_DIRS/*}{@code /applications} (sekä Flatpakin ja Snapin viennit). Lukee nimet (kielen mukaan), kuvakkeet, luokat ja suorituskomennon
 * ({@code Exec}, kenttäkoodit) ja käynnistää ohjelmat. Samat tiedostot löytävät muutkin työpöytäympäristöt.
 *
 * @author petri
 */
final class AppEntries {

    /** Yksi ohjelma. {@code icon} on kuvakkeen nimi tai absoluuttinen polku (tyhjä = ei kuvaketta). */
    record Entry(String id, Path file, String name, String genericName, String comment, String exec, String icon, List<String> categories,
                 boolean terminal, String workDir, boolean noDisplay, boolean hidden, List<String> onlyShowIn, List<String> notShowIn, String tryExec,
                 Map<String, String> raw) { }

    private AppEntries() { }

    // --- haku ---

    /** Ohjelmakansiot tärkeysjärjestyksessä (käyttäjän omat ensin). */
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

    /** Lukee kaikki näytettävät ohjelmat; ensimmäinen samannimisen tunnuksen tiedosto voittaa. Piilotetut ja ympäristöön kuulumattomat jätetään pois. */
    static List<Entry> scan(List<Path> dirs, String desktopName, Locale locale) {
        Map<String, Entry> byId = new LinkedHashMap<>();
        Set<String> seen = new java.util.HashSet<>();
        for (Path dir : dirs) {
            if (!Files.isDirectory( dir )) continue;
            try (Stream<Path> files = Files.walk( dir, 4 )) {
                for (Path f : (Iterable<Path>) files.filter( p -> p.getFileName().toString().endsWith( ".desktop" ) && Files.isRegularFile( p ) )::iterator) {
                    String id = dir.relativize( f ).toString().replace( '/', '-' );
                    if (!seen.add( id )) continue;   // aiempi kansio peittää myöhemmän
                    Entry e = parse( f, id, locale );
                    if (e != null && shown( e, desktopName )) byId.put( id, e );
                }
            } catch (IOException | java.io.UncheckedIOException ex) {
                // kansiota ei voitu lukea: ohitetaan
            }
        }
        return new ArrayList<>( byId.values() );
    }

    /** Kuuluuko ohjelma valikkoon: Type=Application, ei Hidden eikä NoDisplay, OnlyShowIn/NotShowIn ja TryExec täyttyvät. */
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

    // --- jäsennys ---

    /** Lukee yhden tiedoston; null, jos se ei ole kelvollinen sovellus ({@code Type=Application}). */
    static Entry parse(Path file, String id, Locale locale) {
        List<String> lines;
        try {
            lines = Files.readAllLines( file, StandardCharsets.UTF_8 );
        } catch (IOException ex) {   // myös virheellinen UTF-8 (MalformedInputException)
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
                if (inEntry) break;   // toinen ryhmä (Desktop Action ...) alkaa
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
        name = name.replace( "\\;", ";" );   // \; on pako vain luettelokentissä
        return new Entry( id, file, name, nz( localized( raw, "GenericName", locale ) ).replace( "\\;", ";" ), nz( localized( raw, "Comment", locale ) ).replace( "\\;", ";" ), nz( raw.get( "Exec" ) ),
                nz( raw.get( "Icon" ) ), list( raw.get( "Categories" ) ), bool( raw.get( "Terminal" ) ), nz( raw.get( "Path" ) ), bool( raw.get( "NoDisplay" ) ),
                bool( raw.get( "Hidden" ) ), list( raw.get( "OnlyShowIn" ) ), list( raw.get( "NotShowIn" ) ), nz( raw.get( "TryExec" ) ), raw );
    }

    /** Kielen mukainen arvo: avain[lang_COUNTRY], avain[lang], oletus (määrityksen mukainen yksinkertaistettu järjestys). */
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

    /** Puolipisteillä erotettu lista ({@code \;} on kirjaimellinen puolipiste). */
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

    /** Merkkijonon pakoodit: \s välilyönti, \n, \t, \r ja \\ (puolipisteen pako säilyy listojen jäsennystä varten). */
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

    // --- ympäristö ja automaattinen käynnistys ---

    /** Kieli ympäristömuuttujista ({@code LC_ALL}, {@code LC_MESSAGES}, {@code LANG}; esim. {@code fi_FI.UTF-8}); oletus suomi. */
    static Locale localeFromEnv(Map<String, String> env) {
        for (String key : List.of( "LC_ALL", "LC_MESSAGES", "LANG" )) {
            String v = env.get( key );
            if (v == null || v.isBlank() || v.equals( "C" ) || v.equals( "POSIX" )) continue;
            int cut = v.length();
            for (char c : new char[] { '.', '@' }) { int i = v.indexOf( c ); if (i >= 0 && i < cut) cut = i; }
            return Locale.forLanguageTag( v.substring( 0, cut ).replace( '_', '-' ) );
        }
        return Locale.forLanguageTag( "fi" );
    }

    /**
     * Istunnon alussa käynnistettävät ohjelmat: {@code $XDG_CONFIG_HOME/autostart} ja {@code $XDG_CONFIG_DIRS/autostart}; sama tiedostonimi omassa kansiossa peittää
     * järjestelmän. {@code Hidden=true} ohittaa, {@code OnlyShowIn}, {@code NotShowIn} ja {@code TryExec} otetaan huomioon ({@code NoDisplay} ei estä).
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
                // kansiota ei voitu lukea: ohitetaan
            }
        }
        return new ArrayList<>( byName.values() );
    }

    // --- luokat ---

    private static final List<String> MAIN = List.of( "AudioVideo", "Development", "Education", "Game", "Graphics", "Network", "Office", "Science", "Settings", "System", "Utility" );

    /** Ohjelman päävalikkoluokka (valikkomääritys): ensimmäinen tunnettu pääluokka sen Categories-listassa; Audio ja Video kuuluvat luokkaan AudioVideo; muuten {@code Other}. */
    static String mainCategory(Entry e) {
        for (String c : e.categories()) {
            if (MAIN.contains( c )) return c;
            if (c.equals( "Audio" ) || c.equals( "Video" )) return "AudioVideo";
        }
        return "Other";
    }

    static List<String> mainCategories() { return MAIN; }

    // --- suoritus ---

    /**
     * Rakentaa suorituskomennon {@code Exec}-rivistä: lainausmerkit ja pakomerkit, kenttäkoodit (%f %F %u %U korvataan annetuilla tiedostoilla tai poistetaan, %i = --icon nimi,
     * %c = ohjelman nimi, %k = .desktop-tiedoston polku, %% = %, vanhentuneet koodit poistetaan).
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

    /** Exec-rivin sanoiksi: välilyönnit erottavat, "lainausmerkit" ryhmittävät ja niiden sisällä \" \` \$ \\ ovat pakoja. */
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
            } else if (c == '\\' && i + 1 < exec.length()) {   // Exec-rivin oma pako ulkopuolella (\\ -> \)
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

    /** Avaa päätteen annettuun kansioon (ensimmäinen löytyvä pääteohjelma). Palauttaa virheen tai null. */
    static String openTerminal(Path dir, Map<String, String> extraEnv) {
        for (String t : List.of( "x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "mate-terminal", "lxterminal", "alacritty", "kitty", "xterm" )) {
            if (executableExists( t )) return run( List.of( t ), dir.toString(), extraEnv );
        }
        return "Päätettä ei löytynyt";
    }

    /** Käynnistää ohjelman irrallaan (tuloste hylätään); {@code files} korvaavat kenttäkoodit. Palauttaa virheen tekstin tai null. */
    static String launch(Entry e, List<String> files, Map<String, String> extraEnv) {
        List<String> cmd = command( e, files );
        if (cmd.isEmpty()) return "Tyhjä suorituskomento";
        if (e.terminal()) {
            List<String> wrapped = null;
            for (String[] t : TERMINALS) {
                if (executableExists( t[0] )) {
                    wrapped = new ArrayList<>( List.of( t ) );
                    wrapped.addAll( cmd );
                    break;
                }
            }
            if (wrapped == null) return "Päätettä ei löytynyt (Terminal=true)";
            cmd = wrapped;
        }
        return run( cmd, e.workDir(), extraEnv );
    }

    /** Käynnistää komennon irrallaan; virheessä palauttaa tekstin. */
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
