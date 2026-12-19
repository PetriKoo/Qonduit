package pkdesktop;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.regex.Pattern;

/**
 * Lukujen jäsennys ja muotoilu, SPEC.md luvut 4.1 ja 4.3. Laskenta on tarkkaa desimaaliaritmetiikkaa.
 *
 * @author petri
 */
public final class Numbers {

    private static final Pattern VALID = Pattern.compile( "^-?(\\d+\\.?\\d*|\\.\\d+)$" );

    private Numbers() { }

    /** Kentän teksti luvuksi tai null, jos se on virheellinen. */
    public static BigDecimal parse(String text) {
        if (text == null) return null;
        String cleaned = text.replaceAll( "[^0-9,.\\-]", "" ).replace( ',', '.' );
        if (!VALID.matcher( cleaned ).matches()) return null;
        return new BigDecimal( cleaned );
    }

    /** Tarkka arvo ilman turhia nollia ja eksponenttia, desimaalierotin pilkku. */
    public static String formatNumber(BigDecimal v) {
        return v.signum() == 0 ? "0" : v.stripTrailingZeros().toPlainString().replace( '.', ',' );
    }

    /** Kaksi desimaalia (puoli pyöristetään poispäin nollasta), desimaalierotin pilkku. */
    public static String formatMoney(BigDecimal v) {
        return v.setScale( 2, RoundingMode.HALF_UP ).toPlainString().replace( '.', ',' );
    }

    public static String format(BigDecimal v, String format) {
        return "money".equals( format ) ? formatMoney( v ) : formatNumber( v );
    }
}
