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
 * File operations for an ordinary desktop: opening with the default program, renaming, copying, moving, creating new files and folders and
 * the trash according to the freedesktop.org specification ({@code $XDG_DATA_HOME/Trash}). Also choosing the icon matching the file type.
 *
 * @author petri
 */
final class FileOps {

    private FileOps() { }

    // --- opening ---

    /** Opens the file with the default program ({@code xdg-open}, otherwise {@code gio open}); {@code PKSESSION_OPENER} replaces the opener (tests). Returns an error or null. */
    static String open(Path file, Map<String, String> env) {
        if (Files.isDirectory( file ) && ( System.getenv( "PKSESSION_OPENER" ) == null || System.getenv( "PKSESSION_OPENER" ).isBlank() )) return openFolder( file, env );
        String opener = System.getenv( "PKSESSION_OPENER" );
        if (opener == null || opener.isBlank()) opener = AppEntries.executableExists( "xdg-open" ) ? "xdg-open" : AppEntries.executableExists( "gio" ) ? "gio" : null;
        if (opener == null) return "No opener (xdg-open) found";
        List<String> cmd = opener.equals( "gio" ) ? List.of( "gio", "open", file.toString() ) : List.of( opener, file.toString() );
        return AppEntries.run( cmd, file.getParent() == null ? null : file.getParent().toString(), env );
    }

    private static final List<String> FILE_MANAGERS = List.of( "thunar", "nautilus", "dolphin", "pcmanfm", "pcmanfm-qt", "nemo", "caja", "spacefm", "doublecmd", "krusader" );

    /**
     * Opens a folder in the file manager. The default application ({@code xdg-open}) may be some other program handling folders (e.g. a disk usage analyzer),
     * so an installed known file manager is used first ({@code PKSESSION_FILEMANAGER} replaces the choice) and only then the default.
     */
    static String openFolder(Path dir, Map<String, String> env) {
        String chosen = System.getenv( "PKSESSION_FILEMANAGER" );
        List<String> candidates = chosen != null && !chosen.isBlank() ? List.of( chosen ) : FILE_MANAGERS;
        for (String fm : candidates) {
            if (AppEntries.executableExists( fm )) return AppEntries.run( List.of( fm, dir.toString() ), dir.toString(), env );
        }
        String opener = AppEntries.executableExists( "xdg-open" ) ? "xdg-open" : AppEntries.executableExists( "gio" ) ? "gio" : null;
        if (opener == null) return "No file manager found";
        return AppEntries.run( opener.equals( "gio" ) ? List.of( "gio", "open", dir.toString() ) : List.of( opener, dir.toString() ), dir.toString(), env );
    }

    // --- names ---

    static final int MAX_NAME = 255;

    /** Checks a file name: not empty, no path separators, not . or .., at most 255 bytes. Returns an error or null. */
    static String checkName(String name) {
        if (name == null || name.isBlank()) return "The name must not be empty";
        if (name.equals( "." ) || name.equals( ".." )) return "Invalid name";
        if (name.indexOf( '/' ) >= 0 || name.indexOf( '\0' ) >= 0) return "The name must not contain the character /";
        if (name.getBytes( StandardCharsets.UTF_8 ).length > MAX_NAME) return "The name is too long";
        return null;
    }

    /** A free target name in the folder: the name, otherwise "name (2).ext", "name (3).ext"… */
    static Path uniqueTarget(Path dir, String name) {
        Path p = dir.resolve( name );
        if (!Files.exists( p, java.nio.file.LinkOption.NOFOLLOW_LINKS )) return p;
        int dot = name.lastIndexOf( '.' );
        String base = dot > 0 ? name.substring( 0, dot ) : name, ext = dot > 0 ? name.substring( dot ) : "";
        for (int i = 2; i < 10000; i++) {
            p = dir.resolve( base + " (" + i + ")" + ext );
            if (!Files.exists( p, java.nio.file.LinkOption.NOFOLLOW_LINKS )) return p;
        }
        throw new IllegalStateException( "No free name found" );
    }

    /** Renames a file or a folder in the same folder; an existing one is not overwritten. */
    static Path rename(Path src, String newName) throws IOException {
        String err = checkName( newName );
        if (err != null) throw new IOException( err );
        Path target = src.resolveSibling( newName );
        if (target.equals( src )) return src;
        if (Files.exists( target, java.nio.file.LinkOption.NOFOLLOW_LINKS )) throw new IOException( "The target \"" + newName + "\" already exists" );
        Files.move( src, target );
        return target;
    }

    // --- copying and moving ---

    /** Moves into a folder ({@code unique}: a free name if the target already exists). A folder cannot be moved into itself. */
    static Path move(Path src, Path dir) throws IOException {
        if (Files.isDirectory( src ) && ( dir.toAbsolutePath().normalize().startsWith( src.toAbsolutePath().normalize() ) )) throw new IOException( "A folder cannot be moved into itself" );
        Path target = uniqueTarget( dir, src.getFileName().toString() );
        try {
            Files.move( src, target, StandardCopyOption.ATOMIC_MOVE );
        } catch (IOException ex) {   // another disk: copy and delete
            copyTree( src, target );
            deleteTree( src );
        }
        return target;
    }

    static Path copy(Path src, Path dir) throws IOException {
        if (Files.isDirectory( src ) && dir.toAbsolutePath().normalize().startsWith( src.toAbsolutePath().normalize() )) throw new IOException( "A folder cannot be copied into itself" );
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
            throw new IOException( "\"" + name + "\" already exists" );
        }
    }

    static Path createFile(Path dir, String name) throws IOException {
        String err = checkName( name );
        if (err != null) throw new IOException( err );
        try {
            return Files.createFile( dir.resolve( name ) );
        } catch (FileAlreadyExistsException ex) {
            throw new IOException( "\"" + name + "\" already exists" );
        }
    }

    // --- trash ---

    /** Moves to the trash ({@code Trash/files} and {@code Trash/info}); returns the path of the file that went to the trash. */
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

    // --- icons and texts ---

    private static final Set<String> IMAGES = Set.of( "png", "jpg", "jpeg", "gif", "bmp", "webp", "svg", "tif", "tiff", "ico" );

    /** The file's icon: an image file is shown as a thumbnail ({@code path:}), others as the theme icon matching the type ({@code theme:}). */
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

    /** The size in a readable form (e.g. 12 kB, 3.4 MB). */
    static String sizeText(long bytes) {
        if (bytes < 1024) return bytes + " B";
        double v = bytes / 1024.0;
        String[] units = { "kB", "MB", "GB", "TB" };
        int i = 0;
        while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
        return String.format( Locale.ROOT, v < 10 ? "%.1f %s" : "%.0f %s", v, units[i] );
    }
}
