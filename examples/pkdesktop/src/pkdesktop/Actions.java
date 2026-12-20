package pkdesktop;

import java.util.Map;
import java.util.TreeMap;

/**
 * The ready-made actions types.xml refers to with the kind value (SPEC.md 4.5). The engine knows the actions and their
 * results; the user interface (the Qonduit module) shows them.
 *
 * @author petri
 */
public final class Actions {

    private Actions() { }

    /** Whether the action is defined (an unknown kind is an error when types.xml is read). */
    public static boolean isKnown(String kind) {
        return kind.equals( "count-report" );
    }

    /** The text of the count-report action: the desktop's objects by type. */
    public static String reportText(DesktopContainer root) {
        Map<String, Integer> counts = new TreeMap<>();
        count( root, counts );
        StringBuilder sb = new StringBuilder( "Desktop contents:\n" );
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
