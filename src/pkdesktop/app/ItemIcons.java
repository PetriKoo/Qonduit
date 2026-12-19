package pkdesktop.app;

import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import javax.imageio.ImageIO;
import pkdesktop.DesktopItem;
import pkdesktop.SpecFiles;
import qonduit.client.DesktopApi;

/**
 * Olion oma kuvake (types.xml {@code <icon-field>}, SPEC.md 4.6): lukee kuvakekentän osoittaman kuvan ja lähettää sen isännälle
 * ({@link DesktopApi#defineIcon}). Pelkkä nimi haetaan ensin spec/icons-kansiosta, muuten arvo on polku (suhteellinen polku
 * työpöytätiedoston kansiosta). Virheellinen tai puuttuva kuva ei keskeytä mitään: olio näyttää tyypin kuvakkeen (tyhjä nimi).
 *
 * @author petri
 */
final class ItemIcons {

    private static final int MAX_BYTES = 512 * 1024;
    private static final int MAX_PIXELS = 1024;
    private static final Pattern VALID_NAME = Pattern.compile( "^[\\p{L}\\p{N}._-]{1,64}$" );

    private final DesktopApi desk;
    private Path baseDir = Path.of( "" ).toAbsolutePath();
    private final Map<String, String> known = new HashMap<>();   // lähde+versio -> isännän kuvakkeen nimi ("" = ei kelvannut)
    private final Set<String> sent = new HashSet<>();
    private final Set<String> warned = new HashSet<>();

    ItemIcons(DesktopApi desk) {
        this.desk = desk;
    }

    /** Suhteellisten polkujen lähtökansio (nykyisen työpöytätiedoston kansio). */
    void setBase(Path dir) {
        if (dir != null) baseDir = dir.toAbsolutePath();
    }

    /** Isännän kuvakkeen nimi oliolle tai tyhjä merkkijono (= tyypin kuvake). Lähettää kuvan isännälle tarvittaessa. */
    String nameFor(DesktopItem item) {
        String v = item.getIconName();
        if (v.isEmpty()) return "";
        try {
            if (!v.contains( "/" ) && !v.contains( "\\" ) && VALID_NAME.matcher( v ).matches() && SpecFiles.url( "icons/" + v ) != null) {
                if (sent.add( v )) {
                    try (var in = SpecFiles.open( "icons/" + v )) {
                        desk.defineIcon( v, in.readAllBytes() );
                    }
                }
                return v;
            }
            Path p = baseDir.resolve( v ).normalize();
            if (!Files.isRegularFile( p )) return fail( v, "tiedostoa ei löydy" );
            long size = Files.size( p );
            String key = p + "|" + size + "|" + Files.getLastModifiedTime( p ).toMillis();
            String known = this.known.get( key );
            if (known != null) return known;
            String problem = validate( p );
            if (problem != null) return remember( key, fail( v, problem ) );
            byte[] bytes = Files.readAllBytes( p );
            String name = "u-" + HexFormat.of().formatHex( MessageDigest.getInstance( "SHA-256" ).digest( key.getBytes( StandardCharsets.UTF_8 ) ) ).substring( 0, 24 );
            desk.defineIcon( name, bytes );
            return remember( key, name );
        } catch (IOException | java.security.NoSuchAlgorithmException | RuntimeException ex) {
            return fail( v, ex.getMessage() );
        }
    }

    /** Kelpaako tiedosto olion kuvaksi? Palauttaa null, jos kelpaa, muuten syyn (SPEC.md 4.6: PNG/JPEG/GIF/BMP, enintään 512 kt ja 1024 × 1024 px). */
    static String validate(Path p) {
        try {
            if (!Files.isRegularFile( p )) return "tiedostoa ei löydy";
            if (Files.size( p ) > MAX_BYTES) return "kuva on yli 512 kt";
            BufferedImage img = ImageIO.read( p.toFile() );
            if (img == null) return "ei ole tuettu kuva (PNG, JPEG, GIF tai BMP)";
            if (img.getWidth() > MAX_PIXELS || img.getHeight() > MAX_PIXELS) return "kuva on yli 1024 × 1024 px";
            return null;
        } catch (IOException | RuntimeException ex) {
            return String.valueOf( ex.getMessage() );
        }
    }

    /**
     * Kopioi pudotetun kuvan työpöydän kansion alikansioon {@code images} (pysyy mukana, vaikka alkuperäinen siirtyisi) ja palauttaa
     * suhteellisen polun, jonka voi tallentaa kuvakekenttään. Samanniminen samansisältöinen tiedosto käytetään uudelleen; erisisältöinen
     * saa nimeen -2, -3... Palauttaa null, jos kopiointi epäonnistuu.
     */
    String importImage(Path source) {
        try {
            Path dir = baseDir.resolve( "images" );
            Files.createDirectories( dir );
            String file = source.getFileName().toString().replaceAll( "[\\p{Cntrl}/\\\\]", "_" );
            int dot = file.lastIndexOf( '.' );
            String stem = dot > 0 ? file.substring( 0, dot ) : file, ext = dot > 0 ? file.substring( dot ) : "";
            byte[] data = Files.readAllBytes( source );
            for (int n = 1; n < 1000; n++) {
                Path target = dir.resolve( n == 1 ? file : stem + "-" + n + ext );
                if (!Files.exists( target )) {
                    Files.write( target, data );
                    return "images/" + target.getFileName();
                }
                if (java.util.Arrays.equals( Files.readAllBytes( target ), data )) return "images/" + target.getFileName();
            }
            return null;
        } catch (IOException ex) {
            System.err.println( "Kuvan kopiointi epäonnistui (" + source + "): " + ex.getMessage() );
            return null;
        }
    }

    /**
     * Esikatselukuva kuvakekentän arvolle (enintään 64 × 64 px PNG data-osoitteena) tai tyhjä, jos arvo ei osoita kelvolliseen kuvaan.
     * Arvon tulkinta on sama kuin kuvakkeella: pelkkä nimi haetaan ensin spec/icons-kansiosta, muuten polku (suhteellinen työpöytätiedoston kansiosta).
     */
    String thumbnail(String value) {
        String v = value == null ? "" : value.trim();
        if (v.isEmpty()) return "";
        try {
            byte[] bytes;
            if (!v.contains( "/" ) && !v.contains( "\\" ) && VALID_NAME.matcher( v ).matches() && SpecFiles.url( "icons/" + v ) != null) {
                try (var in = SpecFiles.open( "icons/" + v )) {
                    bytes = in.readAllBytes();
                }
            } else {
                Path p = baseDir.resolve( v ).normalize();
                if (validate( p ) != null) return "";
                bytes = Files.readAllBytes( p );
            }
            BufferedImage img = ImageIO.read( new java.io.ByteArrayInputStream( bytes ) );
            if (img == null) return "";
            double scale = Math.min( 1.0, 64.0 / Math.max( img.getWidth(), img.getHeight() ) );
            int w = Math.max( 1, (int) Math.round( img.getWidth() * scale ) ), h = Math.max( 1, (int) Math.round( img.getHeight() * scale ) );
            BufferedImage out = new BufferedImage( w, h, BufferedImage.TYPE_INT_ARGB );
            java.awt.Graphics2D g = out.createGraphics();
            g.setRenderingHint( java.awt.RenderingHints.KEY_INTERPOLATION, java.awt.RenderingHints.VALUE_INTERPOLATION_BILINEAR );
            g.drawImage( img, 0, 0, w, h, null );
            g.dispose();
            java.io.ByteArrayOutputStream png = new java.io.ByteArrayOutputStream();
            ImageIO.write( out, "png", png );
            return "data:image/png;base64," + java.util.Base64.getEncoder().encodeToString( png.toByteArray() );
        } catch (IOException | RuntimeException ex) {
            return "";
        }
    }

    private String remember(String key, String name) {
        known.put( key, name );
        return name;
    }

    private String fail(String value, String reason) {
        if (warned.add( value + reason )) System.err.println( "Olion kuvaketta ei voitu käyttää (" + value + "): " + reason );
        return "";
    }
}
