package pkdesktop;

import java.util.Map;
import java.util.TreeMap;

/**
 * Valmiit toiminnot, joihin types.xml viittaa kind-arvolla (SPEC.md 4.5). Moottori tuntee toiminnot ja niiden
 * tulokset; käyttöliittymä (Qonduit-moduuli) näyttää ne.
 *
 * @author petri
 */
public final class Actions {

    private Actions() { }

    /** Onko toiminto määritelty (tuntematon kind on virhe types.xml:ää luettaessa). */
    public static boolean isKnown(String kind) {
        return kind.equals( "count-report" );
    }

    /** count-report-toiminnon teksti: työpöydän oliot tyypeittäin. */
    public static String reportText(DesktopContainer root) {
        Map<String, Integer> counts = new TreeMap<>();
        count( root, counts );
        StringBuilder sb = new StringBuilder( "Työpöydän sisältö:\n" );
        counts.forEach( (type, n) -> sb.append( "  " ).append( type ).append( ": " ).append( n ).append( '\n' ) );
        return sb.toString();
    }

    private static void count(DesktopContainer c, Map<String, Integer> counts) {
        for (DesktopItem item : c.getChildren()) {
            counts.merge( item.getType().getId(), 1, Integer::sum );
            if (item instanceof DesktopContainer sub) count( sub, counts );
        }
    }
}
