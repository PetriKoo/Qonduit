package pkdesktop.app;

import java.io.IOException;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryNotEmptyException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Tiedostotoiminnot tavallista työpöytää varten: avaaminen oletusohjelmalla, uudelleennimeäminen, kopiointi, siirto, uusien tiedostojen ja kansioiden luonti sekä
 * roskakori freedesktop.org-määrityksen mukaan ({@code $XDG_DATA_HOME/Trash}). Lisäksi tiedostotyyppiä vastaavan kuvakkeen valinta.
 *
 * @author petri
 */
final class FileOps {

    private FileOps() { }

    // --- avaaminen ---

    /** Avaa tiedoston oletusohjelmalla ({@code xdg-open}, muuten {@code gio open}); {@code PKSESSION_OPENER} korvaa avaajan (testit). Palauttaa virheen tai null. */
    static String open(Path file, Map<String, String> env) {
        if (Files.isDirectory( file ) && ( System.getenv( "PKSESSION_OPENER" ) == null || System.getenv( "PKSESSION_OPENER" ).isBlank() )) return openFolder( file, env );
        String opener = System.getenv( "PKSESSION_OPENER" );
        if (opener == null || opener.isBlank()) opener = AppEntries.executableExists( "xdg-open" ) ? "xdg-open" : AppEntries.executableExists( "gio" ) ? "gio" : null;
        if (opener == null) return "Avaajaa (xdg-open) ei löytynyt";
        List<String> cmd = opener.equals( "gio" ) ? List.of( "gio", "open", file.toString() ) : List.of( opener, file.toString() );
        return AppEntries.run( cmd, file.getParent() == null ? null : file.getParent().toString(), env );
    }

    private static final List<String> FILE_MANAGERS = List.of( "thunar", "nautilus", "dolphin", "pcmanfm", "pcmanfm-qt", "nemo", "caja", "spacefm", "doublecmd", "krusader" );

    /**
     * Avaa kansion tiedostonhallinnassa. Oletussovellus ({@code xdg-open}) voi olla jokin muu kansioita käsittelevä ohjelma (esim. levynkäyttöanalysaattori),
     * joten käytetään ensin asennettua tunnettua tiedostonhallintaa ({@code PKSESSION_FILEMANAGER} korvaa valinnan) ja vasta sitten oletusta.
     */
    static String openFolder(Path dir, Map<String, String> env) {
        String chosen = System.getenv( "PKSESSION_FILEMANAGER" );
        List<String> candidates = chosen != null && !chosen.isBlank() ? List.of( chosen ) : FILE_MANAGERS;
        for (String fm : candidates) {
            if (AppEntries.executableExists( fm )) return AppEntries.run( List.of( fm, dir.toString() ), dir.toString(), env );
        }
        String opener = AppEntries.executableExists( "xdg-open" ) ? "xdg-open" : AppEntries.executableExists( "gio" ) ? "gio" : null;
        if (opener == null) return "Tiedostonhallintaa ei löytynyt";
        return AppEntries.run( opener.equals( "gio" ) ? List.of( "gio", "open", dir.toString() ) : List.of( opener, dir.toString() ), dir.toString(), env );
    }

    // --- nimet ---

    static final int MAX_NAME = 255;

    /** Tarkistaa tiedostonimen: ei tyhjä, ei polkuerottimia, ei . tai .., enintään 255 tavua. Palauttaa virheen tai null. */
    static String checkName(String name) {
        if (name == null || name.isBlank()) return "Nimi ei saa olla tyhjä";
        if (name.equals( "." ) || name.equals( ".." )) return "Nimi ei kelpaa";
        if (name.indexOf( '/' ) >= 0 || name.indexOf( '\0' ) >= 0) return "Nimessä ei saa olla merkkiä /";
        if (name.getBytes( StandardCharsets.UTF_8 ).length > MAX_NAME) return "Nimi on liian pitkä";
        return null;
    }

    /** Vapaa kohdenimi kansiossa: nimi, muuten "nimi (2).pääte", "nimi (3).pääte"… */
    static Path uniqueTarget(Path dir, String name) {
        Path p = dir.resolve( name );
        if (!Files.exists( p, java.nio.file.LinkOption.NOFOLLOW_LINKS )) return p;
        int dot = name.lastIndexOf( '.' );
        String base = dot > 0 ? name.substring( 0, dot ) : name, ext = dot > 0 ? name.substring( dot ) : "";
        for (int i = 2; i < 10000; i++) {
            p = dir.resolve( base + " (" + i + ")" + ext );
            if (!Files.exists( p, java.nio.file.LinkOption.NOFOLLOW_LINKS )) return p;
        }
        throw new IllegalStateException( "Vapaata nimeä ei löytynyt" );
    }

    /** Nimeää tiedoston tai kansion uudelleen samassa kansiossa; olemassa olevan päälle ei kirjoiteta. */
    static Path rename(Path src, String newName) throws IOException {
        String err = checkName( newName );
        if (err != null) throw new IOException( err );
        Path target = src.resolveSibling( newName );
        if (target.equals( src )) return src;
        if (Files.exists( target, java.nio.file.LinkOption.NOFOLLOW_LINKS )) throw new IOException( "Kohde \"" + newName + "\" on jo olemassa" );
        Files.move( src, target );
        return target;
    }

    // --- kopiointi ja siirto ---

    /** Siirtää kansioon ({@code unique}: vapaa nimi, jos kohde on jo olemassa). Kansiota ei voi siirtää omaan sisäänsä. */
    static Path move(Path src, Path dir) throws IOException {
        if (Files.isDirectory( src ) && ( dir.toAbsolutePath().normalize().startsWith( src.toAbsolutePath().normalize() ) )) throw new IOException( "Kansiota ei voi siirtää itsensä sisään" );
        Path target = uniqueTarget( dir, src.getFileName().toString() );
        try {
            Files.move( src, target, StandardCopyOption.ATOMIC_MOVE );
        } catch (IOException ex) {   // toinen levy: kopioi ja poista
            copyTree( src, target );
            deleteTree( src );
        }
        return target;
    }

    static Path copy(Path src, Path dir) throws IOException {
        if (Files.isDirectory( src ) && dir.toAbsolutePath().normalize().startsWith( src.toAbsolutePath().normalize() )) throw new IOException( "Kansiota ei voi kopioida itsensä sisään" );
        Path target = uniqueTarget( dir, src.getFileName().toString() );
        copyTree( src, target );
        return target;
    }

    static void copyTree(Path src, Path target) throws IOException {
        Files.walkFileTree( src, new SimpleFileVisitor<>() {
            @Override
            public FileVisitResult preVisitDirectory(Path d, BasicFileAttributes a) throws IOException {
                Files.createDirectories( target.resolve( src.relativize( d ).toString() ) );
                return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult visitFile(Path f, BasicFileAttributes a) throws IOException {
                Path t = target.resolve( src.relativize( f ).toString() );
                if (Files.isSymbolicLink( f )) Files.copy( f, t, java.nio.file.LinkOption.NOFOLLOW_LINKS, StandardCopyOption.COPY_ATTRIBUTES );
                else Files.copy( f, t, StandardCopyOption.COPY_ATTRIBUTES );
                return FileVisitResult.CONTINUE;
            }
        } );
    }

    static void deleteTree(Path p) throws IOException {
        if (!Files.isDirectory( p, java.nio.file.LinkOption.NOFOLLOW_LINKS )) { Files.deleteIfExists( p ); return; }
        Files.walkFileTree( p, new SimpleFileVisitor<>() {
            @Override
            public FileVisitResult visitFile(Path f, BasicFileAttributes a) throws IOException {
                Files.delete( f );
                return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult postVisitDirectory(Path d, IOException e) throws IOException {
                Files.delete( d );
                return FileVisitResult.CONTINUE;
            }
        } );
    }

    static Path createFolder(Path dir, String name) throws IOException {
        String err = checkName( name );
        if (err != null) throw new IOException( err );
        Path p = dir.resolve( name );
        try {
            return Files.createDirectory( p );
        } catch (FileAlreadyExistsException ex) {
            throw new IOException( "\"" + name + "\" on jo olemassa" );
        }
    }

    static Path createFile(Path dir, String name) throws IOException {
        String err = checkName( name );
        if (err != null) throw new IOException( err );
        try {
            return Files.createFile( dir.resolve( name ) );
        } catch (FileAlreadyExistsException ex) {
            throw new IOException( "\"" + name + "\" on jo olemassa" );
        }
    }

    // --- roskakori ---

    /** Siirtää roskakoriin ({@code Trash/files} ja {@code Trash/info}); palauttaa roskakoriin joutuneen tiedoston polun. */
    static Path trash(Path file, Path dataHome) throws IOException {
        Path trash = dataHome.resolve( "Trash" );
        Path files = trash.resolve( "files" ), info = trash.resolve( "info" );
        Files.createDirectories( files );
        Files.createDirectories( info );
        Path target = uniqueTarget( files, file.getFileName().toString() );
        String infoName = target.getFileName() + ".trashinfo";
        String content = "[Trash Info]\nPath=" + encodePath( file.toAbsolutePath() ) + "\nDeletionDate=" + LocalDateTime.now().format( DateTimeFormatter.ofPattern( "yyyy-MM-dd'T'HH:mm:ss" ) ) + "\n";
        Files.writeString( info.resolve( infoName ), content, StandardCharsets.UTF_8 );
        try {
            try {
                Files.move( file, target, StandardCopyOption.ATOMIC_MOVE );
            } catch (IOException ex) {
                copyTree( file, target );
                deleteTree( file );
            }
        } catch (IOException ex) {
            Files.deleteIfExists( info.resolve( infoName ) );
            throw ex;
        }
        return target;
    }

    private static String encodePath(Path p) {
        StringBuilder sb = new StringBuilder();
        for (Path part : p) sb.append( '/' ).append( URLEncoder.encode( part.toString(), StandardCharsets.UTF_8 ).replace( "+", "%20" ) );
        return sb.length() == 0 ? "/" : sb.toString();
    }

    // --- kuvakkeet ja tekstit ---

    private static final Set<String> IMAGES = Set.of( "png", "jpg", "jpeg", "gif", "bmp", "webp", "svg", "tif", "tiff", "ico" );

    /** Tiedoston kuvake: kuvatiedosto näytetään pienoiskuvana ({@code path:}), muut tyyppiä vastaavana teeman kuvakkeena ({@code theme:}). */
    static String iconFor(Path file, boolean directory) {
        if (directory) return "theme:folder";
        String name = file.getFileName().toString().toLowerCase( Locale.ROOT );
        int dot = name.lastIndexOf( '.' );
        String ext = dot >= 0 ? name.substring( dot + 1 ) : "";
        if (IMAGES.contains( ext )) {
            try {
                if (Files.size( file ) <= 15L * 1024 * 1024) return "path:" + file.toAbsolutePath();
            } catch (IOException ignored) { }
            return "theme:image-x-generic";
        }
        return "theme:" + switch (ext) {
            case "txt", "md", "log", "ini", "conf", "cfg", "rst", "tex" -> "text-x-generic";
            case "html", "htm", "xhtml" -> "text-html";
            case "pdf" -> "application-pdf";
            case "doc", "docx", "odt", "rtf", "fodt" -> "x-office-document";
            case "xls", "xlsx", "ods", "csv", "fods" -> "x-office-spreadsheet";
            case "ppt", "pptx", "odp", "fodp" -> "x-office-presentation";
            case "zip", "tar", "gz", "tgz", "xz", "bz2", "7z", "rar", "jar", "deb", "rpm" -> "package-x-generic";
            case "mp3", "ogg", "oga", "flac", "wav", "m4a", "opus", "mid", "midi" -> "audio-x-generic";
            case "mp4", "mkv", "avi", "webm", "mov", "wmv", "flv" -> "video-x-generic";
            case "java", "c", "h", "cpp", "hpp", "cs", "py", "js", "ts", "json", "xml", "yml", "yaml", "sql", "qml", "css", "php", "rb", "go", "rs" -> "text-x-script";
            case "sh", "bash", "run", "appimage" -> "application-x-executable";
            default -> Files.isExecutable( file ) ? "application-x-executable" : "text-x-generic";
        };
    }

    /** Koko luettavassa muodossa (esim. 12 kt, 3,4 Mt). */
    static String sizeText(long bytes) {
        if (bytes < 1024) return bytes + " t";
        double v = bytes / 1024.0;
        String[] units = { "kt", "Mt", "Gt", "Tt" };
        int i = 0;
        while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
        return String.format( Locale.forLanguageTag( "fi" ), v < 10 ? "%.1f %s" : "%.0f %s", v, units[i] );
    }
}
