package pkdesktop;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.regex.Pattern;

/**
 * Parsing and formatting numbers, SPEC.md chapters 4.1 and 4.3. The calculation is exact decimal arithmetic.
 *
 * @author petri
 */
public final class Numbers {

    private static final Pattern VALID = Pattern.compile( "^-?(\\d+\\.?\\d*|\\.\\d+)$" );

    private Numbers() { }

    /** A field's text as a number, or null if it is invalid. */
    public static BigDecimal parse(String text) {
        if (text == null) return null;
        String cleaned = text.replaceAll( "[^0-9,.\\-]", "" ).replace( ',', '.' );
        if (!VALID.matcher( cleaned ).matches()) return null;
        return new BigDecimal( cleaned );
    }

    /** The exact value without needless zeros and exponent, the decimal separator a point. */
    public static String formatNumber(BigDecimal v) {
        return v.signum() == 0 ? "0" : v.stripTrailingZeros().toPlainString();
    }

    /** Two decimals (half rounded away from zero), the decimal separator a point. */
    public static String formatMoney(BigDecimal v) {
        return v.setScale( 2, RoundingMode.HALF_UP ).toPlainString();
    }

    public static String format(BigDecimal v, String format) {
        return "money".equals( format ) ? formatMoney( v ) : formatNumber( v );
    }
}
