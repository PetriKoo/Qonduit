package pkdesktop;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.net.MalformedURLException;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Document;

/**
 * Looks up the files of the language-independent definition (the spec/ folder) in this order: first the user's own folder
 * ({@code ~/.config/pkdesktop/spec/}, or {@code $XDG_CONFIG_HOME/pkdesktop/spec/}; {@code PKDESKTOP_USER_SPEC} replaces the path), then from the class path
 * (in the jar), then from the working directory's spec/ folder (running from the project's root). So the user can override a single file
 * (e.g. {@code theme.xml} or {@code qml/windowframe.qml}) by copying it to their own folder and editing it; the other files come as before.
 *
 * @author petri
 */
public final class SpecFiles {

    private SpecFiles() { }

    private static final java.util.Set<String> announced = java.util.concurrent.ConcurrentHashMap.newKeySet();

    /** The user's own spec folder (does not need to exist). */
    public static Path userDir() {
        String override = System.getenv( "PKDESKTOP_USER_SPEC" );
        if (override != null && !override.isBlank()) return Path.of( override );
        String cfg = System.getenv( "XDG_CONFIG_HOME" );
        if (cfg != null && !cfg.isBlank()) return Path.of( cfg, "pkdesktop", "spec" );
        String home = System.getenv( "HOME" );   // Java's user.home does not follow the HOME variable
        return Path.of( home != null && !home.isBlank() ? home : System.getProperty( "user.home" ), ".config", "pkdesktop", "spec" );
    }

    /** The file's address, or null if it is not found. */
    public static URL url(String relative) {
        if (!relative.contains( ".." ) && !relative.startsWith( "/" )) {   // the user's own file overrides the shipped one
            Path user = userDir().resolve( relative );
            if (Files.isRegularFile( user )) {
                try {
                    if (announced.add( relative )) System.err.println( "Using the user's own file: " + user );
                    return user.toUri().toURL();
                } catch (MalformedURLException ex) { }
            }
        }
        return shippedUrl( relative );
    }

    /** The shipped file's address (the jar or the spec folder, not the user's own file), or null if it is not found. */
    public static URL shippedUrl(String relative) {
        URL u = SpecFiles.class.getResource( "/spec/" + relative );
        if (u != null) return u;
        Path p = Path.of( "spec", relative );
        if (Files.isRegularFile( p )) {
            try {
                return p.toUri().toURL();
            } catch (MalformedURLException ex) { }
        }
        return null;
    }

    public static InputStream open(String relative) throws IOException {
        URL u = url( relative );
        if (u == null) throw new FileNotFoundException( "spec/" + relative );
        return u.openStream();
    }

    /** Parsing XML safely (DOCTYPE forbidden). */
    public static Document parseXml(InputStream in) throws Exception {
        DocumentBuilderFactory f = DocumentBuilderFactory.newInstance();
        f.setFeature( XMLConstants.FEATURE_SECURE_PROCESSING, true );
        f.setFeature( "http://apache.org/xml/features/disallow-doctype-decl", true );
        return f.newDocumentBuilder().parse( in );
    }
}
