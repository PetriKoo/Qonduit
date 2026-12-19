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
 * Hakee kielestä riippumattoman määrittelyn tiedostot (kansio spec/) tässä järjestyksessä: ensin käyttäjän oma kansio
 * ({@code ~/.config/pkdesktop/spec/}, tai {@code $XDG_CONFIG_HOME/pkdesktop/spec/}; {@code PKDESKTOP_USER_SPEC} korvaa polun), sitten luokkapolulta
 * (jarissa), sitten työhakemiston spec/-kansiosta (ajo projektin juuresta). Käyttäjä voi siis ohittaa yksittäisen tiedoston
 * (esim. {@code theme.xml} tai {@code qml/windowframe.qml}) kopioimalla sen omaan kansioonsa ja muokkaamalla; muut tiedostot tulevat entiseen tapaan.
 *
 * @author petri
 */
public final class SpecFiles {

    private SpecFiles() { }

    private static final java.util.Set<String> announced = java.util.concurrent.ConcurrentHashMap.newKeySet();

    /** Käyttäjän oma spec-kansio (ei tarvitse olla olemassa). */
    public static Path userDir() {
        String override = System.getenv( "PKDESKTOP_USER_SPEC" );
        if (override != null && !override.isBlank()) return Path.of( override );
        String cfg = System.getenv( "XDG_CONFIG_HOME" );
        if (cfg != null && !cfg.isBlank()) return Path.of( cfg, "pkdesktop", "spec" );
        String home = System.getenv( "HOME" );   // Javan user.home ei seuraa HOME-muuttujaa
        return Path.of( home != null && !home.isBlank() ? home : System.getProperty( "user.home" ), ".config", "pkdesktop", "spec" );
    }

    /** Tiedoston osoite tai null, jos sitä ei löydy. */
    public static URL url(String relative) {
        if (!relative.contains( ".." ) && !relative.startsWith( "/" )) {   // käyttäjän oma tiedosto ohittaa valmiin
            Path user = userDir().resolve( relative );
            if (Files.isRegularFile( user )) {
                try {
                    if (announced.add( relative )) System.err.println( "Käytetään käyttäjän omaa tiedostoa: " + user );
                    return user.toUri().toURL();
                } catch (MalformedURLException ex) { }
            }
        }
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

    /** XML:n jäsennys turvallisesti (DOCTYPE kielletty). */
    public static Document parseXml(InputStream in) throws Exception {
        DocumentBuilderFactory f = DocumentBuilderFactory.newInstance();
        f.setFeature( XMLConstants.FEATURE_SECURE_PROCESSING, true );
        f.setFeature( "http://apache.org/xml/features/disallow-doctype-decl", true );
        return f.newDocumentBuilder().parse( in );
    }
}
