package pkdesktop;

import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.transform.OutputKeys;
import javax.xml.transform.Transformer;
import javax.xml.transform.TransformerFactory;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;

/**
 * Paikalliset käyttäjätunnukset (SPEC.md luku 5.1). Salasanoja ei tallenneta: tallennetaan
 * suola ja PBKDF2-tiiviste. Jokaisella käyttäjällä on oma työpöytätiedostonsa.
 * Suojaa vain käyttäjien erottelun ohjelmassa, ei tiedostoja käyttöjärjestelmän tasolla.
 *
 * @author petri
 */
public final class UserStore {

    public static final int ITERATIONS = 600_000;
    public static final int MIN_PASSWORD_LENGTH = 6;
    private static final Pattern NAME = Pattern.compile( "[\\p{L}\\p{N}_-][\\p{L}\\p{N}_.-]{0,31}" );

    private record Account(String name, byte[] salt, int iterations, byte[] hash) { }

    private final Path base;
    private final Map<String, Account> accounts = new LinkedHashMap<>();   // avain: pienillä kirjaimilla
    private String last = "";
    private final SecureRandom random = new SecureRandom();

    public UserStore(Path base) {
        this.base = base;
        load();
    }

    public static Path defaultBase() {
        return Path.of( System.getProperty( "user.home" ), ".pkdesktop" );
    }

    public List<String> names() {
        List<String> list = new ArrayList<>();
        accounts.values().forEach( a -> list.add( a.name() ) );
        return list;
    }

    public boolean isEmpty() { return accounts.isEmpty(); }

    public boolean exists(String name) { return accounts.containsKey( key( name ) ); }

    /** Viimeksi kirjautunut käyttäjä (esitäyttö), tai tyhjä. */
    public String getLastUser() { return last; }

    public void setLastUser(String name) {
        last = name;
        save();
    }

    /** Käyttäjän työpöytätiedosto. */
    public Path desktopFile(String name) {
        return base.resolve( "users" ).resolve( name ).resolve( "desktop.xml" );
    }

    /** Onko tunnus sallittu (SPEC.md 5.1). */
    public static boolean isValidName(String name) {
        return NAME.matcher( name ).matches();
    }

    /** Luo käyttäjän; virheellinen syöte antaa IllegalArgumentException-poikkeuksen suomenkielisellä viestillä. */
    public String create(String name, char[] password) {
        name = name.trim();
        if (!isValidName( name )) {
            throw new IllegalArgumentException( "Tunnuksessa saa olla kirjaimia, numeroita sekä merkit _ - ja . (1–32 merkkiä, ei alkaa pisteellä)." );
        }
        if (exists( name )) throw new IllegalArgumentException( "Tunnus on jo käytössä." );
        if (password.length < MIN_PASSWORD_LENGTH) {
            throw new IllegalArgumentException( "Salasanan pitää olla vähintään " + MIN_PASSWORD_LENGTH + " merkkiä." );
        }
        byte[] salt = new byte[16];
        random.nextBytes( salt );
        accounts.put( key( name ), new Account( name, salt, ITERATIONS, hashPassword( password, salt, ITERATIONS ) ) );
        last = name;
        save();
        return name;
    }

    /** Palauttaa käyttäjän tallennetun nimen, jos salasana täsmää, muuten null. */
    public String verify(String name, char[] password) {
        Account a = accounts.get( key( name ) );
        if (a == null) {
            // Tuntemattomalle tunnukselle lasketaan silti tiiviste, ettei vastausaika paljasta tunnuksen olemassaoloa
            hashPassword( password, new byte[16], ITERATIONS );
            return null;
        }
        byte[] got = hashPassword( password, a.salt(), a.iterations() );
        return MessageDigest.isEqual( got, a.hash() ) ? a.name() : null;
    }

    /** PBKDF2-HMAC-SHA256, 256 bittiä (SPEC.md 5.1). */
    public static byte[] hashPassword(char[] password, byte[] salt, int iterations) {
        PBEKeySpec spec = new PBEKeySpec( password, salt, iterations, 256 );
        try {
            return SecretKeyFactory.getInstance( "PBKDF2WithHmacSHA256" ).generateSecret( spec ).getEncoded();
        } catch (GeneralSecurityException ex) {
            throw new IllegalStateException( ex );
        } finally {
            spec.clearPassword();
        }
    }

    private static String key(String name) { return name.trim().toLowerCase( Locale.ROOT ); }

    private Path file() { return base.resolve( "users.xml" ); }

    private void load() {
        if (!Files.exists( file() )) return;
        try (var in = Files.newInputStream( file() )) {
            Element root = SpecFiles.parseXml( in ).getDocumentElement();
            last = root.getAttribute( "last" );
            for (Node n = root.getFirstChild(); n != null; n = n.getNextSibling()) {
                if (n instanceof Element e && e.getTagName().equals( "user" )) {
                    Base64.Decoder d = Base64.getDecoder();
                    Account a = new Account( e.getAttribute( "name" ), d.decode( e.getAttribute( "salt" ) ),
                            Integer.parseInt( e.getAttribute( "iterations" ) ), d.decode( e.getAttribute( "hash" ) ) );
                    accounts.put( key( a.name() ), a );
                }
            }
        } catch (Exception ex) {
            System.err.println( "Käyttäjätiedoston luku epäonnistui: " + ex );
        }
    }

    private void save() {
        try {
            Document doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().newDocument();
            Element root = doc.createElement( "users" );
            root.setAttribute( "last", last );
            doc.appendChild( root );
            Base64.Encoder enc = Base64.getEncoder();
            for (Account a : accounts.values()) {
                Element e = doc.createElement( "user" );
                e.setAttribute( "name", a.name() );
                e.setAttribute( "salt", enc.encodeToString( a.salt() ) );
                e.setAttribute( "iterations", String.valueOf( a.iterations() ) );
                e.setAttribute( "hash", enc.encodeToString( a.hash() ) );
                root.appendChild( e );
            }
            Files.createDirectories( base );
            Path tmp = file().resolveSibling( "users.xml.tmp" );
            Transformer t = TransformerFactory.newInstance().newTransformer();
            t.setOutputProperty( OutputKeys.INDENT, "yes" );
            t.setOutputProperty( OutputKeys.ENCODING, "UTF-8" );
            try (OutputStream out = Files.newOutputStream( tmp )) {
                t.transform( new DOMSource( doc ), new StreamResult( out ) );
            }
            try {   // vain omistajan luku- ja kirjoitusoikeus, jos järjestelmä tukee
                Files.setPosixFilePermissions( tmp, PosixFilePermissions.fromString( "rw-------" ) );
            } catch (UnsupportedOperationException ex) { }
            Files.move( tmp, file(), StandardCopyOption.REPLACE_EXISTING );
        } catch (Exception ex) {
            System.err.println( "Käyttäjätiedoston tallennus epäonnistui: " + ex );
        }
    }
}
